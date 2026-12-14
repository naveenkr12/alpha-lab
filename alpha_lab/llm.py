"""LLM clients. OpenAILLM = real calls (structured JSON output). MockLLM (mock.py) = scripted, for offline demos/tests.
The agents only ever see the `complete_json` interface, so orchestration is identical in both modes.

Cost-safety policy of OpenAILLM (v0.2, borrowed/adapted from the independent v0_1 prototype):
  * tokens are RESERVED before dispatch (input chars/3 + max output); a call that could breach the cap is never sent;
  * only rate-limit (429-type) errors are retried -- anything else may already have been processed/billed, so NO blind retry;
  * tokens of every response received are accounted, even if the JSON is unusable (truncated / refusal / bad JSON);
  * every call is appended to an audit file (prompts, raw output, tokens, finish reason). The API key is never logged;
  * `store=False` is requested so the provider does not keep completions for later retrieval (not a claim about all retention)."""
from __future__ import annotations
import json, os, time
from dataclasses import dataclass


@dataclass
class LLMResult:
    parsed: dict
    tokens_in: int
    tokens_out: int
    raw: str = ""
    model: str = ""


class LLMError(RuntimeError):
    """kind in {ambiguous, truncated, refusal, bad_json, rate_limit, budget}. tokens_* = billed tokens that must still be accounted."""
    def __init__(self, msg, tokens_in=0, tokens_out=0, kind="error"):
        super().__init__(msg)
        self.tokens_in, self.tokens_out, self.kind = tokens_in, tokens_out, kind


class BudgetExceeded(LLMError):
    def __init__(self, msg):
        super().__init__(msg, kind="budget")


def load_env_file(path):
    try:
        for line in open(path):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    except FileNotFoundError:
        pass


class OpenAILLM:
    name = "openai"

    def __init__(self, cfg: dict, models: dict | None = None):
        from openai import OpenAI
        from .config import ROOT
        load_env_file(ROOT / ".env")
        load_env_file(ROOT.parent / "alpha_lab" / ".env")          # dev copy falls back to the live folder's .env
        if not os.environ.get("OPENAI_API_KEY"):
            raise RuntimeError("OPENAI_API_KEY missing. Put it in .env (see .env.example); never paste it in chat.")
        self.client = OpenAI()
        default = cfg["llm"].get("model_default") or os.environ.get("OPENAI_MODEL") or "gpt-5-mini"
        self.models = {"hypothesis": default, "critic_thesis": default, "implement": default, "critic_results": default, "single": default}
        self.models.update(models or {})
        self.max_out = cfg["llm"]["max_output_tokens"]
        self.cap = cfg["budgets"]["max_total_tokens"]
        self.committed = 0                                         # billed tokens so far (in + out)
        self.audit_path = None                                     # set by the orchestrator -> runs/<id>/llm_audit.jsonl
        self.max_rate_retries = 3

    # ------------------------------------------------------------------ helpers
    def _audit(self, **rec):
        if not self.audit_path:
            return
        with open(self.audit_path, "a") as f:
            f.write(json.dumps({"ts": round(time.time(), 2), **rec}, default=str) + "\n")

    def _create(self, kw):
        """chat.completions with max_completion_tokens; falls back to max_tokens only if the API rejects the parameter name
        (a 400 raised before any generation, so it is safe to resend)."""
        try:
            return self.client.chat.completions.create(max_completion_tokens=self.max_out, **kw)
        except Exception as e:
            if "max_completion_tokens" in str(e) and type(e).__name__ == "BadRequestError":
                return self.client.chat.completions.create(max_tokens=self.max_out, **kw)
            raise

    # ------------------------------------------------------------------ main entry
    def complete_json(self, role: str, system: str, user: str, schema: dict, ctx=None) -> LLMResult:
        model = self.models[role]
        reserve = (len(system) + len(user)) // 3 + 200 + self.max_out
        if self.committed + reserve > self.cap:
            self._audit(role=role, model=model, status="blocked_by_reservation", committed=self.committed, reserve=reserve, cap=self.cap)
            raise BudgetExceeded(f"reservation {reserve} + committed {self.committed} would exceed token cap {self.cap}; call not sent")
        kw = dict(model=model, messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                  response_format={"type": "json_schema", "json_schema": {"name": schema["name"], "strict": True, "schema": schema["schema"]}},
                  extra_body={"store": False})
        eff = os.environ.get("OPENAI_REASONING_EFFORT")
        if eff:
            kw["reasoning_effort"] = eff                           # low/medium/high, only for models that support it
        resp, t0 = None, time.time()
        for attempt in range(self.max_rate_retries + 1):
            try:
                resp = self._create(kw)
                break
            except Exception as e:
                if type(e).__name__ == "RateLimitError" and attempt < self.max_rate_retries:
                    self._audit(role=role, model=model, status="rate_limited_retry", attempt=attempt, error=str(e)[:300])
                    time.sleep(3 * (attempt + 1)); continue
                kind = "rate_limit" if type(e).__name__ == "RateLimitError" else "ambiguous"
                self._audit(role=role, model=model, status=f"error_{kind}", error_type=type(e).__name__, error=str(e)[:500])
                raise LLMError(f"{type(e).__name__}: {str(e)[:300]} (not retried: the request may already have been processed/billed)",
                               kind=kind) from None
        u = getattr(resp, "usage", None)
        tin, tout = (getattr(u, "prompt_tokens", 0) or 0), (getattr(u, "completion_tokens", 0) or 0)
        self.committed += tin + tout
        ch = resp.choices[0]
        txt, finish = (ch.message.content or ""), getattr(ch, "finish_reason", None)
        base = dict(role=role, model=model, tokens_in=tin, tokens_out=tout, finish_reason=finish, latency_sec=round(time.time() - t0, 2),
                    system_chars=len(system), user=user, raw=txt, ctx=ctx if isinstance(ctx, dict) else None)
        if finish == "length":
            self._audit(status="truncated", **base)
            raise LLMError(f"output truncated at max_output_tokens={self.max_out} (reasoning models spend hidden tokens: raise llm.max_output_tokens)",
                           tin, tout, kind="truncated")
        if getattr(ch.message, "refusal", None):
            self._audit(status="refusal", **base)
            raise LLMError("model refused", tin, tout, kind="refusal")
        try:
            parsed = json.loads(txt)
        except json.JSONDecodeError as e:
            self._audit(status="bad_json", **base)
            raise LLMError(f"unparseable JSON ({e}); billed tokens accounted, not retried", tin, tout, kind="bad_json") from None
        self._audit(status="ok", **base)
        return LLMResult(parsed, tin, tout, txt, model)

    def check_schemas(self, schemas: dict) -> dict:
        """Cheap probe: send each strict schema with a tiny output cap. A 400 on an unsupported keyword shows up immediately."""
        out = {}
        for name, schema in schemas.items():
            kw = dict(model=self.models["hypothesis"], messages=[{"role": "user", "content": "Reply with a minimal valid object."}],
                      response_format={"type": "json_schema", "json_schema": {"name": schema["name"], "strict": True, "schema": schema["schema"]}},
                      extra_body={"store": False})
            try:
                try:
                    self.client.chat.completions.create(max_completion_tokens=64, **kw)
                except Exception as e:
                    if "max_completion_tokens" in str(e) and type(e).__name__ == "BadRequestError":
                        self.client.chat.completions.create(max_tokens=64, **kw)
                    else:
                        raise
                out[name] = "accepted"
            except Exception as e:
                msg = str(e)
                if "output limit was reached" in msg or "max_tokens" in msg and "reached" in msg:
                    out[name] = "accepted (probe hit its 64-token output cap, which happens after schema validation)"
                else:
                    out[name] = f"REJECTED: {type(e).__name__}: {msg[:200]}"
        return out

"""Planner/orchestrator: runs the bounded research loop. Rules (not an LLM) decide gating, repair, revision, stopping.
LLM roles: hypothesis, thesis critic, implementation, results critic. Everything numeric is deterministic."""
from __future__ import annotations
import json, time
import numpy as np
import pandas as pd

from .llm import LLMError, BudgetExceeded
from .manifest import build_manifest
from .agents import HypothesisAgent, ThesisCritic, ImplementationAgent, ResultsCritic, SingleAgent
from . import prompts as P
from .backtest import Market, evaluate, clean_json
from .placebo import make_market
from .registry import RunStore, Budget, code_version
from . import crossmemory
from .sandbox import run_candidate
from .stats import deflated_sharpe_ratio
from . import factors as FX
from . import trials_global as TG
import hashlib
from .vet import vet_code


# ---------------------------------------------------------------- gates & diagnosis (pure functions)
def check_gates_dev(m: dict, vr, g: dict) -> dict:
    checks = {
        "coverage": (m["coverage"], g["min_coverage"], m["coverage"] >= g["min_coverage"]),
        "mean_ic>min": (m["ic_mean"], g["min_mean_ic"], m["ic_mean"] > g["min_mean_ic"]),
        "ic_tstat_nw": (m["ic_tstat_nw"], g["min_ic_tstat_nw"], (m["ic_tstat_nw"] or -9) >= g["min_ic_tstat_nw"]),
        "net_sharpe>min": (m["net_sharpe"], g["min_net_sharpe"], (m["net_sharpe"] if np.isfinite(m["net_sharpe"]) else -9) > g["min_net_sharpe"]),
        "mean_daily_turnover": (m["mean_daily_turnover"], g["max_mean_daily_turnover"], m["mean_daily_turnover"] <= g["max_mean_daily_turnover"]),
        "complexity_nodes": (vr.n_nodes if vr else None, g["max_complexity_nodes"], (vr.n_nodes <= g["max_complexity_nodes"]) if vr else True),
    }
    _pnl_gate(checks, m, g)
    _factor_gate(checks, m, g)
    failed = [k for k, v in checks.items() if not v[2]]
    return {"passed": not failed, "failed": failed,
            "checks": {k: {"value": v[0], "threshold": v[1], "pass": bool(v[2])} for k, v in checks.items()}}


def _factor_gate(checks: dict, m: dict, g: dict) -> None:
    """Revision #22 (optional, absent in every shipped config): the IC left after removing beta/size/vol/momentum/reversal/sector
    must itself be significant. m['factor_neutral_ic_tstat'] is filled by the orchestrator before the gate check."""
    thr = g.get("min_factor_neutral_ic_tstat")
    if thr is None:
        return
    v = m.get("factor_neutral_ic_tstat")
    checks["factor_neutral_ic_tstat"] = (v, thr, v is not None and np.isfinite(v) and v >= thr)


def _pnl_gate(checks: dict, m: dict, g: dict) -> None:
    """Protocol v0.4: the strategy's own net P&L must be statistically significant, not only the rank IC. Off unless the config has the key."""
    thr = g.get("min_net_pnl_tstat")
    if thr is None:
        return
    v = m.get("net_pnl_tstat")
    checks["net_pnl_tstat"] = (v, thr, v is not None and np.isfinite(v) and v >= thr)


def check_gates_val(m: dict, g: dict) -> dict:
    checks = {
        "mean_ic>min": (m["ic_mean"], g["min_mean_ic"], m["ic_mean"] > g["min_mean_ic"]),
        "ic_tstat_nw": (m["ic_tstat_nw"], g["min_ic_tstat_nw"], (m["ic_tstat_nw"] or -9) >= g["min_ic_tstat_nw"]),
        "net_sharpe>min": (m["net_sharpe"], g["min_net_sharpe"], (m["net_sharpe"] if np.isfinite(m["net_sharpe"]) else -9) > g["min_net_sharpe"]),
    }
    _pnl_gate(checks, m, g)
    failed = [k for k, v in checks.items() if not v[2]]
    return {"passed": not failed, "failed": failed,
            "checks": {k: {"value": v[0], "threshold": v[1], "pass": bool(v[2])} for k, v in checks.items()}}


def rule_diagnosis(m: dict, gates: dict, g: dict, weak_after_costs: bool = False) -> str:
    t, ic = m["ic_tstat_nw"], m["ic_mean"]
    gs, ns = m["gross_sharpe"], m["net_sharpe"]
    if m["coverage"] < g["min_coverage"]: return "low_coverage"
    if t is not None and t <= -2.0: return "wrong_sign"
    if gates["passed"]:
        if m["sector_neutral_ic"] < 0.5 * ic: return "sector_exposure"
        if m["ic_years_total"] and m["ic_years_positive"] / m["ic_years_total"] < 0.6: return "unstable_across_years"
        return "promising"
    if ic > 0 and t is not None and t >= 1.5 and np.isfinite(gs) and gs > 0 and (not np.isfinite(ns) or ns <= 0) \
            and (not np.isfinite(ns) or gs - ns >= 0.5): return "cost_kill"        # real signal, but costs eat >= 0.5 Sharpe
    if "mean_daily_turnover" in gates["failed"]: return "cost_kill"
    # revision #28 (F4, opt-in): the IC itself clears its gate and ONLY the net-P&L / net-Sharpe gates fail -> a real signal that is
    # weak after costs, not "no_signal" (pl_nudge_r1:C002 had IC t 5.25 and was labelled no_signal)
    if (weak_after_costs and ic > 0 and t is not None and t >= g["min_ic_tstat_nw"]
            and set(gates["failed"]) <= {"net_pnl_tstat", "net_sharpe>min"}):
        return "weak_after_costs"
    if t is None or t < 1.5: return "no_signal"
    if m["ic_years_total"] and m["ic_years_positive"] / m["ic_years_total"] < 0.6: return "unstable_across_years"
    return "no_signal"


def _nf(x, spec):
    """Format a metric that is None after a JSON round-trip (NaN is stored as null) without crashing a resumed run."""
    return "nan" if x is None else format(x, spec)


def classify_vet_failure(error_type: str, error: str) -> str:
    e = (error or "").lower()
    if "no space left" in e or "errno 28" in e or "memoryerror" in e or "killed" in e:
        return "environment_error"                       # infrastructure, not the candidate's fault: never repaired, never counted as a coding bug
    if error_type == "causality_violation" or "future" in e or "look-ahead" in e or "over time" in e:
        return "timing_violation"
    return "coding_bug"


def _rank_frame(sig: pd.DataFrame, dates) -> pd.DataFrame:
    return sig.loc[dates].rank(axis=1)


def _mean_rowwise_corr(a: pd.DataFrame, b: pd.DataFrame) -> float:
    ad, bd = a.sub(a.mean(axis=1), axis=0), b.sub(b.mean(axis=1), axis=0)
    num = (ad * bd).sum(axis=1)
    den = np.sqrt((ad ** 2).sum(axis=1) * (bd ** 2).sum(axis=1))
    return float((num / den).replace([np.inf, -np.inf], np.nan).mean())


EMPTY_OUTPUT_COVERAGE = 0.10   # below this share of universe-days with a score the output is treated as a code bug (not a sparse design)
EMPTY_OUTPUT_MSG = ("OUTPUT IS (ALMOST) EMPTY: only %.0f%% of universe-days have a score (the gate needs 80%%). Common causes: "
                    "(1) `panel - panel.mean(axis=1)` (or / or *) aligns the per-DATE Series with the ticker COLUMNS and gives all-NaN: "
                    "use ops.cs_demean(x), ops.cs_zscore(x) or ops.cs_rank(x) instead; (2) a long window plus a delay leaves no history; "
                    "(3) a where/mask condition that is almost never true. Fix the code so most stocks get a score every day; keep the thesis.")


WEAK_AFTER_COSTS_ADVICE = ("The rank IC is strong (its t-stat clears the gate) but the strategy's NET P&L t-stat and/or net Sharpe after costs "
                           "miss their gates. Keep the SAME economic idea and the same core score. Make the score slower and less noisy so the "
                           "book trades less: e.g. average it over 5-10 days (ops.ts_mean or ops.ts_decay_linear), use longer baseline windows, "
                           "winsorize outliers. Do NOT add new conditions, filters or a new mechanism, and do NOT change the sign.")


class Orchestrator:
    def __init__(self, cfg: dict, llm, run_id: str, use_critic: bool = True, use_memory: bool = True, label: str = "multi_agent",
                 cross_memory: bool = False, cross_memory_dir=None, rich_feedback: bool = False, novelty_check: bool = False,
                 paper_cards: int = 0, nudge: dict | None = None):
        self.cfg, self.llm, self.run_id = cfg, llm, run_id
        # protocols whose earlier ideas count as "the same question" for memory / novelty (v0.3 lists 0.2: same horizon, more data)
        self._mem_versions = [str(cfg["protocol_version"])] + [str(x) for x in cfg.get("memory", {}).get("same_as", [])]
        self.use_critic, self.use_memory, self.label = use_critic, use_memory, label
        self.store, self.budget = RunStore(cfg, run_id), Budget(cfg)
        # cross-run memory (system revision #3): OFF by default. The exact block GPT sees is saved in the run folder and reused on resume.
        self.cross_memory, self._xmem, self._xmem_runs = bool(cross_memory), "", []
        # Stage 1b (system revision #4), both OFF by default: richer cross-run feedback, and a cheap novelty pre-check before any critic/code tokens
        self.rich_feedback, self.novelty_check, self._prior = bool(rich_feedback), bool(novelty_check), []
        xdir = cross_memory_dir or crossmemory.default_runs_dir()
        if self.novelty_check:
            npth = self.store.dir / "novelty_index.json"
            if npth.exists():
                self._prior = json.loads(npth.read_text())
            else:
                self._prior = [{"name": e["name"], "run": e["run"], "id": e["id"], "status": e["status"], "diag": e["diag"]}
                               for e in crossmemory.collect(xdir, run_id, self._mem_versions)]
                npth.write_text(json.dumps(self._prior))
        if self.cross_memory:
            xp = self.store.dir / "cross_memory.txt"
            if xp.exists():
                self._xmem = xp.read_text()
                if self._xmem == "(no earlier real-data runs)":
                    self._xmem = ""
                self._xmem_runs = json.loads((self.store.dir / "cross_memory_runs.json").read_text()) if (self.store.dir / "cross_memory_runs.json").exists() else []
            else:
                self._xmem, self._xmem_runs = crossmemory.build_block(xdir, run_id, self._mem_versions if len(self._mem_versions) > 1 else self._mem_versions[0],
                                                                      style="rich" if self.rich_feedback else "basic",
                                                                      include_other=bool(cfg.get("memory", {}).get("include_other_protocols")))
                xp.write_text(self._xmem or "(no earlier real-data runs)")
                (self.store.dir / "cross_memory_runs.json").write_text(json.dumps(self._xmem_runs))
        # Stage 5a (system revision #9), OFF by default: literature cards for the Hypothesis agent
        # researcher nudge (revision #21): frozen per run; a resumed run reuses the saved one even if the flag is omitted
        from . import nudge as NG
        self.nudge = NG.load_saved(self.store.dir) or nudge
        if self.nudge and not (self.store.dir / "nudge.json").exists():
            NG.save(self.store.dir, self.nudge)
        self.paper_cards, self._cards, self._card_tried, self._card_hist = int(paper_cards or 0), [], {}, {}
        if self.paper_cards:
            from . import papercards as PC
            self._cards = PC.load()
            pc = self.store.dir / "paper_cards_context.json"
            if pc.exists():
                self._card_tried = json.loads(pc.read_text())
            else:
                pv = self._mem_versions
                self._card_tried = PC.family_counts(crossmemory.collect(xdir, run_id, pv) + crossmemory.collect(xdir, run_id, pv, match="other"))
                pc.write_text(json.dumps(self._card_tried))
            hp = self.store.dir / "paper_cards_history.json"      # system revision #14: per-card results of earlier runs, frozen per run
            if hp.exists():
                self._card_hist = json.loads(hp.read_text())
            else:
                self._card_hist = PC.card_history(xdir, run_id)
                hp.write_text(json.dumps(self._card_hist))
        self.val_end = cfg["splits"]["validation"][1]
        self.mkt = make_market(cfg, max_date=self.val_end)          # holdout rows are NEVER loaded in the research loop
        # revision #23: trials of the WHOLE project (real-data runs of the same question), frozen per run for reproducible resumes
        gp = self.store.dir / "global_trials.json"
        if gp.exists():
            self._gprior = json.loads(gp.read_text())
        else:
            self._gprior = TG.prior(xdir, run_id, self._mem_versions)
            gp.write_text(json.dumps(self._gprior))
        # revision #25: shadow backtests of a random share of critic-rejected theses (measures the critic on real outcomes)
        self.shadow_rate = float(cfg.get("experiments", {}).get("shadow_rate") or 0.0)
        self.planted = cfg.get("planted") or None
        self.hyp = HypothesisAgent(llm, cfg, self.budget)
        self.tcrit = ThesisCritic(llm, cfg, self.budget)
        self.impl = ImplementationAgent(llm, cfg, self.budget)
        self.rcrit = ResultsCritic(llm, cfg, self.budget)
        self.single = SingleAgent(llm, cfg, self.budget)
        self.is_single = label.startswith("single")
        self.fps: dict[str, str] = {}
        self.rank_frames: dict[str, pd.DataFrame] = {}
        self.dev_dates = self.mkt.window("dev")
        self.sub_dates = self.dev_dates[::5]
        self._planted_rf = (_rank_frame(self.mkt.planted_score.where(self.mkt.universe), self.sub_dates)
                            if self.planted and hasattr(self.mkt, "planted_score") else None)
        # revisions #27 (F1) and #28 (F4): both OFF unless the protocol file asks for them
        pl = cfg.get("planner", {})
        self.weak_revise = bool(pl.get("weak_after_costs_revision"))                      # F4 part 2: one rule-driven revision (OFF in shipped configs: replay showed it did not help)
        self.weak_rev = bool(pl.get("weak_after_costs_label")) or self.weak_revise        # F4 part 1: the diagnosis label
        self.xrun_thr = cfg.get("dedup", {}).get("cross_run_rank_corr")
        self.library, self.library_info = None, None
        if self.xrun_thr is not None:
            synthetic = bool(self.planted) or cfg.get("placebo", {}).get("permute_labels_seed") is not None or getattr(llm, "name", "") == "mock"
            if not synthetic:
                from .dedup import SignalLibrary
                self.library = SignalLibrary(cfg, self.mkt, self.sub_dates, xdir, run_id, self._mem_versions, self.xrun_thr)
                self.library_info = self.library.build()
            else:
                self.library_info = {"entries": 0, "note": "synthetic world or mock: cross-run library not used (in-run check only)"}
        self.revisions_by_root: dict[str, int] = {}
        self.pending_revisions: list[dict] = []
        self.stop_reason = None
        self.new_ideas, self.dup_streak, self.llm_fail_streak, self.max_new = 0, 0, 0, None

    # ---------------------------------------------------------------- memory
    def memory_summary(self) -> str:
        if not self.use_memory:
            return "(research memory disabled for this run)"
        cur = self._in_run_memory()
        if not self._xmem:                       # flag off (or nothing earlier): byte-identical to v0.2 behaviour
            return cur
        return self._xmem + "\n\nTHIS RUN SO FAR:\n" + cur

    def _in_run_memory(self) -> str:
        if not self.store.candidates:
            return "(empty: no candidates tried yet)"
        lines = []
        for c in self.store.candidates.values():
            t = c.get("thesis", {})
            d = c.get("dev", {}).get("metrics") if c.get("dev") else None
            ev = (f" | dev IC={_nf(d['ic_mean'], '+.4f')} (t={_nf(d['ic_tstat_nw'], '+.1f')}), net Sharpe={_nf(d['net_sharpe'], '+.2f')}, "
                  f"turnover={_nf(d['mean_daily_turnover'], '.2f')}") if d else ""
            val = ""
            if c.get("validation"):
                val = " | validation: " + ("PASS" if c["validation"]["gates"]["passed"] else "FAIL") + " (coarse)"
            lesson = (c.get("critic_results") or {}).get("lesson") or (c.get("thesis_review") or {}).get("mechanism_assessment", "")
            lines.append(f"- {c['id']} {t.get('name', '?')} [{c['status']}] diagnosis={c.get('diagnosis', '-')}{ev}{val}\n"
                         f"    thesis: {(t.get('thesis') or '')[:140]}\n    lesson: {lesson[:160]}")
            if self.rich_feedback and crossmemory.ADVICE.get(c.get("diagnosis") or ""):
                lines.append("    next time: " + crossmemory.ADVICE[c["diagnosis"]])
        return "\n".join(lines)[-6000:]

    def _fix_thesis(self, rec: dict, thesis: dict, tr: dict, mem: str):
        """system revision #13: the critic rejected ONLY for a fixable defect (inverted direction, or a formula that does not express a sound,
        buildable, non-duplicate mechanism). The Hypothesis agent gets ONE revision with the critic's instruction; the critic reviews it again."""
        revise_of = {"thesis": thesis, "code": None, "diagnosis": "thesis_%s_defect" % tr["fixable"], "dev_metrics": None,
                     "critic_assessment": "; ".join(tr.get("issues") or []) or tr.get("mechanism_assessment", ""),
                     "revision_suggestion": tr.get("fix_instruction") or ""}
        fixed = self.hyp.propose(mem, revise_of)
        tr2 = self.tcrit.review(fixed, mem)
        rec["thesis_fix"] = {"kind": tr["fixable"], "instruction": tr.get("fix_instruction"), "original_thesis": thesis, "first_review": tr,
                             "fixed_name": fixed.get("name"), "second_verdict": tr2.get("verdict")}
        self.store.log("thesis_fix", id=rec["id"], kind=tr["fixable"], verdict=tr2.get("verdict"))
        rec["thesis"], rec["thesis_review"] = fixed, tr2
        if rec.get("paper_cards_shown") is not None:
            from . import papercards as PC
            rec["paper_cards_cited"] = PC.cited(fixed.get("known_effect"), fixed.get("thesis"), fixed.get("revision_reason"))
        return fixed, tr2

    def _card_block(self, rec: dict) -> str:
        from . import papercards as PC
        from . import families as FAM
        shown, tried = set(), dict(self._card_tried)
        for c in self.store.candidates.values():
            shown.update(c.get("paper_cards_shown") or [])
            th = c.get("thesis") or {}
            if th.get("name") and c is not rec:
                f = FAM.classify(th["name"], th.get("known_effect", ""), th.get("thesis", ""))
                tried[f] = tried.get(f, 0) + 1
        hist = {k: list(v) for k, v in self._card_hist.items()}
        for c in self.store.candidates.values():
            if c is not rec:
                PC.add_history(hist, c, self.run_id, str(self.cfg["protocol_version"]))
        from .features import FEATURE_NAMES, EXT_FEATURE_NAMES
        avail = set(FEATURE_NAMES) | (set(EXT_FEATURE_NAMES) if self.cfg.get("data", {}).get("extended") else set())
        pick = PC.select(self._cards, tried, shown, k=self.paper_cards, seed=f"{self.run_id}/{rec['id']}", history=hist, available=avail)
        rec["paper_cards_shown"] = [c["id"] for c in pick]
        return PC.render(pick, int(self.cfg["scope"].get("horizon_days", 1)), history=hist)

    def _novelty_retry(self, rec: dict, thesis: dict, mem: str, max_retries: int = 2) -> dict:
        """Cheap pre-check: if the proposed name is a near-repeat of an earlier idea (this run or earlier runs), ask the Hypothesis agent
        again (at most twice) BEFORE spending thesis-critic, code or backtest tokens. Every check is recorded in rec['novelty_check']."""
        log = rec.setdefault("novelty_check", [])
        for _ in range(max_retries):
            prior = self._prior + [{"name": (c.get("thesis") or {}).get("name", ""), "run": self.run_id, "id": c["id"], "status": c["status"],
                                    "diag": c.get("diagnosis")} for c in self.store.candidates.values() if c is not rec and c.get("thesis")]
            hit = crossmemory.nearest(thesis["name"], prior)
            if not hit:
                log.append({"proposed": thesis["name"], "result": "novel"})
                return thesis
            j, p = hit
            log.append({"proposed": thesis["name"], "result": "repeat", "matched": p["name"], "matched_ref": f"{p['run']}:{p['id']}", "jaccard": round(j, 3)})
            self.store.log("novelty_retry", id=rec["id"], proposed=thesis["name"], matched=p["name"])
            if self.budget.exhausted():
                return thesis
            note = (f"\n\nNOVELTY CHECK FAILED: your proposal '{thesis['name']}' is a near-repeat of the earlier idea '{p['name']}' "
                    f"({p['run']}:{p['id']}, ended {p['status']}). Propose a DIFFERENT economic mechanism, not a re-wording.")
            thesis = self.hyp.propose(mem + note, None)
        prior_hit = crossmemory.nearest(thesis["name"], self._prior)
        log.append({"proposed": thesis["name"], "result": "repeat_after_retries" if prior_hit else "novel"})
        return thesis

    # ---------------------------------------------------------------- one candidate
    def process_candidate(self, parent: dict | None) -> dict:
        cfg, store, bud = self.cfg, self.store, self.budget
        cid = store.new_id()
        t0, tok0, tc0 = time.time(), bud.tokens, bud.tool_calls
        rec = {"id": cid, "parent_id": parent["id"] if parent else None, "status": "in_progress", "protocol_version": cfg["protocol_version"],
               "config_hash": cfg["_hash"], "code_version": code_version(), "llm": getattr(self.llm, "name", "?"), "workflow": self.label,
               "attempts": [], "detected_issues": []}
        store.candidates[cid] = rec
        mem = self.memory_summary()
        # 1. hypothesis
        revise_of = None
        if parent:
            revise_of = {"thesis": parent["thesis"], "code": parent["attempts"][-1]["code"] if parent["attempts"] else None,
                         "diagnosis": parent.get("diagnosis"), "dev_metrics": {k: parent["dev"]["metrics"][k] for k in
                         ["ic_mean", "ic_tstat_nw", "gross_sharpe", "net_sharpe", "mean_daily_turnover", "net_sharpe_by_bps"]} if parent.get("dev") else None,
                         "critic_assessment": (parent.get("critic_results") or {}).get("assessment"),
                         "revision_suggestion": (parent.get("critic_results") or {}).get("revision_suggestion")}
            if parent.get("diagnosis") == "weak_after_costs":
                revise_of["what_to_change"] = WEAK_AFTER_COSTS_ADVICE
        first_impl = None
        hyp_mem = mem
        if self.paper_cards and not parent:
            hyp_mem = mem + "\n\n" + self._card_block(rec)
        nudge_mem = mem
        if self.nudge and not parent:
            from . import nudge as NG
            hyp_mem = hyp_mem + "\n\n" + NG.render(self.nudge)
            nudge_mem = mem + "\n\n" + NG.render(self.nudge)
            rec["nudge"] = {"sha256": self.nudge["sha256"], "source": self.nudge["source"], "text": self.nudge["text"]}
        if self.is_single:
            sres = self.single.first(hyp_mem, revise_of)
            thesis = {k: sres[k] for k in P.THESIS_KEYS}; first_impl = {k: sres[k] for k in P.IMPL_KEYS}
        else:
            thesis = self.hyp.propose(hyp_mem, revise_of)
            if self.novelty_check and not parent:
                thesis = self._novelty_retry(rec, thesis, nudge_mem)
        if parent:
            parent["status"] = "revised"; parent["revised_by"] = cid; self.store.save(parent)
        rec["thesis"] = thesis
        if rec.get("paper_cards_shown") is not None:
            from . import papercards as PC
            rec["paper_cards_cited"] = PC.cited(thesis.get("known_effect"), thesis.get("thesis"), thesis.get("revision_reason"))
        og = getattr(self.llm, "origin_of", None)
        rec["origin"] = og(thesis["name"]) if og else "llm_generated"
        store.log("hypothesis", id=cid, name=thesis["name"], parent=rec["parent_id"])
        # 2. thesis critic (before any code)
        if self.use_critic and not self.is_single:
            tr = self.tcrit.review(thesis, mem)
            rec["thesis_review"] = tr
            store.log("thesis_review", id=cid, verdict=tr["verdict"])
            if (tr["verdict"] == "reject" and cfg.get("llm", {}).get("thesis_fix") and tr.get("fixable") in ("direction", "formula")
                    and not rec.get("thesis_fix")):
                thesis, tr = self._fix_thesis(rec, thesis, tr, mem)
            if tr["verdict"] == "reject":
                rec.update(status="rejected_thesis", diagnosis="unsound_thesis")
                if self._shadow_pick(cid):
                    self._shadow(rec, thesis)
                return self._finish(rec, t0, tok0, tc0)
        # 3. implementation with bounded repair
        code, err, vr, sig, rep = None, None, None, None, None
        for attempt in range(1, cfg["budgets"]["max_repairs_per_candidate"] + 2):
            if bud.exhausted():
                rec.update(status="aborted_budget"); self.stop_reason = bud.exhausted()
                return self._finish(rec, t0, tok0, tc0)
            if self.is_single:
                impl = first_impl if attempt == 1 else self.single.repair(thesis, code, err, attempt)
                usage = self.single.last_usage
            else:
                impl = self.impl.write(thesis, code, err, attempt); usage = self.impl.last_usage
            code = impl["code"]; bud.tool(1)
            rep, sig, vr = run_candidate(cfg, code, self.val_end, store.dir / "sandbox", f"{cid}_a{attempt}")
            kind = None if rep.get("ok") else classify_vet_failure(rep.get("error_type"), rep.get("error"))
            empty = bool(rep.get("ok") and cfg.get("llm", {}).get("repair_empty_output")
                         and (rep.get("all_nan") or (rep.get("coverage") or 0.0) < EMPTY_OUTPUT_COVERAGE))
            if empty:          # system revision #10: a (nearly) empty output is a code bug -> repair, instead of discarding the idea
                rep = dict(rep, ok=False, error_type="EmptyOutput", error=EMPTY_OUTPUT_MSG % (100.0 * (rep.get("coverage") or 0.0)))
                kind = "empty_output"

            rec["attempts"].append({"attempt": attempt, "code": code, "formula_explanation": impl.get("formula_explanation"),
                                    "normalization_and_missing_rules": impl.get("normalization_and_missing_rules"),
                                    "ok": bool(rep.get("ok")), "error_type": rep.get("error_type"), "failure_class": kind,
                                    "error": (rep.get("error") or "")[:800], "runtime_sec": rep.get("runtime_sec"),
                                    "tokens": list(usage)})
            store.log("implementation_attempt", id=cid, attempt=attempt, ok=bool(rep.get("ok")), failure_class=kind, error=(rep.get("error") or "")[:300])
            if rep.get("ok"):
                break
            if kind == "environment_error":
                rec.update(status="aborted_environment", diagnosis="environment_error")
                self.stop_reason = "environment error (disk/memory): " + (rep.get("error") or "")[-120:]
                return self._finish(rec, t0, tok0, tc0)
            rec["detected_issues"].append({"attempt": attempt, "class": kind, "error_type": rep.get("error_type"), "detail": (rep.get("error") or "")[:400]})
            err = f"{rep.get('error_type')}: {rep.get('error')}"
        if not rep.get("ok"):
            last = rec["attempts"][-1]
            if last["failure_class"] == "empty_output":
                rec.update(status="invalid_code", diagnosis="empty_output")
                return self._finish(rec, t0, tok0, tc0)
            rec.update(status="invalid_timing_violation" if last["failure_class"] == "timing_violation" else "invalid_code",
                       diagnosis=last["failure_class"])
            return self._finish(rec, t0, tok0, tc0)
        rec["vet"] = {"n_nodes": vr.n_nodes, "numeric_constants": vr.n_numeric_constants, "features_used": vr.features_used,
                      "ops_used": vr.ops_used, "fingerprint": vr.fingerprint, "structure_fingerprint": vr.structure_fingerprint}
        rec["validator"] = {"causality_replay": rep["causality"], "coverage": rep["coverage"], "n_valid_scores": rep["n_valid_scores"],
                            "const_cross_sections_frac": rep["const_cross_sections_frac"], "sandbox_runtime_sec": rep["runtime_sec"]}
        if rep["all_nan"] or rep["coverage"] < cfg["gates"]["dev"]["min_coverage"]:
            rec.update(status="rejected_dev", diagnosis="low_coverage")
            return self._finish(rec, t0, tok0, tc0)
        # 4. duplicates (not re-backtested)
        if vr.fingerprint in self.fps:
            rec.update(status="duplicate_exact", diagnosis="duplicate", duplicate_of=self.fps[vr.fingerprint])
            return self._finish(rec, t0, tok0, tc0)
        rf = _rank_frame(sig.where(self.mkt.universe), self.sub_dates)
        thr_in = cfg["gates"]["near_duplicate_rank_corr"] if self.xrun_thr is None else min(cfg["gates"]["near_duplicate_rank_corr"], float(self.xrun_thr))
        lineage = self._lineage(rec) if (self.xrun_thr is not None or self.weak_rev) else set()      # revision #29: a revision is SUPPOSED to resemble its parent
        for oid, orf in self.rank_frames.items():
            if oid in lineage:
                continue
            c = _mean_rowwise_corr(rf, orf)
            if np.isfinite(c) and abs(c) >= thr_in:
                rec.update(status="duplicate_near", diagnosis="duplicate", duplicate_of=oid, duplicate_rank_corr=c)
                return self._finish(rec, t0, tok0, tc0)
        if self.library is not None:          # revision #27: deterministic cross-run duplicate check against signals already backtested
            hit = self.library.match(rf)
            if hit:
                rec.update(status="duplicate_xrun", diagnosis="duplicate", duplicate_of=hit["key"], duplicate_rank_corr=hit["rank_corr"],
                           duplicate_prior=hit)
                store.log("duplicate_xrun", id=cid, of=hit["key"], corr=hit["rank_corr"])
                return self._finish(rec, t0, tok0, tc0)
        # 5. dev backtest
        bud.tool(1)
        res = evaluate(self.mkt, sig, "dev"); m = res["metrics"]
        self.fps[vr.fingerprint] = cid; self.rank_frames[cid] = rf
        dsr, mt = self._record_trial(res)
        fn = self._factor_neutral(sig, "dev")
        if fn is not None:
            m["factor_neutral_ic_tstat"] = fn.get("ic_tstat_factor_neutral")
        gates = check_gates_dev(m, vr, cfg["gates"]["dev"])
        diag = rule_diagnosis(m, gates, cfg["gates"]["dev"], self.weak_rev)
        rec.update(dev={"metrics": m, "dsr": dsr, "n_trials_so_far": store.n_dev_trials(), "multiple_testing": mt, "factor_neutral": fn},
                   gates_dev=gates, diagnosis=diag)
        if self._planted_rf is not None:
            rec["planted_match"] = self._planted_match(rf)
        store.log("dev_backtest", id=cid, ic=m["ic_mean"], t=m["ic_tstat_nw"], net_sharpe=m["net_sharpe"], passed=gates["passed"], diagnosis=diag)
        # 6. results critic (interpretation only; cannot override gates)
        crit = None
        if self.use_critic and not self.is_single:
            bundle = {"candidate": cid, "thesis": {k: thesis[k] for k in ["name", "thesis", "stronger_where", "weaker_or_absent_where", "falsified_if", "expected_turnover", "known_effect"]},
                      "formula": rec["attempts"][-1]["formula_explanation"], "code": code,
                      "validator": rec["validator"], "complexity": {"nodes": vr.n_nodes, "numeric_constants": vr.n_numeric_constants},
                      "gates_dev": gates, "rule_based_diagnosis": diag,
                      "dev_metrics": {k: m[k] for k in ["coverage", "ic_mean", "ic_std", "ic_tstat_nw", "ic_by_year", "ic_by_liquidity_tercile",
                                                       "sector_neutral_ic", "bucket_mean_returns_bps", "bucket_monotonicity", "gross_sharpe",
                                                       "net_sharpe", "net_sharpe_by_bps", "net_sharpe_ci95", "mean_daily_turnover", "beta_to_ew_market"]},
                      "dsr_dev": dsr, "multiple_testing": mt,
                      "factor_neutral_dev": ({k: fn.get(k) for k in ("ic_factor_neutral", "ic_tstat_factor_neutral", "share_of_ic_kept",
                                                                    "mean_r2_on_factors", "mean_loadings")} if fn else None),
                      "lineage": {"parent": rec["parent_id"]}}
            crit = self.rcrit.review(bundle)
            rec["critic_results"] = crit
        # 7. planner decision
        gd = cfg["gates"]["dev"]
        suspicious = (m["ic_mean"] > gd["max_plausible_ic"]) or (np.isfinite(m["net_sharpe"]) and m["net_sharpe"] > gd["max_plausible_net_sharpe"])
        if suspicious:
            rec.update(status="quarantined_suspect_leakage", diagnosis="suspect_leakage",
                       planner_note=f"IC {m['ic_mean']:.3f} / net Sharpe {m['net_sharpe']:.1f} implausibly high for daily large-cap signals; not sent to validation. Inspect for leakage.")
        elif gates["passed"] and cfg.get("human_review", {}).get("require_approval_before_validation"):
            rec.update(status="awaiting_human_approval",
                       planner_note="passed dev gates; a human must approve before a validation access is spent (python -m alpha_lab.cli review/approve/validate)")
            store.log("awaiting_human_approval", id=cid)
        elif gates["passed"]:
            if bud.val_accesses >= bud.max_val:
                rec.update(status="dev_passed_no_validation_budget")
            else:
                bud.val_accesses += 1; bud.tool(1)
                vres = evaluate(self.mkt, sig, "validation"); vm = vres["metrics"]
                vg = check_gates_val(vm, cfg["gates"]["validation"])
                rec["validation"] = {"metrics": vm, "gates": vg, "access_number": bud.val_accesses,
                                     "factor_neutral": self._factor_neutral(sig, "validation"),
                                     "global_validation_accesses_before_run": self._gprior.get("validation_accesses_all_protocols")}
                rec["status"] = "retained_for_further_research" if vg["passed"] else "rejected_validation"
                store.log("validation", id=cid, passed=vg["passed"], access=bud.val_accesses)
        else:
            root = self._root(rec)
            n_rev = self.revisions_by_root.get(root, 0)
            wants = (crit is None) or crit["recommendation"] == "revise"
            # revision #28: a weak-after-costs signal gets ONE rule-driven revision even if the results critic said reject
            weak = diag == "weak_after_costs" and self.weak_revise
            if (diag == "cost_kill" and wants or weak) and n_rev < cfg["budgets"]["max_revisions_per_lineage"]:
                rec["status"] = "revision_requested"
                self.revisions_by_root[root] = n_rev + 1
                self.pending_revisions.append(rec)
                if weak and not wants:
                    rec["planner_note"] = ("rule-driven revision (weak_after_costs): IC clears its gate, only net P&L / net Sharpe gates fail; "
                                           "the results critic's recommendation is recorded but cannot block one cost-focused revision")
            else:
                rec["status"] = "rejected_dev"
            if crit and crit["recommendation"] == "revise" and diag != "cost_kill" and not weak:
                rec["planner_note"] = "critic suggested revision but rule diagnosis is not cost_kill; planner rejected (revisions only for diagnosed cost problems)"
        return self._finish(rec, t0, tok0, tc0)

    # ---------------------------------------------------------------- revisions #22-#25 helpers
    def _record_trial(self, res: dict):
        """Append this dev backtest to the run's trial lists and return (in-run DSR, multiple-testing info incl. the global count)."""
        store = self.store
        net, gross = res["series"]["net"], res["series"]["gross"]
        store.dev_trial_sharpes.append(float(net.mean() / net.std(ddof=1)) if net.std(ddof=1) > 0 else np.nan)
        store.dev_trial_gross_sharpes.append(float(gross.mean() / gross.std(ddof=1)) if gross.std(ddof=1) > 0 else np.nan)
        dsr = deflated_sharpe_ratio(net.values, store.n_dev_trials(), store.trial_sr_var())
        dsr["trial_sr_basis"] = "gross"
        gp = self._gprior
        n_glob = int(gp.get("n_dev_trials", 0)) + store.n_dev_trials()
        pool = np.array(list(gp.get("gross_sr_daily", [])) + list(store.dev_trial_gross_sharpes), float)
        pool = pool[np.isfinite(pool)]
        var_glob = float(np.var(pool, ddof=1)) if len(pool) >= 3 else float("nan")
        dsr_g = deflated_sharpe_ratio(net.values, n_glob, var_glob)
        mt = {"n_trials_in_run": store.n_dev_trials(), "n_trials_global": n_glob,
              "n_trials_global_all_protocols": int(gp.get("n_dev_trials_all_protocols", 0)) + store.n_dev_trials(),
              "validation_accesses_before_run": gp.get("validation_accesses_all_protocols"),
              "dsr_global": dsr_g.get("dsr"), "sr0_daily_global": dsr_g.get("sr0_daily"),
              "sidak_t_bar_global_5pct": TG.sidak_t_bar(n_glob),
              "note": "informational: the frozen gates do not use these numbers"}
        return dsr, mt

    def _factor_neutral(self, sig, split: str):
        try:
            return FX.factor_report(self.mkt, sig, split)
        except Exception as e:  # noqa  (informational metric: never break a run)
            return {"error": f"{type(e).__name__}: {e}"[:300]}

    def _planted_match(self, rf) -> dict:
        c = _mean_rowwise_corr(rf, self._planted_rf)
        return {"recipe": self.planted.get("recipe") or "custom", "strength_bps": self.planted.get("strength_bps"),
                "rank_corr_with_planted": c if np.isfinite(c) else None}

    def _shadow_pick(self, cid: str) -> bool:
        if self.shadow_rate <= 0 or self.is_single:
            return False
        h = int(hashlib.sha256(f"{self.run_id}:{cid}".encode()).hexdigest()[:12], 16) / float(16 ** 12)
        return h < self.shadow_rate

    def _shadow(self, rec: dict, thesis: dict) -> None:
        """Revision #25: implement + DEV-backtest a critic-rejected thesis anyway, so the critic can be scored against real
        outcomes. Status stays rejected_thesis; never validated, revised, or used as a duplicate reference. Tokens are charged to the
        run budget and also recorded separately (shadow.tokens). The backtest counts as a trial (it IS a look at the dev window)."""
        cfg, store, bud = self.cfg, self.store, self.budget
        cid, tok0 = rec["id"], bud.tokens
        sh = {"selected": True, "rate": self.shadow_rate, "attempts": []}
        code, err, sig, rep, vr = None, None, None, {}, None
        try:
            for attempt in range(1, cfg["budgets"]["max_repairs_per_candidate"] + 2):
                if bud.exhausted():
                    sh["stopped"] = "budget"; break
                impl = self.impl.write(thesis, code, err, attempt); code = impl["code"]; bud.tool(1)
                rep, sig, vr = run_candidate(cfg, code, self.val_end, store.dir / "sandbox", f"{cid}_shadow_a{attempt}")
                cov = rep.get("coverage") or 0.0
                ok = bool(rep.get("ok")) and not rep.get("all_nan") and cov >= EMPTY_OUTPUT_COVERAGE
                sh["attempts"].append({"attempt": attempt, "code": code, "ok": ok, "error_type": rep.get("error_type"),
                                       "error": (rep.get("error") or "")[:400]})
                if ok:
                    break
                if rep.get("ok"):
                    err = "EmptyOutput: " + EMPTY_OUTPUT_MSG % (100.0 * cov)
                else:
                    if classify_vet_failure(rep.get("error_type"), rep.get("error")) == "environment_error":
                        sh["stopped"] = "environment_error"; break
                    err = f"{rep.get('error_type')}: {rep.get('error')}"
        except LLMError as e:
            sh["llm_error"] = {"kind": e.kind, "message": str(e)[:300]}
        ok = bool(sh["attempts"]) and sh["attempts"][-1]["ok"]
        if ok and (rep.get("coverage") or 0) < cfg["gates"]["dev"]["min_coverage"]:
            sh["outcome"] = "low_coverage"
        elif ok:
            bud.tool(1)
            res = evaluate(self.mkt, sig, "dev"); m = res["metrics"]
            dsr, mt = self._record_trial(res)
            gates = check_gates_dev(m, vr, cfg["gates"]["dev"])
            diag = rule_diagnosis(m, gates, cfg["gates"]["dev"], self.weak_rev)
            sh.update(outcome="backtested", dev={"metrics": m, "dsr": dsr, "multiple_testing": mt}, gates_dev=gates, diagnosis=diag)
            if self._planted_rf is not None:
                sh["planted_match"] = self._planted_match(_rank_frame(sig.where(self.mkt.universe), self.sub_dates))
        else:
            sh["outcome"] = "invalid_code"
        sh["tokens"] = bud.tokens - tok0
        rec["shadow"] = sh
        store.log("shadow_backtest", id=cid, outcome=sh["outcome"], t=(sh.get("dev") or {}).get("metrics", {}).get("ic_tstat_nw"),
                  passed=(sh.get("gates_dev") or {}).get("passed"))

    def _lineage(self, rec: dict) -> set:
        """Ids of the candidate's ancestors (parent, grandparent, ...)."""
        out, r = set(), rec
        while r.get("parent_id"):
            out.add(r["parent_id"]); r = self.store.candidates[r["parent_id"]]
        return out

    def _root(self, rec):
        r = rec
        while r.get("parent_id"):
            r = self.store.candidates[r["parent_id"]]
        return r["id"]

    def _finish(self, rec, t0, tok0, tc0):
        rec["budget_spent"] = {"tokens": self.budget.tokens - tok0, "tool_calls": self.budget.tool_calls - tc0, "seconds": round(time.time() - t0, 1)}
        self.store.save(rec)
        self.store.log("candidate_final", id=rec["id"], status=rec["status"], diagnosis=rec.get("diagnosis"), **rec["budget_spent"])
        return rec

    # ---------------------------------------------------------------- loop
    # ---------------------------------------------------------------- checkpoint / resume
    def save_state(self):
        bud = self.budget
        st = {"budget": bud.snapshot(), "fps": self.fps, "revisions_by_root": self.revisions_by_root,
              "dev_trial_sharpes": self.store.dev_trial_sharpes, "dev_trial_gross_sharpes": self.store.dev_trial_gross_sharpes, "new_ideas": self.new_ideas, "dup_streak": self.dup_streak,
              "llm_fail_streak": self.llm_fail_streak, "max_new": self.max_new, "rank_ids": list(self.rank_frames),
              "pending_revisions": [r["id"] for r in self.pending_revisions]}
        (self.store.dir / "state.json").write_text(json.dumps(clean_json(st), indent=1))

    def load_state(self):
        """Resume a time-sliced run: reload records, counters, budget and near-duplicate rank frames (re-executing stored code)."""
        st = json.load(open(self.store.dir / "state.json"))
        for p in sorted((self.store.dir / "records").glob("C*.json")):
            rec = json.load(open(p)); self.store.candidates[rec["id"]] = rec
        b, bud = st["budget"], self.budget
        bud.tokens_in, bud.tokens_out, bud.tool_calls, bud.llm_calls, bud.val_accesses = (b["tokens_in"], b["tokens_out"], b["tool_calls"], b["llm_calls"], b["val_accesses"])
        bud.by_role = b["by_role"]; bud.t0 = time.time() - b["elapsed_sec"]
        self.fps, self.revisions_by_root = st["fps"], st["revisions_by_root"]
        self.store.dev_trial_sharpes = [float("nan") if x is None else x for x in st["dev_trial_sharpes"]]
        self.store.dev_trial_gross_sharpes = [float("nan") if x is None else x for x in st.get("dev_trial_gross_sharpes", [])]
        self.new_ideas, self.dup_streak, self.llm_fail_streak, self.max_new = st["new_ideas"], st["dup_streak"], st["llm_fail_streak"], st["max_new"]
        self.pending_revisions = [self.store.candidates[i] for i in st["pending_revisions"]]
        for cid in st["rank_ids"]:
            rec = self.store.candidates[cid]
            rep_, sig, _ = run_candidate(self.cfg, rec["attempts"][-1]["code"], self.val_end, self.store.dir / "sandbox", f"{cid}_resume")
            if sig is not None:
                self.rank_frames[cid] = _rank_frame(sig.where(self.mkt.universe), self.sub_dates)
        if hasattr(self.llm, "committed"):
            self.llm.committed = bud.tokens

    def run(self, max_new_ideas: int | None = None, slice_seconds: float | None = None, resume: bool = False) -> dict:
        b = self.cfg["budgets"]
        t_slice, done_in_slice = time.time(), 0
        if resume:
            self.load_state()
            max_new = max_new_ideas or self.max_new or b["max_new_ideas"]
        else:
            max_new = max_new_ideas or b["max_new_ideas"]
        self.max_new = max_new
        manifest = None if resume else build_manifest(self.cfg, self.run_id, getattr(self.llm, "name", "?"), self.label,
                                  {"use_critic": self.use_critic, "use_memory": self.use_memory, "cross_memory": self.cross_memory, "cross_memory_runs": self._xmem_runs,
                                   "rich_feedback": self.rich_feedback, "novelty_check": self.novelty_check,
                                   "paper_cards": self.paper_cards or None,
                                   "human_nudge": ({k: self.nudge.get(k) for k in ("source", "sha256", "chars", "audio_file", "transcribe_model", "transcript_edited_by_user")} if self.nudge else None),
                                   "critic_sees_ops": bool(self.cfg.get("llm", {}).get("critic_sees_ops")), "thesis_fix": bool(self.cfg.get("llm", {}).get("thesis_fix")), "repair_empty_output": bool(self.cfg.get("llm", {}).get("repair_empty_output")),
                                   "placebo_permute_labels_seed": self.cfg.get("placebo", {}).get("permute_labels_seed"),
                                   "planted": ({k: self.planted.get(k) for k in ("recipe", "strength_bps")} | {"custom_code": bool(self.planted.get("code"))}) if self.planted else None,
                                   "shadow_rate": self.shadow_rate or None,
                                   "weak_after_costs_label": self.weak_rev or None, "weak_after_costs_revision": self.weak_revise or None,
                                   "cross_run_dedup": ({"threshold": self.xrun_thr, **(self.library_info or {})} if self.xrun_thr is not None else None), "critic_thesis_prompt": self.cfg["llm"].get("critic_thesis_prompt", "v1"), "human_gate": bool(self.cfg.get("human_review", {}).get("require_approval_before_validation"))},
                                  models=getattr(self.llm, "models", None))
        if manifest is not None:
            (self.store.dir / "manifest.json").write_text(json.dumps(clean_json(manifest), indent=2, default=str))
        if self.planted and not resume and hasattr(self.mkt, "planted_score"):     # revision #24: the recipe's own score in this world
            orc = {sp: {k: v for k, v in evaluate(self.mkt, self.mkt.planted_score, sp, fast=True)["metrics"].items()
                        if k in ("ic_mean", "ic_tstat_nw", "gross_sharpe", "net_sharpe", "net_pnl_tstat", "mean_daily_turnover")}
                   for sp in ("dev", "validation")}
            (self.store.dir / "planted.json").write_text(json.dumps(clean_json({"recipe": self.planted.get("recipe") or "custom",
                "strength_bps": self.planted.get("strength_bps"), "code": __import__("alpha_lab.planted", fromlist=["x"]).recipe_code(self.planted),
                "oracle_in_planted_world": orc}), indent=2))
        if hasattr(self.llm, "audit_path"):
            self.llm.audit_path = self.store.dir / "llm_audit.jsonl"
        self.store.log("run_resume" if resume else "run_start", run_id=self.run_id, workflow=self.label, llm=getattr(self.llm, "name", "?"), config_hash=self.cfg["_hash"],
                       code_version=code_version(), val_end=self.val_end, holdout_loaded=False)
        while True:
            ex = self.budget.exhausted()
            if ex: self.stop_reason = ex; break
            if slice_seconds is not None and done_in_slice >= 1 and time.time() - t_slice > slice_seconds:
                self.save_state()
                return {"paused": True, "n_candidates": len(self.store.candidates), "tokens": self.budget.tokens}
            if self.pending_revisions:
                parent = self.pending_revisions.pop(0)
            elif self.new_ideas < max_new:
                self.new_ideas += 1; parent = None
            else:
                self.stop_reason = "idea cap reached"; break
            try:
                rec = self.process_candidate(parent)
                self.llm_fail_streak = 0
            except LLMError as e:                      # one bad API call must not kill the run (the failure itself is research data)
                rec = next((c for c in reversed(list(self.store.candidates.values())) if c["status"] == "in_progress"), None)
                if rec is None:
                    raise
                rec.update(status="llm_error", diagnosis="llm_failure", llm_error={"kind": e.kind, "message": str(e)[:400]})
                self.store.log("llm_error", id=rec["id"], kind=e.kind, message=str(e)[:300])
                self.store.save(rec)
                rec.setdefault("thesis", {"name": "(none: LLM call failed)"})
                if isinstance(e, BudgetExceeded):
                    self.stop_reason = f"token reservation: {e}"
                else:
                    self.llm_fail_streak += 1
                    if self.llm_fail_streak >= 3:
                        self.stop_reason = "3 consecutive LLM failures"
            self.dup_streak = self.dup_streak + 1 if rec["status"].startswith("duplicate") else 0
            self.save_state(); done_in_slice += 1
            print(f"  {rec['id']} {rec['thesis']['name'] if rec.get('thesis') else '?':34s} -> {rec['status']} ({rec.get('diagnosis')})", flush=True)
            if self.dup_streak >= 3:
                self.stop_reason = "repeated duplicates"; break
            if self.stop_reason: break
        retained = [c for c in self.store.candidates.values() if c["status"] == "retained_for_further_research"]
        summary = {"run_id": self.run_id, "workflow": self.label, "llm": getattr(self.llm, "name", "?"), "stop_reason": self.stop_reason,
                   "n_candidates": len(self.store.candidates), "status_counts": self._counts(), "retained": [c["id"] for c in retained],
                   "no_candidate_qualified": not retained, "dev_trials": self.store.n_dev_trials(), "budget": self.budget.snapshot(),
                   "config_hash": self.cfg["_hash"], "code_version": code_version(), "holdout_touched": False,
                   "placebo_null_labels": self.cfg.get("placebo", {}).get("permute_labels_seed") is not None,
                   "planted": ({k: self.planted.get(k) for k in ("recipe", "strength_bps")} if self.planted else None),
                   "shadow_backtests": sum(1 for c in self.store.candidates.values() if (c.get("shadow") or {}).get("outcome") == "backtested"),
                   "global_trials_before_run": self._gprior.get("n_dev_trials")}
        (self.store.dir / "summary.json").write_text(json.dumps(clean_json(summary), indent=2))
        self.store.log("run_end", **{k: v for k, v in summary.items() if k != "budget"})
        return summary

    def _counts(self):
        out = {}
        for c in self.store.candidates.values():
            out[c["status"]] = out.get(c["status"], 0) + 1
        return out

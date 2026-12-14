"""Cross-run research memory (system revision #3, Stage 1).

Problem it addresses: every run started with 'empty: no candidates tried yet', so the Hypothesis agent re-proposed ideas that earlier runs
had already tried and failed (baseline: ~20% of real-data ideas repeat an earlier run's idea; abl_multi repeated 5 of 8).

What it does: builds one compact block listing the ideas of EARLIER real-data runs (what was tried, how it ended, the lesson). The block is
put in front of the in-run memory in the Hypothesis and Thesis-critic prompts. Off by default (`run --cross-memory`).

Rules (so memory can never leak or mislead):
  * only runs of the SAME protocol version; null-world (placebo) and mock runs are excluded (their 'results' are noise / scripted);
  * only DEV metrics and a coarse validation PASS/FAIL, exactly what the in-run memory already shows; holdout is never involved;
  * the exact text GPT saw is saved in the run folder (cross_memory.txt) and reused on resume, so a run is auditable and reproducible.
"""
from __future__ import annotations
import json
import re
from pathlib import Path

from .config import ROOT
from . import families as FAM

STATUS_SHORT = {
    "rejected_thesis": "thesis rejected", "invalid_code": "code never valid", "invalid_timing_violation": "timing violation",
    "rejected_dev": "failed dev gates", "rejected_validation": "failed validation", "revised": "sent back for revision",
    "retained_for_further_research": "RETAINED", "quarantined_suspect_leakage": "quarantined (suspect leakage)",
    "duplicate_exact": "duplicate", "duplicate_near": "near-duplicate", "duplicate_xrun": "skipped: signal correlates with an earlier backtested one", "dev_passed_no_validation_budget": "passed dev, no validation budget",
    "awaiting_human_approval": "awaiting approval",
}
HEADER = ("EARLIER RUNS (real-data runs of this same protocol, oldest first). Do NOT re-propose these ideas or trivial re-wordings of them: "
          "a repeat teaches nothing. Propose a different mechanism or a genuinely new angle. Each line: idea -> how it ended | dev evidence | lesson.\n")


def default_runs_dir() -> Path:
    return ROOT / "runs"


def _rj(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def _f(x, spec):
    return "n/a" if x is None else format(x, spec)


def _norm(name: str) -> str:
    return " ".join(sorted("".join(c if c.isalnum() else " " for c in (name or "").lower()).split()))


def collect(runs_dir: Path, exclude_run: str, protocol_version: str, match: str = "same") -> list[dict]:
    """Entries from earlier eligible runs, oldest first. Repeated ideas (identical dev IC, else identical normalised name) are merged."""
    runs_dir = Path(runs_dir)
    if not runs_dir.is_dir():
        return []
    found = []
    for d in runs_dir.iterdir():
        if not d.is_dir() or d.name.startswith((".", "_", "test_")) or d.name == exclude_run or not (d / "records").is_dir():
            continue
        m = _rj(d / "manifest.json") or {}
        flags = m.get("flags") or {}
        if flags.get("placebo_permute_labels_seed") is not None or m.get("llm") == "mock" or flags.get("planted"):
            continue                                       # synthetic worlds (null, planted) and scripted runs are not research memory
        want = {str(x) for x in protocol_version} if isinstance(protocol_version, (list, tuple, set)) else {str(protocol_version)}
        same = str(m.get("protocol_version")) in want      # a list = protocols whose ideas count as the same research question
        if (match == "same") != same:
            continue
        found.append((m.get("created_utc") or "", d.name, d))
    found.sort()
    merged: dict = {}
    order: list = []
    for _created, name, d in found:
        for p in sorted((d / "records").glob("C*.json")):
            r = _rj(p)
            if not isinstance(r, dict) or r.get("status") == "in_progress":
                continue
            th = r.get("thesis") or {}
            if not th.get("name") or str(th["name"]).startswith("(none"):
                continue
            dm = (r.get("dev") or {}).get("metrics") or {}
            ic = dm.get("ic_mean")
            key = ("ic", round(ic, 9)) if ic is not None else ("name", _norm(th["name"]))
            if key in merged:
                merged[key]["n_runs"] += 1
                continue
            val = r.get("validation")
            lesson = (r.get("critic_results") or {}).get("lesson") or (r.get("thesis_review") or {}).get("mechanism_assessment") or ""
            tr = r.get("thesis_review") or {}
            reject_reason = ""
            if r.get("status") == "rejected_thesis":
                iss = tr.get("issues") or []
                reject_reason = str(iss[0]) if iss else (tr.get("novelty_assessment") or tr.get("mechanism_assessment") or "")
            gd = (r.get("gates_dev") or {}).get("checks") or {}
            failed = [(k, v.get("value"), v.get("threshold")) for k, v in gd.items() if not v.get("pass")]
            e = {"run": name, "id": r.get("id"), "protocol": str(m.get("protocol_version")), "name": th["name"], "status": r.get("status"), "diag": r.get("diagnosis"),
                 "ic": ic, "t": dm.get("ic_tstat_nw"), "ns": dm.get("net_sharpe"), "turn": dm.get("mean_daily_turnover"),
                 "gs": dm.get("gross_sharpe"), "cov": dm.get("coverage"), "yp": dm.get("ic_years_positive"), "yt": dm.get("ic_years_total"),
                 "failed": failed, "reject_reason": " ".join(str(reject_reason).split()),
                 "family": FAM.classify(th["name"], th.get("known_effect", ""), th.get("thesis", "")),
                 "val": (("PASS" if val["gates"]["passed"] else "FAIL") if val and val.get("gates") else None),
                 "lesson": " ".join(str(lesson).split()), "n_runs": 1}
            merged[key] = e
            order.append(key)
    return [merged[k] for k in order]


def _line(e: dict, lesson_chars: int) -> str:
    ev = (" | dev t=%s, net Sharpe=%s, turnover=%s" % (_f(e["t"], "+.1f"), _f(e["ns"], "+.2f"), _f(e["turn"], ".2f"))) if e["t"] is not None or e["ns"] is not None else ""
    val = (" | validation %s (coarse)" % e["val"]) if e["val"] else ""
    rep = (" | tried in %d runs" % e["n_runs"]) if e["n_runs"] > 1 else ""
    less = (" | " + e["lesson"][:lesson_chars]) if lesson_chars and e["lesson"] else ""
    diag = (", " + e["diag"]) if e["diag"] and e["diag"] != "-" else ""
    return "- %s:%s %s -> %s%s%s%s%s%s" % (e["run"], e["id"], e["name"], STATUS_SHORT.get(e["status"], e["status"]), diag, ev, val, rep, less)


def render(entries: list[dict], max_chars: int = 9000) -> str:
    """Compact progressively (shorter lessons, then none), and only then drop the OLDEST lines."""
    for lesson_chars in (130, 70, 0):
        lines = [_line(e, lesson_chars) for e in entries]
        body = "\n".join(lines)
        if len(HEADER) + len(body) <= max_chars:
            return HEADER + body
    kept = list(lines)
    while kept and len(HEADER) + len("\n".join(kept)) + 40 > max_chars:
        kept.pop(0)
    return HEADER + "(%d older ideas omitted for length)\n" % (len(lines) - len(kept)) + "\n".join(kept)


def build_block(runs_dir: Path, exclude_run: str, protocol_version: str, max_chars: int = 9000, style: str = "basic",
                include_other: bool = False) -> tuple[str, list[str]]:
    entries = collect(runs_dir, exclude_run, protocol_version)
    other = collect(runs_dir, exclude_run, protocol_version, match="other") if include_other else []
    if other:
        otext = render_other(other, protocol_version if isinstance(protocol_version, str) else str(list(protocol_version)[0]))
        if entries:
            text, runs = build_block(runs_dir, exclude_run, protocol_version, max_chars - len(otext) - 2, style, include_other=False)
        else:
            text, runs = "", []
        oruns = []
        for e in other:
            if e["run"] not in oruns:
                oruns.append(e["run"])
        return (text + "\n\n" + otext if text else otext), runs + oruns
    if not entries:
        return "", []
    if style == "rich":
        runs = []
        for e in entries:
            if e["run"] not in runs:
                runs.append(e["run"])
        return render_rich(entries, max_chars), runs
    runs = []
    for e in entries:
        if e["run"] not in runs:
            runs.append(e["run"])
    return render(entries, max_chars), runs


# ====================================================================== Stage 1b: richer feedback (system revision #4)
# Plain-language "why it failed" + "what to do differently", a per-family scoreboard and the closest misses, so the Hypothesis
# agent learns from the TYPE of failure, not only from the idea's name. Deterministic: built from the rule-based diagnosis and gates.
ADVICE = {
    "no_signal": "no predictive power at this horizon; do not retry this mechanism with a cosmetic tweak",
    "cost_kill": "real gross signal eaten by trading costs; a slower or smoothed version with lower turnover might survive",
    "low_coverage": "too few stocks had a value; avoid long look-backs or sparse fields, keep coverage >= 80%",
    "wrong_sign": "significant in the OPPOSITE direction; only the reverse mechanism could be worth a thesis",
    "unstable_across_years": "worked in only a few years; likely regime-specific",
    "sector_exposure": "mostly a sector bet, not stock-specific",
    "unsound_thesis": "the mechanism itself was judged unsound or not new before any code was written",
    "duplicate": "duplicate of an earlier signal",
    "timing_violation": "used information not available at the close; respect the timing rules",
    "promising": "passed dev gates",
}
GATE_TXT = {"coverage": ("coverage %s < %s", ".2f"), "ic_tstat_nw": ("t %s < %s", ".2f"), "net_sharpe>min": ("net Sharpe %s <= %s", ".2f"),
            "mean_daily_turnover": ("turnover %s > %s", ".2f"), "complexity_nodes": ("complexity %s > %s", ".0f")}   # mean-IC gate implied by t
DEV_PASSED = ("retained_for_further_research", "rejected_validation", "dev_passed_no_validation_budget", "awaiting_human_approval")
RICH_HEADER = ("EARLIER RUNS (real-data runs of this same protocol). Do NOT re-propose these ideas or trivial re-wordings: a repeat teaches "
               "nothing. Use the scoreboard to prefer families that are untried or that came closest; avoid families where many ideas showed "
               "no signal. Learn from WHY each idea failed.\n")


def _num(x, spec):
    try:
        return format(float(x), spec)
    except Exception:
        return "n/a"


def why_failed(e: dict) -> str:
    """Short plain-language reason: the failing gates with numbers, gross-vs-net Sharpe when costs matter, or the critic's reason."""
    if e["status"] == "rejected_thesis":
        return "critic: " + (e.get("reject_reason") or "thesis unsound")[:150]
    if e["status"] in DEV_PASSED:
        return "passed dev gates" + ("; validation %s" % e["val"] if e.get("val") else "")
    parts = []
    for k, v, thr in e.get("failed") or []:
        if k in GATE_TXT:
            txt, spec = GATE_TXT[k]
            parts.append(txt % (_num(v, spec), _num(thr, spec)))
    if e.get("gs") is not None and e.get("ns") is not None and e["gs"] > 0 and e["ns"] < 0:
        parts.append("gross Sharpe %s but net %s" % (_num(e["gs"], "+.2f"), _num(e["ns"], "+.2f")))
    return "; ".join(parts)


def family_scoreboard(entries: list[dict]) -> list[str]:
    fam: dict = {}
    for e in entries:
        f = fam.setdefault(e["family"], {"n": 0, "bt": 0, "dev": 0, "best_t": None, "best": None})
        f["n"] += e["n_runs"]
        if e["t"] is not None:
            f["bt"] += 1
            if f["best_t"] is None or e["t"] > f["best_t"]:
                f["best_t"], f["best"] = e["t"], e["name"]
        if e["status"] in DEV_PASSED:
            f["dev"] += 1
    out = []
    for key, label, _ in FAM.FAMILIES + [(FAM.OTHER[0], FAM.OTHER[1], ())]:
        f = fam.get(key)
        if not f:
            out.append("- %s: untried" % label)
            continue
        bt = f["best_t"] if f["best_t"] is not None else -9
        verdict = ("has a dev pass: a distinct variant may be worth it" if f["dev"] else
                   "came close (t>=2): a substantively different variant may be worth it" if bt >= 2.0 else
                   "crowded: many tries, no pass; only a genuinely new angle" if f["n"] >= 6 else
                   "crowded, no signal: avoid" if f["n"] >= 4 and bt < 1.0 else "lightly explored")
        best = (" | best t=%s (%s)" % (_num(f["best_t"], "+.1f"), f["best"])) if f["best_t"] is not None else ""
        out.append("- %s: %d tried, %d backtested, %d passed dev%s -> %s" % (label, f["n"], f["bt"], f["dev"], best, verdict))
    return out


def closest_misses(entries: list[dict], k: int = 3) -> list[str]:
    ok = [e for e in entries if e["t"] is not None]
    ok.sort(key=lambda e: -e["t"])
    return ["- %s (%s:%s) t=%s: %s" % (e["name"], e["run"], e["id"], _num(e["t"], "+.1f"), why_failed(e) or e["diag"]) for e in ok[:k]]


def _rich_line(e: dict, lesson_chars: int) -> str:
    why = why_failed(e)
    rep = " | tried in %d runs" % e["n_runs"] if e["n_runs"] > 1 else ""
    less = (" | lesson: " + e["lesson"][:lesson_chars]) if lesson_chars and e["lesson"] and e["status"] != "rejected_thesis" else ""
    return "- %s [%s] -> %s%s%s%s" % (e["name"], (e["diag"] or "-"), STATUS_SHORT.get(e["status"], e["status"]),
                                    (": " + why) if why else "", rep, less)


def legend(entries: list[dict]) -> str:
    seen = []
    for e in entries:
        d = e["diag"] or ""
        if d in ADVICE and d not in seen:
            seen.append(d)
    return "WHAT EACH DIAGNOSIS MEANS FOR YOUR NEXT IDEA:\n" + "\n".join("- %s: %s" % (d, ADVICE[d]) for d in seen)


def render_rich(entries: list[dict], max_chars: int = 9000) -> str:
    head = RICH_HEADER + "SCOREBOARD BY MECHANISM FAMILY:\n" + "\n".join(family_scoreboard(entries))
    miss = closest_misses(entries)
    if miss:
        head += "\nCLOSEST MISSES (highest dev t):\n" + "\n".join(miss)
    head += "\n" + legend(entries) + "\nEARLIER IDEAS (newest first):\n"
    newest = list(reversed(entries))
    for lesson_chars in (110, 60, 0):
        body = "\n".join(_rich_line(e, lesson_chars) for e in newest)
        if len(head) + len(body) <= max_chars:
            return head + body
    # still too long: newest ideas in full, the oldest only by name (so the model still sees every idea it must not repeat)
    full, names = [], []
    for i, e in enumerate(newest):
        rest = newest[i + 1:]
        tail = ("\nALSO TRIED EARLIER (names only): " + "; ".join(x["name"] for x in rest)) if rest else ""
        if len(head) + len("\n".join(full + [_rich_line(e, 0)])) + len(tail) > max_chars:
            names = [x["name"] for x in newest[i:]]
            break
        full.append(_rich_line(e, 0))
    out = head + "\n".join(full)
    if names:
        nm = "\nALSO TRIED EARLIER (names only): " + "; ".join(names)
        out += nm[: max(0, max_chars - len(out))]
    return out


# ====================================================================== novelty pre-check (cheap, before any critic/code tokens)
_STOP = {"the", "of", "and", "a", "premium", "signal", "effect"}


def name_tokens(name: str) -> set:
    return {w for w in re.split(r"[^a-z0-9]+", (name or "").lower()) if w and w not in _STOP}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def nearest(name: str, prior: list[dict], threshold: float = 0.5):
    """Closest earlier idea by name-token Jaccard (same rule tools/generator_metrics.py uses to count repeats). None if below threshold."""
    a, best = name_tokens(name), None
    for p in prior:
        j = jaccard(a, name_tokens(p["name"]))
        if j >= threshold and (best is None or j > best[0]):
            best = (j, p)
    return best


# ====================================================================== Stage 4: ideas tested under an EARLIER protocol
def _killed_by_costs(e: dict) -> bool:
    return e.get("diag") == "cost_kill" or (e.get("gs") is not None and e.get("ns") is not None and e["gs"] > 0.3 and e["ns"] < 0
                                            and (e.get("t") or 0) >= 1.5)


def render_other(entries: list[dict], protocol_version: str, max_chars: int = 3500) -> str:
    """Shown only when the config asks for it (memory.include_other_protocols). The earlier protocol had a different horizon,
    label and turnover, so these are NOT repeats by definition; ideas that showed a real gross signal but died from costs are
    flagged as worth re-testing."""
    vers = sorted({e["protocol"] for e in entries})
    head = ("IDEAS TESTED UNDER AN EARLIER PROTOCOL (v%s: 1-day horizon, daily rebalancing). This run uses protocol v%s, so their results "
            "do not carry over: a mechanism is only worth re-testing here if it is genuinely SLOW (days to weeks). Do not re-propose fast "
            "day-to-day ideas from this list.\n" % ("/".join(vers), protocol_version))
    killed = [e for e in entries if _killed_by_costs(e)]
    lines = []
    if killed:
        lines.append("Real gross signal but killed by trading costs at the 1-day horizon (worth a slow re-test here; say so in revision_reason):")
        for e in killed:
            lines.append("- %s (%s:%s) dev t=%s, gross Sharpe %s -> net %s, turnover %s" % (
                e["name"], e["run"], e["id"], _num(e["t"], "+.1f"), _num(e["gs"], "+.2f"), _num(e["ns"], "+.2f"), _num(e["turn"], ".2f")))
    rest = [e["name"] for e in entries if not _killed_by_costs(e)]
    if rest:
        lines.append("All other earlier-protocol ideas (names only): " + "; ".join(rest))
    out = head + "\n".join(lines)
    return out[:max_chars]

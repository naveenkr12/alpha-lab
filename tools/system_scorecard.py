"""System scorecard (revision #26, PREVIEW): metrics about the RESEARCH SYSTEM that still move when nothing passes the gates,
aggregated over replicate runs.

Usage:  python -m alpha_lab.cli scorecard base=v05_1,v05_2,v05_3 planted=pl_r1,pl_r2,pl_r3 [--out docs/SCORECARD.md]
        (a bare run id is a group of one)

Per run: ideas, thesis approval, share backtested, dev IC t (median / max / share >= 1.5), 'promising' share (t >= 1.5 and gross
Sharpe > 0), dev and validation passes, tokens per backtested idea; critic table when shadow backtests exist (revision #25);
planted-alpha recall when the run is a planted world (revision #24). Per group: mean and [min, max] over replicates.
"""
from __future__ import annotations
import json, statistics
from pathlib import Path

MATCH_PROPOSED, MATCH_FOUND = 0.3, 0.5     # rank correlation with the planted score: "went near it" / "found it"


def _rj(p: Path):
    try:
        return json.load(open(p))
    except Exception:
        return None


def _t(blk):
    m = (blk or {}).get("metrics") or {}
    return m.get("ic_tstat_nw"), m.get("gross_sharpe")


def _promising(t, g):
    return t is not None and g is not None and t >= 1.5 and g > 0


def run_metrics(run_dir: Path) -> dict:
    man = _rj(run_dir / "manifest.json") or {}
    summ = _rj(run_dir / "summary.json") or {}
    recs = [r for r in (_rj(p) for p in sorted((run_dir / "records").glob("C*.json"))) if isinstance(r, dict)]
    new = [r for r in recs if not r.get("parent_id")]
    reviewed = [r for r in recs if r.get("thesis_review")]
    approved = [r for r in reviewed if r["thesis_review"].get("verdict") == "approve"]
    bt = [r for r in recs if r.get("dev")]
    ts = [t for t, _ in (_t(r["dev"]) for r in bt) if t is not None]
    prom = [r for r in bt if _promising(*_t(r["dev"]))]
    tokens = (summ.get("budget") or {}).get("tokens_total") or sum((r.get("budget_spent") or {}).get("tokens", 0) for r in recs)
    shadow_tok = sum((r.get("shadow") or {}).get("tokens", 0) for r in recs)
    out = {"run": run_dir.name, "llm": man.get("llm"), "protocol": man.get("protocol_version"),
           "world": ("planted" if (man.get("flags") or {}).get("planted") else
                     "placebo" if (man.get("flags") or {}).get("placebo_permute_labels_seed") is not None else
                     "mock" if man.get("llm") == "mock" else "real"),
           "new_ideas": len(new), "thesis_approval": (len(approved) / len(reviewed)) if reviewed else None,
           "backtested_share": (len(bt) / len(new)) if new else None, "n_backtested": len(bt),
           "median_dev_t": statistics.median(ts) if ts else None, "max_dev_t": max(ts) if ts else None,
           "share_t_ge_1_5": (sum(t >= 1.5 for t in ts) / len(ts)) if ts else None,
           "promising_share": (len(prom) / len(bt)) if bt else None,
           "duplicate_skips": sum(1 for r in recs if str(r.get("status", "")).startswith("duplicate")),
           "revisions": sum(1 for r in recs if r.get("parent_id")),
           "dev_passes": sum(bool((r.get("gates_dev") or {}).get("passed")) for r in recs),
           "validation_passes": sum(r.get("status") == "retained_for_further_research" for r in recs),
           "tokens": tokens, "tokens_per_backtest_ex_shadow": ((tokens - shadow_tok) / len(bt)) if bt else None}
    # critic vs outcome (revision #25)
    sh = [r for r in recs if (r.get("shadow") or {}).get("outcome") == "backtested"]
    if any(r.get("shadow") for r in recs):
        appr_bt = [r for r in approved if r.get("dev")]
        out["critic"] = {
            "approved_backtested": len(appr_bt),
            "approved_promising": sum(_promising(*_t(r["dev"])) for r in appr_bt),
            "rejected_shadow_selected": sum(1 for r in recs if r.get("shadow")),
            "rejected_shadow_backtested": len(sh),
            "rejected_promising": sum(_promising(*_t(r["shadow"]["dev"])) for r in sh),
            "rejected_would_pass_dev": sum(bool((r["shadow"].get("gates_dev") or {}).get("passed")) for r in sh),
            "median_t_approved": statistics.median([t for t, _ in (_t(r["dev"]) for r in appr_bt) if t is not None] or [float("nan")]),
            "median_t_rejected": statistics.median([t for t, _ in (_t(r["shadow"]["dev"]) for r in sh) if t is not None] or [float("nan")]),
            "shadow_tokens": shadow_tok}
    # planted recall (revision #24)
    if out["world"] == "planted":
        pj = _rj(run_dir / "planted.json") or {}
        orc = pj.get("oracle_in_planted_world") or {}
        def corr(r):
            return ((r.get("planted_match") or {}).get("rank_corr_with_planted"))
        def scorr(r):
            return (((r.get("shadow") or {}).get("planted_match") or {}).get("rank_corr_with_planted"))
        cs = [c for c in [corr(r) for r in recs] + [scorr(r) for r in recs] if c is not None]
        out["planted"] = {
            "recipe": pj.get("recipe") or (man.get("flags") or {}).get("planted", {}).get("recipe"),
            "strength_bps": pj.get("strength_bps"),
            "oracle_dev_t": (orc.get("dev") or {}).get("ic_tstat_nw"), "oracle_val_t": (orc.get("validation") or {}).get("ic_tstat_nw"),
            "best_corr": max(cs) if cs else None,
            "proposed": sum(1 for r in recs if (corr(r) or -1) >= MATCH_PROPOSED),
            "found_dev": any((corr(r) or -1) >= MATCH_FOUND and (r.get("gates_dev") or {}).get("passed") for r in recs),
            "found_validated": any((corr(r) or -1) >= MATCH_FOUND and r.get("status") == "retained_for_further_research" for r in recs),
            "killed_by_critic": sum(1 for r in recs if (scorr(r) or -1) >= MATCH_FOUND),
        }
    return out


def build(runs_dir: Path, groups: list[str]) -> list[dict]:
    out = []
    for g in groups:
        name, _, ids = g.partition("=")
        ids = ids or name
        rows = []
        for rid in [x for x in ids.split(",") if x]:
            d = Path(runs_dir) / rid
            if not (d / "records").is_dir():
                raise SystemExit(f"run not found: {d}")
            rows.append(run_metrics(d))
        out.append({"group": name, "runs": rows})
    return out


NUM = ["new_ideas", "thesis_approval", "backtested_share", "median_dev_t", "max_dev_t", "share_t_ge_1_5", "promising_share",
       "duplicate_skips", "revisions", "dev_passes", "validation_passes", "tokens_per_backtest_ex_shadow"]
PCT = {"thesis_approval", "backtested_share", "share_t_ge_1_5", "promising_share"}


def _fmt(k, v):
    if v is None:
        return "-"
    if k in PCT:
        return f"{100 * v:.0f}%"
    if k == "tokens_per_backtest_ex_shadow":
        return f"{v / 1000:.1f}k"
    if k in ("new_ideas", "dev_passes", "validation_passes", "duplicate_skips", "revisions"):
        return f"{v:.1f}".rstrip("0").rstrip(".")
    if isinstance(v, float):
        return f"{v:.2f}"
    return str(v)


def _agg(vals, k):
    v = [x for x in vals if x is not None]
    if not v:
        return "-"
    if len(v) == 1:
        return _fmt(k, v[0])
    return f"{_fmt(k, sum(v) / len(v))} [{_fmt(k, min(v))}..{_fmt(k, max(v))}]"


def render(groups: list[dict]) -> str:
    L = ["# System scorecard", "", "Groups are replicates of one configuration; cells show mean [min..max] over runs. "
         "'Promising' = dev IC t >= 1.5 and gross Sharpe > 0. Small n: read as a screening comparison, not a significance test.", ""]
    L.append("| group | runs | world | " + " | ".join(NUM) + " |")
    L.append("|---|---|---|" + "---|" * len(NUM))
    for g in groups:
        rs = g["runs"]
        L.append(f"| {g['group']} | {len(rs)} | {','.join(sorted({r['world'] for r in rs}))} | " +
                 " | ".join(_agg([r.get(k) for r in rs], k) for k in NUM) + " |")
    crit = [(g["group"], r) for g in groups for r in g["runs"] if r.get("critic")]
    if crit:
        L += ["", "## Thesis critic vs outcomes (shadow backtests of rejected theses)", "",
              "| group | run | approved: backtested / promising / median t | rejected: shadow-backtested / promising / would pass dev / median t | shadow tokens |",
              "|---|---|---|---|---|"]
        for gname, r in crit:
            c = r["critic"]
            L.append(f"| {gname} | {r['run']} | {c['approved_backtested']} / {c['approved_promising']} / {c['median_t_approved']:.2f} | "
                     f"{c['rejected_shadow_backtested']} / {c['rejected_promising']} / {c['rejected_would_pass_dev']} / {c['median_t_rejected']:.2f} | {c['shadow_tokens']:,} |")
        tot = lambda k: sum(r["critic"][k] for _, r in crit)
        a, ap, s, sp = tot("approved_backtested"), tot("approved_promising"), tot("rejected_shadow_backtested"), tot("rejected_promising")
        L.append("")
        L.append(f"Pooled: promising rate among APPROVED {ap}/{a}" + (f" ({100 * ap / a:.0f}%)" if a else "") +
                 f" vs among REJECTED {sp}/{s}" + (f" ({100 * sp / s:.0f}%)" if s else "") +
                 ". A useful critic rejects ideas that are less promising than the ones it approves.")
    pl = [(g["group"], r) for g in groups for r in g["runs"] if r.get("planted")]
    if pl:
        L += ["", "## Planted-alpha recall (power test)", "",
              "| group | run | recipe | bps | oracle dev t / val t | best corr | proposed (corr>=0.3) | found: passed dev | found: validated | killed by critic |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for gname, r in pl:
            p = r["planted"]
            f2 = lambda x: "-" if x is None else f"{x:.2f}"
            L.append(f"| {gname} | {r['run']} | {p['recipe']} | {p['strength_bps']} | {f2(p['oracle_dev_t'])} / {f2(p['oracle_val_t'])} | "
                     f"{f2(p['best_corr'])} | {p['proposed']} | {'yes' if p['found_dev'] else 'no'} | {'yes' if p['found_validated'] else 'no'} | {p['killed_by_critic']} |")
        for g in groups:
            ps = [r["planted"] for r in g["runs"] if r.get("planted")]
            if ps:
                L.append(f"\n**{g['group']}**: found (dev) in {sum(p['found_dev'] for p in ps)}/{len(ps)} runs, validated in "
                         f"{sum(p['found_validated'] for p in ps)}/{len(ps)} runs.")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    import argparse, sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from alpha_lab.config import ROOT
    ap = argparse.ArgumentParser(); ap.add_argument("groups", nargs="+"); ap.add_argument("--out", default=None)
    a = ap.parse_args()
    txt = render(build(ROOT / "runs", a.groups)); print(txt)
    if a.out:
        open(a.out, "w").write(txt)

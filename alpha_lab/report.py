from __future__ import annotations
import json
from pathlib import Path


def f(x, nd=3, pct=False):
    if x is None: return "n/a"
    try:
        return f"{x*100:.{nd}f}%" if pct else f"{x:+.{nd}f}"
    except Exception:
        return str(x)


def _denull(x):
    """NaN metrics are stored as null; after a resume they come back as None. Restore NaN (in memory only) so formatting cannot crash."""
    if x is None:
        return float("nan")
    if isinstance(x, dict):
        return {k: _denull(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_denull(v) for v in x]
    return x


def write_report(store, summary: dict, cfg: dict) -> Path:
    for c in store.candidates.values():                      # in-memory only; records on disk are untouched
        for key in ("dev", "validation"):
            if c.get(key) and c[key].get("metrics"):
                c[key]["metrics"] = {k: (v if k in ("start", "end", "split") else _denull(v)) for k, v in c[key]["metrics"].items()}
    mock = summary["llm"] == "mock"
    L = []
    L.append(f"# Research run `{summary['run_id']}` ({summary['workflow']})\n")
    if summary.get("placebo_null_labels"):
        L.append("> **PLACEBO RUN (null world).** Forward-return labels were permuted across stocks within each date, so NO signal has a genuine relation "
                 "to the labels. Any candidate that passes gates here is a false discovery of the system. This is a calibration run, not research evidence.\n")
    if mock:
        L.append("> **MOCKED WORKFLOW.** LLM outputs are scripted (some failures are deliberately injected and labelled). "
                 "This demonstrates orchestration, validators, backtester and bookkeeping. It is NOT evidence of autonomous LLM research performance.\n")
    L.append(f"- Protocol v{cfg['protocol_version']} config `{summary['config_hash']}` code `{summary['code_version']}`; LLM: **{summary['llm']}**")
    uni_txt = ("point-in-time S&P 500 members; **residual survivorship bias** (names Yahoo lacks), see pit_coverage_report.json"
               if cfg['scope']['universe'].get('membership') else "today's S&P 500 constituents -> **survivorship bias**")
    L.append(f"- Universe: top {cfg['scope']['universe']['size']} by trailing dollar volume ({uni_txt}); "
             f"timing: features at close t, trade open t+1, label {cfg['scope']['timing']['label']}; cost {cfg['costs']['one_way_bps']} bps one-way")
    L.append(f"- Splits: dev {cfg['splits']['dev']}, validation {cfg['splits']['validation']}; **holdout not loaded by this run** (touched: {summary['holdout_touched']})")
    b = summary["budget"]
    L.append(f"- Stop reason: **{summary['stop_reason']}**; candidates: {summary['n_candidates']}; dev trials counted: {summary['dev_trials']}; "
             f"validation accesses: {b['val_accesses']}/{b['limits']['validation_accesses']}")
    L.append(f"- Budget: {b['tokens_total']:,} tokens ({b['llm_calls']} LLM calls), {b['tool_calls']} tool calls, {b['elapsed_sec']}s\n")
    L.append(f"**Outcome:** " + (f"retained for further research: {', '.join(summary['retained'])}" if summary["retained"]
                                  else "**no candidate qualified** (this is a valid research outcome)") + "\n")
    L.append("| id | parent | name | status | diagnosis | dev IC (t) | dev net SR | turnover | val |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for c in store.candidates.values():
        d = c.get("dev", {}).get("metrics") if c.get("dev") else None
        v = c.get("validation")
        L.append(f"| {c['id']} | {c.get('parent_id') or ''} | {c.get('thesis', {}).get('name', '?')} | {c['status']} | {c.get('diagnosis', '')} | "
                 + (f"{f(d['ic_mean'],4)} ({d['ic_tstat_nw']:+.1f}) | {f(d['net_sharpe'],2)} | {d['mean_daily_turnover']:.2f}" if d else " | | ")
                 + f" | {('PASS' if v['gates']['passed'] else 'FAIL') if v else ''} |")
    L.append("\n## Candidate records\n")
    for c in store.candidates.values():
        t = c.get("thesis", {})
        L.append(f"### {c['id']} {t.get('name', '?')}: **{c['status']}** ({c.get('diagnosis', '-')})")
        L.append(f"*origin:* {c.get('origin')}  \n*parent:* {c.get('parent_id')}  \n*budget spent:* {c.get('budget_spent')}")
        L.append(f"\n**Thesis.** {t.get('thesis')}\n\n**Counterparty / limits.** {t.get('counterparty_and_limits')}\n\n"
                 f"**Direction.** {t.get('direction_statement')}  \n**Stronger where.** {t.get('stronger_where')}  \n**Weaker/absent where.** {t.get('weaker_or_absent_where')}  \n"
                 f"**Falsified if.** {t.get('falsified_if')}  \n**Known effect.** {t.get('known_effect')}  \n**Expected turnover.** {t.get('expected_turnover')} - {t.get('cost_sensitivity')}")
        if c.get("revision_of") or t.get("revision_of"):
            L.append(f"\n**Revision of** {t.get('revision_of')}: {t.get('revision_reason')}")
        if c.get("thesis_review"):
            tr = c["thesis_review"]; L.append(f"\n**Thesis critic:** {tr['verdict']}. {tr['mechanism_assessment']} Issues: {tr['issues']}")
        for a in c.get("attempts", []):
            L.append(f"\n*Attempt {a['attempt']}* ok={a['ok']}" + (f" failure_class=**{a['failure_class']}** ({a['error_type']}): {a['error'][:300]}" if not a["ok"] else ""))
            L.append("```python\n" + a["code"].strip() + "\n```")
        if c.get("detected_issues"):
            L.append("\n**Issues detected by deterministic checks (before/while repairing):** " + json.dumps(c["detected_issues"])[:900])
        if c.get("validator"):
            vv = c["validator"]; L.append(f"\n**Correctness checks:** causality replay passed={vv['causality_replay']['passed']} (cuts {vv['causality_replay']['cuts']}); "
                                          f"coverage={vv['coverage']:.2f}; complexity nodes={c['vet']['n_nodes']}, features={c['vet']['features_used']}, ops={c['vet']['ops_used']}")
        if c.get("duplicate_of"):
            L.append(f"\n**Duplicate of {c['duplicate_of']}** (rank corr {c.get('duplicate_rank_corr')}); not re-backtested.")
        if c.get("dev"):
            m = c["dev"]["metrics"]
            L.append(f"\n**Dev ({m['start']}..{m['end']}, {m['n_days']} days):** IC {f(m['ic_mean'],4)} (NW t {m['ic_tstat_nw']:+.2f}), IC>0 days {m['ic_pos_frac']:.0%}, "
                     f"years positive {m['ic_years_positive']}/{m['ic_years_total']}; gross SR {f(m['gross_sharpe'],2)}, net SR {f(m['net_sharpe'],2)} "
                     f"(95% CI {f(m['net_sharpe_ci95'][0],2)}..{f(m['net_sharpe_ci95'][1],2)}); turnover {m['mean_daily_turnover']:.2f}/day; "
                     f"quintile bps {m['bucket_mean_returns_bps']}; liquidity-tercile IC {{{', '.join(f'{k}: {v:+.4f}' for k, v in m['ic_by_liquidity_tercile'].items())}}}; "
                     f"sector-neutral IC {f(m['sector_neutral_ic'],4)}; net SR by cost bps {{{', '.join(f'{k}: {v:+.2f}' for k, v in m['net_sharpe_by_bps'].items())}}}; "
                     f"DSR(dev, N={c['dev']['dsr'].get('n_trials')}) {c['dev']['dsr'].get('dsr')}")
            L.append(f"\n**Dev gates:** passed={c['gates_dev']['passed']}; failed={c['gates_dev']['failed']}")
        if c.get("critic_results"):
            cr = c["critic_results"]; L.append(f"\n**Results critic:** {cr['assessment']} | recommendation={cr['recommendation']} | thesis_supported={cr['thesis_supported']} | flags={cr['suspicious_flags']} | lesson: {cr['lesson']}")
        if c.get("planner_note"):
            L.append(f"\n*Planner note:* {c['planner_note']}")
        if c.get("validation"):
            vm = c["validation"]["metrics"]
            L.append(f"\n**Validation ({vm['start']}..{vm['end']}), access #{c['validation']['access_number']}:** IC {f(vm['ic_mean'],4)} (t {vm['ic_tstat_nw']:+.2f}), "
                     f"net SR {f(vm['net_sharpe'],2)} -> gates passed={c['validation']['gates']['passed']}")
        L.append("")
    L.append("## Failure diagnosis log (auto-filled fields 1-5; fields 6-7 are for the human/system-revision record)\n")
    for c in store.candidates.values():
        if not (c.get("detected_issues") or c["status"] in ("rejected_dev", "rejected_validation", "rejected_thesis", "invalid_code", "invalid_timing_violation", "quarantined_suspect_leakage", "duplicate_near", "duplicate_exact", "duplicate_xrun")):
            continue
        t = c.get("thesis", {})
        ev = []
        if c.get("detected_issues"): ev += [f"{i['class']} detected at attempt {i['attempt']}: {i['detail'][:160]}" for i in c["detected_issues"]]
        if c.get("dev"):
            m = c["dev"]["metrics"]; ev.append(f"dev IC {m['ic_mean']:+.4f} (t {m['ic_tstat_nw']:+.2f}); gross SR {m['gross_sharpe']:+.2f} -> net SR {m['net_sharpe']:+.2f} at {m['base_bps']} bps; turnover {m['mean_daily_turnover']:.2f}")
        if c.get("thesis_review") and c["thesis_review"]["verdict"] == "reject": ev.append("thesis critic rejected: " + str(c["thesis_review"]["issues"]))
        if c.get("duplicate_of"): ev.append(f"duplicate of {c['duplicate_of']}")
        L.append(f"- **{c['id']} {t.get('name')}** ({c['status']}; origin: {c.get('origin')})\n"
                 f"  1. Input: scope+feature contract, memory of prior candidates, thesis request ({'revision of ' + str(c.get('parent_id')) if c.get('parent_id') else 'new idea'})\n"
                 f"  2. Output: thesis `{t.get('name')}`, code attempts: {len(c.get('attempts', []))}\n"
                 f"  3. Evidence: {' | '.join(ev) or 'n/a'}\n"
                 f"  4. Detected by system: {'yes, by deterministic checks' if c.get('detected_issues') or c.get('dev') or c.get('duplicate_of') else 'by LLM thesis critic' if c.get('thesis_review') else 'n/a'}\n"
                 f"  5. Root cause (rule-based diagnosis): {c.get('diagnosis')}\n"
                 f"  6. Process change: TO FILL in docs/SYSTEM_REVISIONS.md\n  7. Verification on new cases: TO FILL (rerun same budget, compare)")
    L.append(f"\n## Honest limitations of this run\n- {'Residual survivorship bias (point-in-time membership, but Yahoo lacks some delisted names)' if cfg['scope']['universe'].get('membership') else 'Survivorship-biased universe'}; free vendor data; sector labels are current.\n"
             "- Costs are a flat-bps assumption (no impact/borrow). Gate thresholds are placeholders until calibrated with placebo runs.\n"
             "- Validation was accessed repeatedly during selection (counted above); the final holdout is the only clean test and is reserved.\n"
             "- LLM training data may overlap the historical sample; restricting features does not eliminate that risk.\n")
    p = store.dir / "report.md"
    p.write_text("\n".join(L))
    return p

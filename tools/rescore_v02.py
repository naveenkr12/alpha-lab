import json, sys
sys.path.insert(0, ".")
from alpha_lab.config import load_config, ROOT
from alpha_lab.backtest import Market, evaluate
from alpha_lab.sandbox import run_candidate
from alpha_lab.orchestrator import check_gates_dev, rule_diagnosis
from alpha_lab.vet import vet_code
picks = [("xmem_1", "C004"), ("fb_1", "C002"), ("batch_2", "C005"), ("batch_2", "C007")]
a, b = load_config(), load_config(ROOT / "config" / "protocol_v02.yaml")
ma, mb = Market(a, a["splits"]["validation"][1]), Market(b, b["splits"]["validation"][1])
out = []
for run, cid in picks:
    rec = json.load(open(ROOT / "runs" / run / "records" / (cid + ".json")))
    code = rec["attempts"][-1]["code"]
    rep, sig, vr = run_candidate(b, code, b["splits"]["validation"][1], ROOT / "runs" / "_rescore_v02", f"{run}_{cid}")
    m1 = evaluate(ma, sig, "dev")["metrics"]; m5 = evaluate(mb, sig, "dev")["metrics"]
    g5 = check_gates_dev(m5, vr, b["gates"]["dev"]); d5 = rule_diagnosis(m5, g5, b["gates"]["dev"])
    row = {"run": run, "id": cid, "name": rec["thesis"]["name"], "v01": {k: m1[k] for k in ("ic_mean", "ic_tstat_nw", "gross_sharpe", "net_sharpe", "mean_daily_turnover")},
           "v02": {k: m5[k] for k in ("ic_mean", "ic_tstat_nw", "gross_sharpe", "net_sharpe", "mean_daily_turnover", "ic_years_positive", "ic_years_total", "net_sharpe_by_bps")},
           "v02_gates_passed": g5["passed"], "v02_failed": g5["failed"], "v02_diagnosis": d5}
    out.append(row)
    print("%-48s v0.1 t=%+.2f gSR=%+.2f nSR=%+.2f turn=%.2f | v0.2 t=%+.2f gSR=%+.2f nSR=%+.2f turn=%.2f yrs+ %d/%d -> %s %s" % (
        rec["thesis"]["name"][:48], m1["ic_tstat_nw"], m1["gross_sharpe"], m1["net_sharpe"], m1["mean_daily_turnover"],
        m5["ic_tstat_nw"], m5["gross_sharpe"], m5["net_sharpe"], m5["mean_daily_turnover"], m5["ic_years_positive"], m5["ic_years_total"],
        "PASS" if g5["passed"] else "fail", d5 if not g5["passed"] else ""))
json.dump(out, open(ROOT / "runs" / "_rescore_v02" / "rescore.json", "w"), indent=1, default=str)

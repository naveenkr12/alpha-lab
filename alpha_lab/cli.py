from __future__ import annotations
import argparse, json
from .config import load_config


def main(argv=None):
    import sys
    argv = list(sys.argv[1:] if argv is None else argv)
    cfg_path = None
    if "--config" in argv:            # protocol file (e.g. config/protocol_v02.yaml); default = config/config.yaml (v0.1)
        i = argv.index("--config")
        if i + 1 >= len(argv):
            raise SystemExit("--config needs a path")
        cfg_path = argv[i + 1]; del argv[i:i + 2]
    ap = argparse.ArgumentParser(prog="alpha_lab")
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch-data"); f.add_argument("--force", action="store_true"); f.add_argument("--limit", type=int, default=None); f.add_argument("--max-seconds", type=float, default=None)
    sub.add_parser("quality")
    fp = sub.add_parser("fetch-pit", help="revision #18: point-in-time S&P 500 membership + prices of removed names (resumable; protocol v0.5)")
    fp.add_argument("--max-seconds", type=float, default=None); fp.add_argument("--limit", type=int, default=None)
    sub.add_parser("pit-report", help="how much survivorship bias is left? (needs fetch-pit first)")
    sub.add_parser("fetch-ext", help="system revision #11: download FRED + Yahoo market/macro/ETF series and build the point-in-time panel")
    r = sub.add_parser("run"); r.add_argument("--llm", choices=["mock", "openai"], default="mock"); r.add_argument("--run-id", default=None)
    r.add_argument("--max-ideas", type=int, default=None); r.add_argument("--no-critic", action="store_true"); r.add_argument("--no-memory", action="store_true")
    r.add_argument("--rich-feedback", action="store_true", help="system revision #4: cross-run memory explains WHY each idea failed, a family scoreboard and closest misses (needs --cross-memory)")
    r.add_argument("--paper-cards", type=int, default=0, help="system revision #9: show the Hypothesis agent K literature cards per new idea (e.g. 6)")
    r.add_argument("--nudge", default=None, help="system revision #21: a typed research direction for the Hypothesis agent (combined with paper cards)")
    r.add_argument("--nudge-file", default=None, help="same, read from a text file")
    r.add_argument("--nudge-audio", default=None, help="same, spoken: an audio file (m4a/mp3/wav/webm...) transcribed with the OpenAI audio API; the transcript is printed and saved")
    r.add_argument("--nudge-transcript", default=None, help="use this (already checked/edited) transcript for --nudge-audio instead of calling the API")
    r.add_argument("--novelty-check", action="store_true", help="system revision #4: before any critic/code tokens, re-ask the Hypothesis agent (max 2x) if its idea repeats an earlier one")
    r.add_argument("--cross-memory", action="store_true", help="system revision #3: also show the Hypothesis/Thesis agents the ideas of EARLIER real-data runs (null-world and mock excluded)")
    r.add_argument("--critic-prompt", choices=["v1", "v2", "v3"], default=None, help="thesis-critic prompt version (v3, revision #27: duplication decided by data) (v2: reject only named defects; cost/novelty are warnings)")
    r.add_argument("--null-labels", type=int, default=None, help="PLACEBO: permute forward-return labels across stocks within each date (seed). Not evidence.")
    r.add_argument("--planted", default=None, help="POWER TEST (revision #24): plant a known effect in forward returns: abnormal_volume | range_compression | close_strength | custom (with --planted-code). Not evidence.")
    r.add_argument("--planted-strength", type=float, default=2.0, help="planted effect in bps of daily return per 1 z of the recipe score (pick with `planted-oracle`)")
    r.add_argument("--planted-code", default=None, help="file with a custom compute_signal(f, ops) to plant (use with --planted custom)")
    r.add_argument("--shadow-rate", type=float, default=0.0, help="revision #25: share (0-1) of critic-REJECTED theses that are still implemented and dev-backtested, to score the critic")
    r.add_argument("--resume", action="store_true", help="continue a time-sliced run (same --run-id)")
    r.add_argument("--slice", type=float, default=None, help="stop starting new candidates after this many seconds, save state and exit (re-run with --resume)")
    r.add_argument("--human-gate", action="store_true", help="dev-passers wait for `approve` before a validation access is spent")
    r.add_argument("--model", default=None); r.add_argument("--workflow", choices=["multi", "single"], default="multi")
    sub.add_parser("baselines")
    co = sub.add_parser("check-openai"); co.add_argument("--schemas", action="store_true", help="also probe that OpenAI accepts our 5 strict JSON schemas (tiny cost)")
    rv = sub.add_parser("review"); rv.add_argument("--run-id", required=True)
    ap_ = sub.add_parser("approve"); ap_.add_argument("--run-id", required=True); ap_.add_argument("--cand", required=True)
    ap_.add_argument("--note", default=""); ap_.add_argument("--reject", action="store_true")
    cb = sub.add_parser("critic-bench"); cb.add_argument("--prompt", choices=["v1", "v2", "v3"], required=True)
    cp = sub.add_parser("compare"); cp.add_argument("run_ids", nargs="+")
    va = sub.add_parser("validate"); va.add_argument("--run-id", required=True)
    tr = sub.add_parser("transcribe"); tr.add_argument("--file", required=True); tr.add_argument("--model", default=None)
    sub.add_parser("selftest")
    di = sub.add_parser("dedup-index", help="revision #27: pre-build the cross-run signal library (re-runs stored code of every backtested signal once; resumable)")
    di.add_argument("--max-seconds", type=float, default=None)
    sub.add_parser("trials", help="revision #23: global trial ledger (dev backtests and validation accesses across ALL real runs)")
    po = sub.add_parser("planted-oracle", help="revision #24: how strong is a planted recipe at a given strength? (dev + validation, planted vs real world)")
    po.add_argument("--recipe", default="abnormal_volume"); po.add_argument("--strength", type=float, nargs="+", default=[1.0, 2.0, 3.0, 5.0])
    sc = sub.add_parser("scorecard", help="system scorecard over runs; groups as NAME=run1,run2,run3 (replicates)")
    sc.add_argument("groups", nargs="+"); sc.add_argument("--out", default=None)
    h = sub.add_parser("holdout"); h.add_argument("--run-id", required=True); h.add_argument("--cand", required=True); h.add_argument("--confirm", default="")
    c = sub.add_parser("calibrate"); c.add_argument("--n-noise", type=int, default=60); c.add_argument("--n-expr", type=int, default=60); c.add_argument("--max-seconds", type=float, default=150)
    args = ap.parse_args(argv)
    cfg = load_config(cfg_path)
    if cfg_path:
        print(f"config: {cfg['_path']} (protocol v{cfg['protocol_version']}, horizon {cfg['scope']['horizon_days']}d)")
    if args.cmd == "fetch-data":
        from . import data
        rep = data.download_prices(cfg, force=args.force, limit=args.limit, max_seconds=args.max_seconds)
        print(json.dumps(rep, indent=2)[:1500])
        if rep["status"] == "complete":
            data.build_panels(cfg)
            print("panels built")
        else:
            print("PARTIAL: run the same command again to resume")
    elif args.cmd == "run":
        import time
        from .orchestrator import Orchestrator
        from .report import write_report
        if args.null_labels is not None:
            cfg["placebo"] = {"permute_labels_seed": args.null_labels}
        if args.planted:
            if args.null_labels is not None:
                raise SystemExit("choose either --null-labels (placebo) or --planted (power test), not both")
            from .planted import RECIPES
            if args.planted == "custom":
                if not args.planted_code:
                    raise SystemExit("--planted custom needs --planted-code FILE")
                cfg["planted"] = {"recipe": "custom", "code": open(args.planted_code).read(), "strength_bps": args.planted_strength}
            elif args.planted in RECIPES:
                cfg["planted"] = {"recipe": args.planted, "strength_bps": args.planted_strength}
            else:
                raise SystemExit(f"unknown --planted {args.planted!r}; choose {sorted(RECIPES)} or custom")
        if not 0.0 <= args.shadow_rate <= 1.0:
            raise SystemExit("--shadow-rate must be between 0 and 1")
        if args.shadow_rate:
            cfg.setdefault("experiments", {})["shadow_rate"] = args.shadow_rate
        if args.critic_prompt:
            cfg["llm"]["critic_thesis_prompt"] = args.critic_prompt
        if args.human_gate:
            cfg["human_review"]["require_approval_before_validation"] = True
        if args.llm == "mock":
            from .mock import MockLLM; llm = MockLLM()
        else:
            from .llm import OpenAILLM
            if args.model: cfg["llm"]["model_default"] = args.model
            llm = OpenAILLM(cfg)
        if args.cross_memory and args.no_memory:
            raise SystemExit("--cross-memory needs the in-run memory; do not combine it with --no-memory")
        if args.rich_feedback and not args.cross_memory:
            raise SystemExit("--rich-feedback changes the cross-run memory text; add --cross-memory")
        from . import nudge as NG
        if args.nudge_audio and args.llm != "openai" and not args.nudge_transcript:
            raise SystemExit("--nudge-audio needs --llm openai (transcription uses the OpenAI audio API), or pass --nudge-transcript TEXT")
        try:
            nudge_rec = NG.build(args.nudge, args.nudge_file, args.nudge_audio, args.nudge_transcript)
        except (ValueError, OSError, RuntimeError) as e:
            raise SystemExit(f"nudge error: {e}")
        if nudge_rec and args.llm == "mock":
            raise SystemExit("the mock LLM replays scripted ideas and ignores a nudge; use --llm openai")
        if nudge_rec:
            print(f"NUDGE ({nudge_rec['source']}, {nudge_rec['chars']} chars, sha {nudge_rec['sha256'][:10]}): {nudge_rec['text']}")
        label = ("multi_agent" if args.workflow == "multi" else "single_agent") + ("_no_critic" if args.no_critic else "") + ("_no_memory" if args.no_memory else "") + ("_human_nudge" if nudge_rec else "") + ("_planted" if args.planted else "")
        run_id = args.run_id or f"{args.llm}_{label}_{time.strftime('%Y%m%d_%H%M%S')}"
        print(f"run {run_id} llm={args.llm} workflow={label}")
        orch = Orchestrator(cfg, llm, run_id, use_critic=not args.no_critic, use_memory=not args.no_memory, label=label, cross_memory=args.cross_memory,
                            rich_feedback=args.rich_feedback, novelty_check=args.novelty_check,
                            paper_cards=args.paper_cards, nudge=nudge_rec)
        if not args.resume and (orch.store.dir / "state.json").exists():
            raise SystemExit(f"run {run_id} already exists; use --resume to continue it or pick a new --run-id")
        summary = orch.run(args.max_ideas, slice_seconds=args.slice, resume=args.resume)
        if summary.get("paused"):
            print(f"PAUSED after {summary['n_candidates']} candidate(s), {summary['tokens']:,} tokens. Re-run the same command with --resume to continue."); return
        p = write_report(orch.store, summary, cfg)
        print(json.dumps({k: summary[k] for k in ["stop_reason", "status_counts", "retained", "no_candidate_qualified", "dev_trials"]}, indent=1))
        print("budget:", {k: summary["budget"][k] for k in ["tokens_total", "llm_calls", "tool_calls", "val_accesses", "elapsed_sec"]})
        print("report:", p)
    elif args.cmd == "calibrate":
        from . import calibrate
        pv = str(cfg["protocol_version"])
        res, nn, ne = calibrate.run(cfg, args.n_noise, args.n_expr, max_seconds=args.max_seconds,
                                    out_name="placebo_dev.json" if pv == "0.1" else f"placebo_dev_v{pv}.json")
        print(f"completed noise={nn} expr={ne}"); print(json.dumps(res, indent=1))
    elif args.cmd == "transcribe":
        from . import nudge as NG
        try:
            txt = NG.transcribe(args.file, args.model or NG.DEFAULT_TRANSCRIBE_MODEL)
        except Exception as e:
            print(json.dumps({"error": str(e)[:300]})); raise SystemExit(1)
        print(json.dumps({"text": txt}))
    elif args.cmd == "selftest":
        from . import selftest
        out = selftest.run(cfg); print(json.dumps(out["summary"], indent=1))
        for r in out["planted"]: print(f"  {r['case']:30s} static_vet={r['caught_by_static_vet']!s:5} replay_if_bypassed={r['caught_when_vet_bypassed']!s:5} ({r['bypass_error_type']})")
        for c in out["controls"]: print(f"  {c['case']:30s} passed={c['passed_all_checks']}")
    elif args.cmd == "dedup-index":
        from .config import ROOT
        from .placebo import make_market
        from .dedup import SignalLibrary
        thr = cfg.get("dedup", {}).get("cross_run_rank_corr")
        if thr is None:
            raise SystemExit("this protocol has no dedup.cross_run_rank_corr; use --config config/protocol_v05.yaml")
        mkt = make_market(cfg, max_date=cfg["splits"]["validation"][1])
        sub_dates = mkt.window("dev")[::5]
        versions = [str(cfg["protocol_version"])] + [str(x) for x in cfg.get("memory", {}).get("same_as", [])]
        lib = SignalLibrary(cfg, mkt, sub_dates, ROOT / "runs", "", versions, thr)
        print(f"library: {len(lib.entries)} backtested signals of protocols {versions}; cache {lib.cache}")
        print(json.dumps(lib.build(max_seconds=args.max_seconds, verbose=True)))
    elif args.cmd == "trials":
        from . import trials_global as TG
        from .config import ROOT
        print(json.dumps(TG.summary(ROOT / "runs"), indent=1))
    elif args.cmd == "planted-oracle":
        from . import planted as PL
        print(f"recipe {args.recipe}: {PL.RECIPES[args.recipe]['story']}")
        print(f"{'bps':>5} {'world':14s} {'split':10s} {'IC':>8} {'IC t':>6} {'grossSR':>8} {'netSR':>6} {'PnL t':>6}")
        for b in args.strength:
            cfg["planted"] = {"recipe": args.recipe, "strength_bps": b}
            o = PL.oracle(cfg)
            for w in ("planted_world", "real_market"):
                if w == "real_market" and b != args.strength[0]:
                    continue
                for sp in ("dev", "validation"):
                    m = o[f"{w}_{sp}"]
                    print(f"{b:5.1f} {w:14s} {sp:10s} {m['ic_mean']:+8.4f} {m['ic_tstat_nw']:+6.2f} {m['gross_sharpe']:+8.2f} {m['net_sharpe']:+6.2f} {m['net_pnl_tstat']:+6.2f}")
        g = cfg["gates"]
        print(f"gates: dev IC t >= {g['dev']['min_ic_tstat_nw']}, net PnL t >= {g['dev'].get('min_net_pnl_tstat')}; validation IC t >= {g['validation']['min_ic_tstat_nw']}")
    elif args.cmd == "scorecard":
        import importlib.util
        from .config import ROOT
        spec = importlib.util.spec_from_file_location("system_scorecard", ROOT / "tools" / "system_scorecard.py")
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        txt = mod.render(mod.build(ROOT / "runs", args.groups))
        print(txt)
        if args.out:
            open(args.out, "w").write(txt); print("written:", args.out)
    elif args.cmd == "holdout":
        from . import holdout
        out = holdout.run_final(cfg, args.run_id, args.cand, args.confirm); print(json.dumps(out["holdout_metrics"], indent=1)[:1500])
    elif args.cmd == "baselines":
        from .backtest import Market, evaluate
        from .sandbox import run_candidate
        from .baselines import BASELINES
        import pathlib
        from .config import ROOT
        mkt = Market(cfg, cfg["splits"]["validation"][1])
        for name, code in BASELINES.items():
            rep, sig, vr = run_candidate(cfg, code, cfg["splits"]["validation"][1], ROOT / "runs" / "_baselines", name)
            for sp in ["dev", "validation"]:
                m = evaluate(mkt, sig, sp)["metrics"]
                print(f"{name:14s} {sp:10s} IC={m['ic_mean']:+.4f} t={m['ic_tstat_nw']:+.2f} grossSR={m['gross_sharpe']:+.2f} netSR={m['net_sharpe']:+.2f} turn={m['mean_daily_turnover']:.2f}")
    elif args.cmd == "check-openai":
        from .llm import OpenAILLM, load_env_file
        from .config import ROOT
        import os
        load_env_file(ROOT / ".env"); load_env_file(ROOT.parent / "alpha_lab" / ".env")
        if not os.environ.get("OPENAI_API_KEY"):
            raise SystemExit("OPENAI_API_KEY not found. Copy .env.example to .env and put the key there (never in chat).")
        from openai import OpenAI
        cl = OpenAI(); ids = sorted(m.id for m in cl.models.list().data)
        print("key ok; models containing gpt/o:", [i for i in ids if i.startswith(("gpt", "o1", "o3", "o4"))][:60])
        if args.schemas:
            from . import prompts as P
            llm = OpenAILLM(cfg)
            print("model:", llm.models["hypothesis"])
            print(json.dumps(llm.check_schemas({"thesis": P.THESIS_SCHEMA, "critic_thesis": P.CRITIC_THESIS_SCHEMA, "implement": P.IMPLEMENT_SCHEMA,
                                               "critic_results": P.CRITIC_RESULTS_SCHEMA, "single": P.SINGLE_SCHEMA}), indent=1))
    elif args.cmd == "fetch-ext":
        from . import extdata
        rep = extdata.fetch(cfg)
        bad = {k: v for grp in rep.values() for k, v in grp.items() if v != "ok"}
        out = extdata.build(cfg)
        print(f"ext series: {out.shape[1]} columns x {out.shape[0]} days; problems: {bad or 'none'}")
        print(out.loc["2013":"2021"].notna().mean().round(3).to_string())
    elif args.cmd == "fetch-pit":
        from . import data, pit
        if not cfg["scope"]["universe"].get("membership"):
            raise SystemExit("this protocol has no scope.universe.membership; use --config config/protocol_v05.yaml")
        rep = pit.download_missing(cfg, max_seconds=args.max_seconds, limit=args.limit)
        print(json.dumps({k: v for k, v in rep.items() if k != "unavailable"}, indent=2))
        if rep["status"] == "complete":
            data.build_panels(cfg)
            print("panels rebuilt with point-in-time membership")
            print(json.dumps(pit.coverage_report(cfg)["by_year"], indent=1)[:3000])
        else:
            print("PARTIAL: run the same command again to resume")
    elif args.cmd == "pit-report":
        from . import pit
        print(json.dumps(pit.coverage_report(cfg), indent=1))
    elif args.cmd == "quality":
        from . import data
        print(json.dumps(data.quality_report(cfg), indent=2))
    elif args.cmd == "critic-bench":
        from . import critic_bench
        from .llm import OpenAILLM
        out = critic_bench.run(cfg, OpenAILLM(cfg), args.prompt)
        for r in out["rows"]: print(f"{r['label']:8s} {r['verdict']:8s} {r['name']}")
        print(f"prompt {args.prompt}: sound approved {out['sound_approved']}/{out['n_sound']}, unsound rejected {out['unsound_rejected']}/{out['n_unsound']}, tokens {out['tokens']}")
    elif args.cmd == "compare":
        from . import compare
        print(compare.compare(args.run_ids))
    elif args.cmd == "review":
        from . import review
        q = review.queue(args.run_id); dec = review.decisions(args.run_id)
        print(f"{len(q)} candidate(s) awaiting human approval in {args.run_id}")
        for r in q:
            print(review.describe(r)); print(f"   decision so far: {dec.get(r['id'], {}).get('decision', '-')}\n")
    elif args.cmd == "approve":
        from . import review
        print(review.decide(args.run_id, args.cand, "reject" if args.reject else "approve", args.note))
    elif args.cmd == "validate":
        from . import review
        for cid, st in review.validate_approved(cfg, args.run_id): print(cid, "->", st)


if __name__ == "__main__":
    main()

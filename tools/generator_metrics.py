#!/usr/bin/env python3
"""Score the IDEA GENERATOR (not the alphas) from existing run folders. Standard library only. Free: no API, no data load.

  python tools/generator_metrics.py                      # all runs in ../runs, writes docs/GENERATOR_BASELINE.md + .json
  python tools/generator_metrics.py --runs ../runs --out docs/GENERATOR_AFTER_STAGE1.md

Why: with 8 ideas per run, alpha results are too noisy to judge a prompt change. These metrics measure what a change is MEANT to
improve: valid ideas, no repeats, diversity of mechanisms. Compare the same metrics before and after each change.
"""
import argparse, collections, json, math, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from alpha_lab.families import classify, label_of, FAMILIES, OTHER   # noqa: E402


def rj(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def kind_of(manifest, name):
    flags = (manifest or {}).get("flags") or {}
    if flags.get("placebo_permute_labels_seed") is not None:
        return "placebo"
    if flags.get("planted"):
        return "planted"
    if (manifest or {}).get("llm") == "mock":
        return "mock"
    return "ablation" if name.startswith("abl_") else "real"


def toks(name):
    stop = {"the", "of", "and", "a", "premium", "signal", "effect"}
    return {w for w in re.split(r"[^a-z0-9]+", (name or "").lower()) if w and w not in stop}


def jacc(a, b):
    return len(a & b) / len(a | b) if a and b else 0.0


def load_runs(runs_dir):
    out = []
    for name in sorted(os.listdir(runs_dir)):
        d = os.path.join(runs_dir, name)
        rec_dir = os.path.join(d, "records")
        if name.startswith((".", "_")) or not os.path.isdir(rec_dir):
            continue
        m = rj(os.path.join(d, "manifest.json")) or {}
        s = rj(os.path.join(d, "summary.json")) or {}
        recs = [rj(os.path.join(rec_dir, f)) for f in sorted(os.listdir(rec_dir)) if f.endswith(".json")]
        recs = [r for r in recs if isinstance(r, dict)]
        out.append({"id": name, "manifest": m, "summary": s, "records": recs, "kind": kind_of(m, name), "created": m.get("created_utc") or ""})
    out.sort(key=lambda r: (r["created"], r["id"]))
    return out


def has_dev(r):
    return bool((r.get("dev") or {}).get("metrics"))


def ic_key(r):
    v = ((r.get("dev") or {}).get("metrics") or {}).get("ic_mean")
    return None if v is None else round(v, 9)


def run_metrics(run, earlier):
    new = [r for r in run["records"] if not r.get("parent_id")]
    n = len(new)
    th = lambda r: r.get("thesis") or {}
    reviewed = [r for r in new if r.get("thesis_review")]
    approved = [r for r in reviewed if r["thesis_review"].get("verdict") != "reject"]
    past_thesis = [r for r in new if r.get("status") != "rejected_thesis"]
    reached = [r for r in new if has_dev(r)]
    dev_pass = [r for r in new if (r.get("gates_dev") or {}).get("passed")]
    fams = collections.Counter(classify(th(r).get("name"), th(r).get("known_effect"), th(r).get("thesis")) for r in new)
    top_share = (max(fams.values()) / n) if n else None
    within = 0
    seen = {}
    for r in new:
        k = ic_key(r)
        if k is not None:
            within += 1 if k in seen else 0
            seen[k] = 1
    rep = 0
    rep_items = []
    for r in new:
        a, k = toks(th(r).get("name")), ic_key(r)
        hit = None
        for e in earlier:
            if (k is not None and k == e["ic"]) or jacc(a, e["toks"]) >= 0.5:
                hit = e
                break
        if hit:
            rep += 1
            rep_items.append({"idea": th(r).get("name"), "id": r["id"], "like": "%s:%s %s" % (hit["run"], hit["id"], hit["name"])})
    tokens = (run["summary"].get("budget") or {}).get("tokens_total")
    m = {
        "run": run["id"], "kind": run["kind"], "n_new_ideas": n,
        "thesis_approval_rate": (len(approved) / len(reviewed)) if reviewed else None,
        "valid_code_rate": (len([r for r in past_thesis if has_dev(r)]) / len(past_thesis)) if past_thesis else None,
        "reached_backtest_rate": (len(reached) / n) if n else None,
        "dev_pass_rate": (len(dev_pass) / n) if n else None,
        "n_families": len(fams), "top_family_share": top_share, "families": dict(fams),
        "within_run_duplicates": within,
        "repeat_of_earlier_run": rep, "repeat_rate": (rep / n) if n else None, "repeat_items": rep_items,
        "novelty_reasks": sum(1 for r in new for x in (r.get("novelty_check") or []) if x.get("result") == "repeat"),
        "tokens": tokens, "tokens_per_idea": (tokens / n) if (tokens and n) else None,
    }
    added = [{"run": run["id"], "id": r["id"], "name": th(r).get("name"), "toks": toks(th(r).get("name")), "ic": ic_key(r)} for r in new]
    return m, added


def aggregate(rows):
    n = sum(r["n_new_ideas"] for r in rows)
    if not n:
        return {}
    fams = collections.Counter()
    for r in rows:
        fams.update(r["families"])
    w = lambda key: sum((r[key] or 0) * r["n_new_ideas"] for r in rows) / n
    return {"n_new_ideas": n, "reached_backtest_rate": w("reached_backtest_rate"), "dev_pass_rate": w("dev_pass_rate"),
            "repeat_rate": w("repeat_rate"), "n_families": len(fams), "top_family_share": max(fams.values()) / n, "families": dict(fams)}


def pct(x):
    return "–" if x is None else "%d%%" % round(x * 100)


def render(rows, agg, title):
    L = ["# %s" % title, "",
         "Scores the idea **generator** on existing runs. No API calls. Families use a coarse keyword taxonomy (`alpha_lab/families.py`), so read family counts as indicative.", "",
         "| Run | Kind | New ideas | Approved by thesis critic | Valid code (of those past thesis) | Reached backtest | Passed dev gates | Families (top share) | Repeats of earlier runs | Pre-check re-asks | Tokens / idea |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        L.append("| %s | %s | %d | %s | %s | %s | %s | %d (%s) | %d (%s) | %s | %s |" % (
            r["run"], r["kind"], r["n_new_ideas"], pct(r["thesis_approval_rate"]), pct(r["valid_code_rate"]), pct(r["reached_backtest_rate"]),
            pct(r["dev_pass_rate"]), r["n_families"], pct(r["top_family_share"]), r["repeat_of_earlier_run"], pct(r["repeat_rate"]), r.get("novelty_reasks") or "–",
            "{:,.0f}".format(r["tokens_per_idea"]) if r["tokens_per_idea"] else "–"))
    if agg:
        L += ["", "## Real-data runs combined (real + ablations, excluding null worlds)", "",
              "- New ideas: **%d**; reached the backtest: **%s**; passed dev gates: **%s**" % (agg["n_new_ideas"], pct(agg["reached_backtest_rate"]), pct(agg["dev_pass_rate"])),
              "- Repeats of an idea from an earlier run (similar name or identical dev IC): **%s**" % pct(agg["repeat_rate"]),
              "- Distinct mechanism families: **%d**; the biggest family holds **%s** of ideas" % (agg["n_families"], pct(agg["top_family_share"])), "",
              "| Family | Ideas |", "|---|---|"]
        for k, v in sorted(agg["families"].items(), key=lambda kv: -kv[1]):
            L.append("| %s | %d |" % (label_of(k), v))
    reps = [(r["run"], x) for r in rows for x in r["repeat_items"]]
    if reps:
        L += ["", "## Ideas that repeat an earlier run's idea", ""]
        for run, x in reps:
            L.append("- `%s` %s  ≈  %s" % (run, x["idea"], x["like"]))
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default=os.path.join(os.path.dirname(HERE), "runs"))
    ap.add_argument("--out", default=os.path.join(os.path.dirname(HERE), "docs", "GENERATOR_BASELINE.md"))
    ap.add_argument("--title", default="Idea-generator baseline (before any generator change)")
    a = ap.parse_args()
    runs = [r for r in load_runs(a.runs) if r["kind"] != "mock"]
    earlier, rows = [], []
    for run in runs:
        m, added = run_metrics(run, earlier if run["kind"] in ("real", "ablation") else [])
        rows.append(m)
        if run["kind"] in ("real", "ablation"):
            earlier += added
    agg = aggregate([r for r in rows if r["kind"] in ("real", "ablation")])
    md = render(rows, agg, a.title)
    with open(a.out, "w", encoding="utf-8") as fh:
        fh.write(md)
    with open(os.path.splitext(a.out)[0] + ".json", "w", encoding="utf-8") as fh:
        json.dump({"rows": rows, "aggregate": agg}, fh, indent=1)
    print(md)
    print("wrote", a.out)


if __name__ == "__main__":
    main()

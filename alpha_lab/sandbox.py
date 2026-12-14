from __future__ import annotations
import json, os, subprocess, sys, tempfile, uuid
from pathlib import Path
import pandas as pd

from .config import ROOT
from .vet import vet_code, VetResult


def run_candidate(cfg: dict, code: str, max_date: str, workdir: Path, tag: str, vet: bool = True,
                  cut_quantiles=(0.4, 0.6, 0.8)) -> tuple[dict, pd.DataFrame | None, VetResult | None]:
    """Vet -> subprocess execute -> causality replay. Returns (report, signal or None, vet_result)."""
    workdir.mkdir(parents=True, exist_ok=True)
    vr = None
    if vet:
        vr = vet_code(code, cfg["gates"]["dev"]["max_complexity_nodes"])
        if not vr.ok:
            return {"ok": False, "error_type": "ast_violation", "error": " ; ".join(vr.errors)}, None, vr
    nonce = uuid.uuid4().hex
    tmp = Path(tempfile.gettempdir()) / "alpha_lab_sandbox" / workdir.parent.name   # scratch lives OUTSIDE the project folder
    tmp.mkdir(parents=True, exist_ok=True)
    code_p = workdir.parent / "code" / f"{tag}.py"                                   # audit trail: every attempted code version kept
    code_p.parent.mkdir(parents=True, exist_ok=True)
    code_p.write_text(code)
    rep_p, out_p, job_p = tmp / f"{tag}.report.json", tmp / f"{tag}.signal.parquet", tmp / f"{tag}.job.json"
    json.dump({"config_path": cfg["_path"], "code_path": str(code_p), "out_path": str(out_p), "report_path": str(rep_p),
               "max_date": max_date, "timeout": cfg["budgets"]["sandbox_timeout_sec"],
               "cut_quantiles": list(cut_quantiles), "nonce": nonce}, open(job_p, "w"))
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": str(ROOT), "HOME": os.environ.get("HOME", ""),
           "OMP_NUM_THREADS": "2"}                       # NOTE: no API keys are forwarded to generated code
    try:
        proc = subprocess.run([sys.executable, "-m", "alpha_lab.sandbox_worker", str(job_p)], cwd=str(ROOT), env=env,
                              capture_output=True, text=True, timeout=cfg["budgets"]["sandbox_timeout_sec"] + 20)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error_type": "exec_error", "error": "timeout"}, None, vr
    rep = json.load(open(rep_p)) if rep_p.exists() else None
    if rep is None or rep.get("nonce") != nonce:
        return {"ok": False, "error_type": "exec_error",
                "error": f"worker crashed: {(proc.stderr or proc.stdout)[-600:]}"}, None, vr
    sig = pd.read_parquet(out_p) if rep.get("ok") and out_p.exists() else None
    for q in (rep_p, out_p, job_p):                  # scratch lives in the OS temp dir: clean it so long runs cannot fill the disk
        try:
            q.unlink()
        except OSError:
            pass
    return rep, sig, vr

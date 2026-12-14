#!/usr/bin/env bash
# Revision #26: run the SAME configuration N times and print the system scorecard.
# Usage (from the alpha_lab folder, venv active):
#   tools/run_replicates.sh NAME N <arguments for `python -m alpha_lab.cli`, WITHOUT --run-id>
# Example:
#   tools/run_replicates.sh pl_vol 3 --config config/protocol_v05.yaml run --llm openai --max-ideas 8 --paper-cards 6 --planted abnormal_volume --planted-strength 3
# Runs NAME_r1..NAME_rN one after another (logs in logs/). Set PARALLEL=1 to start them together, so that with --cross-memory
# no replicate sees another replicate's ideas (sequential replicates would). Planted / placebo runs never enter memory anyway.
set -euo pipefail
NAME="$1"; N="$2"; shift 2
cd "$(dirname "$0")/.."
mkdir -p logs
PY="${PYTHON:-python3}"
ids=()
for k in $(seq 1 "$N"); do
  id="${NAME}_r${k}"; ids+=("$id")
  if [ -d "runs/$id" ]; then echo "runs/$id exists: skipping (delete it or pick a new NAME)"; continue; fi
  echo ">>> $id  (log: logs/$id.log)"
  if [ "${PARALLEL:-0}" = "1" ]; then
    "$PY" -m alpha_lab.cli "$@" --run-id "$id" > "logs/$id.log" 2>&1 &
  else
    "$PY" -m alpha_lab.cli "$@" --run-id "$id" 2>&1 | tee "logs/$id.log"
  fi
done
wait
group="$NAME=$(IFS=,; echo "${ids[*]}")"
"$PY" -m alpha_lab.cli scorecard "$group" --out "logs/${NAME}_scorecard.md"

#!/bin/bash
# Double-click to start Alpha Lab. Close this window (or press Ctrl+C) to stop it.
cd "$(dirname "$0")"
PY=python3
[ -x "../.venv/bin/python" ] && PY="../.venv/bin/python"
"$PY" server.py

#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
if [[ "$(uname -s)" == "Linux" && "$(uname -m)" == "x86_64" ]]; then
  .venv/bin/python -m pip install torch==2.9.1+cpu torchvision==0.24.1+cpu --index-url https://download.pytorch.org/whl/cpu
fi
.venv/bin/python -m pip install -e '.[dev]'
echo 'Ready. Run ./run.sh and open http://127.0.0.1:8000'

#!/bin/bash
set -e
cd ~/diploma
python3 -m venv .venv
. .venv/bin/activate
pip install --upgrade pip wheel >/dev/null 2>&1
pip install -r infra/aws/requirements-node.txt
mkdir -p analysis/results/full_run_diploma
echo "BOOTSTRAP_DONE $(python --version)"

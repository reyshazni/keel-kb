#!/bin/sh
# Make the benchmark venv in bench/.work (gitignored). Needs uv: https://docs.astral.sh/uv/
set -e
cd "$(dirname "$0")/.."
[ -x bench/.work/venv/bin/python ] || uv venv -q --python 3.12 bench/.work/venv
uv pip install -q --python bench/.work/venv/bin/python -r bench/requirements.txt
echo "bench venv ok. Run: bench/.work/venv/bin/python -m bench.run"

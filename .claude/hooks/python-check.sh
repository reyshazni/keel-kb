#!/bin/sh
# After an agent edits a .py file, format it and send any ruff, mypy, or style failure back to the agent.
file=$(python3 -c 'import json, sys; print(json.load(sys.stdin).get("tool_input", {}).get("file_path", ""))')
case "$file" in *.py) ;; *) exit 0 ;; esac
cd "$(dirname "$0")/../.." || exit 0
if [ ! -x .venv/bin/ruff ] || [ ! -x .venv/bin/mypy ]; then
  echo "Python checks need dev tools. Run: bin/setup --dev" >&2
  exit 2
fi
.venv/bin/ruff format -q "$file"
.venv/bin/ruff check --fix -q "$file" >/dev/null 2>&1
out=$( { .venv/bin/ruff check -q "$file" && .venv/bin/mypy && .venv/bin/python3 -m unittest -q tests.test_style; } 2>&1 ) || {
  printf 'Fix these before you continue (pyproject.toml has the rules):\n%s\n' "$out" >&2
  exit 2
}

#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
py="${RTL_VENV:-$HOME/.venvs/eda-work}/bin/python"
if [[ ! -x "$py" ]]; then
  if python3 -c 'import langgraph, requests, dotenv' 2>/dev/null; then
    py=python3
  else
    echo 'Run bash setup.sh first.' >&2
    exit 1
  fi
fi
exec "$py" -m rtl_agent "$@"

#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
env_dir="${RTL_VENV:-$HOME/.venvs/eda-work}"
for tool in yosys yosys-abc iverilog vvp python3; do
  if ! command -v "$tool" >/dev/null; then
    echo "Missing $tool. On Ubuntu install yosys iverilog python3 python3-venv." >&2
    exit 1
  fi
done
if command -v uv >/dev/null; then
  if [[ ! -x "$env_dir/bin/python" ]]; then uv venv "$env_dir" --python python3; fi
  uv pip install --python "$env_dir/bin/python" -r requirements.txt
else
  if [[ ! -x "$env_dir/bin/python" ]]; then python3 -m venv "$env_dir"; fi
  "$env_dir/bin/python" -m pip install -r requirements.txt
fi
"$env_dir/bin/python" - <<'PY'
import hashlib
import os
from pathlib import Path
from dotenv import dotenv_values
import requests
custom = os.getenv("LIB_FILE") or dotenv_values(".env").get("LIB_FILE")
lib = Path(custom or "tech/NangateOpenCellLibrary_typical.lib")
if custom:
    if not lib.is_file():
        raise SystemExit("Configured LIB_FILE does not exist")
else:
    if lib.is_file():
        data = lib.read_bytes()
    else:
        url = ("https://raw.githubusercontent.com/The-OpenROAD-Project/"
               "OpenROAD-flow-scripts/master/flow/platforms/nangate45/lib/" + lib.name)
        r = requests.get(url, timeout=60)
        r.raise_for_status()
        data = r.content
    if hashlib.sha256(data).hexdigest() != "8d540a4d4cf6d09d27c87ad067857a9c0c2eeb023ab7a56e058cd3113db4e9b1":
        raise SystemExit("Unexpected Nangate45 digest. Inspect the library or configure LIB_FILE.")
    if not lib.is_file():
        lib.parent.mkdir(exist_ok=True)
        lib.write_bytes(data)
from rtl_agent.graph import build_graph
print("Ready. Run: bash run_demo.sh --all --jobs 4")
PY

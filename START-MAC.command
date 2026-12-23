#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if command -v brew >/dev/null && brew --prefix rustup >/dev/null 2>&1; then
 export PATH="$(brew --prefix rustup)/bin:$PATH"
fi
export PATH="$HOME/.cargo/bin:$PATH"
cargo --version
if command -v python3.14 >/dev/null; then PYTHON=python3.14; else PYTHON=python3; fi
"$PYTHON" -c 'import sys; assert sys.version_info >= (3,11), "Python 3.11+ required"'
"$PYTHON" -m venv .venv
source .venv/bin/activate
python3 -m pip install -r engine/requirements.txt
npm ci
npm run tauri dev

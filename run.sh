#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi
if ! .venv/bin/python -c 'import fastapi, uvicorn, multipart, pypdf, sklearn, fastembed, socksio' >/dev/null 2>&1; then
  .venv/bin/python -m pip install -r requirements-semantic.txt
fi
export PF_RETRIEVAL="${PF_RETRIEVAL:-semantic}"
exec .venv/bin/python -m uvicorn backend.app:create_app --factory --host 127.0.0.1 --port 8000

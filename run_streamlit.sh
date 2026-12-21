#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
# Prefer the project's existing extraction environment when launched from Finder.
runtime=python3
if [[ -z "${VIRTUAL_ENV:-}" && -x ../.vcc_runtime_pdf/bin/python ]]; then
  runtime=../.vcc_runtime_pdf/bin/python
fi
exec "$runtime" -m streamlit run streamlit_app.py --server.port 8507 "$@"

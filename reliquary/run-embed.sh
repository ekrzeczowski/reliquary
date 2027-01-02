#!/usr/bin/env bash
# Example launcher for running the embedder from a checkout.
# Set PYTHON if you need a specific interpreter (e.g. one that has qdrant-client).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec "${PYTHON:-python3}" "$HERE/reliquary/embed.py" "$@"

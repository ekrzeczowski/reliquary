#!/bin/bash
# mirror the gateway's own resolution: tools python + install-env overlay (has qdrant_client etc.)
PY=$(ls -t /home/eric/.hermes/tools/python-*/bin/python3 2>/dev/null | head -1)
SP=$(ls -td /home/eric/.hermes/installs/*/environments/*/venv/lib/python*/site-packages 2>/dev/null | xargs -I{} sh -c 'test -d "{}/qdrant_client" && echo {}' 2>/dev/null | head -1)
export PYTHONPATH="${SP:+$SP}"
exec "${PY:-/usr/bin/python3}" /home/eric/.hermes/scripts/vault-embed.py

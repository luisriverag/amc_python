#!/bin/bash
# Keep the regular web-only startup when no network MCP key is configured.
set -eu
if [ "${1:-}" = --health ]; then
    exec python - "${2:-/api/v1/catalog}" <<'PYTHON'
import os
import sys
from http.client import HTTPConnection

def check(port, path, status):
    connection = HTTPConnection("127.0.0.1", port, timeout=3)
    connection.request("GET", path)
    result = connection.getresponse()
    connection.close()
    if result.status != status:
        sys.exit(f"Unexpected status on {path}: {result.status}")

check(int(os.environ["AMC_PORT"]), sys.argv[1], 200)
if os.environ.get("AMC_MCP_KEY"):
    check(6911, "/mcp", 401)
PYTHON
fi
if [ "$#" = 0 ]; then
    set -- "$AMC_CATALOG" --host "$AMC_HOST" --port "$AMC_PORT"
fi
if [[ "$AMC_PORT" =~ ^0*6911$ ]]; then
    echo 'AMC_PORT must differ from the internal MCP port 6911. Use AMC_PUBLISHED_PORT to remap the web port.' >&2
    exit 1
fi
if [ -z "${AMC_MCP_KEY:-}" ]; then
    exec python -m amc.web "$@"
fi

# Neither service should remain available if the other fails.
python -m amc.mcp_server "$AMC_CATALOG" --network &
mcp=$!
unset AMC_MCP_KEY
python -m amc.web "$@" &
web=$!
stop() {
    kill "$web" "$mcp" 2>/dev/null || true
    wait || true
}
trap 'exit 0' TERM INT
trap stop EXIT
wait -n "$web" "$mcp"
exit 1

#!/usr/bin/env bash
# Start the private editor from a working copy in data/, leaving the original alone.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ $# != 2 || $2 == */* || ! $2 =~ \.(amc|json)$ ]]; then
    echo "Usage: bash tools/lan-editor.sh SERVER_LAN_IP catalog.amc" >&2
    exit 1
fi
python3 - "$1" <<'PY'
from ipaddress import IPv4Address, IPv4Network
import sys
address = IPv4Address(sys.argv[1])
if not any(address in IPv4Network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
    sys.exit("Use the Docker host's private IPv4 address.")
PY
export AMC_LAN_IP="$1" AMC_CATALOG="/data/$2" AMC_DATA_DIR="$PWD/data"
mkdir -p data/Scripts
if [[ ! -e data/$2 ]]; then
    [[ -s $2 ]] || { echo "Missing catalog: $2" >&2; exit 1; }
    cp -n -- "$2" "data/$2"
fi
[[ -s data/$2 ]] || { echo "Empty catalog: data/$2" >&2; exit 1; }
export AMC_UID="$(stat -c %u "data/$2")" AMC_GID="$(stat -c %g "data/$2")"
if [[ $AMC_UID == 0 ]]; then
    echo "Use a catalog owned by your non-root account in data/." >&2
    exit 1
fi
echo "Working copy: $AMC_DATA_DIR/$2"
echo "Use only on a trusted LAN. HTTP sends passwords and catalog data unencrypted."
if [[ -z ${AMC_WEB_EDITOR_SECRET:-} ]]; then
    read -rs -p "Choose an editor password: " AMC_WEB_EDITOR_SECRET
    echo
fi
export AMC_WEB_EDITOR_SECRET
docker compose -f compose.editor.yaml up -d --build --wait
docker compose -f compose.editor.yaml ps

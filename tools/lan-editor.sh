#!/usr/bin/env bash
# Start the private editor from a working copy in data/, leaving the original alone.
set -euo pipefail
caller=$PWD
cd "$(dirname "$0")/.."
if [[ $# != 2 || ! ${2,,} =~ \.(amc|json)$ ]]; then
    echo "Usage: bash tools/lan-editor.sh SERVER_LAN_IP /path/to/catalog.amc" >&2
    exit 1
fi
python3 - "$1" <<'PY'
from ipaddress import IPv4Address, IPv4Network
import sys
address = IPv4Address(sys.argv[1])
if not any(address in IPv4Network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
    sys.exit("Use the Docker host's private IPv4 address.")
PY
source_path=$2
case "$source_path" in
    /*) ;;
    */*) source_path="$caller/$source_path" ;;
esac
name=${source_path##*/}
working="data/$name"
export AMC_LAN_IP="$1" AMC_CATALOG="/data/$name" AMC_DATA_DIR="$PWD/data"
mkdir -p data/Scripts
if [[ ! -e $working ]]; then
    [[ -f $source_path && -s $source_path ]] || { echo "Missing or empty catalog: $source_path" >&2; exit 1; }
    cp -n -- "$source_path" "$working"
elif [[ $source_path == */* && ! $source_path -ef $working ]]; then
    echo "Reusing $working. The external catalog will not overwrite local edits."
fi
[[ -f $working && -s $working && ! -L $working ]] || { echo "Invalid working copy: $working" >&2; exit 1; }
export AMC_UID="$(stat -c %u "$working")" AMC_GID="$(stat -c %g "$working")"
if [[ $AMC_UID == 0 ]]; then
    echo "Use a catalog owned by your non-root account in data/." >&2
    exit 1
fi
echo "Working copy: $AMC_DATA_DIR/$name"
echo "Use only on a trusted LAN. HTTP sends passwords and catalog data unencrypted."
if [[ -z ${AMC_WEB_EDITOR_SECRET:-} ]]; then
    read -rs -p "Choose an editor password: " AMC_WEB_EDITOR_SECRET
    echo
fi
export AMC_WEB_EDITOR_SECRET
docker compose -f compose.editor.yaml up -d --build --wait
docker compose -f compose.editor.yaml ps

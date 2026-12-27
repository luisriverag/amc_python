#!/usr/bin/env bash
# Start the private editor from a working copy unless explicitly editing in place.
set -euo pipefail
caller=$PWD
cd "$(dirname "$0")/.."
in_place=false
configure=false
if [[ ${1:-} == --configure ]]; then
    configure=true
    in_place=true
    shift
elif [[ ${1:-} == --in-place ]]; then
    in_place=true
    shift
fi
if [[ $# != 2 || ! ${2,,} =~ \.(amc|json)$ ]]; then
    echo "Usage: bash tools/lan-editor.sh [--in-place|--configure] SERVER_LAN_IP /path/to/catalog.amc" >&2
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
export AMC_LAN_IP="$1" AMC_CATALOG="/data/$name"
if [[ $in_place == true ]]; then
    [[ $source_path == */* ]] || source_path="$caller/$source_path"
    [[ -f $source_path && -s $source_path && ! -L $source_path ]] || {
        echo "Expected a nonempty regular catalog, not a symlink: $source_path" >&2
        exit 1
    }
    AMC_DATA_DIR=$(realpath -e -- "${source_path%/*}/")
    if [[ $AMC_DATA_DIR == / || $AMC_DATA_DIR == "${HOME:-}" ]]; then
        echo "Choose a dedicated catalog folder, not the filesystem root or your home folder." >&2
        exit 1
    fi
    working="$AMC_DATA_DIR/$name"
    if [[ ! $working -ef $source_path || ! -O $working || ! -r $working || ! -w $working ]]; then
        echo "Run as the catalog owner with read and write access: $working" >&2
        exit 1
    fi
    if [[ ! -r $AMC_DATA_DIR || ! -w $AMC_DATA_DIR || ! -x $AMC_DATA_DIR ]]; then
        echo "The editor needs read, write and search access to the folder: $AMC_DATA_DIR" >&2
        exit 1
    fi
    echo "Editing the original: $working"
    echo "The entire folder will be writable in the container: $AMC_DATA_DIR"
else
    AMC_DATA_DIR="$PWD/data"
    working="data/$name"
    mkdir -p data/Scripts
    if [[ ! -e $working ]]; then
        [[ -f $source_path && -s $source_path ]] || { echo "Missing or empty catalog: $source_path" >&2; exit 1; }
        cp -n -- "$source_path" "$working"
    elif [[ $source_path == */* && ! $source_path -ef $working ]]; then
        echo "Reusing $working. The external catalog will not overwrite local edits."
    fi
    [[ -f $working && -s $working && ! -L $working ]] || { echo "Invalid working copy: $working" >&2; exit 1; }
    echo "Working copy: $AMC_DATA_DIR/$name"
fi
AMC_UID=$(stat -c %u "$working")
AMC_GID=$(stat -c %g "$working")
export AMC_DATA_DIR AMC_UID AMC_GID
if [[ $AMC_UID == 0 ]]; then
    echo "Use a catalog owned by your non-root account." >&2
    exit 1
fi
echo "Use only on a trusted LAN. HTTP sends passwords and catalog data unencrypted."
save_secret=false
if [[ $configure == true || -z ${AMC_WEB_EDITOR_SECRET:-} ]]; then
    # Ask Compose to parse .env without any password override from the shell.
    if [[ $configure == true ]]; then
        AMC_WEB_EDITOR_SECRET=check docker compose -f compose.editor.yaml config --quiet
    fi
    if env -u AMC_WEB_EDITOR_SECRET docker compose -f compose.editor.yaml config --quiet >/dev/null 2>&1; then
        unset AMC_WEB_EDITOR_SECRET
    else
        if [[ -z ${AMC_WEB_EDITOR_SECRET:-} ]]; then
            IFS= read -rs -p "Choose an editor password: " AMC_WEB_EDITOR_SECRET
            echo
            [[ -n $AMC_WEB_EDITOR_SECRET ]] || { echo "Password required." >&2; exit 1; }
            export AMC_WEB_EDITOR_SECRET
        fi
        save_secret=true
    fi
fi
if [[ $configure == true ]]; then
    python3 - "$save_secret" <<'PY'
import json
import os
from pathlib import Path
import re
import sys
import tempfile

path = Path(".env")
if path.is_symlink():
    sys.exit("Refusing to replace a symlinked .env.")
original = path.read_text() if path.exists() else ""
settings = {"COMPOSE_FILE": "compose.editor.yaml"}
for key in ("AMC_DATA_DIR", "AMC_CATALOG", "AMC_LAN_IP", "AMC_UID", "AMC_GID"):
    settings[key] = os.environ[key]
if sys.argv[1] == "true":
    settings["AMC_WEB_EDITOR_SECRET"] = os.environ["AMC_WEB_EDITOR_SECRET"]
lines = []
for line in original.splitlines():
    match = re.match(r"^\s*(?:export\s+)?(\w+)\s*=", line)
    if not match or match[1] not in settings:
        lines.append(line)
for key, value in settings.items():
    lines.append(key + "=" + json.dumps(value.replace("$", "$$"), ensure_ascii=False))
with tempfile.NamedTemporaryFile(mode="w", dir=".", delete=False) as out:
    out.write("\n".join(lines) + "\n")
os.replace(out.name, path)
PY
    echo "Saved private editor settings in $PWD/.env. Start with docker compose up."
    exit 0
fi
docker compose -f compose.editor.yaml up -d --build --wait
docker compose -f compose.editor.yaml ps

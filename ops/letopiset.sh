#!/usr/bin/env bash
# Only open this checkout. The shared CLI also has installation commands.
set -euo pipefail
unset CDPATH
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

usage() {
    echo "Usage: npm run docs -- [--port N] [--print-config]" >&2
    exit 2
}

options=()
while (( $# )); do
    case "$1" in
        --port)
            [[ ${2-} =~ ^[0-9]+$ ]] || usage
            options+=("$1" "$2")
            shift 2 ;;
        --print-config)
            options+=("$1")
            shift ;;
        *) usage ;;
    esac
done

reader=${LETOPISET_BIN:-letopiset}
if ! command -v -- "$reader" >/dev/null; then
    echo "Install the shared Letopiseț CLI on PATH or set LETOPISET_BIN to its executable." >&2
    exit 0
fi
exec -- "$reader" open . "${options[@]}"

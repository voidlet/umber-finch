#!/usr/bin/env bash
# Run only the WASM unpack export; no network or native host bridge.
set -euo pipefail
if [[ $# != 3 ]]; then
  echo "Usage: bash tools/unpack.sh <program.wasm> <descriptor.json> <output.bin>" >&2
  exit 2
fi
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WASM="$(realpath "$1")"
DESC="$(realpath "$2")"
OUT="$3"
mkdir -p "$(dirname "$OUT")"
# A bounded, read-only process in an isolated network namespace. Fail closed
# if Linux namespaces or the Node permission model are unavailable.
unshare -Urn timeout 60 node --permission \
  --allow-fs-read="$ROOT/tools/clean_unpack.mjs" \
  --allow-fs-read="$WASM" --allow-fs-read="$DESC" \
  "$ROOT/tools/clean_unpack.mjs" "$WASM" --descriptor "$DESC" \
  > "$OUT" 2> "$OUT.log"

#!/usr/bin/env bash
# End-to-end demo: serve interfaces-mini, probe it, tear down.
#
# Usage:
#   cd core && bash examples/demo.sh

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODULE="$HERE/interfaces-mini.yang"
PORT=8300

echo "==> starting yangsim-core serving $MODULE on :$PORT"
yangsim-core serve --module "$MODULE" --port "$PORT" --seed 42 &
SERVER_PID=$!
trap 'kill $SERVER_PID 2>/dev/null || true' EXIT

sleep 1

echo "==> get all"
yangsim-core probe --port "$PORT"

echo
echo "==> get-config only"
yangsim-core probe --port "$PORT" --config-only

echo
echo "==> filter on /interfaces"
yangsim-core probe --port "$PORT" --xpath "/interfaces"

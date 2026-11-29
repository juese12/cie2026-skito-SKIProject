#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 2 ]]; then
  echo 'Usage: bash replay.sh FIXTURE_DIRECTORY DOT_VARIANT' >&2
  exit 2
fi
source_dir=$(cd "$(dirname "$0")" && pwd)
fixtures=$(realpath "$1")
case "$2" in
  dot_i[01]_h[01]) ;;
  *) exit 2 ;;
esac

cd "$fixtures/$2"
verilator --cc --exe --build -j 2 -O0 -CFLAGS '-O0' --trace-saif --trace-underscore \
  --timescale-override 1ps/1ps --top-module VDot8 -Wno-fatal \
  --Mdir obj -o dot-replay mapped.v "$fixtures/cells.v" \
  "$source_dir/dot-replay.cpp" > replay-build.log 2>&1
for workload in continuous mixed idle; do
  obj/dot-replay "$fixtures/$workload.txt" "$workload.saif" "$workload.csv" > "$workload.replay.log"
done

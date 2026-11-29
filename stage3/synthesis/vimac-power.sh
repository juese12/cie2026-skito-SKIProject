#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 4 ]]; then
  echo 'Usage: bash vimac-power.sh MAPPED_VERILOG CELL_MODELS LIBERTY OUTPUT_DIRECTORY' >&2
  exit 2
fi
script_dir=$(cd "$(dirname "$0")" && pwd)
mapped=$(realpath "$1")
models=$(realpath "$2")
export PPA_LIBERTY=$(realpath "$3")
export PPA_MAPPED="$mapped"
mkdir "$4"
cd "$4"
verilator --cc --exe --build -j 2 -O0 -CFLAGS '-O0' \
  --trace-saif --trace-underscore --trace-depth 1 --timescale-override 1ps/1ps \
  --top-module VimacMeasured -Wno-fatal --Mdir obj -o vimac-replay \
  "$mapped" "$models" "$script_dir/vimac-replay.cpp" > replay-build.log 2>&1

for workload in stream burst idle; do
  export PPA_SAIF="$workload.saif"
  obj/vimac-replay "$workload" "$PPA_SAIF" "$workload.csv" > "$workload.replay.log"
  sta -no_init -no_splash -exit "$script_dir/vimac-power.tcl" > "$workload.power.log" 2>&1
  if rg -n '^(Error:|Error |Warning:)' "$workload.power.log"; then exit 1; fi
done

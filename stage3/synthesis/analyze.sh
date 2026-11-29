#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 3 ]]; then
  echo 'Usage: bash analyze.sh FIXTURE_DIRECTORY LIBERTY_LIBRARY VARIANT' >&2
  exit 2
fi
source_dir=$(cd "$(dirname "$0")" && pwd)
fixtures=$(realpath "$1")
export PPA_LIBERTY=$(realpath "$2")
export PPA_VARIANT=$3
case "$PPA_VARIANT" in
  vimac_baseline|vimac_current) export PPA_TOP=VimacMeasured ;;
  dot_i[01]_h[01]) export PPA_TOP=VDot8 ;;
  *) exit 2 ;;
esac
cd "$fixtures/$PPA_VARIANT"
sta -no_init -no_splash -exit "$source_dir/timing.tcl" > timing.log 2>&1
if [[ "$PPA_TOP" == VDot8 ]]; then
  for workload in continuous mixed idle; do
    export PPA_SAIF="$workload.saif"
    sta -no_init -no_splash -exit "$source_dir/power.tcl" > "$workload.power.log" 2>&1
  done
fi
if rg -n '^(Error:|Error )' timing.log ./*.power.log 2>/dev/null; then exit 1; fi

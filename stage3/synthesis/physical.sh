#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 3 ]]; then
  echo 'Usage: bash physical.sh MAPPED_VERILOG NANGATE45_PLATFORM OUTPUT_DIRECTORY' >&2
  exit 2
fi
script_dir=$(cd "$(dirname "$0")" && pwd)
mapped=$(realpath "$1")
export PPA_PLATFORM=$(realpath "$2")
export PPA_THREADS=${PPA_THREADS:-6}
export PPA_START=floorplan
mkdir "$3"
cd "$3"

library="$PPA_PLATFORM/lib/NangateOpenCellLibrary_typical.lib"
yosys -Q -T -p "read_liberty -lib \"$library\"; read_verilog \"$mapped\"; hierarchy -check -top VimacMeasured; hilomap -hicell LOGIC1_X1 Z -locell LOGIC0_X1 Z -singleton; check -mapped -assert; write_verilog -noattr -noexpr -simple-lhs input.v" > netlist.log 2>&1
openroad -no_init -no_splash -exit "$script_dir/physical.tcl" > physical.log 2>&1
rg -q '^PPA_PHASE complete$' physical.log

#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 3 ]]; then
  echo 'Usage: bash map.sh FIXTURE_DIRECTORY LIBERTY_LIBRARY VARIANT' >&2
  exit 2
fi
fixtures=$(realpath "$1")
library=$(realpath "$2")
variant=$3
case "$variant" in
  vimac_baseline|vimac_current) top=VimacMeasured; dependencies="\"$fixtures/vimac_deps.sv\"" ;;
  dot_i[01]_h[01]) top=VDot8; dependencies= ;;
  *) echo "Unknown PPA variant: $variant" >&2; exit 2 ;;
esac

mkdir "$fixtures/$variant"
cd "$fixtures/$variant"
abc_options=
if [[ "$top" == VimacMeasured ]]; then
  printf 'set_driving_cell BUF_X4\nset_load 5.0\n' > abc.constr
  abc_options='-constr abc.constr -D 10000'
fi
cat > map.ys <<SCRIPT
read_liberty -lib "$library"
read_verilog -sv -D SYNTHESIS "$fixtures/$variant.sv" $dependencies
hierarchy -check -top $top
synth -top $top -flatten -noabc
# Strip hierarchy metadata emitted by Yosys before checking physical cells.
delete t:\$scopeinfo
check -assert
dffunmap
dfflibmap -liberty "$library"
abc -liberty "$library" $abc_options
clean
check -mapped -assert
stat -liberty "$library"
write_verilog -noattr -noexpr -simple-lhs mapped.v
SCRIPT
yosys -Q -T -l synthesis.log -s map.ys > synthesis.stdout 2>&1

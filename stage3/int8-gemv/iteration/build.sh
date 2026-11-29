#!/usr/bin/env bash
set -euo pipefail
source_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
project_dir=$(cd "$source_dir/../../.." && pwd)
source "$project_dir/../env.sh"
make -C "$source_dir/.." -f iteration/Makefile ARCH=riscv64-xs "$@"

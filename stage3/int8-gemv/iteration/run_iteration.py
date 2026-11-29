#!/usr/bin/env python3
"""Run the optimized GEMV image against the existing core and reference."""

import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import run as gemv

SEEDS = ((101, 0x56444f54), (202, 1), (303, 0x9e3779b9), (404, 0xdeadbeef))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--suite', choices=('smoke', 'full'), required=True)
    parser.add_argument('--index', type=int, choices=range(4), default=0)
    args = parser.parse_args()
    gemv.IMAGE = HERE / 'build/cie2026-int8-gemv-iteration-riscv64-xs.bin'
    gemv.ELF = gemv.IMAGE.with_suffix('.elf')
    for p in (gemv.IMAGE, gemv.ELF, gemv.REF, gemv.CORE):
        if not p.is_file():
            parser.error(f'missing prerequisite: {p}')
    seed, data = SEEDS[args.index]
    out = args.out.resolve()
    out.mkdir(parents=True)
    smoke = args.suite == 'smoke'
    gemv.execute(out, f'{args.suite}-{seed}', 1 if smoke else 2, args.index, data, seed, events=smoke)


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Find the physical registers that drive the named vdot stage nets."""

import argparse
import json
import re
from pathlib import Path


def register_groups(netlist):
    groups = {'product': {}, 'sum': {}, 'mode': {}}
    source = Path(netlist).read_text()
    pattern = re.compile(
        r'^ +DFF_X1 (\w+) \(\n'
        r'(?:(?!^ +\);)[\s\S])*?'
        r'^ +\.Q\(\\dut\.vdot\.(products_[0-7]|sum|sew16S2)(?: \[(\d+)\]| )\),?$',
        re.M,
    )
    for instance, signal, bit in pattern.findall(source):
        kind = 'product' if signal.startswith('products_') else 'sum' if signal == 'sum' else 'mode'
        name = f'{signal}[{bit}]' if bit else signal
        if name in groups[kind]:
            raise ValueError(f'Multiple drives for {name}')
        groups[kind][name] = instance
    if {k: len(v) for k, v in groups.items()} != {'product': 256, 'sum': 35, 'mode': 1}:
        raise ValueError('Unexpected mapped vdot register groups')
    return groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('netlist', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    groups = register_groups(args.netlist)
    values = []
    for name, group in groups.items():
        values.append(f'set {name}_cells {{{" ".join(group.values())}}}')
    with args.output.open('x') as stream:
        stream.write('\n'.join(values) + '\n')
    args.output.with_suffix('.json').write_text(json.dumps(groups, indent=2) + '\n')


if __name__ == '__main__':
    main()

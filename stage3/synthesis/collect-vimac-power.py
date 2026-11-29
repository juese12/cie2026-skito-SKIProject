#!/usr/bin/env python3
"""Check the paired gate replays and archive their activity-based power reports."""

import argparse
import csv
from decimal import Decimal
import gzip
import io
import json
import re
import shutil
from pathlib import Path


WORKLOADS = {'stream': 256, 'burst': 128, 'idle': 0}
VARIANTS = ('vimac_baseline', 'vimac_current')
CYCLES = 257
PS_PER_CYCLE = 10000


def input_activity(path):
    """Read the per-port activity tuples from the first (top-level) SAIF NET block."""
    inputs = re.compile(r'^   \(((?:clock|reset|io_in_valid|io_out_ready|io_vxrm\S*|io_in_bits_\S*)) (\(T0 .*)$', re.M)
    top = path.read_text().split('  (INSTANCE VimacMeasured', 1)[0]
    values = dict(inputs.findall(top))
    if len(values) != 736 or 'clock' not in values:
        raise ValueError(f'SAIF top-level input activity is incomplete: {path}')
    return values


def read_power(folder, workload):
    prefix = folder / workload
    result = prefix.with_suffix('.replay.log').read_text().strip()
    if result != f'PASS cycles={CYCLES} exact_128bit_outputs={WORKLOADS[workload]}':
        raise ValueError(f'Gate output validation failed: {prefix}')

    activity = prefix.with_suffix('.saif').read_text()
    if '(TIMESCALE 1ps)' not in activity or f'(DURATION {CYCLES * PS_PER_CYCLE})' not in activity:
        raise ValueError(f'Unexpected activity timescale or length: {prefix}')
    if '(DATE ' in activity:
        raise ValueError(f'Unexpected activity date field: {prefix}')
    clock = re.search(r'\(clock \(T0 (\d+)\) \(T1 (\d+)\).*?\(TC (\d+)\)', activity)
    if clock is None or tuple(map(int, clock.groups())) != (CYCLES * 5000, CYCLES * 5000, 2 * CYCLES):
        raise ValueError(f'Activity does not match the 10 ns clock: {prefix}')

    report = prefix.with_suffix('.power.log').read_text()
    if re.search(r'^(?:Error|Warning)', report, re.M):
        raise ValueError(f'OpenSTA emitted a warning or error: {prefix}')
    annotated = int(re.search(r'Annotated (\d+) pin activities', report)[1])
    rest = int(re.search(r'^unannotated\s+(\d+)', report, re.M)[1])
    if annotated < 100000 or rest != 0:
        raise ValueError(f'Incomplete activity annotation: {prefix} ({annotated}, {rest})')
    internal, switching, leakage, total = map(Decimal, re.search(
        r'^Total\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)', report, re.M).groups())
    if not total > 0 or abs(internal + switching + leakage - total) > total * Decimal('0.0000001'):
        raise ValueError(f'Inconsistent power components: {prefix}')
    return dict(annotation_pins=annotated, unannotated_pins=rest, internal_mw=float(internal * 1000),
                switching_mw=float(switching * 1000), dynamic_mw=float((internal + switching) * 1000),
                leakage_mw=float(leakage * 1000), total_mw=float(total * 1000))


def review(root):
    comparison = {}
    for workload, valid_count in WORKLOADS.items():
        source_activity = [input_activity(root / variant / f'{workload}.saif') for variant in VARIANTS]
        if source_activity[0] != source_activity[1]:
            raise ValueError(f'Paired input activity differs: {workload}')
        samples = [(root / variant / f'{workload}.csv').read_text() for variant in VARIANTS]
        if samples[0] != samples[1]:
            raise ValueError(f'Paired gate outputs differ: {workload}')
        rows = list(csv.DictReader(io.StringIO(samples[0])))
        if len(rows) != CYCLES or sum(row['out_valid'] == '1' for row in rows) != valid_count:
            raise ValueError(f'Unexpected replay coverage: {workload}')
        valid_widths = {int(row['in_sew']) for row in rows if row['in_valid'] == '1'}
        if valid_widths != ({8, 16, 32, 64} if valid_count else set()):
            raise ValueError(f'Unexpected SEW coverage: {workload}')
        metrics = {variant: read_power(root / variant, workload) for variant in VARIANTS}
        ref, test = (metrics[variant] for variant in VARIANTS)
        delta = {key: test[key] - ref[key] for key in ('dynamic_mw', 'leakage_mw', 'total_mw')}
        relative = {key.removesuffix('_mw') + '_percent': delta[key] / ref[key] * 100 for key in delta}
        comparison[workload] = dict(cycles=CYCLES, valid_outputs=valid_count, identical_gate_outputs=True,
                                    matching_primary_input_activity_bits=len(source_activity[0]),
                                    **metrics, delta_mw=delta, relative_change=relative)
    return dict(status='PASS', clock_ns=10, stimulus_seed=2026, scope='VimacMeasured full mapped interface',
                matching_ordinary_workloads=comparison)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workdir', type=Path)
    parser.add_argument('archive', type=Path)
    args = parser.parse_args()
    result = review(args.workdir)
    args.archive.mkdir()
    for variant in VARIANTS:
        src = args.workdir / variant
        dst = args.archive / variant
        dst.mkdir()
        for workload in WORKLOADS:
            for suffix in ('csv', 'replay.log', 'power.log'):
                name = f'{workload}.{suffix}'
                shutil.copyfile(src / name, dst / name)
            name = f'{workload}.saif'
            (dst / f'{name}.gz').write_bytes(gzip.compress((src / name).read_bytes(), mtime=0))
    (args.archive / 'summary.json').write_text(json.dumps(result, indent=2) + '\n')
    print('PASS three paired VimacMeasured workloads with SAIF power and exact gate output comparison')


if __name__ == '__main__':
    main()

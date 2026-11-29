#!/usr/bin/env python3
"""Reconstruct the rows and check every GEMV iteration timing group."""

import argparse
import csv
import json
from pathlib import Path
import re
import statistics

from run_iteration import SEEDS, gemv

SHAPES = ((16, 64), (17, 65))
METHODS = ('rvv', 'legacy', 'direct', 'packed')
MODES = dict(pack=1, x=1, compute=1, single=1, n2=2, n4=4, n8=8)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def groups(k, smoke):
    for metric in MODES:
        if smoke and metric in ('n4', 'n8'):
            break
        for name in METHODS:
            if metric == 'pack' and name not in ('legacy', 'packed'):
                continue
            if metric == 'x' and (name != 'packed' or k % 8 == 0):
                continue
            if metric.startswith('n') and name == 'legacy':
                continue
            yield metric, name


def inputs(seed, m, k, n):
    def sample():
        nonlocal seed
        seed = (seed ^ (seed << 13)) & 0xffffffff
        seed ^= seed >> 17
        seed = (seed ^ (seed << 5)) & 0xffffffff
        value = seed & 255
        return value - 256 if value >= 128 else value

    w = [[sample() for _ in range(k)] for _ in range(m)]
    vectors = [[sample() for _ in range(k)] for _ in range(n)]
    return [[sum(a*b for a, b in zip(row, x)) for row in w] for x in vectors]


def read_sample_run(directory, index, smoke):
    seed, data = SEEDS[index]
    prefix = directory / f'{"smoke" if smoke else "full"}-{seed}'
    record = json.loads(prefix.with_suffix('.result.json').read_text())
    text = gemv.clean(prefix.with_suffix('.full.log'))
    require(record['status'] == 'PASS' and record['returncode'] == 0, f'failed process {seed}')
    require(text.count('HIT GOOD TRAP') == 1 and 'Difftest enabled' in text and '[process exit] 0' in text,
            f'missing successful diff/trap/exit {seed}')
    profile, warm, reps, directed, shots = (1, 0, 1, 12, 2) if smoke else (2, 1, 3, 17, 8)
    expected_meta = f'iter meta profile={profile} first={index} seed={data:08x} warm={warm} reps={reps} directed={directed}'
    require(text.splitlines().count(expected_meta) == 1, f'meta mismatch {seed}')
    require(text.count(f'gemv PASS profile={profile} iteration=1 outputs_and_guards=1') == 1,
            f'guest evidence {seed}')
    cases = re.findall(r'^iter case=(\d+) m=(\d+) k=(\d+) data=([0-9a-f]+) y0=([\d,-]+) ylast=([\d,-]+)$',
                       text, re.M)
    require(len(cases) == len(SHAPES), f'incomplete cases {seed}')
    for case, (m, k) in enumerate(SHAPES):
        row_id, h, w, input_seed, y0, ylast = cases[case]
        derived = (data ^ (0x13579bdf * (case+1))) & 0xffffffff or 1
        require((int(row_id), int(h), int(w), int(input_seed, 16)) == (case, m, k, derived),
                f'wrong case metadata {seed}/{case}')
        expected = inputs(derived, m, k, shots)
        require(list(map(int, y0.split(','))) == expected[0] and
                list(map(int, ylast.split(','))) == expected[-1], f'independent oracle differs {seed}/{case}')
    samples = {}
    for case, metric, name, raw in re.findall(
            r'^iter seq case=(\d+) metric=(\w+) method=(\w+) cycles=([\d,]+)$', text, re.M):
        key = int(case), metric, name
        values = list(map(int, raw.split(',')))
        require(key not in samples and len(values) == warm+reps and min(values) > 0, f'bad samples {seed}/{key}')
        samples[key] = values
    expected_groups = {(c, metric, method) for c, (_, k) in enumerate(SHAPES)
                       for metric, method in groups(k, smoke)}
    require(samples.keys() == expected_groups, f'timing groups differ {seed}')
    evidence = [line for line in text.splitlines()
                if line.startswith(('iter ', 'gemv PASS', 'Core 0: HIT GOOD TRAP', '[process exit]'))
                or 'Difftest enabled' in line]
    return dict(seed=seed, data=data, directed=directed, warm=warm, reps=reps, samples=samples, evidence=evidence)


def summarize(runs):
    medians = [
        {key: statistics.median(seq[r['warm']:]) for key, seq in r['samples'].items()}
        for r in runs
    ]
    summaries, warnings = [], []
    for case, metric, name in sorted(medians[0]):
        key = case, metric, name
        values = [m[key] for m in medians]
        group = dict(case=case, metric=metric, method=name, calls=MODES[metric],
                     cycles=statistics.median(values), per_seed_cycles=values)
        baseline = case, metric, 'rvv'
        if baseline in medians[0]:
            ratios = [m[baseline]/m[key] for m in medians]
            group.update(rvv_over_method=statistics.median(ratios), ratio_range=[min(ratios),max(ratios)])
        for run, median in zip(runs, values):
            series = run['samples'][key][run['warm']:]
            spread = (max(series)-min(series))/median
            if spread > .10:
                warnings.append(dict(seed=run['seed'], case=case, metric=metric, method=name, spread=spread))
        summaries.append(group)
    return dict(status='PASS', shapes=SHAPES, directed_per_process=runs[0]['directed'],
                process_seeds=[r['seed'] for r in runs], groups=summaries, warnings=warnings,
                warmups=sum(len(r['samples'])*r['warm'] for r in runs),
                formal_samples=sum(len(r['samples'])*r['reps'] for r in runs))


def archive(out, runs, timing_audit=None):
    data = summarize(runs)
    out.mkdir(parents=True)
    for run in runs:
        (out / f'seed-{run["seed"]}.log').write_text('\n'.join(line.rstrip() for line in run['evidence'])+'\n')
    with (out / 'samples.csv').open('x', newline='') as target:
        csv_writer = csv.writer(target)
        csv_writer.writerow(('seed','case','metric','method','phase','repetition','cycles'))
        for run in runs:
            for (case, metric, method), seq in sorted(run['samples'].items()):
                for rep, value in enumerate(seq):
                    csv_writer.writerow((run['seed'],case,metric,method,
                                         'warmup' if rep < run['warm'] else 'sample',rep,value))
    (out / 'summary.json').write_text(json.dumps(data, indent=2)+'\n')
    if timing_audit is not None:
        (out / 'timer-audit.json').write_text(json.dumps(timing_audit, indent=2)+'\n')
    print(f'PASS processes={len(runs)} formal_samples={data["formal_samples"]} warnings={len(data["warnings"])}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs', type=Path, nargs='+')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--smoke', action='store_true')
    parser.add_argument('--timer-audit', type=Path)
    args = parser.parse_args()
    require(len(args.runs) == (1 if args.smoke else 4), 'provide one smoke directory or four full seed directories in order')
    runs = [read_sample_run(path, i, args.smoke) for i, path in enumerate(args.runs)]
    timer = json.loads(args.timer_audit.read_text()) if args.timer_audit else None
    archive(args.out, runs, timer)


if __name__ == '__main__':
    main()

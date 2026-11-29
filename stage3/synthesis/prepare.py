#!/usr/bin/env python3
"""Prepare the PPA fixtures from the generated RTL and retained GEMV inputs."""

import argparse
import json
import random
import re
from pathlib import Path


def replace_once(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f'Expected one occurrence of {before!r}')
    return source.replace(before, after, 1)


def dependencies(rtl, top):
    files = {path.stem: path for path in rtl.glob('*.sv')}
    found = {}

    def visit(name):
        if name in found:
            return
        source = files[name].read_text()
        found[name] = source
        for child in re.findall(r'^  (\w+)\s+\w+\s*\(', source, re.M):
            if child in files and child != name:
                visit(child)

    visit(top)
    return found


def vimac_variants(rtl, out):
    sources = dependencies(rtl, 'VIMacU')
    original = sources.pop('VIMacU')
    baseline = original
    for name in ('inIsVdot', 'outIsVdot'):
        baseline, count = re.subn(rf'(\bwire\s+{name}\s*=)[^;]+;', r"\1 1'b0;", baseline)
        if count != 1:
            raise ValueError(f'Unable to disable {name}')
    baseline, count = re.subn(r'(?ms)^  VDot8 vdot \(.*?^  \);', "  assign _vdot_io_result = 128'h0;", baseline)
    if count != 1:
        raise ValueError('Expected one VDot8 instance')

    # Measure the execution unit with the same debug sideband tied off on both sides.
    header = re.search(r'(?ms)^module VIMacU\(\n(.*?)^\);', original)[1]
    ports, bindings = [], []
    for row in header.splitlines():
        direction, name = row.split()[0], row.split()[-1].rstrip(',')
        if 'perfDebugInfo' in name:
            bindings.append(f'.{name}({"0" if direction == "input" else ""})')
        else:
            ports.append(row.rstrip(','))
            bindings.append(f'.{name}({name})')
    wrapper = 'module VimacMeasured(\n' + ',\n'.join(ports) + '\n);\n'
    wrapper += '  VIMacU dut (\n    ' + ',\n    '.join(bindings) + '\n  );\nendmodule\n'
    (out / 'vimac_deps.sv').write_text('\n'.join(sources.values()))
    (out / 'vimac_current.sv').write_text(original + wrapper)
    (out / 'vimac_baseline.sv').write_text(baseline + wrapper)
    return list(sources)


def dot_variants(rtl, out):
    original = (rtl / 'VDot8.sv').read_text()
    for isolate, hold in ((False, False), (True, False), (False, True), (True, True)):
        source = original
        if not isolate:
            for side in (1, 2):
                source = replace_once(source, f"io_enable_0 ? io_vs{side} : 128'h0", f'io_vs{side}')
            source = replace_once(source, 'io_enable_0 & io_sew16', 'io_sew16')
        if not hold:
            for stage in (0, 1):
                source = replace_once(source, f'if (io_enable_{stage}) begin', 'begin')
        (out / f'dot_i{int(isolate)}_h{int(hold)}.sv').write_text(source)


def pack(elements, width):
    return sum((value & ((1 << width) - 1)) << (index * width)
               for index, value in enumerate(elements))


def stimuli(evidence, out):
    checked = json.loads(evidence.read_text())['checked']
    saved = [(row['a'], row['b']) for row in checked]
    if len(saved) != 12:
        raise ValueError('Expected twelve checked GEMV dots')
    sizes = {}
    for name in ('continuous', 'mixed', 'idle'):
        rng = random.Random(2026)
        rows = []
        for index in range(192):
            valid = name == 'continuous' or (name == 'mixed' and index % 4 in (0, 2))
            # The mixed invalid slots represent inputs carrying ordinary multiplication data.
            # Idle keeps the input bus stable. Enable1 models an unstalled next stage.
            sew16 = bool(index % 4 in (1, 2)) if name != 'idle' else False
            width = 16 if sew16 else 8
            if name == 'idle':
                left = right = [0] * 8
            elif valid and not sew16:
                left, right = saved[(index // 2) % len(saved)]
            else:
                left = [rng.randrange(-(1 << (width - 1)), 1 << (width - 1)) for _ in range(8)]
                right = [rng.randrange(-(1 << (width - 1)), 1 << (width - 1)) for _ in range(8)]
            a = pack(left, width)
            b = pack(right, width)
            if not sew16 and name != 'idle':
                a |= rng.getrandbits(64) << 64
                b |= rng.getrandbits(64) << 64
            result = sum(x * y for x, y in zip(left, right)) & ((1 << (64 if sew16 else 32)) - 1)
            rows.append((int(valid), int(sew16), a, b, result))
        # Drain the last result while retaining the final bus value.
        _, mode, a, b, _ = rows[-1]
        rows.append((0, mode, a, b, 0))
        (out / f'{name}.txt').write_text(''.join(
            f'{valid} {mode} {a:032x} {b:032x} {result:032x}\n'
            for valid, mode, a, b, result in rows))
        sizes[name] = dict(cycles=len(rows), valid_dots=sum(row[0] for row in rows))
    return sizes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rtl', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir()
    evidence = Path(__file__).resolve().parents[1] / 'reports/figures/int8-gemv/signal-evidence.json'
    modules = vimac_variants(args.rtl, args.out)
    dot_variants(args.rtl, args.out)
    (args.out / 'inputs.json').write_text(json.dumps({
        'vimac_dependencies': modules, 'stimuli': stimuli(evidence, args.out),
    }, indent=2) + '\n')


if __name__ == '__main__':
    main()

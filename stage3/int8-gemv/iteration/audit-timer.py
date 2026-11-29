#!/usr/bin/env python3
"""Audit the smoke image's timing boundaries and committed vector configurations."""

import argparse
import json
from pathlib import Path

from analyze import MODES, SHAPES, groups, read_sample_run, require
from run_iteration import HERE, gemv

MARKERS = ('pre_guard','start_read','start_guard','end_guard','end_read')


def signed_bytes(raw):
    packed = int(raw, 16)
    lanes = [(packed >> (8*i)) & 255 for i in range(8)]
    return [v-256 if v >= 128 else v for v in lanes]


def committed_events(path):
    records, live = [], {}
    last, event_count, footer = -1, 0, None
    with path.open() as stream:
        header = json.loads(next(stream))
        require(header.get('phase') == 'settled_low' and header.get('allocation_gate') == 'firstUop',
                'wrong observer schema')
        for line in stream:
            frame = json.loads(line)
            if frame.get('type') == 'footer':
                footer = frame
                require(not stream.read().strip(), 'events after footer')
                break
            cycle = frame['c']
            require(cycle > last, 'unordered events')
            last, event_count = cycle, event_count+1
            for tag, pc, instr, _ in frame.get('d', []):
                old = live.get(tag, {})
                require(not old or 'commit' in old or 'cancel' in old, f'live tag reuse {tag}/{cycle}')
                record = dict(seq=len(records), pc=pc, instr=instr, dispatch=cycle)
                live[tag] = record
                records.append(record)
            if 'i' in frame:
                entry = frame['i']
                rec = live[entry['tag']]
                require(rec['instr'] & 0xfc00707f == 0x200b and 'input' not in rec, 'unmatched dot input')
                require([entry[k] for k in ('sew','vl','lmul','vm','start','vill')] == [0,8,0,1,0,0],
                        'dot input configuration')
                rec['input'] = cycle
                rec['result'] = sum(a*b for a,b in zip(signed_bytes(entry['a']),signed_bytes(entry['b']))) & 0xffffffff
            if 'o' in frame:
                entry = frame['o']
                rec = live[entry['tag']]
                require(cycle-rec['input'] == 2 and 'output' not in rec, 'dot output misaligned')
                require([entry[k] for k in ('sew','vl','lmul','vm','start','vill','illegal')] == [0,8,0,1,0,0,0],
                        'dot output configuration')
                require(int(entry['result'],16) == rec['result'], 'wrong exact dot')
                rec['output'] = cycle
            for tag in frame.get('k', []):
                rec = live[tag]
                require('commit' not in rec and 'cancel' not in rec, 'unexpected commit')
                rec['commit'] = cycle
            for key in ('f','r'):
                if key in frame:
                    origin, level = frame[key]
                    for tag, rec in live.items():
                        distance = (tag-origin)%512
                        if 'commit' not in rec and (0 < distance < 256 or (level and distance == 0)):
                            rec['cancel'] = cycle
    require(footer and footer['rows'] == event_count and footer['last_cycle'] >= last, 'incomplete trace')
    return [rec for rec in records if 'commit' in rec]


def expected_dot_counts(case, metric, method):
    m,k = SHAPES[case]
    if metric in ('pack','x') or method == 'rvv':
        return 0, None
    blocks = k//8 if method == 'direct' else (k+7)//8
    rows = m//4+m%4
    configurations = rows*(1+2*(blocks if method == 'legacy' else (blocks+1)//2))+1
    return MODES[metric]*m*blocks, MODES[metric]*configurations


def audit(directory):
    smoke = read_sample_run(directory, 0, True)
    prefix = directory / 'smoke-101'
    gemv.ELF = HERE / 'build/cie2026-int8-gemv-iteration-riscv64-xs.elf'
    syms = gemv.symbols()
    PCs = {syms['gemv_iter_'+name]: name for name in MARKERS}
    expected_instructions = dict(pre_guard=0x00805073, start_read=0xb0002473,
                                 start_guard=0x00805073, end_guard=0x00805073, end_read=0xb00022f3)
    calls = [(case,metric,name) for case, (_,k) in enumerate(SHAPES) for metric,name in groups(k, True)]
    require(set(calls) == smoke['samples'].keys(), 'smoke timer sample groups differ')
    records = committed_events(prefix.with_suffix('.events.jsonl'))
    marker_pos = [(index, PCs[r['pc']]) for index,r in enumerate(records) if r['pc'] in PCs]
    require([name for _,name in marker_pos] == list(MARKERS)*len(calls),
            'missing or unordered timer markers')
    audited = []
    for i,(case,metric,method) in enumerate(calls):
        positions = marker_pos[5*i:5*(i+1)]
        require(all(records[pos]['instr'] == expected_instructions[name] for pos,name in positions),
                'wrong timer instruction')
        pre,start,guard,end,read = (records[pos] for pos,_ in positions)
        body = records[positions[2][0]+1:positions[3][0]]
        require(body and pre['commit'] <= start['dispatch'] and start['commit'] <= guard['dispatch'],
                'incorrect start marker')
        require(guard['commit'] <= min(r['dispatch'] for r in body), 'body dispatched before opening guard')
        require(max(r['commit'] for r in body) <= end['dispatch'] and end['commit'] <= read['dispatch'],
                'closing guard did not follow the body')
        dots = [r for r in body if r['instr'] & 0xfc00707f == 0x200b]
        count_vset = sum(r['instr'] & 0x707f == 0x7057 for r in body)
        expected_dots, expected_vset = expected_dot_counts(case, metric, method)
        require(len(dots) == expected_dots and all('output' in r and r['output'] <= r['commit'] for r in dots),
                f'wrong committed dot count {case}/{metric}/{method}')
        require(expected_vset is None or count_vset == expected_vset,
                f'wrong configuration count {case}/{metric}/{method}: {count_vset}')
        audited.append(dict(case=case, metric=metric, method=method, vset=count_vset, vdot=len(dots),
                            body_instructions=len(body), measured_cycles=smoke['samples'][case,metric,method][0],
                            start_read_commit=start['commit'], start_guard_commit=guard['commit'],
                            first_body_dispatch=min(r['dispatch'] for r in body),
                            last_body_commit=max(r['commit'] for r in body),
                            end_guard_dispatch=end['dispatch'], end_read_commit=read['commit']))
    return dict(status='PASS', checked_windows=len(audited), windows=audited)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('smoke', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.smoke)
    gemv.write(args.out, result)
    print(f'PASS timer boundaries and vdot/vset counts for {result["checked_windows"]} windows')

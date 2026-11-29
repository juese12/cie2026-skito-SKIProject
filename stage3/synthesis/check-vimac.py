#!/usr/bin/env python3
"""Compare the current and no-vdot RTL on the same ordinary multiply traffic."""

import argparse
import re
import subprocess
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fixtures', type=Path)
    folder = parser.parse_args().fixtures.resolve()
    current = (folder / 'vimac_current.sv').read_text()
    baseline = (folder / 'vimac_baseline.sv').read_text()
    baseline = baseline.replace('VIMacU(', 'VIMacUBaseline(').replace('VIMacU dut (', 'VIMacUBaseline dut (')
    baseline = baseline.replace('VimacMeasured(', 'VimacMeasuredBaseline(')
    header = re.search(r'(?ms)^module VimacMeasured\(\n(.*?)^\);', current)[1]
    declarations, a, b, randomize, outputs = [], [], [], [], []
    for line in header.splitlines():
        direction, packed, name = re.fullmatch(r'\s*(input|output)\s+(\[\d+:0\])?\s*(\w+),?', line).groups()
        span = (packed + ' ') if packed else ''
        if direction == 'input':
            declarations.append(f'logic {span}{name} = 0;')
            a.append(f'.{name}({name})')
            b.append(f'.{name}({name})')
            if name not in {'clock', 'reset', 'io_in_valid', 'io_out_ready'} and not name.endswith('fuOpType'):
                width = int(packed.split(':')[0][1:]) + 1 if packed else 1
                randomize.append(f'{name} = {width}\'({{$urandom, $urandom, $urandom, $urandom}});')
        else:
            declarations.extend((f'wire {span}a_{name};', f'wire {span}b_{name};'))
            a.append(f'.{name}(a_{name})')
            b.append(f'.{name}(b_{name})')
            outputs.append(f'if (a_{name} !== b_{name}) $fatal(1, "Mismatch {name} at cycle %0d", step);')

    rtl = 'module OrdinaryCheck;\n' + '\n'.join(declarations) + '\n'
    rtl += 'VimacMeasured current (' + ',\n'.join(a) + ');\n'
    rtl += 'VimacMeasuredBaseline baseline (' + ',\n'.join(b) + ');\n'
    rtl += '''
logic [8:0] ops [0:6] = '{9'h60, 9'h61, 9'h62, 9'h64, 9'h65, 9'h66, 9'h68};
logic [8:0] op1 = 9'h60, op2 = 9'h60;
int valid_outputs = 0;
initial begin
    reset = 1;
    #5; clock = 1;
    #5; clock = 0; reset = 0;
    for (int step = 0; step < 512; step++) begin
'''
    rtl += '\n'.join(randomize) + '\n'
    rtl += '''
        io_in_bits_ctrl_fuOpType = ops[step % 7];
        io_in_bits_ctrlPipe_1_fuOpType = op1;
        io_in_bits_ctrlPipe_2_fuOpType = op2;
        op2 = op1;
        op1 = io_in_bits_ctrl_fuOpType;
        io_in_valid = step % 5 != 3;
        io_out_ready = step % 11 != 7;
        #5; clock = 1;
        #5;
        if (step > 3) begin
'''
    rtl += '\n'.join(outputs) + '\n'
    rtl += '''
            if (a_io_out_valid) valid_outputs++;
        end
        clock = 0;
    end
    if (valid_outputs < 100) $fatal(1, "Insufficient ordinary output activity");
    $display("PASS cycles=512 compared_ports valid_outputs=%0d", valid_outputs);
    $finish;
end
endmodule
'''
    (folder / 'ordinary-check.sv').write_text(baseline + rtl)
    with (folder / 'ordinary-build.log').open('w') as log:
        subprocess.run(['verilator', '--binary', '-j', '3', '-O0', '--timing', '-DSYNTHESIS',
                        '-Wno-fatal', '--top-module', 'OrdinaryCheck', '--Mdir', 'ordinary-obj',
                        'ordinary-check.sv', 'vimac_current.sv', 'vimac_deps.sv'],
                       cwd=folder, stdout=log, stderr=subprocess.STDOUT, check=True)
    result = subprocess.run(['ordinary-obj/VOrdinaryCheck', '+verilator+seed+101'], cwd=folder,
                            text=True, capture_output=True, check=True)
    match = re.search(r'^PASS .*$', result.stdout, re.M)
    if not match:
        raise ValueError('Missing ordinary-path PASS record')
    record = match[0] + '\n'
    (folder / 'ordinary-check.log').write_text(record)
    print(record, end='')


if __name__ == '__main__':
    main()

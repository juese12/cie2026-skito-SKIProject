#!/usr/bin/env python3
"""Draw the final placed cell coordinates from two routed DEF files."""

import argparse
import importlib.util
import json
import os
import re
import tempfile
from pathlib import Path


GRID = 50
PLACEMENT = re.compile(r'\+ (?:PLACED|FIXED) \(\s*(-?\d+)\s+(-?\d+)\s*\)')


def read_placement(path):
    units = None
    area = None
    counts = [[0] * GRID for _ in range(GRID)]
    states = {}
    component_count = None
    sections = {'pins': {}, 'components': 0}
    section = None
    statement = ''
    with path.open() as source:
        for raw in source:
            line = raw.strip()
            if line.startswith('UNITS DISTANCE MICRONS '):
                units = int(line.split()[3])
            elif line.startswith('DIEAREA '):
                coords = [int(x) for x in re.findall(r'-?\d+', line)]
                if list(coords[:2]) != [0, 0] or coords[2] != coords[3]:
                    raise ValueError('Expected a square die from zero')
                area = coords[2]
            elif line.startswith('COMPONENTS '):
                section = 'components'
                component_count = int(line.split()[1])
            elif line.startswith('PINS '):
                section = 'pins'
            elif line.startswith('END ') and line[4:].lower() == section:
                section = None
            elif section and (line.startswith('- ') or statement):
                statement += ' ' + line
                if not line.endswith(';'):
                    continue
                name = statement.split()[1]
                loc = PLACEMENT.search(statement)
                if section == 'components':
                    if not loc or area is None:
                        raise ValueError(f'Component is not placed: {name}')
                    x, y = map(int, loc.groups())
                    if not (0 <= x < area and 0 <= y < area):
                        raise ValueError(f'Out-of-die coordinate: {name}')
                    counts[y * GRID // area][x * GRID // area] += 1
                    sections['components'] += 1
                    kind = statement.split()[2]
                    states[kind] = states.get(kind, 0) + 1
                elif not re.search(r'\+ USE (?:POWER|GROUND)\b', statement):
                    layers = re.findall(r'\+ LAYER (\w+)', statement)
                    if not loc or len(layers) != 1:
                        raise ValueError(f'Missing fixed signal pin location: {name}')
                    sections['pins'][name] = [*map(int, loc.groups()), layers[0]]
                statement = ''
    if not units or not area or not component_count or sections['components'] != component_count:
        raise ValueError(f'Invalid DEF component census: {path}')
    return dict(die_um=area / units, dbu_per_um=units, components=component_count,
                signal_pins=sections['pins'], library_cell_counts=states, bins=counts)


def draw_layout(data, path):
    project = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location('drawing', project / 'stage2/tests/render-vdot-design-diagrams.py')
    drawing = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(drawing)
    d = drawing.Drawing('两版 VIMacU 的布线后单元分布', '相同外框和信号引脚 · 读取最终 DEF 中的实际单元坐标', 870)
    peak = max(max(max(row) for row in version['bins']) for version in data.values())
    tile = data['baseline']['die_um'] / GRID

    def color(value):
        f = value / peak
        low, high = (246, 249, 252), (29, 79, 135)
        return '#' + ''.join(f'{round(a + (b - a) * f):02x}' for a, b in zip(low, high))

    for name, label, x in [('baseline', '无 vdot', 211), ('current', '接入 vdot', 917)]:
        version = data[name]
        d.text(x + 275, 161, label, 25, weight='700', anchor='middle')
        cell = 11
        for row, values in enumerate(version['bins']):
            for col, value in enumerate(values):
                px, py = x + col * cell, 183 + (GRID - 1 - row) * cell
                d.parts.append(f'<rect x="{px}" y="{py}" width="{cell}" height="{cell}" fill="{color(value)}"/>')
        for (pin_x, pin_y, _) in version['signal_pins'].values():
            scale = 550 / (version['die_um'] * version['dbu_per_um'])
            px, py = x + pin_x * scale, 733 - pin_y * scale
            d.parts.append(f'<circle cx="{px:.2f}" cy="{py:.2f}" r="1.1" fill="#c17d2c"/>')
        d.parts.append(f'<rect x="{x}" y="183" width="550" height="550" fill="none" stroke="#7b8a99"/>')
        d.text(x + 275, 774, f"外框 {version['die_um']:g} × {version['die_um']:g} µm · {version['components']:,} 个放置实例",
               19, anchor='middle')

    for value in range(6):
        d.parts.append(f'<rect x="{570 + value * 55}" y="805" width="55" height="18" fill="{color(peak * value / 5)}"/>')
    d.text(539, 821, '0', 17)
    d.text(911, 821, f'{peak} 实例 / {tile:g} × {tile:g} µm 网格', 17)
    d.text(48, 852, '橙点为信号引脚。网格按单元放置坐标计数。', 18, drawing.GRAY)
    svg = path.with_suffix('.svg')
    svg.write_text(d.finish())
    if path == svg:
        return
    with tempfile.TemporaryDirectory(prefix='skito-pnr-fonts-') as folder:
        config = Path(folder) / 'fonts.conf'
        config.write_text(f'<fontconfig><dir>/usr/share/fonts</dir><dir>/mnt/c/Windows/Fonts</dir><cachedir>{folder}</cachedir></fontconfig>')
        os.environ.setdefault('FONTCONFIG_FILE', str(config))
        drawing.rasterize(svg, path, 2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('current', type=Path)
    parser.add_argument('figure', type=Path, help='output .svg or .png file')
    parser.add_argument('data', type=Path)
    args = parser.parse_args()
    if args.figure.suffix not in {'.svg', '.png'}:
        parser.error('figure must use the .svg or .png extension')
    result = {'baseline': read_placement(args.baseline), 'current': read_placement(args.current)}
    if result['baseline']['signal_pins'] != result['current']['signal_pins']:
        raise ValueError('Physical signal pin layouts differ')
    for key in ('die_um', 'dbu_per_um'):
        if result['baseline'][key] != result['current'][key]:
            raise ValueError(f'Inconsistent DEF geometry: {key}')
    draw_layout(result, args.figure)
    with args.data.open('x') as f:
        json.dump(result, f, indent=2)
        f.write('\n')
    print(f"PASS matched {len(result['baseline']['signal_pins'])} pin locations and layers")


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Check that a folder of stroke icons is one family: one canvas, one stroke, one set of angles, radii and cut-outs.

  icon_check.py icons/ [--canvas 24] [--stroke 2] [--angles 0 45 90] [--radii 2 3] [--cuts 1.9]
                       [--allow-fill] [--allow-curves] [--md check/icons.md]

An icon set reads as a family when every icon is drawn by the same few numbers. This script reads
those numbers out of the SVG files and compares them, so the book can state them as rules and a new
icon can be tested before it joins the set. It never edits a file.

Read from every .svg in the folder (official icon files are checked as delivered, never redrawn):
  canvas   the viewBox; one value for the set (and --canvas, if given)
  stroke   stroke-width on every stroked shape, inherited from its groups; one value for the set
           (and --stroke); line caps and joins: one value each
  angles   every straight segment of a path, line, polyline or polygon lies on one of --angles
           (degrees, also mirrored: 45 allows 135), within half a degree
  radii    the radius of every arc; with --radii, every radius is on the list
  curves   Bezier curves have no radius to state: they fail unless --allow-curves
  cuts     shapes drawn in black inside a <mask> (a joint or gap cut out of the stroke): the radius of
           every circle; with --cuts, every radius is on the list
  fill     a stroke icon has no filled shape outside a mask, unless --allow-fill
Without --radii or --cuts the values found are listed, so they can be decided and written into the book.
What it cannot see: whether two parts that almost meet leave a hairline between them. Look at each
icon at its smallest stated size for that.
Exit 1 when any check fails.
"""
import argparse, glob, math, os, re, sys
from html.parser import HTMLParser

SKIP = {'defs', 'mask', 'clippath', 'metadata', 'symbol', 'pattern'}
VOID = set()


def fnum(v, d=None):
    try:
        return float(re.match(r'-?[\d.]+(?:e-?\d+)?', str(v).strip()).group(0))
    except Exception:
        return d


def segments(d):
    """Yield ('L', x0, y0, x1, y1), ('A', r) and ('C',) from a path's d."""
    tok = re.findall(r'[MmLlHhVvAaCcSsQqTtZz]|-?(?:\d+\.?\d*|\.\d+)(?:[eE]-?\d+)?', d or '')
    i, x, y, sx, sy, cmd = 0, 0.0, 0.0, 0.0, 0.0, None
    need = {'M': 2, 'L': 2, 'H': 1, 'V': 1, 'A': 7, 'C': 6, 'S': 4, 'Q': 4, 'T': 2, 'Z': 0}
    while i < len(tok):
        if re.fullmatch(r'[A-Za-z]', tok[i]):
            cmd = tok[i]
            i += 1
            if cmd in 'Zz':
                if (x, y) != (sx, sy):
                    yield ('L', x, y, sx, sy)
                x, y = sx, sy
                continue
        if cmd is None:
            return
        n = need[cmd.upper()]
        if i + n > len(tok):
            return
        v = [float(t) for t in tok[i:i + n]]
        i += n
        rel = cmd.islower()
        c = cmd.upper()
        if c == 'M':
            x, y = (x + v[0], y + v[1]) if rel else (v[0], v[1])
            sx, sy = x, y
            cmd = 'l' if rel else 'L'
        elif c == 'L':
            nx, ny = (x + v[0], y + v[1]) if rel else (v[0], v[1])
            yield ('L', x, y, nx, ny)
            x, y = nx, ny
        elif c == 'H':
            nx = x + v[0] if rel else v[0]
            yield ('L', x, y, nx, y)
            x = nx
        elif c == 'V':
            ny = y + v[0] if rel else v[0]
            yield ('L', x, y, x, ny)
            y = ny
        elif c == 'A':
            yield ('A', v[0]) if abs(v[0] - v[1]) < 1e-6 else ('C',)
            x, y = (x + v[5], y + v[6]) if rel else (v[5], v[6])
        else:
            yield ('C',)
            x, y = (x + v[-2], y + v[-1]) if rel else (v[-2], v[-1])


class Icon(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.viewbox, self.strokes, self.caps, self.joins = [], None, set(), set(), set()
        self.lines, self.radii, self.curves, self.cuts, self.fills = [], set(), 0, set(), 0

    def inherited(self, key, a):
        if a.get(key) is not None:
            return a[key]
        for f in reversed(self.stack):
            if f['a'].get(key) is not None:
                return f['a'][key]
        return None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'svg' and self.viewbox is None:
            self.viewbox = ' '.join((a.get('viewbox') or '').split())
        in_mask = any(f['tag'] == 'mask' for f in self.stack)
        skipped = any(f['tag'] in SKIP for f in self.stack)
        if in_mask and tag == 'circle' and (a.get('fill') or '').lower() in ('#000', '#000000', 'black'):
            self.cuts.add(round(fnum(a.get('r'), 0), 3))
        if not skipped and tag in ('path', 'line', 'polyline', 'polygon', 'rect', 'circle', 'ellipse'):
            stroke = self.inherited('stroke', a)
            if stroke and stroke != 'none':
                self.strokes.add(fnum(self.inherited('stroke-width', a), 1.0))
                self.caps.add(self.inherited('stroke-linecap', a) or 'butt')
                self.joins.add(self.inherited('stroke-linejoin', a) or 'miter')
            fill = self.inherited('fill', a)
            if fill is None or fill.lower() != 'none':
                self.fills += 1
            if tag == 'path':
                for s in segments(a.get('d')):
                    if s[0] == 'L':
                        self.lines.append(s[1:])
                    elif s[0] == 'A':
                        self.radii.add(round(s[1], 3))
                    else:
                        self.curves += 1
            elif tag == 'line':
                self.lines.append((fnum(a.get('x1'), 0), fnum(a.get('y1'), 0), fnum(a.get('x2'), 0), fnum(a.get('y2'), 0)))
            elif tag in ('polyline', 'polygon'):
                pts = [float(t) for t in re.findall(r'-?[\d.]+', a.get('points') or '')]
                pts = list(zip(pts[0::2], pts[1::2]))
                if tag == 'polygon' and pts:
                    pts.append(pts[0])
                self.lines += [p + q for p, q in zip(pts, pts[1:])]
            elif tag == 'circle':
                self.radii.add(round(fnum(a.get('r'), 0), 3))
            elif tag == 'rect' and fnum(a.get('rx'), 0):
                self.radii.add(round(fnum(a.get('rx'), 0), 3))
        self.stack.append({'tag': tag, 'a': a})

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i]['tag'] == tag:
                del self.stack[i:]
                break


def off_angle(seg, allowed):
    x0, y0, x1, y1 = seg
    if math.hypot(x1 - x0, y1 - y0) < 0.05:
        return None
    ang = math.degrees(math.atan2(y1 - y0, x1 - x0)) % 180
    ok = set()
    for a in allowed:
        ok |= {a % 180, (180 - a) % 180}
    best = min(min(abs(ang - a), 180 - abs(ang - a)) for a in ok)
    return None if best <= 0.5 else round(ang, 1)


def fmt(vals):
    return ', '.join(f'{v:g}' for v in sorted(vals)) or 'none'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('folder')
    ap.add_argument('--canvas', type=float)
    ap.add_argument('--stroke', type=float)
    ap.add_argument('--angles', type=float, nargs='+', default=[0, 45, 90])
    ap.add_argument('--radii', type=float, nargs='+')
    ap.add_argument('--cuts', type=float, nargs='+')
    ap.add_argument('--allow-fill', action='store_true')
    ap.add_argument('--allow-curves', action='store_true')
    ap.add_argument('--md')
    a = ap.parse_args()
    files = sorted(glob.glob(os.path.join(a.folder, '*.svg')))
    if not files:
        sys.exit('no .svg files in ' + a.folder)
    icons, fails = {}, []
    for f in files:
        ic = Icon()
        ic.feed(open(f, encoding='utf-8', errors='replace').read())
        icons[os.path.basename(f)] = ic
    def one(label, values, want=None):
        allv = set().union(*values.values())
        if len(allv) > 1:
            by = {}
            for n, v in values.items():
                by.setdefault(fmt(v) if not all(isinstance(x, str) for x in v) else ', '.join(sorted(v)), []).append(n)
            fails.append(f'{label}: the set uses more than one value: ' + '; '.join(f'{k} ({", ".join(v)})' for k, v in sorted(by.items())))
        elif want is not None and allv and next(iter(allv)) != want:
            fails.append(f'{label}: {next(iter(allv))}, expected {want}')
        return allv
    vb = one('canvas', {n: {i.viewbox} for n, i in icons.items()}, f'0 0 {a.canvas:g} {a.canvas:g}' if a.canvas else None)
    sw = one('stroke', {n: i.strokes for n, i in icons.items() if i.strokes}, a.stroke)
    caps = one('line cap', {n: i.caps for n, i in icons.items() if i.caps})
    joins = one('line join', {n: i.joins for n, i in icons.items() if i.joins})
    radii, cuts = set(), set()
    for n, i in icons.items():
        bad = sorted({x for x in (off_angle(s, a.angles) for s in i.lines) if x is not None})
        if bad:
            fails.append(f'angles: {n} has segments at {", ".join(f"{x:g}" for x in bad)} degrees (allowed: {fmt(a.angles)} and their mirrors)')
        if i.curves and not a.allow_curves:
            fails.append(f'curves: {n} has {i.curves} free curve segment(s); a family states its curves as radii')
        if i.fills and not a.allow_fill:
            fails.append(f'fill: {n} has {i.fills} filled shape(s) outside a mask')
        if a.radii:
            off = [r for r in i.radii if not any(abs(r - w) < 0.01 for w in a.radii)]
            if off:
                fails.append(f'radii: {n} uses {fmt(off)} (allowed: {fmt(a.radii)})')
        if a.cuts:
            off = [r for r in i.cuts if not any(abs(r - w) < 0.01 for w in a.cuts)]
            if off:
                fails.append(f'cuts: {n} cuts with radius {fmt(off)} (allowed: {fmt(a.cuts)})')
        radii |= i.radii
        cuts |= i.cuts
    out = ['# Icon family', '', f'{len(icons)} icons in {a.folder}', '',
           f'- canvas: {", ".join(sorted(vb))}', f'- stroke: {fmt(sw)}', f'- line cap: {", ".join(sorted(caps)) or "none"} · line join: {", ".join(sorted(joins)) or "none"}',
           f'- radii found: {fmt(radii)}' + ('' if a.radii else ' (not checked: pass --radii once they are decided)'),
           f'- cut-out radii found: {fmt(cuts)}' + ('' if a.cuts else ' (not checked: pass --cuts once they are decided)'), '',
           '## Failures', ''] + ([f'- {f}' for f in fails] or ['None.']) + ['']
    text = '\n'.join(out)
    if a.md:
        open(a.md, 'w', encoding='utf-8').write(text)
    print(text)
    print(f'{len(icons)} icons, {len(fails)} failures')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()

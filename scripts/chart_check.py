#!/usr/bin/env python3
"""Check that every chart in the book draws data, and nothing that only looks like data.

  chart_check.py guidelines.html [--brand brand.json] [--md check/charts.md]

A reader takes every change of color and every extra line in a chart for a change in the data. These
checks catch the cases where it is not one. They read inline SVG charts that carry these attributes:

  on the <svg>      data-chart="<name>"         one chart
                    data-series="N"             how many series it shows (default: the series found)
                    data-ground="dark|light"    which chart palette of brand.json applies
  on a mark         data-mark="<series>"        a bar, segment, wedge, line or dot that draws data
                    data-highlight              the one mark the chart is about (a one-series chart)
                    data-plan                   a planned or forecast value (drawn as an outline)
  on anything else  data-axis, data-grid, data-leader, data-decor
  on a legend item  data-legend-for="<series>"  with its color in fill, data-color or a background style;
                                                inside the svg, or in an element with
                                                data-legend="<name>" anywhere in the same file
  on a direct name  data-label-for="<series>"

Checks:
  fill     In a chart of two or more series every mark has one flat color: a gradient inside a mark
           reads as a second series. In a chart of one series a fade is allowed when every stop of
           the gradient is the same color and only its opacity changes.
  entity   A series keeps one color within the chart (highlight and plan marks apart).
  legend   Two or more series: every series is named by a legend item or a direct name, a legend
           item's color equals its series' color, and no legend item names a series that is not drawn.
  palette  With --brand: every series color is a slot of color.chart.<ground> (or colour.chart). When
           brand.json has no slots for a chart's ground, the script prints NOT CHECKED for the palette.
           A recorded exception passes too: color.chart.<ground>.exceptions lists colors the brand
           allows on that ground outside the slots, each {"name": ..., "hex": ...}. Each exception
           used is printed as a note with its chart and page. A mark in an exception color that
           carries the same data-mark as the series' own marks is part of that series: it is not a
           second series for the fill rule and not a second color for the entity rule.
  vision   Two or more series: neighboring series stay apart for normal, protan, deutan and tritan
           vision (the same measure and thresholds as chart_palette.py; a warning needs direct names).
  decor    Every drawn shape says what it is. A shape with none of the attributes above fails, and so
           does a data-decor shape that touches a mark: a cap on a bar, a rule across a segment or a
           glow over a column reads as data. (Marks drawn as paths are checked by their end points
           only when they are rects, lines or circles; look at path charts yourself.)
A chart inside a wrong-use tile (.tile.wrong, [data-wrong]) or in an element marked data-off-system
shows a wrong use on purpose: it is counted as skipped, not checked.

A check that reads nothing has not run. When no element carries data-chart the script reads no chart
and exits 2 with the reason (how many <svg> elements the file holds without the attribute); it never
reports 0 failures for charts it did not read.
Exit 0: no failures. Exit 1: failures. Exit 2: no chart read, nothing was checked.
"""
import argparse, json, os, re, sys
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chart_palette import worst_de, PASS_DE, FAIL_DE  # noqa: E402

SHAPES = {'rect', 'line', 'circle', 'ellipse', 'path', 'polyline', 'polygon'}
ROLES = ('data-mark', 'data-axis', 'data-grid', 'data-leader', 'data-decor', 'data-legend-for', 'data-swatch')
SKIP_IN = {'defs', 'mask', 'clippath', 'lineargradient', 'radialgradient', 'pattern', 'symbol', 'marker'}
VOID = {'br', 'img', 'hr', 'meta', 'link', 'input', 'source', 'area', 'col', 'embed', 'wbr', 'base', 'track', 'param'}
NAMED = {'white': '#FFFFFF', 'black': '#000000'}


def norm(c):
    """A color as #RRGGBB, a gradient as url(#id), or None for none/transparent/unknown."""
    if not c:
        return None
    c = c.strip()
    if c.lower() in ('none', 'transparent', 'currentcolor', ''):
        return None
    m = re.fullmatch(r'url\(["\']?#([^"\')]+)["\']?\)', c)
    if m:
        return 'url(#' + m.group(1) + ')'
    if c.lower() in NAMED:
        return NAMED[c.lower()]
    m = re.fullmatch(r'#([0-9a-fA-F]{3})', c)
    if m:
        return '#' + ''.join(ch * 2 for ch in m.group(1)).upper()
    m = re.fullmatch(r'#([0-9a-fA-F]{6})([0-9a-fA-F]{2})?', c)
    if m:
        return '#' + m.group(1).upper()
    m = re.match(r'rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)', c)
    if m:
        return '#%02X%02X%02X' % tuple(int(x) for x in m.groups())
    return c


def style_of(a, key):
    m = re.search(r'(?:^|;)\s*' + key + r'\s*:\s*([^;]+)', a.get('style') or '')
    return m.group(1).strip() if m else None


def color_of(a):
    return norm(a.get('fill') if a.get('fill') not in (None, 'none') else None) or norm(style_of(a, 'fill')) or \
        norm(a.get('stroke')) or norm(style_of(a, 'stroke'))


def num(a, k, d=0.0):
    try:
        return float(re.match(r'-?[\d.]+', a.get(k, '')).group(0))
    except Exception:
        return d


def bbox(tag, a):
    if tag == 'rect':
        x, y = num(a, 'x'), num(a, 'y')
        return (x, y, x + num(a, 'width'), y + num(a, 'height'))
    if tag == 'line':
        x1, y1, x2, y2 = num(a, 'x1'), num(a, 'y1'), num(a, 'x2'), num(a, 'y2')
        return (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))
    if tag in ('circle', 'ellipse'):
        cx, cy = num(a, 'cx'), num(a, 'cy')
        rx, ry = num(a, 'r', num(a, 'rx')), num(a, 'r', num(a, 'ry'))
        return (cx - rx, cy - ry, cx + rx, cy + ry)
    return None


def touches(p, q, tol=0.5):
    return p and q and p[0] <= q[2] + tol and q[0] <= p[2] + tol and p[1] <= q[3] + tol and q[1] <= p[3] + tol


class Charts(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.charts, self.cur, self.grad, self.gid, self.legends = [], [], None, {}, None, []
        self.svgs, self.skipped = 0, 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'svg':
            self.svgs += 1
        inside_skip = any(f['tag'] in SKIP_IN for f in self.stack)
        if tag in ('lineargradient', 'radialgradient') and a.get('id'):
            self.gid = a['id']
            self.grad[self.gid] = []
        elif tag == 'stop' and self.gid:
            self.grad[self.gid].append(norm(a.get('stop-color') or style_of(a, 'stop-color') or '#000000'))
        off = 'data-wrong' in a or 'data-off-system' in a or {'tile', 'wrong'} <= set((a.get('class') or '').split())
        if 'data-chart' in a and (off or any(f.get('off') for f in self.stack)):
            self.skipped += 1
        elif 'data-chart' in a:
            self.cur = {'name': a['data-chart'] or f'chart {len(self.charts) + 1}', 'n': a.get('data-series'), 'ground': a.get('data-ground'),
                        'marks': [], 'decor': [], 'bare': [], 'legend': [], 'labels': set(), 'depth': len(self.stack), 'line': self.getpos()[0],
                        'page': next((f['page'] for f in reversed(self.stack) if f.get('page')), None)}
            self.charts.append(self.cur)
        holder = next((f['legend'] for f in reversed(self.stack) if f['legend']), None)
        if 'data-legend-for' in a:
            item = {'series': a['data-legend-for'], 'color': norm(a.get('data-color')) or norm(a.get('fill')) or norm(style_of(a, 'background-color')) or norm(style_of(a, 'background')) or norm(style_of(a, 'fill'))}
            if self.cur:
                self.cur['legend'].append(item)
            elif holder:
                self.legends.append((holder, item))
        if self.cur:
            if 'data-label-for' in a:
                self.cur['labels'].add(a['data-label-for'])
            if tag in SHAPES and not inside_skip:
                if 'data-mark' in a:
                    self.cur['marks'].append({'series': a['data-mark'], 'fill': color_of(a), 'box': bbox(tag, a), 'hi': 'data-highlight' in a, 'plan': 'data-plan' in a, 'line': self.getpos()[0]})
                elif 'data-decor' in a:
                    self.cur['decor'].append({'box': bbox(tag, a), 'line': self.getpos()[0], 'tag': tag})
                elif not any(k in a for k in ROLES):
                    self.cur['bare'].append({'line': self.getpos()[0], 'tag': tag})
        if tag not in VOID:
            self.stack.append({'tag': tag, 'legend': a.get('data-legend'), 'page': a.get('data-page'),
                               'off': off or any(f.get('off') for f in self.stack)})

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in ('lineargradient', 'radialgradient'):
            self.gid = None
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i]['tag'] == tag:
                del self.stack[i:]
                break
        if self.cur and len(self.stack) <= self.cur['depth']:
            self.cur = None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('html')
    ap.add_argument('--brand')
    ap.add_argument('--md')
    a = ap.parse_args()
    p = Charts()
    p.feed(open(a.html, encoding='utf-8').read())
    if not p.charts:
        if p.skipped:
            why = f'the {p.skipped} charts found are all wrong-use examples or marked data-off-system.'
        elif p.svgs:
            why = (f'{p.svgs} <svg> elements in {a.html}, none carries data-chart. Tag each chart\'s <svg> with '
                   f'data-chart="<name>" (and data-series, data-ground) and its marks with data-mark.')
        else:
            why = (f'no <svg> in {a.html}. Charts drawn as images or canvas cannot be read; draw them as inline '
                   f'svg with data-chart, or check them by eye and say so.')
        if a.md:
            open(a.md, 'w', encoding='utf-8').write(f'# Charts\n\nNOT RUN: 0 charts read. {why}\n')
        sys.stderr.write(f'chart_check: NOT RUN: 0 charts read. {why}\n')
        sys.exit(2)
    slots, excepts = {}, {}
    if a.brand:
        bj = json.load(open(a.brand, encoding='utf-8'))
        ch = (bj.get('color') or bj.get('colour') or {}).get('chart') or {}
        slots = {g: {norm(s['hex']) for s in v.get('slots', [])} for g, v in ch.items() if isinstance(v, dict)}
        excepts = {g: {norm(e['hex']): e.get('name') or e['hex'] for e in v.get('exceptions', []) if isinstance(e, dict) and e.get('hex')}
                   for g, v in ch.items() if isinstance(v, dict)}
    fails, warns, unchecked, used = [], [], set(), []
    for c in p.charts:
        c['legend'] += [it for name, it in p.legends if name == c['name']]
        tag = f'{c["name"]} (line {c["line"]})'
        order = []
        for m in c['marks']:
            if m['series'] not in order:
                order.append(m['series'])
        n = int(c['n']) if (c['n'] or '').isdigit() else len(order)
        if not c['marks']:
            fails.append(f'{tag}: no data-mark found: tag every bar, segment, wedge, line and dot')
            continue
        exc = excepts.get(c['ground'] or '', {})
        own = {}  # series -> colors of its marks outside the exceptions
        for m in c['marks']:
            if m['fill'] and m['fill'] not in exc:
                own.setdefault(m['series'], set()).add(m['fill'])
        where = f'{c["name"]}' + (f', page {c["page"]}' if c['page'] else '')
        col = {}
        for m in c['marks']:
            f = m['fill']
            if f in exc:
                if (exc[f], where) not in [(u[0], u[2]) for u in used]:
                    used.append((exc[f], f, where))
                if m['series'] in own:
                    continue  # part of a series drawn in its own color: not a second series, not a second color
            if f and f.startswith('url(#'):
                stops = [s for s in p.grad.get(f[5:-1], []) if s]
                if n >= 2:
                    fails.append(f'{tag}: fill: "{m["series"]}" is filled with a gradient in a chart of {n} series (line {m["line"]})')
                elif len(set(stops)) > 1:
                    fails.append(f'{tag}: fill: the fade on "{m["series"]}" changes color ({", ".join(sorted(set(stops)))}); one color, opacity only')
                f = stops[0] if stops else f
            if f and not m['plan']:
                col.setdefault((m['series'], m['hi']), set()).add(f)
        for (s, hi), cs in col.items():
            if len(cs) > 1:
                fails.append(f'{tag}: entity: series "{s}"{" (highlight)" if hi else ""} is drawn in {len(cs)} colors: {", ".join(sorted(cs))}')
        first = {s: sorted(cs)[0] for (s, hi), cs in col.items() if not hi}
        first.update({s: sorted(cs)[0] for (s, hi), cs in col.items() if hi and s not in first})
        if n >= 2:
            named = {it['series'] for it in c['legend']} | c['labels']
            for s in order:
                if s not in named:
                    fails.append(f'{tag}: legend: series "{s}" has no legend item and no direct name')
            for it in c['legend']:
                if it['series'] not in order:
                    fails.append(f'{tag}: legend: "{it["series"]}" is in the legend and not in the chart')
                elif it['color'] and first.get(it['series']) and it['color'] != first[it['series']] and it['color'] not in exc:
                    fails.append(f'{tag}: legend: "{it["series"]}" is {first[it["series"]]} in the chart and {it["color"]} in the legend')
            for s1, s2 in zip(order, order[1:]):
                if first.get(s1) and first.get(s2) and first[s1].startswith('#') and first[s2].startswith('#'):
                    d, v = worst_de(first[s1], first[s2])
                    if d < FAIL_DE:
                        fails.append(f'{tag}: vision: "{s1}" and "{s2}" are {d:.1f} apart ({v}); they cannot sit side by side')
                    elif d < PASS_DE and not {s1, s2} <= c['labels']:
                        warns.append(f'{tag}: vision: "{s1}" and "{s2}" are {d:.1f} apart ({v}); both need a direct name')
        if a.brand and not slots.get(c['ground'] or ''):
            unchecked.add(c['ground'] or '(no data-ground)')
        if c['ground'] and slots.get(c['ground']):
            for s, f in first.items():
                if f.startswith('#') and f not in slots[c['ground']] and f not in exc:
                    fails.append(f'{tag}: palette: "{s}" is {f}, not a slot of color.chart.{c["ground"]}')
        for d in c['decor']:
            if any(touches(d['box'], m['box']) for m in c['marks']):
                fails.append(f'{tag}: decor: a {d["tag"]} marked data-decor touches a mark (line {d["line"]}); it reads as data')
        for b in c['bare']:
            fails.append(f'{tag}: decor: a {b["tag"]} with no role (line {b["line"]}); mark it data-mark, data-axis, data-grid, data-leader or data-decor')
    notes = [f'NOT CHECKED: palette on {g}: brand.json has no color.chart.{g}.slots' for g in sorted(unchecked)]
    notes += [f'Exception used: {name} {hx} ({where})' for name, hx, where in used]
    if not a.brand:
        notes.append('NOT CHECKED: palette: no --brand given')
    head = f'{len(p.charts)} charts read' + (f'; {p.skipped} wrong-use or off-system charts skipped' if p.skipped else '') + '.'
    out = ['# Charts', '', head, ''] + ([*notes, ''] if notes else []) + [ '## Failures', ''] + ([f'- {f}' for f in fails] or ['None.']) + ['', '## Warnings', ''] + ([f'- {w}' for w in warns] or ['None.']) + ['']
    text = '\n'.join(out)
    if a.md:
        open(a.md, 'w', encoding='utf-8').write(text)
    print(text)
    print(f'{len(p.charts)} charts, {p.skipped} skipped, {len(fails)} failures, {len(warns)} warnings')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()

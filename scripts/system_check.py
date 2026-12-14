#!/usr/bin/env python3
"""Check that the book's own pages use only the values the system defines.

  system_check.py guidelines.html --tokens tokens.css [--brand brand.json]
                  [--pages "[data-page], section.page"] [--json out.json]

Renders the book in Chromium at 1440 px and reads the computed style of every
visible element on every page. Each value is compared with the system:

  font-size       a whole pixel, and one of the sizes in brand.json type.scale
                  (when given) or in tokens.css
  font-weight     one of the weights the type scale or tokens.css names
  spacing         padding, margin and gap values: on the spacing scale
                  (--space-* tokens, or brand.json spacing.steps)
  durations       transition and animation durations: one of the duration tokens
  colors          text, background and border colors: a palette color, at any alpha

A kind for which neither file holds a value is not compared, and the script prints NOT CHECKED with
what is missing (font sizes are then checked for whole pixels only).

The book's text often says what a value is (hairline 16%, body 14 px). The page
then uses something else. This check finds those by measuring what renders,
not what the text claims. A value used on purpose outside the system (a demo of
a wrong use, a reproduced third-party page) sits inside an element marked
data-off-system and is skipped; so is everything inside a wrong-use tile
(.tile.wrong or [data-wrong]), the same tiles rules_check.py reads.

Reports each value outside the system with how often it occurs and on which
pages. Exit 1 if anything is outside the system.
"""
import argparse, json, os, re, sys
from collections import defaultdict

JS = r"""
(sel) => {
  let pages = [...document.querySelectorAll(sel)];
  if (!pages.length) pages = [document.body];
  const out = [];
  let skipped = 0;
  const num = v => parseFloat(v);
  pages.forEach((page, i) => {
    const id = page.getAttribute('data-page') || page.id || String(i + 1);
    page.querySelectorAll('*').forEach(el => {
      if (el.closest('[data-off-system], [data-wrong], .tile.wrong')) { skipped++; return; }
      const r = el.getBoundingClientRect();
      if (!r.width || !r.height) return;
      const cs = getComputedStyle(el);
      if (cs.visibility === 'hidden' || cs.display === 'none') return;
      const hasText = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
      const rec = {page: id};
      if (hasText) { rec.fs = cs.fontSize; rec.fw = cs.fontWeight; rec.color = cs.color; }
      rec.bg = cs.backgroundColor;
      if (num(cs.borderTopWidth) > 0) rec.bc = cs.borderTopColor;
      rec.sp = [cs.paddingTop, cs.paddingRight, cs.paddingBottom, cs.paddingLeft,
                cs.marginTop, cs.marginBottom, cs.rowGap, cs.columnGap].filter(v => v && v !== 'normal' && num(v) > 0);
      rec.dur = [cs.transitionDuration, cs.animationDuration].join(',').split(',').map(s => s.trim()).filter(s => s && s !== '0s');
      out.push(rec);
    });
  });
  return {recs: out, skipped};
}
"""


def px(v):
    m = re.match(r'(-?[\d.]+)px', v or '')
    return float(m.group(1)) if m else None


def ms(v):
    v = v.strip()
    if v.endswith('ms'):
        return float(v[:-2])
    if v.endswith('s'):
        return float(v[:-1]) * 1000
    return None


def rgb(v):
    m = re.match(r'rgba?\(\s*([\d.]+)[ ,]+([\d.]+)[ ,]+([\d.]+)(?:[ ,/]+([\d.]+))?', v or '')
    if not m:
        return None
    a = float(m.group(4)) if m.group(4) else 1.0
    return tuple(int(round(float(x))) for x in m.groups()[:3]), a


def hex_rgb(h):
    h = h.lstrip('#')
    if len(h) == 3:
        h = ''.join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def load_system(tokens_path, brand_path):
    sizes, weights, spacing, durations, colors = set(), set(), set(), set(), set()
    css = open(tokens_path, encoding='utf-8').read() if tokens_path else ''
    for name, val in re.findall(r'--([\w-]+)\s*:\s*([^;]+);', css):
        val = val.strip()
        if re.search(r'space|gap|pad|margin', name):
            spacing.update(float(x) for x in re.findall(r'([\d.]+)px', val))
        if re.search(r'size|fs|font-size|text-', name):
            sizes.update(float(x) for x in re.findall(r'([\d.]+)px', val))
        if re.search(r'weight', name):
            weights.update(int(x) for x in re.findall(r'\b([1-9]00)\b', val))
        for d in re.findall(r'([\d.]+m?s)\b', val):
            if re.match(r'[\d.]+m?s$', val) or name in ('fast', 'base', 'slow', 'live'):
                durations.add(ms(d))
        for h in re.findall(r'#[0-9A-Fa-f]{6}\b|#[0-9A-Fa-f]{3}\b', val):
            colors.add(hex_rgb(h))
        for m in re.finditer(r'rgba?\(\s*(\d+)[ ,]+(\d+)[ ,]+(\d+)', val):
            colors.add(tuple(int(x) for x in m.groups()))
    if brand_path:
        b = json.load(open(brand_path, encoding='utf-8'))
        col = b.get('color') or b.get('colour') or {}
        for c in col.get('palette', []):
            if isinstance(c, dict) and c.get('hex'):
                colors.add(hex_rgb(c['hex']))
        # colors the book may use on its own pages only (the wrong-use marker, tints, chart slots)
        extra = [col.get('guideOnly', []), col.get('tints', []), col.get('functional', []), col.get('chart', {})]
        extra += [v for k, v in b.items() if k.lower().startswith('guide')]
        for h in re.findall(r'#[0-9A-Fa-f]{6}\b', json.dumps(extra)):
            colors.add(hex_rgb(h))
        t = b.get('type', {})
        for s in t.get('scale', []) if isinstance(t.get('scale'), list) else []:
            if 'sizePx' in s:
                sizes.add(float(s['sizePx']))
            if 'weight' in s:
                weights.add(int(s['weight']))
        for role in t.values() if isinstance(t, dict) else []:
            if isinstance(role, dict) and isinstance(role.get('weight'), int):
                weights.add(role['weight'])
        sp = b.get('spacing', {})
        steps = sp.get('steps') if isinstance(sp, dict) else None
        if isinstance(steps, list):
            spacing.update(float(x) for x in steps)
        elif isinstance(sp, dict) and isinstance(sp.get('scale'), str):
            m = re.search(r'steps?:\s*([\d,\s]+)', sp['scale'])
            if m:
                spacing.update(float(x) for x in re.findall(r'\d+', m.group(1)))
        mo = b.get('motion', {})
        toks = mo.get('tokens', []) if isinstance(mo, dict) else []
        for tk in toks if isinstance(toks, list) else []:
            if isinstance(tk, dict) and ms(str(tk.get('value', ''))) is not None:
                durations.add(ms(str(tk['value'])))
    colors.update({(255, 255, 255), (0, 0, 0)})
    return sizes, weights, spacing, durations, colors


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('html')
    ap.add_argument('--tokens')
    ap.add_argument('--brand')
    ap.add_argument('--pages', default='[data-page], section.page')
    ap.add_argument('--json')
    ap.add_argument('--top', type=int, default=12, help='values to list per kind')
    a = ap.parse_args()
    sizes, weights, spacing, durations, colors = load_system(a.tokens, a.brand)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={'width': 1440, 'height': 900})
        pg.goto('file://' + os.path.abspath(a.html), wait_until='load', timeout=180000)
        pg.wait_for_timeout(1500)
        res = pg.evaluate(JS, a.pages)
        recs, skipped = res['recs'], res['skipped']
        b.close()

    off = defaultdict(lambda: defaultdict(set))  # kind -> value -> pages
    count = defaultdict(lambda: defaultdict(int))

    def flag(kind, value, page):
        off[kind][value].add(page)
        count[kind][value] += 1

    for r in recs:
        page = r['page']
        if 'fs' in r:
            v = px(r['fs'])
            if v is not None:
                if abs(v - round(v)) > 0.01:
                    flag('font-size not a whole pixel', f'{v:g}px', page)
                elif sizes and v not in sizes:
                    flag('font-size not in the type scale', f'{v:g}px', page)
            if weights and int(r['fw']) not in weights:
                flag('font-weight not in the system', r['fw'], page)
            c = rgb(r['color'])
            if c and colors and c[0] not in colors:
                flag('text color not in the palette', r['color'], page)
        for key, label in (('bg', 'background not in the palette'), ('bc', 'border color not in the palette')):
            c = rgb(r.get(key))
            if c and c[1] > 0 and colors and c[0] not in colors:
                flag(label, r[key], page)
        for v in r.get('sp', []):
            n = px(v)
            if n is not None and spacing and round(n, 1) not in spacing:
                flag('spacing not on the scale', f'{n:g}px', page)
        for d in r.get('dur', []):
            n = ms(d)
            if n is not None and durations and n not in durations:
                flag('duration not a motion token', f'{n:g}ms', page)

    print(f"system: {len(sizes)} sizes, {len(weights)} weights, {len(spacing)} spacing steps, "
          f"{len(durations)} durations, {len(colors)} colors; {len(recs)} elements read"
          + (f", {skipped} inside wrong-use tiles or data-off-system skipped" if skipped else ""))
    # a kind with no values in the system was not compared: say so, so it is never read as a pass
    src = (f'neither {a.brand} nor {a.tokens} holds' if a.brand and a.tokens else
           f'{a.brand or a.tokens} holds no' if (a.brand or a.tokens) else 'no --tokens or --brand given, so no')
    for found, what, where in ((sizes, 'font sizes against a scale (whole pixels still checked)', 'type.scale with sizePx or a size token'),
                               (weights, 'font weights', 'type.scale weights or a weight token'),
                               (spacing, 'spacing', 'spacing.steps or --space-* tokens'),
                               (durations, 'durations', 'motion.tokens or duration tokens'),
                               (colors - {(255, 255, 255), (0, 0, 0)}, 'colors', 'color.palette or color tokens')):
        if not found:
            print(f"NOT CHECKED: {what}: {src} {where}")
    total = 0
    report = {}
    for kind in sorted(off):
        items = sorted(off[kind].items(), key=lambda kv: -count[kind][kv[0]])
        total += len(items)
        report[kind] = [{'value': v, 'uses': count[kind][v], 'pages': sorted(ps)} for v, ps in items]
        print(f'\n{kind}: {len(items)} values')
        for v, ps in items[:a.top]:
            pages = sorted(ps)
            print(f"  {v:<34} {count[kind][v]:>5} uses  pages {', '.join(pages[:8])}{' …' if len(pages) > 8 else ''}")
    if a.json:
        json.dump(report, open(a.json, 'w'), indent=1)
    print(f'\n{total} values outside the system' if total else '\nall values are in the system')
    sys.exit(1 if total else 0)


if __name__ == '__main__':
    main()

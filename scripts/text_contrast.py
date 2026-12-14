#!/usr/bin/env python3
"""Measure every rendered text against the ground it actually sits on.

  text_contrast.py guidelines.html [--brand brand.json] [--pages "[data-page], section.page"]
                   [--md check/contrast.md] [--json out.json]

contrast.py measures pairs of palette colors. A page does not show pairs: it shows a text color
at some opacity, inside elements that have their own opacity, over a background that may itself
be translucent. This check renders the book in Chromium at 1440 px and, for every text, measures
what a reader sees:

  text      the text color (fill for SVG text), its alpha multiplied by the opacity of the
            element and of every ancestor
  ground    the layers under the text at its center (elementsFromPoint), composited down to the
            nearest opaque background; the canvas (white) when there is none
  ratio     WCAG 2 contrast of the composited text color on that ground

Fails:
  floor     a ratio under the book's floor: brand.json color.contrast.text (default 4.5) and
            color.contrast.largeText (default 3) for large text (24 px and up, or 18.66 px and up
            at weight 700 or more)
  never     a text color that brand.json color.never marks as never text on a ground
            ({"fg": "#hex", "bg": "#hex", "why": ...}) drawn on that ground (within 2 per channel)

Where the ground under a text is an image, a gradient, a video or canvas, a text filled with a
background (background-clip: text) or a blend mode, the script does not guess: it lists the text as
"ground not measured". Text inside a wrong-use example (.tile.wrong, [data-wrong]) or data-off-system
is skipped. Embedded pages (iframes with a local src) are read once each, at their own size, and
reported as "page N > <file>".

Exit 0: nothing under the floor. Exit 1: failures. Exit 2: no text read, nothing was checked.
"""
import argparse, json, os, sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import embedded  # noqa: E402

JS = r"""
(sel) => {
  const parse = s => {
    const m = (s || '').match(/^rgba?\(\s*([\d.]+)[ ,]+([\d.]+)[ ,]+([\d.]+)(?:\s*[,/]\s*([\d.]+)(%?))?\s*\)$/);
    if (!m) return null;
    let a = m[4] === undefined ? 1 : parseFloat(m[4]) / (m[5] ? 100 : 1);
    return [+m[1], +m[2], +m[3], a];
  };
  const over = (top, a, bottom) => top.map((c, i) => c * a + bottom[i] * (1 - a));
  const off = el => el.closest('[data-off-system], [data-wrong], .tile.wrong');
  const MEDIA = new Set(['IMG', 'VIDEO', 'CANVAS', 'PICTURE', 'IFRAME', 'OBJECT', 'EMBED']);
  let pages = [...document.querySelectorAll(sel)];
  if (!pages.length) pages = [document.body];
  const out = [];
  let skipped = 0;
  pages.forEach((page, pi) => {
    const id = page.getAttribute('data-page') || page.id || String(pi + 1);
    const w = document.createTreeWalker(page, NodeFilter.SHOW_TEXT);
    let n;
    while ((n = w.nextNode())) {
      const text = n.textContent.replace(/\s+/g, ' ').trim();
      if (!text) continue;
      const el = n.parentElement;
      if (!el || el.closest('script, style, noscript, title, defs')) continue;
      if (off(el)) { skipped++; continue; }
      const cs = getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility !== 'visible') continue;
      const range = document.createRange();
      range.selectNodeContents(n);
      let r = [...range.getClientRects()].find(q => q.width > 0 && q.height > 0);
      if (!r) continue;
      let op = 1, blend = false;
      for (let a = el; a; a = a.parentElement) {
        const acs = getComputedStyle(a);
        op *= parseFloat(acs.opacity);
        if (acs.mixBlendMode !== 'normal') blend = true;
      }
      if (op < 0.01) continue;
      const rec = {page: id, text: text.slice(0, 70), size: parseFloat(cs.fontSize), weight: parseInt(cs.fontWeight) || 400};
      const svgText = el instanceof SVGElement;
      let fg = parse(svgText ? cs.fill : (cs.webkitTextFillColor && cs.webkitTextFillColor !== cs.color ? cs.webkitTextFillColor : cs.color));
      if (svgText && fg) fg[3] *= parseFloat(cs.fillOpacity || '1');
      if (cs.webkitBackgroundClip === 'text' || cs.backgroundClip === 'text') { rec.unmeasured = 'text filled with a background'; out.push(rec); continue; }
      if (!fg) { rec.unmeasured = 'text color not read (' + (svgText ? cs.fill : cs.color) + ')'; out.push(rec); continue; }
      if (blend) { rec.unmeasured = 'blend mode'; out.push(rec); continue; }
      if (r.top < 0 || r.bottom > innerHeight || r.left < 0 || r.right > innerWidth) {
        el.scrollIntoView({block: 'center', inline: 'center'});
        r = [...range.getClientRects()].find(q => q.width > 0 && q.height > 0) || r;
      }
      const x = Math.min(Math.max(r.left + r.width / 2, 0), innerWidth - 1), y = Math.min(Math.max(r.top + r.height / 2, 0), innerHeight - 1);
      const stack = document.elementsFromPoint(x, y);
      let i = stack.indexOf(el), chain;
      if (i >= 0) chain = stack.slice(i);
      else { chain = []; for (let a = el; a; a = a.parentElement) chain.push(a); }
      const layers = [];
      let reason = null, opaque = null;
      for (const e of chain) {
        if (e !== el && MEDIA.has(e.tagName)) { reason = 'image (' + e.tagName.toLowerCase() + ')'; break; }
        const ecs = getComputedStyle(e);
        if (ecs.backgroundImage && ecs.backgroundImage !== 'none') { reason = ecs.backgroundImage.includes('gradient') ? 'gradient' : 'background image'; break; }
        let c = parse(ecs.backgroundColor);
        if (e instanceof SVGGraphicsElement && !['svg', 'g', 'text', 'tspan', 'textPath', 'a', 'switch'].includes(e.tagName)) {
          if ((ecs.fill || '').startsWith('url(')) { reason = 'gradient'; break; }
          c = parse(ecs.fill);
          if (c) c[3] *= parseFloat(ecs.fillOpacity || '1');
        }
        if (c && c[3] > 0) {
          const a = c[3] * parseFloat(ecs.opacity);
          layers.push([c[0], c[1], c[2], a]);
          if (a >= 0.999) { opaque = e.tagName.toLowerCase() + (e.classList && e.classList.length ? '.' + [...e.classList].join('.') : ''); break; }
        }
      }
      if (reason) { rec.unmeasured = reason; out.push(rec); continue; }
      let g = [255, 255, 255];
      for (let k = layers.length - 1; k >= 0; k--) g = over(layers[k].slice(0, 3), layers[k][3], g);
      rec.fg = fg.slice(0, 3);
      rec.alpha = fg[3] * op;
      rec.seen = over(fg.slice(0, 3), rec.alpha, g);
      rec.ground = g;
      rec.groundFrom = opaque || 'canvas';
      out.push(rec);
    }
  });
  return {recs: out, skipped};
}
"""


def lum(rgb):
    def ch(c):
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(a, b):
    x, y = lum(a), lum(b)
    return (max(x, y) + 0.05) / (min(x, y) + 0.05)


def hx(rgb):
    return '#%02X%02X%02X' % tuple(int(round(c)) for c in rgb)


def rgb_of(h):
    h = h.strip().lstrip('#')
    if len(h) == 3:
        h = ''.join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def near(a, b, tol=2):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def plural(n):
    return f'{n} text' + ('' if n == 1 else 's')


def large(r):
    return r['size'] >= 24 or (r['size'] >= 18.66 and r['weight'] >= 700)


def load_brand(path):
    """(text floor, large-text floor, never pairs) from brand.json color (or colour)."""
    if not path:
        return 4.5, 3.0, []
    b = json.load(open(path, encoding='utf-8'))
    col = b.get('color') or b.get('colour') or {}
    con = col.get('contrast') if isinstance(col.get('contrast'), dict) else {}
    never = []
    for n in col.get('never', []) if isinstance(col.get('never'), list) else []:
        if isinstance(n, dict) and n.get('fg') and n.get('bg'):
            never.append({'fg': rgb_of(n['fg']), 'bg': rgb_of(n['bg']), 'why': n.get('why', ''), 'pair': f"{n['fg']} on {n['bg']}"})
    return float(con.get('text', 4.5)), float(con.get('largeText', 3.0)), never


def judge(recs, floor, floor_large, never):
    """Failures and unmeasured texts, grouped: [{where, kind, ...}]."""
    fails, unmeasured = defaultdict(lambda: {'count': 0, 'texts': []}), defaultdict(lambda: {'count': 0, 'texts': []})
    measured = 0
    for r in recs:
        if r.get('unmeasured'):
            u = unmeasured[(r['page'], r['unmeasured'])]
            u['count'] += 1
            if len(u['texts']) < 3:
                u['texts'].append(r['text'])
            continue
        measured += 1
        q = ratio(r['seen'], r['ground'])
        f = floor_large if large(r) else floor
        keys = []
        if q < f - 0.005:
            keys.append(('floor', f'{q:.2f}:1, floor {f:g}:1{" (large text)" if large(r) else ""}'))
        for n in never:
            if near(r['fg'], n['fg']) and near(r['ground'], n['bg']):
                keys.append(('never', f'never text on this ground' + (f' ({n["why"]})' if n['why'] else '')))
        for kind, what in keys:
            k = (r['page'], kind, hx(r['fg']), round(r['alpha'], 2), hx(r['ground']), what, r['groundFrom'])
            fails[k]['count'] += 1
            if len(fails[k]['texts']) < 3:
                fails[k]['texts'].append(r['text'])
    return measured, fails, unmeasured


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('html')
    ap.add_argument('--brand')
    ap.add_argument('--pages', default='[data-page], section.page')
    ap.add_argument('--md')
    ap.add_argument('--json')
    a = ap.parse_args()
    floor, floor_large, never = load_brand(a.brand)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={'width': 1440, 'height': 900})
        pg.goto('file://' + os.path.abspath(a.html), wait_until='load', timeout=180000)
        pg.wait_for_timeout(1500)
        res = pg.evaluate(JS, a.pages)
        recs, skipped = res['recs'], res['skipped']
        embeds, e_off, e_remote = embedded.find(pg, a.pages)
        for e in embeds:
            ep = embedded.open_page(b, e)
            er = ep.evaluate(JS, 'body')
            ep.close()
            for r in er['recs']:
                r['page'] = embedded.label(e)
            recs += er['recs']
            skipped += er['skipped']
        b.close()
    if not recs:
        msg = f'NOT RUN: no rendered text read in {a.html} (pages selector {a.pages!r}).'
        if a.md:
            open(a.md, 'w', encoding='utf-8').write(f'# Text contrast\n\n{msg}\n')
        sys.stderr.write('text_contrast: ' + msg + '\n')
        sys.exit(2)
    measured, fails, unmeasured = judge(recs, floor, floor_large, never)
    head = (f'{len(recs)} texts read, {measured} measured, {sum(u["count"] for u in unmeasured.values())} on a ground not measured'
            + (f', {skipped} inside wrong-use examples or data-off-system skipped' if skipped else '') + '.')
    floors = f'Floor {floor:g}:1, large text {floor_large:g}:1' + ('' if a.brand else ' (defaults: no --brand given)') + \
        f'; {len(never)} never-text pairs.'
    out = ['# Text contrast', '', head, floors]
    if embeds or e_off or e_remote:
        out.append(embedded.summary(embeds, e_off, e_remote) + '.')
    out += ['', '## Failures', '']
    order = lambda kv: (str(kv[0][0]), kv[0][1])
    for (where, kind, fg, alpha, ground, what, src), v in sorted(fails.items(), key=order):
        al = '' if alpha >= 0.995 else f' at {alpha:.0%}'
        out.append(f'- page {where}: {kind}: {fg}{al} on {ground} ({src}): {what}; {plural(v["count"])}, e.g. "{v["texts"][0]}"')
    if not fails:
        out.append('None.')
    out += ['', '## Ground not measured', '']
    for (where, reason), v in sorted(unmeasured.items(), key=lambda kv: (str(kv[0][0]), kv[0][1])):
        out.append(f'- page {where}: {reason}: {plural(v["count"])}, e.g. "{v["texts"][0]}"')
    if not unmeasured:
        out.append('None.')
    text = '\n'.join(out) + '\n'
    if a.md:
        open(a.md, 'w', encoding='utf-8').write(text)
    if a.json:
        json.dump({'failures': [dict(zip(('where', 'kind', 'fg', 'alpha', 'ground', 'what', 'groundFrom'), k), **v) for k, v in fails.items()],
                   'unmeasured': [{'where': k[0], 'reason': k[1], **v} for k, v in unmeasured.items()]}, open(a.json, 'w'), indent=1)
    print(text)
    nf = sum(v['count'] for v in fails.values())
    print(f'{len(recs)} texts, {measured} measured, {nf} failures in {len(fails)} groups, '
          f'{sum(u["count"] for u in unmeasured.values())} ground not measured')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()

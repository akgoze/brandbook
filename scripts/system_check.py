#!/usr/bin/env python3
"""Check that the book's own pages use only the values the system defines.

  system_check.py guidelines.html --tokens tokens.css [--brand brand.json]
                  [--pages "[data-page], section.page"] [--version-in "<selector>"] [--json out.json]

Renders the book in Chromium at 1440 px and reads the computed style of every
visible element on every page. Each value is compared with the system:

  font-size       a whole pixel, and one of the sizes in brand.json type.scale
                  (when given) or in tokens.css
  font-weight     one of the weights the type scale or tokens.css names
  spacing         padding, margin and gap values: on the spacing scale
                  (--space-* tokens, or brand.json spacing.steps). A value off the scale
                  that equals a named component token (a custom property in tokens.css
                  outside --space-* whose value is one px length, or a name listed in
                  brand.json spacing.componentTokens) is reported on its own line,
                  "N values match a component token", and does not fail: layout takes
                  the steps, components keep their own measures as named tokens.
  durations       transition and animation durations: one of the duration tokens
  colors          text, background and border colors: a palette color, at any alpha

Embedded pages (iframes with a local src: live specimens, tiles) are read too, each once at its own
size (see embedded.py); a value found there is reported as "page N > <file>". Iframes inside a
wrong-use example or data-off-system are skipped.

A kind for which neither file holds a value is not compared, and the script prints NOT CHECKED with
what is missing (font sizes are then checked for whole pixels only).

The book's text often says what a value is (hairline 16%, body 14 px). The page
then uses something else. This check finds those by measuring what renders,
not what the text claims. A value used on purpose outside the system (a demo of
a wrong use, a reproduced third-party page) sits inside an element marked
data-off-system and is skipped; so is everything inside a wrong-use tile
(.tile.wrong or [data-wrong]), the same tiles rules_check.py reads.

Two guards run in the same pass:

  version         the book states one version. Version strings ("v1.2", "V1.2",
                  "Version 1.2") are read from the first page (the cover), from
                  footers and headers, and from separator pages (--version-in sets
                  the selector). More than one distinct version fails, with the pages
                  of the versions in the minority.
  custom props    one name, one kind. Every custom property declared in tokens.css, in
                  the stylesheets the book links and in its <style> blocks is
                  classed as a length, color, duration or number. A name declared
                  with two kinds (a 6px size and a color, say) fails: the later
                  declaration wins wherever both apply, and the earlier use draws
                  nothing. Values that hold var() or are of no clear kind are not
                  compared.

Reports each value outside the system with how often it occurs and on which
pages. Exit 1 if anything is outside the system, the book states more than one
version, or a custom property is declared with two kinds.
"""
import argparse, json, os, re, sys
from collections import defaultdict, Counter
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import embedded  # noqa: E402

VERSION_IN = ('footer, header, [role="contentinfo"], [class*="foot"], [class*="folio"], [data-version], '
              '[data-separator], [class*="separator"], [class*="divider"]')

JS = r"""
([sel, vsel]) => {
  let pages = [...document.querySelectorAll(sel)];
  if (!pages.length) pages = [document.body];
  const out = [];
  const versions = [];
  let skipped = 0;
  const num = v => parseFloat(v);
  const vre = /\b(?:v|version)\s?(\d+(?:\.\d+)+)\b/gi;
  const off = el => el.closest('[data-off-system], [data-wrong], .tile.wrong');
  const textOf = root => {
    const parts = [];
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    let n;
    while ((n = w.nextNode())) {
      const p = n.parentElement;
      if (!p || off(p) || p.closest('svg, script, style')) continue;
      parts.push(n.textContent);
    }
    return parts.join(' ');
  };
  pages.forEach((page, i) => {
    const id = page.getAttribute('data-page') || page.id || String(i + 1);
    const roots = i === 0 ? [page] : [...(page.matches(vsel) ? [page] : []), ...page.querySelectorAll(vsel)];
    const seen = new Set();
    roots.forEach(r => {
      if (seen.has(r) || [...seen].some(s => s.contains(r))) return;
      seen.add(r);
      for (const m of textOf(r).matchAll(vre)) versions.push({page: id, version: m[1], text: m[0]});
    });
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
  return {recs: out, skipped, versions};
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


def custom_props(css):
    """(name, value, line) for every custom property declared in a block of CSS."""
    css = re.sub(r'/\*.*?\*/', lambda m: re.sub(r'[^\n]', ' ', m.group(0)), css, flags=re.S)
    return [(m.group(1), m.group(2).strip(), css.count('\n', 0, m.start()) + 1)
            for m in re.finditer(r'(?<![\w-])--([\w-]+)\s*:\s*([^;{}]+?)\s*(?:;|(?=}))', css)]


def component_tokens(tokens_path, brand_path):
    """px value -> names of the component tokens that hold it.

    A component token is a custom property in tokens.css outside --space-* whose value is one px
    length, or a name (or {name, value}) listed in brand.json spacing.componentTokens."""
    out = defaultdict(set)
    decl = {}
    if tokens_path:
        for name, val, _ in custom_props(open(tokens_path, encoding='utf-8').read()):
            decl[name] = val
            m = re.fullmatch(r'(-?[\d.]+)px', val)
            if m and not name.startswith('space'):
                out[round(abs(float(m.group(1))), 1)].add('--' + name)
    if brand_path:
        sp = json.load(open(brand_path, encoding='utf-8')).get('spacing', {})
        for t in (sp.get('componentTokens') or []) if isinstance(sp, dict) else []:
            name, val = (t, None) if isinstance(t, str) else (t.get('name'), t.get('value', t.get('px')))
            if not name:
                continue
            name = name.lstrip('-')
            val = decl.get(name) if val is None else str(val)
            m = re.fullmatch(r'(-?[\d.]+)(?:px)?', (val or '').strip())
            if m:
                out[round(abs(float(m.group(1))), 1)].add('--' + name)
    return out


COLOR_WORDS = {'transparent', 'currentcolor', 'white', 'black', 'red', 'green', 'blue', 'gray', 'grey'}


def kind_of(value):
    """length, color, duration or number; None when the kind is not clear (var(), keywords, lists)."""
    v = value.strip().lower().replace('!important', '').strip()
    if 'var(' in v or not v:
        return None
    if re.fullmatch(r'#[0-9a-f]{3,4}|#[0-9a-f]{6}|#[0-9a-f]{8}', v) or v in COLOR_WORDS or \
            re.fullmatch(r'(rgba?|hsla?|hwb|lab|lch|oklab|oklch|color|color-mix)\(.*\)', v):
        return 'color'
    if re.fullmatch(r'-?[\d.]+m?s', v):
        return 'duration'
    if re.fullmatch(r'-?[\d.]+(px|rem|em|pt|vw|vh|vmin|vmax|ch|ex|cm|mm|in|pc)', v) or \
            re.fullmatch(r'calc\([^a-z]*(px|rem|em|pt)[^a-z]*\)', v):
        return 'length'
    if re.fullmatch(r'-?[\d.]+', v):
        return 'number'
    return None


class _Css(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links, self.blocks, self._in = [], [], None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'link' and 'stylesheet' in (a.get('rel') or '').lower() and a.get('href'):
            self.links.append(a['href'])
        elif tag == 'style':
            self._in = [self.getpos()[0], '']

    def handle_data(self, data):
        if self._in is not None:
            self._in[1] += data

    def handle_endtag(self, tag):
        if tag == 'style' and self._in is not None:
            self.blocks.append(tuple(self._in))
            self._in = None


def css_sources(html_path, tokens_path=None):
    """(label, css, first line) for tokens.css, each local stylesheet the book links (and its
    @imports), and each <style> block of the book."""
    out, seen = [], set()

    def add_file(path, label):
        path = os.path.normpath(path)
        if path in seen or not os.path.isfile(path):
            return
        seen.add(path)
        css = open(path, encoding='utf-8').read()
        out.append((label, css, 1))
        for imp in re.findall(r'@import\s+(?:url\()?["\']?([^"\')\s;]+)', css):
            if not re.match(r'[a-z]+:', imp):
                add_file(os.path.join(os.path.dirname(path), imp), os.path.relpath(os.path.join(os.path.dirname(path), imp), base))

    base = os.path.dirname(os.path.abspath(html_path))
    if tokens_path:
        add_file(os.path.abspath(tokens_path), os.path.basename(tokens_path))
    p = _Css()
    p.feed(open(html_path, encoding='utf-8').read())
    for href in p.links:
        if not re.match(r'[a-z]+:|//', href):
            add_file(os.path.join(base, href.split('?')[0]), href.split('?')[0])
    name = os.path.basename(html_path)
    for i, (line, css) in enumerate(p.blocks):
        out.append((f'{name} <style> {i + 1}' if len(p.blocks) > 1 else f'{name} <style>', css, line))
    return out


def prop_collisions(sources):
    """Custom properties declared with values of two or more kinds: [{name, kinds, uses}]."""
    uses = defaultdict(list)
    for label, css, first in sources:
        for name, val, line in custom_props(css):
            k = kind_of(val)
            if k:
                uses[name].append({'where': f'{label}:{first + line - 1}', 'value': val, 'kind': k})
    out = []
    for name, us in sorted(uses.items()):
        kinds = sorted({u['kind'] for u in us})
        if len(kinds) > 1:
            out.append({'name': '--' + name, 'kinds': kinds, 'uses': us})
    return out


def version_report(hits):
    """hits: [{page, version}]. Returns (pages per version, the version most pages state, minority
    versions with their pages); the minority is empty when the book states one version."""
    pages = defaultdict(set)
    for h in hits:
        pages[h['version']].add(str(h['page']))
    if not pages:
        return pages, None, {}
    main = max(pages, key=lambda v: (len(pages[v]), Counter(h['version'] for h in hits)[v]))
    return pages, main, {v: sorted(ps, key=lambda x: (len(x), x)) for v, ps in pages.items() if v != main}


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
    ap.add_argument('--version-in', default=VERSION_IN,
                    help='where version strings are read, besides the first page (a CSS selector)')
    ap.add_argument('--json')
    ap.add_argument('--top', type=int, default=12, help='values to list per kind')
    a = ap.parse_args()
    sizes, weights, spacing, durations, colors = load_system(a.tokens, a.brand)
    comps = component_tokens(a.tokens, a.brand)
    collisions = prop_collisions(css_sources(a.html, a.tokens))
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={'width': 1440, 'height': 900})
        pg.goto('file://' + os.path.abspath(a.html), wait_until='load', timeout=180000)
        pg.wait_for_timeout(1500)
        res = pg.evaluate(JS, [a.pages, a.version_in])
        recs, skipped, vhits = res['recs'], res['skipped'], res['versions']
        embeds, e_off, e_remote = embedded.find(pg, a.pages)
        embed_collisions = []
        for e in embeds:
            ep = embedded.open_page(b, e)
            er = ep.evaluate(JS, ['body', ':not(*)'])  # the whole embedded page; versions are read from the book only
            ep.close()
            where = embedded.label(e)
            for r in er['recs']:
                r['page'] = where
            recs += er['recs']
            skipped += er['skipped']
            for c in prop_collisions(css_sources(e['path'])):
                c['in'] = where
                embed_collisions.append(c)
        b.close()

    off = defaultdict(lambda: defaultdict(set))  # kind -> value -> pages
    count = defaultdict(lambda: defaultdict(int))

    comp_used = defaultdict(set)  # value -> pages, for spacing that equals a component token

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
                if round(n, 1) in comps:
                    comp_used[round(n, 1)].add(page)
                else:
                    flag('spacing not on the scale', f'{n:g}px', page)
        for d in r.get('dur', []):
            n = ms(d)
            if n is not None and durations and n not in durations:
                flag('duration not a motion token', f'{n:g}ms', page)

    if embeds or e_off or e_remote:
        print(embedded.summary(embeds, e_off, e_remote))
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
    if comp_used:
        print(f'\n{len(comp_used)} values match a component token (not failed):')
        for v in sorted(comp_used):
            pages = sorted(comp_used[v])
            print(f"  {v:g}px  {', '.join(sorted(comps[v]))}  pages {', '.join(pages[:8])}{' …' if len(pages) > 8 else ''}")
        report['spacing that matches a component token'] = [
            {'value': f'{v:g}px', 'tokens': sorted(comps[v]), 'pages': sorted(comp_used[v])} for v in sorted(comp_used)]

    vpages, vmain, vminor = version_report(vhits)
    if not vpages:
        print('\nNOT CHECKED: version: no version string on the first page or in ' + a.version_in)
    elif vminor:
        print(f'\nversion: the book states {len(vpages)} versions; most pages say {vmain} ({len(vpages[vmain])} pages)')
        for v, ps in sorted(vminor.items()):
            print(f"  {v:<10} pages {', '.join(ps)}")
    else:
        print(f'\nversion: one version, {vmain} ({len(vpages[vmain])} pages)')
    report['version'] = {'versions': {v: sorted(ps) for v, ps in vpages.items()}, 'main': vmain, 'minority': vminor}

    if collisions:
        print(f'\ncustom properties declared with two kinds: {len(collisions)}')
        for c in collisions:
            print(f"  {c['name']}: {' and '.join(c['kinds'])}")
            for u in c['uses'][:a.top]:
                print(f"    {u['kind']:<8} {u['value']:<28} {u['where']}")
    else:
        print('\ncustom properties: no name declared with two kinds')
    if embed_collisions:
        print(f'\nin embedded pages, custom properties declared with two kinds: {len(embed_collisions)}')
        for c in embed_collisions:
            print(f"  {c['in']}: {c['name']}: {' and '.join(c['kinds'])}")
            for u in c['uses'][:a.top]:
                print(f"    {u['kind']:<8} {u['value']:<28} {u['where']}")
    collisions = collisions + embed_collisions
    report['custom property collisions'] = collisions

    if a.json:
        json.dump(report, open(a.json, 'w'), indent=1)
    print(f'\n{total} values outside the system' if total else '\nall values are in the system')
    sys.exit(1 if total or vminor or collisions else 0)


if __name__ == '__main__':
    main()

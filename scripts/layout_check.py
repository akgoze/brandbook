#!/usr/bin/env python3
"""Check the composition rules on rendered guideline pages (Playwright, Chromium).

  layout_check.py guidelines.html [--widths 1280 1440 1920] [--pages "[data-page]"]
                  [--brand brand.json] [--json out.json]

Reads the data attributes the page template uses:
  data-page        one page (rules are checked per page); --pages takes any CSS selector
                   for a book with other markup, e.g. --pages "section.page"
  data-lead        the lead paragraph            rule 1: at most N lines (brand.json layout.leadMaxLines, default 8)
  data-zone        an area that holds a figure   rule 2: no more than 1/3 of the zone left empty
  data-figure      the figure inside a zone
  data-callout="n" a numbered badge              rule 3: within 80 px of [data-target="n"]
  data-target="n"  what the badge points at
  data-stage       an embedded interface         rule 6: nothing cut, no blank band over 8 px inside its frame
                   (its parent); space a sibling fills, such as a caption row under it, is not blank.
                   A stage that draws its own frame (a border or an outline) has no blank band to
                   measure: the space beside it is page space, not the inside of a frame
Also: any element overflowing its page horizontally, and text overflowing its box. The overflow rule
measures what is visible: an element clipped by an ancestor inside the page (overflow hidden or clip,
a detail crop, a drawing cut by its frame) is not reported.

A check that reads nothing has not run. When the selector finds no page the script says which
selector found nothing and exits 2; it never reports 0 failures for a book it did not read. For each
rule it prints how many marked elements it read, so a rule with 0 is visibly not checked.
Exit 0: no failures. Exit 1: failures. Exit 2: no page found, nothing was checked.

Install: pip install playwright && python -m playwright install chromium
"""
import argparse, json, os, sys

JS = r"""
(cfg) => {
  const out = [];
  const pages = [...document.querySelectorAll(cfg.sel)];
  const read = {lead: 0, zone: 0, callout: 0, stage: 0};
  const r = el => el.getBoundingClientRect();
  const tagOf = el => {
    const c = (el.getAttribute('class') || '').trim().split(/\s+/)[0];
    return `<${el.tagName.toLowerCase()}${c ? '.' + c : ''}>`;
  };
  // true when an ancestor between el and the page clips horizontal overflow
  const clipped = (el, page) => {
    for (let a = el.parentElement; a && a !== page; a = a.parentElement) {
      const ox = getComputedStyle(a).overflowX;
      if (ox === 'hidden' || ox === 'clip') return true;
    }
    return false;
  };
  const dist = (a, b) => {
    const dx = Math.max(b.left - a.right, a.left - b.right, 0);
    const dy = Math.max(b.top - a.bottom, a.top - b.bottom, 0);
    return Math.hypot(dx, dy);
  };
  pages.forEach((page, i) => {
    const id = page.getAttribute('data-page') || page.id || String(i + 1);
    read.lead += page.querySelectorAll('[data-lead]').length;
    read.zone += page.querySelectorAll('[data-zone]').length;
    read.callout += page.querySelectorAll('[data-callout]').length;
    read.stage += page.querySelectorAll('[data-stage]').length;
    const pr = r(page);
    const fail = (rule, msg) => out.push({page: id, rule, msg});
    // rule 1: lead length
    page.querySelectorAll('[data-lead]').forEach(el => {
      const lh = parseFloat(getComputedStyle(el).lineHeight) || parseFloat(getComputedStyle(el).fontSize) * 1.4;
      const lines = Math.round(r(el).height / lh);
      if (lines > cfg.leadMax) fail(1, `lead runs ${lines} lines (max ${cfg.leadMax})`);
    });
    // rule 2: figure fills its zone
    page.querySelectorAll('[data-zone]').forEach(zone => {
      const z = r(zone);
      const figs = [...zone.querySelectorAll('[data-figure]')];
      if (!figs.length || z.width * z.height === 0) return;
      const area = figs.reduce((s, f) => { const b = r(f); return s + b.width * b.height; }, 0);
      const empty = 1 - area / (z.width * z.height);
      if (empty > 1 / 3 + 0.01) fail(2, `zone ${zone.getAttribute('data-zone') || ''} is ${Math.round(empty * 100)}% empty`);
    });
    // rule 3: callouts on target
    page.querySelectorAll('[data-callout]').forEach(c => {
      const n = c.getAttribute('data-callout');
      const t = page.querySelector(`[data-target="${n}"]`);
      if (!t) { fail(3, `callout ${n} has no data-target`); return; }
      const d = dist(r(c), r(t));
      if (d > 80) fail(3, `callout ${n} is ${Math.round(d)} px from its target (max 80)`);
    });
    // rule 6: embedded interface shown whole
    // A band is the empty strip between the frame's edge and the nearest content on that side, measured
    // across the stage's span: space a sibling of the stage fills (a caption row under it) is not blank.
    page.querySelectorAll('[data-stage]').forEach(st => {
      const frame = st.parentElement, s = r(st), f = r(frame);
      if (s.right > f.right + 1 || s.bottom > f.bottom + 1 || s.left < f.left - 1 || s.top < f.top - 1)
        fail(6, 'embedded interface is cut by its frame');
      const cs = getComputedStyle(st), w = k => parseFloat(cs[k]) || 0;
      const own = (cs.outlineStyle !== 'none' && w('outlineWidth') > 0) ||
        ['Top', 'Right', 'Bottom', 'Left'].some(k => cs['border' + k + 'Style'] !== 'none' && w('border' + k + 'Width') > 0);
      if (own) return;
      const sibs = [...frame.children].filter(c => c !== st).map(r).filter(b => b.width && b.height);
      const acrossX = b => b.right > s.left + 1 && b.left < s.right - 1;
      const acrossY = b => b.bottom > s.top + 1 && b.top < s.bottom - 1;
      const bands = {
        bottom: f.bottom - Math.max(s.bottom, ...sibs.filter(acrossX).map(b => b.bottom)),
        top: Math.min(s.top, ...sibs.filter(acrossX).map(b => b.top)) - f.top,
        right: f.right - Math.max(s.right, ...sibs.filter(acrossY).map(b => b.right)),
        left: Math.min(s.left, ...sibs.filter(acrossY).map(b => b.left)) - f.left,
      };
      for (const [side, band] of Object.entries(bands))
        if (band > 8) fail(6, `blank band of ${Math.round(band)} px at the ${side} inside the interface frame`);
    });
    // horizontal overflow of the page
    page.querySelectorAll('*').forEach(el => {
      const b = r(el);
      if (b.width && b.right > pr.right + 1 && getComputedStyle(el).position !== 'fixed' && !clipped(el, page))
        fail('overflow', `${tagOf(el)} runs ${Math.round(b.right - pr.right)} px past the page`);
    });
    // text overflowing its box
    page.querySelectorAll('h1,h2,h3,p,li,figcaption,td,th,span,a,button,label').forEach(el => {
      if (el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).overflow !== 'visible')
        fail('text', `text cut in <${el.tagName.toLowerCase()}>: "${el.textContent.trim().slice(0, 40)}"`);
    });
  });
  return {pages: pages.length, read, failures: out};
}
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('html')
    ap.add_argument('--widths', nargs='*', type=int, default=[1280, 1440, 1920])
    ap.add_argument('--pages', default='[data-page]', help='CSS selector for one page (default: [data-page])')
    ap.add_argument('--brand')
    ap.add_argument('--json')
    a = ap.parse_args()
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sys.exit('playwright is not installed: pip install playwright && python -m playwright install chromium')
    lead_max = 8
    if a.brand:
        lead_max = json.load(open(a.brand, encoding='utf-8')).get('layout', {}).get('leadMaxLines', 8)
    url = 'file://' + os.path.abspath(a.html)
    report, total, empty = {}, 0, []
    with sync_playwright() as p:
        b = p.chromium.launch()
        for w in a.widths:
            pg = b.new_page(viewport={'width': w, 'height': 900})
            # 'load', as system_check.py: a book with looping media or live embeds never goes network-idle
            pg.goto(url, wait_until='load', timeout=180000)
            pg.evaluate('document.fonts && document.fonts.ready')
            pg.wait_for_timeout(1500)
            res = pg.evaluate(JS, {'leadMax': lead_max, 'sel': a.pages})
            report[w] = res
            if not res['pages']:
                empty.append(w)
                print(f"\n{w} px: NOT RUN: the selector {a.pages!r} found no page in {a.html}")
                pg.close()
                continue
            total += len(res['failures'])
            rd = res['read']
            print(f"\n{w} px: {res['pages']} pages, {len(res['failures'])} failures")
            print(f"  read: {rd['lead']} data-lead (rule 1), {rd['zone']} data-zone (rule 2), "
                  f"{rd['callout']} data-callout (rule 3), {rd['stage']} data-stage (rule 6)")
            for k, rule in (('lead', 1), ('zone', 2), ('callout', 3), ('stage', 6)):
                if not rd[k]:
                    print(f"  rule {rule} not checked: no data-{k} on any page")
            for f in res['failures']:
                print(f"  page {f['page']:<6} rule {f['rule']:<8} {f['msg']}")
            pg.close()
        b.close()
    if a.json:
        json.dump(report, open(a.json, 'w', encoding='utf-8'), indent=1)
    if empty:
        sys.stderr.write(f"layout_check: nothing checked at {', '.join(map(str, empty))} px: no element matches "
                         f"{a.pages!r}. Mark each page with data-page, or pass its selector with --pages.\n")
        sys.exit(2)
    sys.exit(1 if total else 0)


if __name__ == '__main__':
    main()

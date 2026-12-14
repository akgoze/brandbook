"""Embedded pages: the local pages a book shows in iframes (live specimens, tiles, mockups).

A check that reads only the main document misses what these pages draw. Findings in an embedded
page are labeled "<embedding pages> > <file>", e.g. "3, 4 > specimens/type.html". The checks that render
the book (system_check.py, text_contrast.py) use this module to read each embedded page once, at
its own size: the layout size of its iframe (before any CSS scale), or 1440 x 900 when the iframe
has no size. A page embedded several times is read once, and its findings name every embedding
page. Iframes inside a wrong-use example (.tile.wrong, [data-wrong]) or data-off-system are skipped,
as everything there is. Only local pages (file: URLs) are read; one level deep (an iframe inside an
embedded page is not followed).
"""
from urllib.parse import unquote, urlparse

FIND_JS = r"""
(sel) => {
  let pages = [...document.querySelectorAll(sel)];
  if (!pages.length) pages = [document.body];
  const out = [];
  pages.forEach((page, i) => {
    const id = page.getAttribute('data-page') || page.id || String(i + 1);
    page.querySelectorAll('iframe[src]').forEach(f => {
      if (f.closest('[data-off-system], [data-wrong], .tile.wrong')) { out.push({page: id, skip: 'off'}); return; }
      out.push({page: id, url: f.src, file: f.getAttribute('src'), w: f.offsetWidth, h: f.offsetHeight});
    });
  });
  return out;
}
"""


def find(pg, pages_selector):
    """The local embedded pages of the document open in pg: (entries, skipped off-system, skipped not local).

    Each entry: {url, file, path, pages, w, h}."""
    found, off, remote = {}, 0, 0
    for r in pg.evaluate(FIND_JS, pages_selector):
        if r.get('skip'):
            off += 1
            continue
        if not (r.get('url') or '').startswith('file:'):
            remote += 1
            continue
        e = found.setdefault(r['url'], {'url': r['url'], 'file': r['file'], 'path': unquote(urlparse(r['url']).path),
                                        'pages': [], 'w': r['w'] or 1440, 'h': r['h'] or 900})
        if r['page'] not in e['pages']:
            e['pages'].append(r['page'])
    return list(found.values()), off, remote


def label(e):
    pages = e['pages']
    return f"{', '.join(pages[:6])}{' …' if len(pages) > 6 else ''} > {e['file']}"


def open_page(browser, e, settle=800):
    """A new browser page with the embedded page loaded at its own size."""
    p = browser.new_page(viewport={'width': max(int(e['w']), 1), 'height': max(int(e['h']), 1)})
    p.goto(e['url'], wait_until='load', timeout=120000)
    p.wait_for_timeout(settle)
    return p


def summary(entries, off, remote):
    frames = sum(len(e['pages']) for e in entries)
    s = f'{len(entries)} embedded pages read, each once (embedded {frames} times in all)'
    if off:
        s += f', {off} inside wrong-use examples or data-off-system skipped'
    if remote:
        s += f', {remote} not local (not file:) skipped'
    return s

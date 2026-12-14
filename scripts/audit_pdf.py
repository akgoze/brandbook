#!/usr/bin/env python3
"""Turn the three audit outputs into one visual PDF: the report, then every finding
with the page it is about, then the revision request.

  audit_pdf.py <audit-folder> --out audit.pdf [--pages pages] [--title "..."]

Reads audit-report.md, audit-findings.md and revision-request.md from the folder,
and page images from <folder>/<pages>/ named pNNN.png (or page-N.png, NN-NN-NN.png:
any file whose name holds the page number).

Each finding row (| F-nn | page | area | severity | finding | evidence | fix |) gets a
card with the page image beside it. If the findings table has an extra last column
"Region" holding x,y,w,h as fractions of the page (for example 0.52,0.10,0.40,0.35),
that area is outlined in red on the image, so the reader sees exactly what is wrong.

Needs: pip install markdown playwright && python -m playwright install chromium
"""
import argparse, base64, glob, html, os, re, sys


def md(text):
    import markdown
    return markdown.markdown(text, extensions=['tables'])


def page_image(folder, n):
    pats = [f'p{n:03d}.png', f'p{n}.png', f'page-{n}.png', f'page-{n:02d}.png', f'page-{n:03d}.png']
    for p in pats:
        f = os.path.join(folder, p)
        if os.path.isfile(f):
            return f
    for f in sorted(glob.glob(os.path.join(folder, '*.png'))):
        nums = re.findall(r'\d+', os.path.basename(f))
        if nums and int(nums[0]) == n:
            return f
    return None


def data_uri(path):
    if path.lower().endswith('.png'):
        try:
            import cv2
            img = cv2.imread(path)
            h, w = img.shape[:2]
            if w > 1400:
                img = cv2.resize(img, (1400, int(h * 1400 / w)), interpolation=cv2.INTER_AREA)
            ok, buf = cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 82])
            return 'data:image/jpeg;base64,' + base64.b64encode(buf.tobytes()).decode()
        except Exception:
            pass
    return 'data:image/png;base64,' + base64.b64encode(open(path, 'rb').read()).decode()


def parse_findings(text):
    out = []
    for line in text.splitlines():
        if not re.match(r'\|\s*F-\d+', line):
            continue
        c = [x.strip() for x in line.strip().strip('|').split('|')]
        f = {'id': c[0], 'page': c[1], 'area': c[2], 'sev': c[3], 'finding': c[4],
             'evidence': c[5] if len(c) > 5 else '', 'fix': c[6] if len(c) > 6 else '',
             'region': c[7] if len(c) > 7 else ''}
        out.append(f)
    return out


CSS = """
@page{size:A4;margin:16mm 14mm}
*{box-sizing:border-box}
body{font:10.5pt/1.5 -apple-system,'Helvetica Neue',Arial,sans-serif;color:#111;margin:0}
h1{font-size:22pt;line-height:1.15;margin:0 0 10pt}
h2{font-size:14pt;margin:18pt 0 6pt}
h3{font-size:11.5pt;margin:12pt 0 4pt}
table{border-collapse:collapse;width:100%;font-size:8.8pt;margin:8pt 0}
th,td{border-bottom:1px solid #ddd;padding:4pt 5pt;text-align:left;vertical-align:top}
th{font-weight:600;color:#555}
code{font-size:8.5pt;background:#f3f3f3;padding:0 2pt}
.part{page-break-before:always}
.card{page-break-inside:avoid;border:1px solid #ddd;margin:0 0 10pt;padding:9pt}
.head{display:flex;gap:8pt;align-items:baseline;margin-bottom:5pt;flex-wrap:wrap}
.id{font-weight:700}
.sev{font-size:8pt;font-weight:700;text-transform:uppercase;letter-spacing:.04em;padding:1pt 5pt;border-radius:2pt;color:#fff}
.sev.blocker{background:#b3261e}.sev.major{background:#c25e00}.sev.minor{background:#5f6368}
.meta{color:#666;font-size:8.5pt}
.shot{position:relative;margin:6pt 0;border:1px solid #ccc;overflow:hidden}
.shot img{display:block;width:100%}
.box{position:absolute;border:2.5px solid #e0261b;box-shadow:0 0 0 2000px rgba(255,255,255,.35)}
.lab{font-size:8pt;font-weight:700;color:#555;text-transform:uppercase;letter-spacing:.04em;margin-top:5pt}
p{margin:0 0 6pt}
"""


def card(f, pages_dir):
    sev = f['sev'].lower()
    first = re.match(r'(\d+)', f['page'])
    img_html = ''
    if first:
        img = page_image(pages_dir, int(first.group(1)))
        if img:
            box = ''
            m = re.match(r'\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)', f['region'] or '')
            if m:
                x, y, w, h = (float(v) * 100 for v in m.groups())
                box = f'<div class="box" style="left:{x}%;top:{y}%;width:{w}%;height:{h}%"></div>'
            img_html = f'<div class="shot"><img src="{data_uri(img)}">{box}</div>'
    inline = lambda s: md(s).replace('<p>', '').replace('</p>', '')
    return (f'<div class="card"><div class="head"><span class="id">{html.escape(f["id"])}</span>'
            f'<span class="sev {sev}">{html.escape(f["sev"])}</span>'
            f'<span class="meta">Page {html.escape(f["page"])} · {html.escape(f["area"])}</span></div>'
            f'<p>{inline(f["finding"])}</p>{img_html}'
            f'<div class="lab">Evidence</div><p class="meta">{inline(f["evidence"])}</p>'
            f'<div class="lab">Suggested fix</div><p>{inline(f["fix"])}</p></div>')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('folder')
    ap.add_argument('--out', default='audit.pdf')
    ap.add_argument('--pages', default='pages')
    a = ap.parse_args()
    read = lambda n: open(os.path.join(a.folder, n), encoding='utf-8').read() if os.path.isfile(os.path.join(a.folder, n)) else ''
    report, findings_md, revision = read('audit-report.md'), read('audit-findings.md'), read('revision-request.md')
    if not report or not findings_md:
        sys.exit('audit-report.md and audit-findings.md are required in ' + a.folder)
    findings = parse_findings(findings_md)
    order = {'blocker': 0, 'major': 1, 'minor': 2}
    findings.sort(key=lambda f: (order.get(f['sev'].lower(), 3), f['id']))
    pages_dir = os.path.join(a.folder, a.pages)
    missing = [f['id'] for f in findings if re.match(r'\d+', f['page']) and not page_image(pages_dir, int(re.match(r'\d+', f['page']).group()))]
    body = (f'<section>{md(report)}</section>'
            f'<section class="part"><h1>Findings with the pages they are about</h1>'
            f'<p class="meta">{len(findings)} findings, blockers first. Each card shows the page the finding is about.</p>'
            + ''.join(card(f, pages_dir) for f in findings) + '</section>')
    if revision:
        body += f'<section class="part">{md(revision)}</section>'
    doc = f'<!doctype html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body>{body}</body></html>'
    tmp = os.path.abspath(a.out) + '.html'
    open(tmp, 'w', encoding='utf-8').write(doc)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.goto('file://' + tmp, wait_until='load')
        pg.pdf(path=a.out, format='A4', print_background=True,
               display_header_footer=True, header_template='<span></span>',
               footer_template='<div style="font-size:7pt;color:#888;width:100%;text-align:center"><span class="pageNumber"></span> / <span class="totalPages"></span></div>',
               margin={'top': '16mm', 'bottom': '16mm', 'left': '14mm', 'right': '14mm'})
        b.close()
    os.remove(tmp)
    print(f'{a.out}: {len(findings)} findings' + (f'; no page image for {", ".join(missing)}' if missing else ''))


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Compare an exported .pptx with the slides it was exported from, slide by slide.

  deck_compare.py deck.pptx --canvas canvas/ [--texts texts.json] [--out check/deck]
                            [--shift 2] [--level 50] [--max-px 1500] [--allow-picture-slides]

A deck designed on a canvas (HTML, a design tool) and exported to PowerPoint changes on the way: lines
wrap differently, a font is substituted, a mask or a gradient is dropped, a paragraph goes missing.
This script shows where, so the differences are found by measuring, not by flipping through the file.

--canvas   a folder with one image per slide, in slide order by file name (01.png, 02.png, ...): the
           design as approved.
--texts    optional JSON: a list with one list of paragraphs per slide (or an object keyed by slide
           number). Every paragraph must be found in that slide of the .pptx.

What it does:
  1. Reads the .pptx (it is a zip): slide count, the text of every slide, the fonts every run asks for
     (theme fonts resolved), and slides that are one picture with no text (not editable).
  2. Renders the .pptx with LibreOffice (soffice) and pdftoppm at the canvas size.
  3. Compares each render with its canvas image. A pixel counts as different only when it is outside
     the range of its neighbors within --shift px on the other image by more than --level (0 to 255),
     so a line that moved by a pixel or two is not reported and a line that wrapped is.
  4. Writes, per slide, a side-by-side image and an overlay with the differences marked, into --out,
     and a report (report.md) with the slides ordered by how much they differ.
  5. Reads the size of every text run in points, the unit a reader meets the slide in, and reports how
     much text sits in each size band. With --min-pt, text under that size is listed per slide.
     A size chosen on a pixel canvas is easy to get wrong: 14 px on a 1280 px slide is 10.5 pt.
Exit 1 when the slide count differs, a paragraph is missing, a slide is a picture, a slide differs by
more than --max-px pixels, or (with --min-pt) a slide outside --exempt has text under the floor.
Always look at the side-by-side images of the worst slides yourself.

--min-pt   the reading floor in points (for example 12). Text in the label face may go down to
           --label-pt (for example 10) when --label-font names it.
--exempt   slides allowed under the floor by the brand owner's decision (a legal notice, a team
           slide): numbers and ranges, for example 27 28 33-35. Source lines and footers are text
           too: exempt them by size with --allow-pt (for example 7.5), not by slide.

The render uses the fonts installed on this machine. A font the deck asks for that is not installed is
drawn in a substitute, here and on the reader's computer: the report lists the fonts the deck needs.
What LibreOffice draws is not exactly what PowerPoint draws. Say so when you report, and open the file
in PowerPoint when the person can.

Needs: Pillow; LibreOffice and poppler (pdftoppm) for steps 2 to 4.
"""
import argparse, glob, json, os, re, shutil, subprocess, sys, tempfile, zipfile
from html import unescape


def read_pptx(path):
    z = zipfile.ZipFile(path)
    names = z.namelist()
    pres = z.read('ppt/presentation.xml').decode('utf-8', 'replace')
    rels = z.read('ppt/_rels/presentation.xml.rels').decode('utf-8', 'replace')
    rid = dict(re.findall(r'<Relationship[^>]*Id="([^"]+)"[^>]*Target="([^"]+)"', rels))
    rid.update({a: b for b, a in re.findall(r'<Relationship[^>]*Target="([^"]+)"[^>]*Id="([^"]+)"', rels)})
    order = [rid[r] for r in re.findall(r'<p:sldId [^>]*r:id="([^"]+)"', pres) if r in rid]
    m = re.search(r'<p:sldSz[^>]*cx="(\d+)"[^>]*cy="(\d+)"', pres)
    W, H = (int(m.group(1)), int(m.group(2))) if m else (12192000, 6858000)
    theme = next((z.read(n).decode('utf-8', 'replace') for n in names if re.fullmatch(r'ppt/theme/theme1\.xml', n)), '')
    major = re.search(r'<a:majorFont>.*?<a:latin typeface="([^"]*)"', theme, re.S)
    minor = re.search(r'<a:minorFont>.*?<a:latin typeface="([^"]*)"', theme, re.S)
    tf = {'+mj-lt': major.group(1) if major else '', '+mn-lt': minor.group(1) if minor else ''}
    slides, fonts = [], {}
    for i, target in enumerate(order, 1):
        xml = z.read('ppt/' + target.lstrip('/').replace('ppt/', '')).decode('utf-8', 'replace')
        paras = []
        for p in re.findall(r'<a:p>.*?</a:p>|<a:p [^>]*>.*?</a:p>', xml, re.S):
            t = ''.join(unescape(x) for x in re.findall(r'<a:t>([^<]*)</a:t>', p))
            if t.strip():
                paras.append(t)
        for f in re.findall(r'<a:latin typeface="([^"]+)"', xml):
            f = tf.get(f, f)
            if f:
                fonts.setdefault(f, set()).add(i)
        if re.search(r'<a:t>', xml) and not re.search(r'<a:latin ', xml):
            fonts.setdefault(tf['+mn-lt'] or '(theme body font)', set()).add(i)
        sizes = {}
        for r in re.findall(r'<a:r>.*?</a:r>', xml, re.S):
            sz = re.search(r'<a:rPr[^>]*\bsz="(\d+)"', r)
            t = ''.join(unescape(x) for x in re.findall(r'<a:t>([^<]*)</a:t>', r))
            face = re.search(r'<a:latin typeface="([^"]+)"', r)
            if sz and t.strip():
                key = (int(sz.group(1)) / 100, tf.get(face.group(1), face.group(1)) if face else '')
                sizes[key] = sizes.get(key, 0) + len(t.strip())
        pics = [(int(a), int(b)) for a, b in re.findall(r'<p:pic>.*?<a:ext cx="(\d+)" cy="(\d+)"', xml, re.S)]
        full = any(cx * cy >= 0.9 * W * H for cx, cy in pics)
        slides.append({'n': i, 'paras': paras, 'picture': full and not paras, 'sizes': sizes})
    return slides, fonts, tf


def squash(s):
    return re.sub(r'\s+', '', s).replace(' ', '')


def installed(font):
    if not shutil.which('fc-list'):
        return None
    out = subprocess.run(['fc-list', ':', 'family', 'fullname'], capture_output=True, text=True).stdout.lower()
    return font.lower() in out


def render(pptx, width, tmp):
    soffice = shutil.which('soffice') or shutil.which('libreoffice')
    if not soffice or not shutil.which('pdftoppm'):
        return None
    subprocess.run([soffice, '--headless', '--convert-to', 'pdf', '--outdir', tmp, pptx], capture_output=True, timeout=900,
                   env=dict(os.environ, HOME=os.environ.get('HOME', tmp)))
    pdf = os.path.join(tmp, os.path.splitext(os.path.basename(pptx))[0] + '.pdf')
    if not os.path.exists(pdf):
        return None
    subprocess.run(['pdftoppm', '-png', '-scale-to-x', str(width), '-scale-to-y', '-1', pdf, os.path.join(tmp, 's')], capture_output=True, timeout=900)
    return sorted(glob.glob(os.path.join(tmp, 's-*.png')))


def differ(a, b, shift, level):
    """Mask (mode 1-like L image) of pixels of a outside b's neighborhood range by more than level, both ways."""
    from PIL import ImageChops, ImageFilter
    k = 2 * shift + 1

    def tol(x, y):
        lo, hi = y.filter(ImageFilter.MinFilter(k)), y.filter(ImageFilter.MaxFilter(k))
        return ImageChops.lighter(ImageChops.subtract(lo, x), ImageChops.subtract(x, hi))
    d = ImageChops.lighter(tol(a, b), tol(b, a))
    return d.point(lambda v: 255 if v > level else 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('pptx')
    ap.add_argument('--canvas', required=True)
    ap.add_argument('--texts')
    ap.add_argument('--out', default='check/deck')
    ap.add_argument('--shift', type=int, default=2)
    ap.add_argument('--level', type=int, default=50)
    ap.add_argument('--max-px', type=int, default=1500)
    ap.add_argument('--allow-picture-slides', action='store_true')
    ap.add_argument('--min-pt', type=float)
    ap.add_argument('--label-pt', type=float)
    ap.add_argument('--label-font', default='')
    ap.add_argument('--allow-pt', type=float, nargs='*', default=[])
    ap.add_argument('--exempt', nargs='*', default=[])
    a = ap.parse_args()
    from PIL import Image
    os.makedirs(a.out, exist_ok=True)
    slides, fonts, tf = read_pptx(a.pptx)
    canvas = sorted(f for f in glob.glob(os.path.join(a.canvas, '*')) if f.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')))
    fails, rows = [], []
    if len(canvas) != len(slides):
        fails.append(f'slide count: {len(slides)} in the .pptx, {len(canvas)} canvas images')
    for s in slides:
        if s['picture'] and not a.allow_picture_slides:
            fails.append(f'slide {s["n"]}: one picture and no text; it cannot be edited')
    if a.texts:
        t = json.load(open(a.texts, encoding='utf-8'))
        want = {int(k): v for k, v in t.items()} if isinstance(t, dict) else {i + 1: v for i, v in enumerate(t)}
        total = miss = 0
        for n, paras in sorted(want.items()):
            have = squash(' '.join(slides[n - 1]['paras'])) if n <= len(slides) else ''
            for p in paras:
                total += 1
                if squash(p) and squash(p) not in have:
                    miss += 1
                    fails.append(f'slide {n}: text not found: "{p[:70]}"')
        rows.append(f'Text: {total} paragraphs checked, {miss} missing.')
    need = []
    for f, where in sorted(fonts.items()):
        ok = installed(f)
        need.append(f'- {f}: slides {min(where)} to {max(where)} ({len(where)} slides)' + ('' if ok is None else ('; installed here' if ok else '; NOT installed here: drawn in a substitute')))
    # text sizes in points
    exempt = set()
    for e in a.exempt:
        lo, _, hi = e.partition('-')
        exempt.update(range(int(lo), int(hi or lo) + 1))
    bands, total_c, size_rows = {}, 0, []
    for sl in slides:
        under = 0
        for (pt, face), n in sl['sizes'].items():
            total_c += n
            b = 'under 8' if pt < 8 else '8 to 9.9' if pt < 10 else '10 to 11.9' if pt < 12 else '12 to 13.9' if pt < 14 else '14 and over'
            bands[b] = bands.get(b, 0) + n
            if a.min_pt and pt < a.min_pt and not any(abs(pt - x) < 0.01 for x in a.allow_pt):
                if not (a.label_pt and a.label_font and a.label_font.lower() in face.lower() and pt >= a.label_pt):
                    under += n
        if under:
            size_rows.append((sl['n'], under))
            if sl['n'] not in exempt:
                fails.append(f'slide {sl["n"]}: {under} characters under {a.min_pt:g} pt')
    order = ['under 8', '8 to 9.9', '10 to 11.9', '12 to 13.9', '14 and over']
    size_out = ['', '## Text sizes in points', '', '| Size | Share of all characters |', '|---|---|'] + [f'| {b} pt | {100 * bands.get(b, 0) / max(total_c, 1):.1f}% |' for b in order]
    if a.min_pt:
        size_out += ['', f'Under the floor of {a.min_pt:g} pt' + (f' (labels {a.label_pt:g} pt, sizes always allowed: {", ".join(f"{x:g}" for x in a.allow_pt) or "none"})' if a.label_pt else '') + ':', ''] + \
                    ([f'- slide {n}: {c} characters' + (' (exempt by decision)' if n in exempt else '') for n, c in size_rows] or ['- none'])
    worst = []
    with tempfile.TemporaryDirectory() as tmp:
        w = Image.open(canvas[0]).size[0] if canvas else 1280
        shots = render(os.path.abspath(a.pptx), w, tmp)
        if shots is None:
            rows.append('Render: not run (LibreOffice or pdftoppm not found). The visual comparison was NOT made.')
        else:
            for i, (c, s) in enumerate(zip(canvas, shots), 1):
                A = Image.open(c).convert('RGB')
                B = Image.open(s).convert('RGB').resize(A.size)
                d = differ(A.convert('L'), B.convert('L'), a.shift, a.level)
                px = d.histogram()[255]
                side = Image.new('RGB', (A.width * 2 + 8, A.height), (255, 0, 255))
                side.paste(A, (0, 0))
                side.paste(B, (A.width + 8, 0))
                side.save(os.path.join(a.out, f'side-{i:02d}.jpg'), quality=85)
                ov = B.copy()
                ov.paste((255, 0, 80), mask=d)
                ov.save(os.path.join(a.out, f'diff-{i:02d}.jpg'), quality=85)
                worst.append((px, i, d.getbbox()))
                if px > a.max_px:
                    fails.append(f'slide {i}: {px} pixels differ (limit {a.max_px}); see side-{i:02d}.jpg and diff-{i:02d}.jpg')
            rows.append(f'Render: {len(shots)} slides drawn with LibreOffice and compared at {w} px wide, shift {a.shift} px, level {a.level}.')
    worst.sort(reverse=True)
    out = ['# Deck export check', '', f'{os.path.basename(a.pptx)}: {len(slides)} slides.', ''] + rows + ['', '## Fonts the deck needs', ''] + (need or ['None found.']) + \
          size_out + ['', '## Failures', ''] + ([f'- {f}' for f in fails] or ['None.']) + ['', '## Slides by difference', '', '| Slide | Pixels that differ | Where (left, top, right, bottom) |', '|---|---|---|'] + \
          [f'| {i} | {px} | {bb if bb else ""} |' for px, i, bb in worst] + ['']
    text = '\n'.join(out)
    open(os.path.join(a.out, 'report.md'), 'w', encoding='utf-8').write(text)
    print('\n'.join(out[:12 + len(rows) + len(need) + len(fails)]))
    print(f'{len(slides)} slides, {len(fails)} failures; report: {os.path.join(a.out, "report.md")}')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()

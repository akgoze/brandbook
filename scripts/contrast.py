#!/usr/bin/env python3
"""Contrast between colors: WCAG 2 ratio and APCA Lc (APCA-W3 0.0.98G-4g constants).

Usage:
  contrast.py FG BG                       one pairing, e.g. contrast.py "#050706" "#1BC28A"
  contrast.py --matrix name=#hex ...      every pairing in a palette
  contrast.py --matrix-from brand.json    every pairing of color.palette (or colour.palette) in brand.json
  add --json to print machine-readable output

WCAG: 4.5 text, 3.0 large text and UI boundaries.
APCA: Lc is signed (positive: dark text on light; negative: light text on dark).
      Rough guides: |Lc| 75 body text, 60 interface labels around 16 px medium, 45 large text, 30 non-text.
"""
import argparse, json, sys


def parse(h):
    h = h.strip().lstrip('#')
    if len(h) == 3:
        h = ''.join(c * 2 for c in h)
    if len(h) != 6:
        raise ValueError(f'not a hex color: {h}')
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def wcag_lum(rgb):
    def ch(c):
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def wcag(fg, bg):
    a, b = wcag_lum(parse(fg)), wcag_lum(parse(bg))
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def apca(fg, bg):
    def y(rgb):
        r, g, b = (c / 255 for c in rgb)
        return 0.2126729 * r ** 2.4 + 0.7151522 * g ** 2.4 + 0.0721750 * b ** 2.4

    def clamp(v):
        return v + (0.022 - v) ** 1.414 if v < 0.022 else v

    yt, yb = clamp(y(parse(fg))), clamp(y(parse(bg)))
    if abs(yb - yt) < 0.0005:
        return 0.0
    if yb > yt:  # dark text on light ground
        s = (yb ** 0.56 - yt ** 0.57) * 1.14
        return 0.0 if s < 0.1 else (s - 0.027) * 100
    s = (yb ** 0.65 - yt ** 0.62) * 1.14
    return 0.0 if s > -0.1 else (s + 0.027) * 100


def classify(ratio):
    if ratio >= 4.5:
        return 'text-safe'
    if ratio >= 3.0:
        return 'ui-safe'
    return 'decorative'


def row(fg_name, fg, bg_name, bg):
    r = wcag(fg, bg)
    return {'fg': fg_name, 'fg_hex': fg, 'bg': bg_name, 'bg_hex': bg,
            'wcag': round(r, 2), 'apca': round(apca(fg, bg), 1), 'class': classify(r)}


def palette_from_brand(path):
    data = json.load(open(path, encoding='utf-8'))
    pal = (data.get('color') or data.get('colour') or {}).get('palette', [])
    out = {}
    for c in pal:
        if isinstance(c, dict) and 'hex' in c:
            out[c.get('name', c['hex'])] = c['hex']
    if not out:
        sys.exit('no color.palette (or colour.palette) entries with "name" and "hex" found in ' + path)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('pair', nargs='*', help='FG BG')
    ap.add_argument('--matrix', nargs='+', metavar='name=#hex')
    ap.add_argument('--matrix-from', metavar='brand.json')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()

    if a.matrix or a.matrix_from:
        pal = palette_from_brand(a.matrix_from) if a.matrix_from else dict(p.split('=', 1) for p in a.matrix)
        rows = [row(n1, h1, n2, h2) for n1, h1 in pal.items() for n2, h2 in pal.items() if n1 != n2]
    elif len(a.pair) == 2:
        rows = [row(a.pair[0], a.pair[0], a.pair[1], a.pair[1])]
    else:
        ap.error('give FG BG, or --matrix, or --matrix-from')

    if a.json:
        print(json.dumps(rows, indent=1))
        return
    w = max(len(r['fg']) for r in rows)
    v = max(len(r['bg']) for r in rows)
    print(f"{'text / element':<{w}}  {'on ground':<{v}}  {'WCAG':>6}  {'APCA Lc':>7}  class")
    for r in rows:
        print(f"{r['fg']:<{w}}  {r['bg']:<{v}}  {r['wcag']:>5.2f}:1  {r['apca']:>7.1f}  {r['class']}")


if __name__ == '__main__':
    main()

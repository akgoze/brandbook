"""Tests for the script fixes in v1.4.1, v1.4.2 and v1.4.3, and for setup_check.py. Run from the repository root:

  python -m unittest discover tests

The tests that render pages need Playwright with Chromium; they are skipped without it.
The audit PDF test also needs the markdown package (pip install markdown).
"""
import json, os, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'scripts')
FIX = os.path.join(ROOT, 'tests', 'fixtures')
sys.path.insert(0, SCRIPTS)

try:
    from playwright.sync_api import sync_playwright  # noqa: F401
    HAVE_PW = True
except ImportError:
    HAVE_PW = False
try:
    import markdown  # noqa: F401
    HAVE_MD = True
except ImportError:
    HAVE_MD = False


def run(script, *args):
    return subprocess.run([sys.executable, os.path.join(SCRIPTS, script), *args],
                          capture_output=True, text=True, timeout=180)


class Checksums(unittest.TestCase):
    def test_dot_slash_paths_match(self):
        r = run('checksums.py', 'verify', os.path.join(FIX, 'checksums'),
                '--file', os.path.join(FIX, 'checksums-dot-slash.txt'))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('2 of 2 files unchanged', r.stdout)
        self.assertNotIn('NEW', r.stdout)
        self.assertNotIn('MISSING', r.stdout)

    def test_superseded_entries_are_skipped(self):
        r = run('checksums.py', 'verify', os.path.join(FIX, 'checksums'),
                '--file', os.path.join(FIX, 'checksums-superseded.txt'))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('2 of 2 files unchanged; 1 recorded entries under _superseded/ skipped', r.stdout)
        self.assertNotIn('MISSING', r.stdout)

    def test_change_is_still_found(self):
        tmp = tempfile.mkdtemp()
        try:
            folder = os.path.join(tmp, 'logo')
            shutil.copytree(os.path.join(FIX, 'checksums'), folder)
            with open(os.path.join(folder, 'sub', 'lockup.svg'), 'a') as fh:
                fh.write('changed\n')
            r = run('checksums.py', 'verify', folder, '--file', os.path.join(FIX, 'checksums-dot-slash.txt'))
            self.assertEqual(r.returncode, 1)
            self.assertIn('CHANGED  sub/lockup.svg', r.stdout)
        finally:
            shutil.rmtree(tmp)

    def test_empty_list_is_not_a_pass(self):
        tmp = tempfile.mkdtemp()
        try:
            empty = os.path.join(tmp, 'empty.txt')
            open(empty, 'w').close()
            r = run('checksums.py', 'verify', os.path.join(FIX, 'checksums'), '--file', empty)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn('nothing was verified', r.stderr)
        finally:
            shutil.rmtree(tmp)


class SetupCheck(unittest.TestCase):
    def test_missing_package_and_tool_are_found(self):
        import setup_check
        self.assertEqual(setup_check.missing_packages([('json', 'json', ''), ('no_such_module_bb', 'nope', '')]),
                         [('no_such_module_bb', 'nope', '')])
        self.assertEqual(setup_check.missing_tools([('no-such-tool-bb', '')]), [('no-such-tool-bb', '')])

    def test_requirements_file_lists_every_package(self):
        import setup_check
        with open(os.path.join(ROOT, 'requirements.txt')) as fh:
            listed = {line.strip().lower() for line in fh if line.strip() and not line.startswith('#')}
        self.assertEqual(listed, {p[1] for p in setup_check.PACKAGES})

    def test_package_lists_match_the_imports(self):
        """Every package a script imports is listed for that script, and no list names a script that does not import it."""
        import ast, importlib.util, sysconfig
        import setup_check
        std = sysconfig.get_paths()['stdlib']

        def is_std(m):
            if m in sys.builtin_module_names:
                return True
            spec = importlib.util.find_spec(m)
            return bool(spec and spec.origin and (spec.origin in ('built-in', 'frozen') or
                                                  (spec.origin.startswith(std) and 'site-packages' not in spec.origin)))

        local = {f[:-3] for f in os.listdir(SCRIPTS) if f.endswith('.py')}
        listed = {imp: {x.strip() for x in used.split(',')} for imp, _, used in setup_check.PACKAGES}
        for f in sorted(os.listdir(SCRIPTS)):
            name = f[:-3]
            if not f.endswith('.py') or name == 'setup_check':
                continue
            with open(os.path.join(SCRIPTS, f), encoding='utf-8') as fh:
                tree = ast.parse(fh.read())
            mods = set()
            for n in ast.walk(tree):
                if isinstance(n, ast.Import):
                    mods |= {x.name.split('.')[0] for x in n.names}
                elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
                    mods.add(n.module.split('.')[0])
            imported = {m for m in mods if m not in local and not is_std(m)}
            for m in imported:
                self.assertIn(m, listed, f'{f} imports {m}, which setup_check.PACKAGES does not name')
                self.assertIn(name, listed[m], f'{f} imports {m}, but the {m} entry does not list {name}')
            for m, users in listed.items():
                if name in users:
                    self.assertIn(m, imported, f'the {m} entry lists {name}, which does not import it')

    def test_missing_poppler_fails_with_install_command(self):
        tmp = tempfile.mkdtemp()  # an empty folder as PATH: no pdftoppm on it
        try:
            out = os.path.join(tmp, 'setup.json')
            r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'setup_check.py'), '--json', out],
                               capture_output=True, text=True, timeout=180, env={**os.environ, 'PATH': tmp})
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn('MISSING  pdftoppm from poppler', r.stdout)
            self.assertIn('To install what is missing, run:', r.stdout)
            with open(out) as fh:
                self.assertEqual(json.load(fh)['missing_tools'], ['pdftoppm'])
        finally:
            shutil.rmtree(tmp)


class Contrast(unittest.TestCase):
    def test_colour_key(self):
        r = run('contrast.py', '--matrix-from', os.path.join(FIX, 'brand-colour.json'), '--json')
        self.assertEqual(r.returncode, 0, r.stderr)
        rows = json.loads(r.stdout)
        self.assertEqual({(x['fg'], x['bg']) for x in rows}, {('Ink', 'Paper'), ('Paper', 'Ink')})


class ChartCheck(unittest.TestCase):
    def test_untagged_svg_is_not_run(self):
        r = run('chart_check.py', os.path.join(FIX, 'charts-untagged.html'))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn('NOT RUN', r.stderr)
        self.assertIn('none carries data-chart', r.stderr)

    def test_wrong_use_chart_is_skipped(self):
        r = run('chart_check.py', os.path.join(FIX, 'charts-wrong-use.html'))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('1 charts read; 1 wrong-use or off-system charts skipped', r.stdout)

    def test_palette_from_colour_key(self):
        r = run('chart_check.py', os.path.join(FIX, 'charts-wrong-use.html'), '--brand', os.path.join(FIX, 'brand-chart-slots.json'))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn('NOT CHECKED', r.stdout)

    def test_palette_not_checked_is_said(self):
        r = run('chart_check.py', os.path.join(FIX, 'charts-wrong-use.html'), '--brand', os.path.join(FIX, 'brand-colour.json'))
        self.assertIn('NOT CHECKED: palette on dark', r.stdout)

    def test_tagged_chart_is_read(self):
        r = run('chart_check.py', os.path.join(FIX, 'charts-tagged.html'))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('1 charts read', r.stdout)

    def test_recorded_exception_passes(self):
        r = run('chart_check.py', os.path.join(FIX, 'charts-exception.html'), '--brand', os.path.join(FIX, 'brand-chart-exceptions.json'))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('Exception used: Orange #CC7722 (sample, page 7)', r.stdout)
        self.assertIn('0 failures', r.stdout)

    def test_unrecorded_color_still_fails(self):
        r = run('chart_check.py', os.path.join(FIX, 'charts-exception.html'), '--brand', os.path.join(FIX, 'brand-chart-slots.json'))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn('entity: series "total" is drawn in 2 colors', r.stdout)
        self.assertNotIn('Exception used', r.stdout)


@unittest.skipUnless(HAVE_PW, 'playwright is not installed')
class LayoutCheck(unittest.TestCase):
    def test_no_page_is_not_run(self):
        r = run('layout_check.py', os.path.join(FIX, 'pages-section.html'), '--widths', '1280')
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn('NOT RUN', r.stdout)
        self.assertIn("'[data-page]'", r.stderr)
        self.assertNotIn('0 failures', r.stdout)

    def test_pages_option(self):
        r = run('layout_check.py', os.path.join(FIX, 'pages-section.html'), '--widths', '1280', '--pages', 'section.page')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('2 pages, 0 failures', r.stdout)
        self.assertIn('1 data-lead', r.stdout)
        self.assertIn('rule 2 not checked', r.stdout)


    def test_clipped_elements_are_not_overflow(self):
        r = run('layout_check.py', os.path.join(FIX, 'layout-clipped.html'), '--widths', '1280')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('1 pages, 0 failures', r.stdout)

    def test_caption_row_is_not_a_blank_band(self):
        r = run('layout_check.py', os.path.join(FIX, 'layout-stage-caption.html'), '--widths', '1280')
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertNotIn('page 1 ', r.stdout)
        self.assertIn('blank band of 40 px at the bottom', r.stdout)
        self.assertIn('1 failures', r.stdout)

    def test_stage_with_its_own_frame_has_no_band(self):
        r = run('layout_check.py', os.path.join(FIX, 'layout-stage-own-frame.html'), '--widths', '1280')
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertNotIn('page 1 ', r.stdout)
        self.assertIn('page 2 ', r.stdout)
        self.assertIn('2 failures', r.stdout)

    def test_svg_named_by_its_class(self):
        r = run('layout_check.py', os.path.join(FIX, 'layout-overflow-svg.html'), '--widths', '1280')
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn('<svg.chart> runs', r.stdout)
        self.assertNotIn('[object', r.stdout)


@unittest.skipUnless(HAVE_PW, 'playwright is not installed')
class SystemCheck(unittest.TestCase):
    def test_no_size_tokens_says_not_checked(self):
        r = run('system_check.py', os.path.join(FIX, 'system-no-sizes.html'),
                '--tokens', os.path.join(FIX, 'tokens-no-sizes.css'))
        self.assertIn('NOT CHECKED: font sizes against a scale', r.stdout)
        self.assertIn('0 sizes', r.stdout)

    def test_wrong_use_tile_is_skipped(self):
        r = run('system_check.py', os.path.join(FIX, 'system-wrong-use.html'),
                '--brand', os.path.join(FIX, 'brand-colour.json'))
        self.assertIn('inside wrong-use tiles or data-off-system skipped', r.stdout)
        self.assertNotIn('255, 0, 255', r.stdout)

    def test_component_token_is_not_failed(self):
        r = run('system_check.py', os.path.join(FIX, 'system-component.html'), '--tokens', os.path.join(FIX, 'tokens-component.css'),
                '--brand', os.path.join(FIX, 'brand-component.json'))
        self.assertIn('2 values match a component token (not failed)', r.stdout)
        self.assertIn('20px  --tile-inset', r.stdout)
        self.assertIn('10px  --chip-gap', r.stdout)
        self.assertIn('spacing not on the scale: 1 values', r.stdout)
        self.assertIn('13px', r.stdout)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)

    def test_two_versions_fail(self):
        r = run('system_check.py', os.path.join(FIX, 'system-versions.html'), '--tokens', os.path.join(FIX, 'tokens-component.css'))
        self.assertIn('version: the book states 2 versions; most pages say 2.0 (3 pages)', r.stdout)
        self.assertIn('1.9        pages 4', r.stdout)
        self.assertNotIn('0.9', r.stdout)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)

    def test_no_version_says_not_checked(self):
        r = run('system_check.py', os.path.join(FIX, 'system-no-sizes.html'), '--tokens', os.path.join(FIX, 'tokens-no-sizes.css'))
        self.assertIn('NOT CHECKED: version', r.stdout)

    def test_custom_property_collision_fails(self):
        r = run('system_check.py', os.path.join(FIX, 'system-collision.html'), '--tokens', os.path.join(FIX, 'tokens-collision.css'))
        self.assertIn('custom properties declared with two kinds: 1', r.stdout)
        self.assertIn('--marker: color and length', r.stdout)
        self.assertIn('tokens-collision.css:2', r.stdout)
        self.assertIn('system-collision.html <style>:5', r.stdout)
        self.assertNotIn('--gap-x', r.stdout)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)


class SystemGuards(unittest.TestCase):
    """The parts of the two guards that need no browser."""

    def test_kinds(self):
        import system_check as sc
        self.assertEqual(sc.kind_of('6px'), 'length')
        self.assertEqual(sc.kind_of('#3366998C'), 'color')
        self.assertEqual(sc.kind_of('rgba(0, 0, 0, .5)'), 'color')
        self.assertEqual(sc.kind_of('240ms'), 'duration')
        self.assertEqual(sc.kind_of('1.5'), 'number')
        self.assertIsNone(sc.kind_of('var(--a)'))
        self.assertIsNone(sc.kind_of('calc(var(--a) / 2)'))

    def test_collisions_from_sources(self):
        import system_check as sc
        found = sc.prop_collisions([('a.css', ':root{--x:4px;--y:#fff}', 1), ('b.css', '.k{--x:red;--y:#000}', 1)])
        self.assertEqual([c['name'] for c in found], ['--x'])

    def test_version_minority(self):
        import system_check as sc
        hits = [{'page': p, 'version': v} for p, v in (('1', '3.1'), ('2', '3.1'), ('3', '3.0'), ('4', '3.1'))]
        _, main, minor = sc.version_report(hits)
        self.assertEqual(main, '3.1')
        self.assertEqual(minor, {'3.0': ['3']})


@unittest.skipUnless(HAVE_PW, 'playwright is not installed')
class EmbeddedPages(unittest.TestCase):
    def test_system_check_reads_embedded_page_once(self):
        r = run('system_check.py', os.path.join(FIX, 'embed-defect.html'), '--tokens', os.path.join(FIX, 'tokens-embed.css'))
        self.assertIn('1 embedded pages read, each once (embedded 2 times in all), 1 inside wrong-use examples or data-off-system skipped', r.stdout)
        self.assertIn('13px', r.stdout)
        self.assertIn('pages 3, 4 > embed/specimen-low.html', r.stdout)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)

    def test_system_check_clean_embedded_page(self):
        r = run('system_check.py', os.path.join(FIX, 'embed-clean.html'), '--tokens', os.path.join(FIX, 'tokens-embed.css'))
        self.assertIn('1 embedded pages read', r.stdout)
        self.assertIn('all values are in the system', r.stdout)

    def test_contrast_reads_embedded_page(self):
        r = run('text_contrast.py', os.path.join(FIX, 'embed-defect.html'))
        self.assertIn('page 3, 4 > embed/specimen-low.html: floor: #111111 at 25% on #FAFAFA', r.stdout)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)

    def test_contrast_clean_embedded_page(self):
        r = run('text_contrast.py', os.path.join(FIX, 'embed-clean.html'))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('1 embedded pages read', r.stdout)


@unittest.skipUnless(HAVE_PW, 'playwright is not installed')
class TextContrast(unittest.TestCase):
    def test_defects_are_found(self):
        r = run('text_contrast.py', os.path.join(FIX, 'contrast-defect.html'), '--brand', os.path.join(FIX, 'brand-contrast.json'))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn('floor: #111111 at 40% on #FAFAFA (body): 2.60:1', r.stdout)
        self.assertIn('never: #2A9D8F on #FAFAFA', r.stdout)
        self.assertIn('page 1: gradient: 1 text', r.stdout)
        self.assertIn('1 inside wrong-use examples or data-off-system skipped', r.stdout)
        self.assertNotIn('#EEEEEE', r.stdout)

    def test_clean_page_passes(self):
        r = run('text_contrast.py', os.path.join(FIX, 'contrast-clean.html'), '--brand', os.path.join(FIX, 'brand-contrast.json'))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('2 texts read, 2 measured', r.stdout)

    def test_no_text_is_not_run(self):
        r = run('text_contrast.py', os.path.join(FIX, 'contrast-empty.html'))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn('NOT RUN: no rendered text read', r.stderr)


class RulesRecord(unittest.TestCase):
    def test_page_says_more_and_token_differs(self):
        r = run('rules_check.py', os.path.join(FIX, 'brand-record.json'), os.path.join(FIX, 'record-defect.html'))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn('type.caps: the page says more than the record (page 2). Record: "Headlines are never set in capitals." '
                      'Page: "Headlines are never set in capitals, except in the masthead."', r.stdout)
        self.assertIn('--quick: the record says 150ms (motion.tokens[0]), the book declares 200ms (record-defect.html <style>:3)', r.stdout)
        self.assertNotIn('--gutter', r.stdout.split('## Proposals')[0])  # the @media override is not compared
        self.assertNotIn('logo.min: the page says more', r.stdout)  # a second sentence is not an addition

    def test_clean_record(self):
        r = run('rules_check.py', os.path.join(FIX, 'brand-record.json'), os.path.join(FIX, 'record-clean.html'))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('tokens: 3 recorded with a value, 3 root declarations of them in the book compared', r.stdout)

    def test_mapping(self):
        import rules_check as rc
        rec = rc.recorded_tokens({'tokens': {'--a': '1px'}, 'x': [{'name': '--b', 'hex': '#ABC'}, {'token': 'palette.c', 'hex': '#000000'},
                                                                   {'name': '--d', 'value': 8}, {'name': '--e', 'px': 4}]})
        self.assertEqual(sorted(rec), ['--a', '--b', '--e'])
        self.assertEqual(rec['--e'][0], '4px')
        self.assertEqual(rc.norm_value('#ABC'), '#aabbcc')
        self.assertEqual([d[0] for d in rc.root_declarations(':root{--a:1px}.k{--a:2px}@media print{:root{--a:3px}}html{--b:0}')], ['--a', '--b'])


@unittest.skipUnless(HAVE_PW and HAVE_MD, 'playwright or markdown is not installed')
class AuditPdfHighlight(unittest.TestCase):
    """The red box dims the page image around it; it must not dim the card's text."""

    def test_text_stays_black(self):
        import audit_pdf
        from playwright.sync_api import sync_playwright
        tmp = tempfile.mkdtemp()
        try:
            pages = os.path.join(tmp, 'pages')
            os.makedirs(pages)
            with sync_playwright() as p:
                b = p.chromium.launch()
                pg = b.new_page(viewport={'width': 800, 'height': 500})
                pg.set_content('<body style="margin:0;background:#3a6ea5"></body>')
                pg.screenshot(path=os.path.join(pages, 'p001.png'))
                with open(os.path.join(FIX, 'audit', 'audit-findings.md'), encoding='utf-8') as fh:
                    findings = audit_pdf.parse_findings(fh.read())
                cards = ''.join(audit_pdf.card(f, pages) for f in findings)
                pg.set_viewport_size({'width': 700, 'height': 2400})
                pg.set_content(f'<style>{audit_pdf.CSS}</style>{cards}')
                for i in range(len(findings)):
                    shot = pg.locator('.shot').nth(i)
                    self.assertEqual(shot.evaluate('e => getComputedStyle(e).overflow'), 'hidden')
                    # the evidence and fix text under the image: its darkest pixel must be near black
                    label = pg.locator('.card').nth(i).locator('.lab').first
                    png = label.screenshot()
                    self.assertLess(darkest(png), 120, f'card {i + 1}: label text is washed out')
                    fix = pg.locator('.card').nth(i).locator('p').last
                    self.assertLess(darkest(fix.screenshot()), 40, f'card {i + 1}: fix text is washed out')
                b.close()
        finally:
            shutil.rmtree(tmp)


def darkest(png_bytes):
    """Lowest channel value in a PNG, decoded with the standard library only."""
    import struct, zlib
    data, pos, idat, w = png_bytes, 8, b'', 0
    while pos < len(data):
        n, kind = struct.unpack('>I4s', data[pos:pos + 8])
        chunk = data[pos + 8:pos + 8 + n]
        if kind == b'IHDR':
            w, h, depth, ctype = struct.unpack('>IIBB', chunk[:10])
            bpp = {2: 3, 6: 4}[ctype]
        elif kind == b'IDAT':
            idat += chunk
        pos += 12 + n
    raw, stride, prev, low = zlib.decompress(idat), w * bpp, None, 255
    for y in range(h):
        f, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for x in range(stride):
            a = line[x - bpp] if x >= bpp else 0
            up = prev[x] if prev else 0
            c = prev[x - bpp] if prev and x >= bpp else 0
            if f == 1:
                line[x] = (line[x] + a) & 255
            elif f == 2:
                line[x] = (line[x] + up) & 255
            elif f == 3:
                line[x] = (line[x] + (a + up) // 2) & 255
            elif f == 4:
                pa, pb, pc = abs(up - c), abs(a - c), abs(a + up - 2 * c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else up if pb <= pc else c)) & 255
        prev = line
        for x in range(0, stride, bpp):
            low = min(low, line[x], line[x + 1], line[x + 2])
    return low


if __name__ == '__main__':
    unittest.main()

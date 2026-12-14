#!/usr/bin/env python3
"""Check that everything the other scripts need is installed, before the first run.

  setup_check.py [--json out.json]

Looks for the Python packages in requirements.txt, the Chromium build Playwright drives,
and pdftoppm from poppler. Prints one line per requirement (OK or MISSING, with the
scripts that need it), then the commands that install whatever is missing. Exit 0 when
nothing is missing, 1 otherwise.

Installing a skill with `npx skills add` copies its files only: it never runs pip,
so a fresh install fails here until the commands it prints have been run.
"""
import argparse, importlib.util, json, os, shutil, sys

# (import name, pip name, scripts that import it). tests/test_scripts.py fails when a script imports a
# package that is not listed here, or when a list names a script that does not import it.
PACKAGES = [
    ('playwright', 'playwright', 'layout_check, system_check, text_contrast, claims_check, direction_board, '
                                 'logo_inspect, place_logo, audit_pdf, share_package'),
    ('cv2', 'opencv-python', 'place_logo, audit_pdf'),
    ('numpy', 'numpy', 'logo_inspect, place_logo'),
    ('PIL', 'pillow', 'logo_inspect, deck_compare'),
    ('markdown', 'markdown', 'audit_pdf'),
]
# (command, scripts that need it)
TOOLS = [
    ('pdftoppm', 'pdf_pages, deck_compare'),
]


def missing_packages(packages):
    return [p for p in packages if importlib.util.find_spec(p[0]) is None]


def missing_tools(tools):
    return [t for t in tools if shutil.which(t[0]) is None]


def chromium_installed():
    """True when Playwright's own Chromium is on disk; None when Playwright itself is missing."""
    if importlib.util.find_spec('playwright') is None:
        return None
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            return os.path.exists(p.chromium.executable_path)
    except Exception:
        return False


def poppler_command():
    if sys.platform == 'darwin':
        return 'brew install poppler'
    if sys.platform.startswith('linux'):
        return 'sudo apt-get install poppler-utils   # or your distribution\'s poppler package'
    return 'conda install -c conda-forge poppler   # or add a poppler build\'s bin folder to PATH'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--json', help='also write the result to this file')
    a = ap.parse_args()

    pk = missing_packages(PACKAGES)
    tl = missing_tools(TOOLS)
    chromium = chromium_installed()

    for name, pip, used in PACKAGES:
        state = 'MISSING' if any(p[0] == name for p in pk) else 'OK     '
        print(f'{state}  python package {pip}  (used by {used})')
    if chromium is not None:
        print(f'{"OK     " if chromium else "MISSING"}  Chromium for Playwright  (used by the scripts that need playwright)')
    for cmd, used in TOOLS:
        state = 'MISSING' if any(t[0] == cmd for t in tl) else 'OK     '
        print(f'{state}  {cmd} from poppler  (used by {used})')

    commands = []
    if pk:
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        commands.append(f'{sys.executable} -m pip install -r "{os.path.join(here, "requirements.txt")}"')
    if chromium is not True:
        commands.append(f'{sys.executable} -m playwright install chromium')
    if tl:
        commands.append(poppler_command())

    if commands:
        print('\nTo install what is missing, run:')
        for c in commands:
            print(f'  {c}')
    else:
        print('\nEverything the scripts need is installed.')

    if a.json:
        with open(a.json, 'w') as fh:
            json.dump({'missing_packages': [p[1] for p in pk],
                       'chromium': chromium,
                       'missing_tools': [t[0] for t in tl],
                       'commands': commands}, fh, indent=2)
    sys.exit(1 if commands else 0)


if __name__ == '__main__':
    main()

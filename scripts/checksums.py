#!/usr/bin/env python3
"""Record and verify SHA-256 checksums of source files (normally the logo folder).

  checksums.py create <folder> [--out FILE]   write FILE (default <folder>/CHECKSUMS.txt)
  checksums.py verify <folder> [--file FILE]  compare; exit 1 if anything changed, was added or removed

Files inside a folder named _superseded and the checksum file itself are ignored, on disk and in the
recorded list alike; verify says how many recorded entries it skipped.
Paths are compared in one form on both sides: "./logo.svg", "logo.svg" and "sub\\logo.svg" written
by another tool (sha256sum, shasum, Windows) all match the file they name. A "*" binary-mode marker is
accepted.
"""
import argparse, hashlib, os, posixpath, re, sys

LINE = re.compile(r'^([0-9a-fA-F]{64})\s+\*?(.+?)\s*$')


def norm(rel):
    """One spelling for a relative path: forward slashes, no leading ./, no doubled separators."""
    rel = rel.strip().replace('\\', '/')
    rel = posixpath.normpath(rel)
    while rel.startswith('./'):
        rel = rel[2:]
    return rel


def walk(folder, skip):
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d != '_superseded' and not d.startswith('.'))
        for f in sorted(files):
            p = os.path.join(root, f)
            if f.startswith('.') or os.path.abspath(p) == os.path.abspath(skip):
                continue
            yield norm(os.path.relpath(p, folder)), p


def digest(p):
    h = hashlib.sha256()
    with open(p, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b''):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('mode', choices=['create', 'verify'])
    ap.add_argument('folder')
    ap.add_argument('--out')
    ap.add_argument('--file')
    a = ap.parse_args()
    path = a.out or a.file or os.path.join(a.folder, 'CHECKSUMS.txt')

    current = {rel: digest(p) for rel, p in walk(a.folder, path)}
    if a.mode == 'create':
        with open(path, 'w', encoding='utf-8') as fh:
            for rel, d in current.items():
                fh.write(f'{d}  {rel}\n')
        print(f'{len(current)} files recorded in {path}')
        return

    recorded, skipped = {}, 0
    for n, line in enumerate(open(path, encoding='utf-8'), 1):
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        m = LINE.match(line.rstrip('\n'))
        if not m:
            sys.exit(f'{path}, line {n}: not "<sha256>  <path>": {line.strip()[:60]}')
        rel = norm(m.group(2))
        if '_superseded' in rel.split('/'):
            skipped += 1
            continue
        recorded[rel] = m.group(1).lower()
    if not recorded:
        sys.exit(f'{path} lists no files: nothing was verified')
    changed = [r for r in recorded if r in current and current[r] != recorded[r]]
    missing = [r for r in recorded if r not in current]
    added = [r for r in current if r not in recorded]
    ok = len(recorded) - len(changed) - len(missing)
    print(f'{ok} of {len(recorded)} files unchanged'
          + (f'; {skipped} recorded entries under _superseded/ skipped' if skipped else ''))
    for label, items in (('CHANGED', changed), ('MISSING', missing), ('NEW', added)):
        for r in items:
            print(f'{label}  {r}')
    sys.exit(1 if changed or missing else 0)


if __name__ == '__main__':
    main()

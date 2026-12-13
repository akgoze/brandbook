#!/usr/bin/env python3
"""Check that every restriction the book prints has an owner, and that proposals are shown as proposals.

  rules_check.py brand.json [guidelines.html] [--md check/rules.md]

A guideline prints restrictions: bans, limits, wrong-use tiles. Each one is either a decision of the
person who owns the brand, a consequence of a measurement, a statement in a source the brand supplied,
or a proposal (a default of this skill, or your own suggestion). Only the first three are rules. A
proposal that is printed as a rule tells every later reader that the brand decided something it never
decided.

brand.json records them in `rules` (a list):
  {"id": "charts.two-axes", "rule": "No chart has two y-axes", "chapter": "09",
   "source": "decided" | "measured" | "source" | "proposed",
   "by": "<name or role>", "date": "YYYY-MM-DD",          required when source is decided
   "evidence": "<file, page or check report>"}            required when source is measured or source

Checks on brand.json:
  - every entry has id, rule and a source from the four above; ids are unique
  - decided needs by and date; measured and source need evidence
Checks on the book (when an HTML file is given):
  - every wrong-use tile (.tile inside a .wrong page or a [data-wrong] element) carries data-rule="<id>"
  - every data-rule id exists in brand.json
  - a proposed rule is never shown as wrong use, and appears only inside an element marked
    data-proposed (a page or a block that prints the word PROPOSED)
Prints the proposals still open, so they can be shown to the person in one round.
Exit 1 when any check fails.
"""
import argparse, json, re, sys
from html.parser import HTMLParser

SOURCES = ('decided', 'measured', 'source', 'proposed')
VOID = {'br', 'img', 'hr', 'meta', 'link', 'input', 'source', 'area', 'col', 'embed', 'wbr', 'base', 'track', 'param'}


class Book(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.uses, self.bare, self.page = [], [], [], '?'

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = (a.get('class') or '').split()
        if 'data-page' in a:
            self.page = a['data-page'] or '?'
        wrong = 'wrong' in cls or 'data-wrong' in a or any(f['wrong'] for f in self.stack)
        proposed = 'data-proposed' in a or any(f['proposed'] for f in self.stack)
        if 'data-rule' in a:
            self.uses.append({'id': a['data-rule'], 'page': self.page, 'wrong': wrong, 'proposed': proposed, 'line': self.getpos()[0]})
        elif 'tile' in cls and wrong:
            self.bare.append({'page': self.page, 'line': self.getpos()[0]})
        if tag not in VOID:
            self.stack.append({'tag': tag, 'wrong': wrong, 'proposed': proposed})

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i]['tag'] == tag:
                del self.stack[i:]
                break


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('brand')
    ap.add_argument('html', nargs='?')
    ap.add_argument('--md')
    a = ap.parse_args()
    b = json.load(open(a.brand, encoding='utf-8'))
    rules = b.get('rules')
    fails, notes = [], []
    if not isinstance(rules, list) or not rules:
        sys.exit('no rules list in ' + a.brand + ': record every restriction the book prints, with its source')
    by_id = {}
    for i, r in enumerate(rules):
        rid = r.get('id') or f'(entry {i + 1})'
        if not r.get('id') or not r.get('rule'):
            fails.append(f'{rid}: needs id and rule')
        if rid in by_id:
            fails.append(f'{rid}: id used twice')
        by_id[rid] = r
        src = r.get('source')
        if src not in SOURCES:
            fails.append(f'{rid}: source must be one of {", ".join(SOURCES)}')
        elif src == 'decided':
            if not r.get('by'):
                fails.append(f'{rid}: decided, but by whom is not recorded')
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', str(r.get('date') or '')):
                fails.append(f'{rid}: decided, but the date (YYYY-MM-DD) is not recorded')
        elif src in ('measured', 'source') and not r.get('evidence'):
            fails.append(f'{rid}: {src}, but no evidence (file, page or check report) is recorded')
    if a.html:
        bk = Book()
        bk.feed(open(a.html, encoding='utf-8').read())
        for t in bk.bare:
            fails.append(f'page {t["page"]} (line {t["line"]}): a wrong-use tile without data-rule')
        for u in bk.uses:
            r = by_id.get(u['id'])
            where = f'page {u["page"]} (line {u["line"]})'
            if not r:
                fails.append(f'{where}: data-rule="{u["id"]}" is not in brand.json')
            elif r.get('source') == 'proposed':
                if u['wrong']:
                    fails.append(f'{where}: "{u["id"]}" is a proposal, shown as wrong use')
                elif not u['proposed']:
                    fails.append(f'{where}: "{u["id"]}" is a proposal, printed outside a data-proposed block')
        used = {u['id'] for u in bk.uses}
        for rid, r in by_id.items():
            if rid not in used and r.get('source') != 'proposed':
                notes.append(f'{rid}: recorded, not shown in the book')
    count = {s: sum(1 for r in rules if r.get('source') == s) for s in SOURCES}
    open_props = [r for r in rules if r.get('source') == 'proposed']
    out = ['# Rules and proposals', '', ' · '.join(f'{count[s]} {s}' for s in SOURCES), '']
    out += ['## Failures', ''] + ([f'- {f}' for f in fails] or ['None.']) + ['']
    out += ['## Proposals to show the person', ''] + ([f'- {r.get("id")}: {r.get("rule")}' for r in open_props] or ['None.']) + ['']
    if notes:
        out += ['## Notes', ''] + [f'- {n}' for n in notes] + ['']
    text = '\n'.join(out)
    if a.md:
        open(a.md, 'w', encoding='utf-8').write(text)
    print(text)
    print(f'{len(fails)} failures, {len(open_props)} open proposals')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()

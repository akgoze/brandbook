#!/usr/bin/env python3
"""Check that every restriction the book prints has an owner, and that proposals are shown as proposals.

  rules_check.py brand.json [guidelines.html] [--tokens tokens.css] [--md check/rules.md]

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
  - the page says more than the record: a rule that records the page it is printed on ("page": "12",
    matched with data-page) and whose text appears there only as the start of a longer sentence
    (the page adds an exception or a condition the record lacks). Both sentences are printed.
    A rule whose text is not on its page at all is counted in a note, not failed.
  - a token value the record and the book disagree on: brand.json records a custom property with a
    value, and a stylesheet of the book declares the same property at the root with another value.
    Both values and both places are printed.

Which brand.json values are tokens. Only these are compared; nothing else is mapped by guessing:
  - "tokens": {"--name": "value", ...} at the top level
  - any object, anywhere, whose "name" or "token" is a custom property name (starts with --) and
    that holds the value in "value", "hex" or "px" (for example motion.tokens, spacing.tokens)
A palette entry whose "token" is not a custom property name (palette.ink, say) is not mapped.
The book's declarations are read from --tokens, the stylesheets the book links and its <style>
blocks; only declarations at the root (:root, html, body, outside @media and other at-rules) are
compared, because a declaration on another selector is a scoped override (a light mode, a tile)
the record does not cover. Values are compared after lowercasing, collapsing spaces and expanding
#abc to #aabbcc.
Prints the proposals still open, so they can be shown to the person in one round.
Exit 1 when any check fails.
"""
import argparse, json, os, re, sys
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from system_check import css_sources  # noqa: E402

SOURCES = ('decided', 'measured', 'source', 'proposed')
VOID = {'br', 'img', 'hr', 'meta', 'link', 'input', 'source', 'area', 'col', 'embed', 'wbr', 'base', 'track', 'param'}


BLOCK = {'p', 'div', 'section', 'article', 'li', 'ul', 'ol', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'td', 'th', 'tr',
         'table', 'figcaption', 'figure', 'blockquote', 'header', 'footer', 'main', 'aside', 'dt', 'dd', 'br', 'hr'}


class Book(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.uses, self.bare, self.page = [], [], [], '?'
        self.text = {}  # page -> text, blocks separated by newlines
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = (a.get('class') or '').split()
        if 'data-page' in a:
            self.page = a['data-page'] or '?'
        if tag in ('script', 'style', 'svg'):
            self.skip += 1
        if tag in BLOCK:
            self.text[self.page] = self.text.get(self.page, '') + '\n'
        wrong = 'wrong' in cls or 'data-wrong' in a or any(f['wrong'] for f in self.stack)
        proposed = 'data-proposed' in a or any(f['proposed'] for f in self.stack)
        if 'data-rule' in a:
            self.uses.append({'id': a['data-rule'], 'page': self.page, 'wrong': wrong, 'proposed': proposed, 'line': self.getpos()[0]})
        elif 'tile' in cls and wrong:
            self.bare.append({'page': self.page, 'line': self.getpos()[0]})
        if tag not in VOID:
            self.stack.append({'tag': tag, 'wrong': wrong, 'proposed': proposed})

    def handle_data(self, data):
        if not self.skip:
            self.text[self.page] = self.text.get(self.page, '') + data

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'svg') and self.skip:
            self.skip -= 1
        if tag in BLOCK:
            self.text[self.page] = self.text.get(self.page, '') + '\n'
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i]['tag'] == tag:
                del self.stack[i:]
                break


def norm_text(t):
    t = t.replace('\u00a0', ' ').replace('\u2019', "'").replace('\u2018', "'").replace('\u201c', '"').replace('\u201d', '"')
    return '\n'.join(re.sub(r'[ \t\r\f\v]+', ' ', line).strip() for line in t.split('\n'))


def says_more(rule, page_text):
    """None when the rule is printed as it is recorded (or not at all); else the longer page sentence.

    The rule must start a sentence on the page (after a block break or . ! ? :) and is matched
    without its final punctuation, ignoring case."""
    core = norm_text(rule).replace('\n', ' ').strip().rstrip('.!?;:').strip()
    if len(core) < 12:
        return None
    hay = norm_text(page_text)
    longer = None
    for m in re.finditer(re.escape(core), hay, re.I):
        before = hay[:m.start()].rstrip(' ')
        if before and before[-1] not in '\n.!?:':
            continue
        rest = hay[m.end():]
        if re.match(r'[.!?;:]?\s*(\n|$)', rest) or re.match(r'[.!?]\s', rest):
            return None  # printed as recorded
        end = re.search(r'[.!?](?=\s|$)|\n', rest)
        longer = longer or (hay[m.start():m.end()] + rest[:end.end() if end else len(rest)]).strip()
    return longer


TOKEN_VALUE_KEYS = ('value', 'hex', 'px')


def recorded_tokens(b):
    """{--name: (value, brand.json path)} from the mapping in the docstring."""
    out = {}
    top = b.get('tokens')
    if isinstance(top, dict):
        for k, v in top.items():
            if isinstance(k, str) and k.startswith('--') and isinstance(v, (str, int, float)):
                out[k] = (str(v), f'tokens.{k}')

    def walk(x, path):
        if isinstance(x, dict):
            name = next((x[k] for k in ('name', 'token') if isinstance(x.get(k), str) and re.fullmatch(r'--[\w-]+', x[k])), None)
            key = next((k for k in TOKEN_VALUE_KEYS if isinstance(x.get(k), (str, int, float)) and not isinstance(x.get(k), bool)), None)
            val = x.get(key) if key else None
            if key == 'px' and isinstance(val, (int, float)):
                val = f'{val:g}px'
            elif isinstance(val, (int, float)):
                val = None  # a bare number without a unit: not mapped
            if name and val is not None and name not in out:
                out[name] = (str(val), path)
            for k, v in x.items():
                if path == '' and k == 'tokens' and isinstance(v, dict):
                    continue
                walk(v, f'{path}.{k}' if path else k)
        elif isinstance(x, list):
            for i, v in enumerate(x):
                walk(v, f'{path}[{i}]')
    walk(b, '')
    return out


def root_declarations(css):
    """[(name, value, line)] declared on :root, html or body, outside at-rules."""
    css = re.sub(r'/\*.*?\*/', lambda m: re.sub(r'[^\n]', ' ', m.group(0)), css, flags=re.S)
    out, stack, start = [], [], 0
    for i, ch in enumerate(css):
        if ch == '{':
            stack.append(css[start:i].strip())
            start = i + 1
        elif ch == '}':
            body = css[start:i]
            if stack:
                prelude = stack[-1]
                at = any(p.startswith('@') for p in stack)
                sels = [p.strip() for p in prelude.split(',')]
                if not at and sels and all(re.fullmatch(r':root|html|body|html:root', p_) for p_ in sels):
                    base = start
                    for m in re.finditer(r'(?<![\w-])(--[\w-]+)\s*:\s*([^;]+?)\s*(?:;|$)', body):
                        out.append((m.group(1), m.group(2).strip(), css.count('\n', 0, base + m.start()) + 1))
                stack.pop()
            start = i + 1
        elif ch == ';' and not stack:
            start = i + 1
    return out


def norm_value(v):
    v = re.sub(r'\s*!important\s*$', '', str(v).strip().lower())
    v = re.sub(r'\s+', ' ', v)
    v = re.sub(r'#([0-9a-f])([0-9a-f])([0-9a-f])\b', lambda m: '#' + ''.join(c * 2 for c in m.groups()), v)
    v = re.sub(r'(?<![\d.])0\.(\d)', r'.\1', v)
    return v


def token_differences(b, html, tokens_path):
    rec = recorded_tokens(b)
    found = []
    seen = 0
    for label, css, first in css_sources(html, tokens_path):
        for name, val, line in root_declarations(css):
            if name in rec:
                seen += 1
                if norm_value(val) != norm_value(rec[name][0]):
                    found.append({'token': name, 'record': rec[name][0], 'recordAt': rec[name][1],
                                  'book': val, 'bookAt': f'{label}:{first + line - 1}'})
    return rec, seen, found


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('brand')
    ap.add_argument('html', nargs='?')
    ap.add_argument('--tokens', help='tokens.css, read with the stylesheets the book links and its <style> blocks')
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
        missing = 0
        for rid, r in by_id.items():
            pg = str(r.get('page') or '').strip()
            if not pg or not r.get('rule') or pg not in bk.text:
                continue
            more = says_more(r['rule'], bk.text[pg])
            if more:
                fails.append(f'{rid}: the page says more than the record (page {pg}). Record: "{r["rule"]}" Page: "{more}"')
            elif not re.search(re.escape(norm_text(r['rule']).replace(chr(10), ' ').rstrip('.!?;: ')), norm_text(bk.text[pg]), re.I):
                missing += 1
        if missing:
            notes.append(f'{missing} recorded rules are not printed word for word on the page they record (not compared)')
        rec, seen, diffs = token_differences(b, a.html, a.tokens)
        for d in diffs:
            fails.append(f'{d["token"]}: the record says {d["record"]} ({d["recordAt"]}), the book declares {d["book"]} ({d["bookAt"]})')
        notes.append(f'tokens: {len(rec)} recorded with a value, {seen} root declarations of them in the book compared')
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

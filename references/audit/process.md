# Audit process

## 1. Intake

Ask in one message (see "Start with one intake question round" in SKILL.md) for everything the agency delivered, not just the PDF: the guideline itself, the logo files, fonts, color files, templates, and the brief or contract scope if the client has it (it tells you what was promised). Ask what the client is deciding: accept, request revisions, or compare two agencies. That decision shapes the verdict. Score Coverage against the scope the brief gives (a Phase I book that promised logo, color and type is complete with those three). Without an answer, use the full 14 chapters and state that assumption at the top of the report.

Confirm who the readers are: the revision list goes to the agency, the report to the client's decision maker.

## 2. Extract

```bash
python scripts/pdf_pages.py guideline.pdf --out audit/pages --dpi 110
python scripts/logo_inspect.py delivered/logo --json audit/logo.json
python scripts/checksums.py create delivered/logo --out audit/CHECKSUMS.txt
```

`pdf_pages.py` writes one PNG and one text file per page and a `pages.json` index. For an HTML guideline, render it with Playwright at 1440 px and treat each section as a page. For a Figma export, ask for a PDF.

## 3. Read every page

Look at every rendered page image, in order. Do not audit from extracted text alone: most craft findings (a crop, an empty zone, a badge without a target, a cut-off interface) are only visible in the image.

For each page, note:
- what the page claims to specify;
- whether the rule is measurable, and what the value is;
- whether the page follows the book's own rules;
- any mismatch with the delivered files.

Keep findings in a working list as you go, one line each: page, rubric area, severity, what is wrong, evidence, suggested fix.

## 4. Measure

- **Contrast:** collect every color pairing the book recommends or shows for text and controls; run `python scripts/contrast.py <fg> <bg>` for each, or build a matrix from the palette with `--matrix`.
- **Logo:** compare stated clear space, minimum and gap with the files. Render the files at the stated minimum and look at the result.
- **Consistency:** measure the book's own pages against its rules (for example render a page and measure the clear space around its own logo).
- **Claims:** if the organization has a live site, compare stated facts with it.
- **Charts and slides:** run `python scripts/chart_palette.py` on the chart colors the book shows, per ground; count the charts without a message title, a source line or labeled values, and the slides whose logo breaks the book's own deck-type rule (or, with no rule, uses the full lockup on every slide).

## 5. A check that read nothing has not run

When a script reads nothing (0 pages, 0 charts, no `rules` list, 0 size tokens, an empty checksum list), report that check under "Not checked" as not run, never as passed, and name what the book's markup or `brand.json` lacks (for example "no element matches `[data-page]`" or "tokens.css has no font-size token"). `layout_check.py` and `chart_check.py` exit 2 in that case and `rules_check.py` stops with a message; `system_check.py` goes on and prints what it read ("0 sizes" means sizes were not checked). Read the counts, not only the exit code.

## 6. Severity

| Severity | Meaning | Example |
|---|---|---|
| Blocker | Following the book produces a visible error or a false claim | Logo color in the book differs from the files; body text pairing fails contrast |
| Major | A designer cannot apply the rule without asking, or gets different results | Minimum size missing; clear space described in words; two different header sizes |
| Minor | Polish; does not change a designer's result | Inconsistent caption style; uneven spacing on one page |

A preference ("I would use a warmer gray") is recorded separately, labeled as a preference, and costs nothing.

## 7. Score

Score each area from the findings, using the anchors in `rubric.md`. Write one sentence per area explaining the score, naming the findings that cost points.

## 8. Write the three outputs

See `outputs.md`. Check that every finding in the revision list is in the page-by-page list, and that every point lost in the report traces to a finding.

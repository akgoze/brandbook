# Production: how the book is built and delivered

## Files

```
<brand>-brand/
├── brand.json          single source of every value; pages and checks read it
├── tokens.css          generated from brand.json: colors, type scale, spacing, motion tokens
├── logo/source/        the logo files as delivered, never edited (checksums in logo/CHECKSUMS.txt)
├── pages/              one HTML file per page, built from assets/template/
├── guidelines.html     all pages in order, with navigation; the live version
├── guidelines.pdf      the print version, one page per page
└── check/              reports from every check, one file per check
```

Keep the logo source folder read-only in spirit: anything derived from the logo (a favicon, a resized PNG, a corrected gap approved by the person) goes into its own folder, and superseded originals go to `logo/source/_superseded/`.

## Pages

- Page size 1200 × 675 pt (16:9), the same for HTML and PDF. Start every page from `assets/template/page.html` and `assets/template/page.css`.
- The template marks the parts of a page with data attributes that `scripts/layout_check.py` reads: `data-page`, `data-zone`, `data-figure`, `data-lead`, `data-stage` (an embedded interface), `data-callout` and `data-target`. Keep them on every page you build; the checks depend on them.
- Read every value from `brand.json` through `tokens.css`. A literal hex value or pixel size in a page is a bug.
- Embed what the HTML needs (fonts, images as data URIs or relative files in the same folder) so that `guidelines.html` works when opened from disk. Hover and motion examples must work from disk too.

## PDF

- Export with a Chromium-based browser (Playwright or Puppeteer) at the page size, with backgrounds printed.
- Some PDF viewers do not draw CSS gradients, blend modes or masks correctly. For those areas, render the area to an image at 3x and place the image in the PDF; keep text and logos as vectors.
- Large raster images (a product render, a photo) are placed once and referenced, so the PDF stays a reasonable size.
- Motion pages show their start and end states in the PDF and say so in a small label.

## The check loop

Run after every chapter and before showing any work:

```bash
python scripts/checksums.py verify logo/source
python scripts/contrast.py --matrix-from brand.json
python scripts/chart_palette.py check --brand brand.json --mode light --md check/chart-palette.md
python scripts/chart_palette.py check --brand brand.json --mode dark --md check/chart-palette.md
python scripts/banned_words.py --brand brand.json guidelines.html
python scripts/layout_check.py guidelines.html --widths 1280 1440 1920 --brand brand.json
python scripts/system_check.py guidelines.html --tokens tokens.css --brand brand.json
python scripts/claims_check.py guidelines.html --brand brand.json
python scripts/rules_check.py brand.json guidelines.html --tokens tokens.css --md check/rules.md
python scripts/text_contrast.py guidelines.html --brand brand.json --md check/contrast.md
python scripts/chart_check.py guidelines.html --brand brand.json --md check/charts.md
python scripts/icon_check.py icons/ --md check/icons.md
```

Mark example copy in the book's pages with `data-copy` so `claims_check.py` reads it; it reads every embedded mockup whole, menus and hidden panels included. Copy that is knowingly not yet published carries `data-placeholder` and a visible PLACEHOLDER label. A value used outside the system on purpose (a wrong-use demo, a reproduced third-party page) sits inside `data-off-system`. A component measure kept outside the spacing scale is a named token in `tokens.css` (or listed in `brand.json` `spacing.componentTokens`); `system_check.py` lists those apart instead of failing them. It also fails when the cover, footers and separators state more than one version (`--version-in` names where else to read), and when a custom property name is declared as two kinds of value. Both rendering checks read each embedded page (an iframe with a local src) once at its own size. `text_contrast.py` measures every rendered text over its real ground against `color.contrast` and `color.never`; text over an image or a gradient is listed as not measured, never guessed. `rules_check.py` fails when a page prints a recorded rule with an addition the record lacks, or when a stylesheet declares a recorded token at the root with another value. A chart color decided outside the slots is recorded in `color.chart.<ground>.exceptions` with a name and a hex; `chart_check.py` then passes it and notes each use.

Before delivery, audit the finished book with Mode 2 and build the audit PDF. Deliver only when no blocker or major is left open without the person's decision.

Write each report to `check/`. A failing check is fixed before showing work, unless the fix would change wording or a brand decision; then stop and ask, and list it in the report as open.

Also look at the pages yourself: render each changed page to PNG and view it. Checks measure geometry; they do not see that a crop reads as an accident or that a caption contradicts its figure.

## A deck exported from the book

When the person asks for a deck built with the book, design it on the canvas first (HTML slides at the slide size the book states), get it approved, then export. After every export:

```bash
python scripts/deck_compare.py deck.pptx --canvas canvas/ --texts texts.json --out check/deck \
    --min-pt 12 --label-pt 10 --label-font "<label face>" --allow-pt <source and footer sizes> --exempt <slides exempt by decision>
```

`canvas/` holds one image per approved slide; `texts.json` one list of paragraphs per slide. Read the report, then open the side-by-side images of the slides that differ most. Three things to settle before sending: every font the file needs is delivered with it (as installable files whose internal names match the names the file asks for); every picture-only slide is intended; the share of text under the floor is what the person decided. Say in the delivery message which program drew the comparison and whether the file was opened in PowerPoint.

When the person edits the exported file and sends it back, read what they changed (sizes, positions, widths) from the file itself before changing anything: their edits are directions.

## Rounds and reporting

Work in rounds. A round ends with a short report to the person:

1. What changed, page by page.
2. Check results: what ran, what passed, what failed, what could not run.
3. Decisions needed, each with the options (shown visually where it is a visual decision).

Stop after the report. Do not start the next round until the person answers.

## Delivery

An HTML book loads its images, logos, fonts and embedded pages from the folders beside it, so `guidelines.html` sent on its own opens with every picture missing. Never hand over the HTML file alone. Make the share package and send that:

```bash
python scripts/share_package.py guidelines.html --out <brand>-guidelines-share.zip --name <brand>-guidelines
```

It collects only the files the page and its embedded pages use, adds a README, zips them, then unzips the zip elsewhere and opens it in a browser to prove nothing is missing. Fix and rerun until it reports 0 failed loads. Tell the person the zip size, and that the reader unzips it and opens `guidelines.html`. For a link instead of a file, publish the same folder as a hosted page where the person's tools allow it; say who will be able to open it before publishing anything that shows real people.

Deliver the whole folder. Point the person to `guidelines.html` (the live version with working motion) and `guidelines.pdf` (for sharing and print), and to `check/` for the evidence. List open items from chapter 14 in the delivery message.

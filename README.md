# brandbook

A Claude Code skill for brand guidelines that hold up when someone actually uses them.

It does two jobs:

1. **Build.** You have a logo. The skill measures it, agrees the decisions with you, and builds a full brand guideline around it: 14 chapters in four parts, as a live HTML book and a PDF, with every rule stated as a number or a named file.
2. **Audit.** An agency delivered your guideline. The skill reads every page, checks the book against the files it came with and against its own rules, and gives you one PDF holding three things: a scored report, every finding shown on the page it is about, and a polite revision list you can send to the agency.

Both modes share one set of standards, and Build ends by auditing its own book, so what it delivers has already passed the audit a client would run.

It can also generate the book's imagery: example photos for the image rules, real examples of the imagery the brand never uses, and mockup scenes. The logo is never generated; it is placed from its source files in perspective, and every generated image is labeled as generated.

## Why

Most brand guidelines look finished and fail on first use. A minimum logo size that differs between dark and light. Clear space described as "generous". A logo in the book that does not match the delivered file. A wrong-use page with empty boxes. Contrast nobody measured. A "live" motion page that never moves.

None of these are matters of taste. They can be measured, so the skill measures them.

## What is inside

```
brandbook/
├── SKILL.md                     the workflow for both modes
├── requirements.txt             the Python packages the scripts need
├── references/
│   ├── standards.md             the shared standard: logo sizes, header, composition rules,
│   │                            wrong use, tables, contrast, motion, claims, imagery,
│   │                            where a rule comes from, charts, icons, slides and exported decks
│   ├── build/intake.md          what to collect and measure before building
│   ├── build/chapters.md        the 14 chapters, each with what it must contain and how it is accepted
│   ├── build/imagery.md         direction options for icons, illustration and photography; generated examples,
│   │                            wrong-use images and mockups, with the real logo placed
│   ├── build/production.md      files, page template, PDF export, the check loop
│   ├── audit/process.md         how to read and measure a delivered book
│   ├── audit/rubric.md          nine scored areas, 0 to 4, weighted to 100
│   └── audit/outputs.md         templates for the report, findings and revision request
├── scripts/
│   ├── setup_check.py           what the other scripts need and is not installed, with the commands to install it
│   ├── contrast.py              WCAG ratio and APCA Lc, for a pair or a whole palette
│   ├── chart_palette.py         derives chart colors from the brand tokens; checks contrast and color blindness
│   ├── logo_inspect.py          viewBox, colors, live text, raster inside, whole-pixel sizes; --measure: gap and mark size, dark vs light
│   ├── checksums.py             proves the logo files were never edited
│   ├── banned_words.py          words the brand never uses, and em dashes
│   ├── layout_check.py          the composition rules on rendered pages (Playwright)
│   ├── pdf_pages.py             splits a delivered PDF into page images and text
│   ├── system_check.py          every rendered size, weight, spacing, duration and color against the tokens; one version; one kind per custom property
│   ├── claims_check.py          every figure and status in example copy and mockups against what is published
│   ├── rules_check.py           every ban and limit the book prints has an owner; proposals are shown as proposals
│   ├── text_contrast.py         every rendered text against the ground it sits on, embedded pages included; never-text pairs
│   ├── chart_check.py           every chart draws data and nothing that only looks like data; legends match the marks; recorded palette exceptions
│   ├── icon_check.py            the icon folder is one family: canvas, stroke, angles, radii, joints
│   ├── deck_compare.py          an exported .pptx against the approved slides: text, fonts, render, sizes in points
│   ├── audit_pdf.py             the audit as one PDF: every finding beside its page, the problem outlined
│   ├── share_package.py         zips the HTML book with every file it uses, then opens it to prove nothing is missing
│   ├── direction_board.py       one options board: the same icons from three open sets, illustration samples, photo directions
│   ├── image_gen.py             generates images with OpenAI or Gemini, or writes the prompts
│   └── place_logo.py            places the real logo file on a mockup scene, in perspective
├── assets/
│   ├── template/                page.html and page.css with the data attributes the checks read
│   └── brand.schema.json        the shape of brand.json, the single source of every value
└── tests/                       a generic fixture and test per script fix (repository only, not in the release zip)
```

## Get started

You need your logo files (SVG if you have them) and, if you have one, your website link.
To audit, you need the guideline the agency sent you (PDF or link) and their logo files.

### Option 1: Claude app, no terminal
1. Download `brandbook.zip` from [Releases](https://github.com/slnsenturk-cpu/brandbook/releases).
2. In Claude, open Plugins in the left sidebar, choose Add > Upload plugin and pick the zip.
3. Start a new chat, attach your logo files and write:
   "Build a brand guideline from these logos."

**For a Claude Team or Enterprise organization:** an owner can add it for everyone
in Organization settings > Library > Plugins > Add plugins > Upload a file.

### Option 2: Claude Code
1. Install [Claude Code](https://docs.claude.com/en/docs/claude-code/overview).
2. Open Claude Code and paste:
   "Install the brandbook skill from https://github.com/slnsenturk-cpu/brandbook and everything it needs."
3. Put your logo files in a folder, open Claude Code in that folder and write:
   "Build a brand guideline from the logo files in this folder."
   or "Audit the brand guideline our agency sent: guideline.pdf and the logo folder."

**Or with the [skills](https://skills.sh) CLI,** for Claude Code, Cursor and the other coding agents the skills CLI supports:

    npx skills add slnsenturk-cpu/brandbook -g

`-g` installs the skill for your user, so it works in every folder you open; without it the
skill is installed only into the folder you run the command in. The CLI copies the skill's
files only. At the start of a job the agent runs `scripts/setup_check.py` and asks
before it installs the Python packages, Chromium and poppler the checks need.

Claude asks everything it needs in one message before it starts.

**Optional: generated images.** To have example images generated, add an OpenAI or
Gemini API key. Claude always asks before spending credits.

<details>
<summary>Manual install (for developers)</summary>

    git clone https://github.com/slnsenturk-cpu/brandbook ~/.claude/skills/brandbook
    pip install -r ~/.claude/skills/brandbook/requirements.txt && python -m playwright install chromium
    brew install poppler
    python ~/.claude/skills/brandbook/scripts/setup_check.py   # lists anything still missing
    export OPENAI_API_KEY=...   # or GEMINI_API_KEY, optional
</details>

## Run the checks yourself

```bash
python scripts/contrast.py "#0B0C0C" "#1F6FEB"
python scripts/contrast.py --matrix-from brand.json
python scripts/logo_inspect.py logo/source --heights 24 32 40 48
python scripts/checksums.py create logo/source
python scripts/checksums.py verify logo/source
python scripts/banned_words.py --brand brand.json --dash guidelines.html
python scripts/layout_check.py guidelines.html --widths 1280 1440 1920 --pages "[data-page]"
python scripts/pdf_pages.py guideline.pdf --out audit/pages
python scripts/system_check.py guidelines.html --tokens tokens.css --brand brand.json
python scripts/claims_check.py guidelines.html --brand brand.json
python scripts/rules_check.py brand.json guidelines.html
python scripts/chart_check.py guidelines.html --brand brand.json
python scripts/text_contrast.py guidelines.html --brand brand.json --md check/contrast.md
python scripts/icon_check.py icons/ --canvas 24 --stroke 2 --angles 0 45 90
python scripts/deck_compare.py deck.pptx --canvas canvas/ --texts texts.json --min-pt 12 --label-pt 10 --label-font "<label face>"
python scripts/audit_pdf.py audit/ --out audit.pdf
python scripts/share_package.py guidelines.html --out guidelines-share.zip
python scripts/direction_board.py icons --out options/icons --sets lucide phosphor:bold tabler:1.5
python scripts/direction_board.py render options/directions.json --out options/board.html --png options/board.png
python scripts/image_gen.py plan imagery/jobs.json
python scripts/image_gen.py run imagery/jobs.json --out imagery/generated --yes
python scripts/place_logo.py scene.png logo/source/lockup.svg --corners "x1,y1 x2,y2 x3,y3 x4,y4" --out mockup.png
```

## Unreleased

On main, not yet in a release zip; they ship in the next one. From [PR #1](https://github.com/slnsenturk-cpu/brandbook/pull/1) by akgoze.

- **`scripts/setup_check.py`** lists what the other scripts need and is not installed (Python packages, Playwright's Chromium, poppler), with the scripts each item blocks and the commands that install it. A test keeps its lists in line with what each script imports.
- **`requirements.txt`** names the Python packages the scripts need.
- **"Check the setup first"** in SKILL.md: the agent runs `setup_check.py` at the start of a job and installs nothing without asking.
- **Install with the skills CLI:** `npx skills add slnsenturk-cpu/brandbook -g`.

## What changed in v1.4.3

Three additions. Each would have caught a defect that was found by hand in a real book.

- **Embedded pages are read.** A book embeds other pages (iframes with a local `src`: live specimens, tiles). `system_check.py` and `text_contrast.py` now read each embedded page once, at its own size (the iframe's layout size), and label what they find there "<embedding pages> > <file>". Iframes inside a wrong-use example or `data-off-system` stay skipped. One level deep: an iframe inside an embedded page is not followed. The shared code is `scripts/embedded.py`.
- **`text_contrast.py` (new) measures rendered text.** Every text in the book and in its embedded pages is measured against its effective ground: the text color composed with the opacity of the element and every ancestor, over the layers under it down to the nearest opaque background. It fails under the floor in `brand.json` `color.contrast.text` and `color.contrast.largeText` (default 4.5:1 and 3:1; large is 24 px, or 18.66 px at weight 700), and when a pair in `color.never` (`{fg, bg, why}`) appears as text on that ground. Over an image, a gradient, a video or canvas, a background-clipped text or a blend mode it does not guess: the text is listed as "ground not measured". It is its own script and not part of `system_check.py`: system_check asks whether each value belongs to the token set, this asks whether two rendered values together can be read, with its own floor, its own grouping and its own "not measured" outcome, and it can be run alone after a color change.
- **`rules_check.py` compares the record with the book.** (a) A recorded rule with a `page` whose text appears there only as the start of a longer sentence is reported as "the page says more than the record", with both sentences. (b) A token `brand.json` records with a value (a top-level `tokens` map, or any object whose `name` or `token` is a custom property name and holds `value`, `hex` or `px`) that a stylesheet of the book declares at the root with another value is reported with both values and both places. Nothing else is mapped: a palette `token` that is not a custom property name, a bare number without a unit, and declarations on other selectors or inside `@media` (scoped overrides such as a light mode) are skipped. `--tokens` adds tokens.css to the stylesheets read.
- **Schema:** `brand.schema.json` documents `color.contrast`, `color.never`, the top-level `tokens` map and a rule's `page`.

## What changed in v1.4.2

Two fixes and two guards. Each guard catches a defect found in a real book.

- **`system_check.py` reads component measures.** A spacing value off the scale that equals a named component token is no longer a failure: it is listed on its own line, "N values match a component token", with the token names and pages. A component token is a custom property in `tokens.css` outside `--space-*` whose value is one px length, or a name in `brand.json` `spacing.componentTokens` (a token name, or `{name, value}`). A value that matches neither still fails. This fits a book whose rule is "layout takes the steps, components keep their own measures as named tokens". The match is by value, so any spacing that equals a component measure passes, wherever it is used.
- **`chart_check.py` reads recorded palette exceptions.** `color.chart.<ground>.exceptions` (or `colour.chart`) lists colors allowed on that ground outside the slots, each with a name and a hex. A mark in an exception color passes the palette rule. When it carries the same `data-mark` as its series' own marks, it is part of that series: not a second series for the fill rule, not a second color for the entity rule. Each exception used is printed as a note with its chart and page.
- **Guard: one version.** `system_check.py` reads version strings (`v1.2`, `Version 1.2`) from the first page, footers, headers and separator pages, and fails when the book states more than one, listing the pages of the minority. `--version-in <selector>` sets where it reads besides the cover. It sits in `system_check.py` because that script already reads every page of the book for the values the book must keep the same everywhere; the version is one more such value. `claims_check.py` compares statements with what the organization publishes, a different source.
- **Guard: one name, one kind.** `system_check.py` fails when a custom property is declared with values of different kinds (a length in `tokens.css`, a color elsewhere) in `tokens.css`, the stylesheets the book links or its `<style>` blocks. It lists the name, and each file, line and value. Where both declarations apply, the later one wins: an element sized with a length token that a color declaration overrides is drawn at 0 px.
- **Schema:** `brand.schema.json` documents `spacing.steps`, `spacing.componentTokens` and `color.chart.<ground>.exceptions`.

## What changed in v1.4.1

A check that reads nothing now says so, instead of reporting a pass.

- **`layout_check.py`** takes `--pages <selector>` (like `system_check.py`) for a book whose pages are not marked `data-page`. When the selector finds no page it names the selector and exits 2; it prints how many leads, zones, callouts and stages it read, and which rules went unchecked. The overflow rule measures what is visible: an element cropped by an ancestor inside the page (overflow hidden or clip) is not reported. SVG elements are named by their class. It waits for the page's load event, not network idle, so a book with live embeds no longer times out.
- **`chart_check.py`** exits 2 with the reason when it reads no chart: how many `<svg>` elements the file holds without `data-chart`, or that there is no inline svg at all.
- **Wrong-use examples are not checked as if they were rules:** `chart_check.py` and `system_check.py` skip what sits inside a wrong-use tile (`.tile.wrong`, `[data-wrong]`), as they skip `data-off-system`, and say how much they skipped. `chart_check.py` reads `colour.chart` as well as `color.chart`, and prints NOT CHECKED for the palette when brand.json has no slots for a chart's ground. `layout_check.py` rule 6 measures no blank band around a stage that draws its own frame (a border or an outline).
- **`checksums.py verify`** compares paths in one form on both sides, so a list written as `./logo.svg` (sha256sum, shasum) or with backslashes matches its files; recorded entries under `_superseded/` are skipped and counted, as on disk; an empty list is an error, not a pass.
- **`contrast.py --matrix-from`** reads `colour.palette` as well as `color.palette`.
- **`system_check.py`** prints NOT CHECKED for every kind it has no values for (font sizes, weights, spacing, durations, colors), with what `brand.json` or `tokens.css` lacks.
- **`audit_pdf.py`**: the highlight's dimming stays on the page image; the card's text is no longer washed out.
- **Audit process:** a check that read nothing is reported as not run, with what the markup or `brand.json` lacks (`references/audit/process.md`, step 5).
- **Tests:** `python -m unittest discover tests` runs a generic fixture for each fix (the page tests need Playwright). They live in the repository and are not part of the release zip.

## What changed in v1.4

The skill's own defaults used to be printed as rules. Now a restriction is a rule only when it has an owner.

- **Rules have a source.** Every ban and limit is recorded in `brand.json` under `rules` as decided, measured, from a source, or proposed. Proposals are shown as options; only the rest are printed as rules or wrong-use tiles. No form is banned by default (a donut or a pie included): the person picks from drawn candidates.
- **Charts are checked for what a reader would misread:** a gradient that looks like segments, a highlight that looks like another series, a legend that cannot be matched, colors too close to tell apart.
- **Icons are checked as a family:** one canvas, stroke, angle set, radius set and joint rule, read from the files.
- **Slide type is set in points** at the slide's real size, with a reading floor and recorded exceptions.
- **An exported deck is compared** with the approved slides: text, fonts, render differences, and text under the floor.

## What it does not do

It does not design a logo, ask an image model to draw one, judge a brand strategy, invent claims, or print general design advice as a brand's rule. When something cannot be verified, it says so.

## License

MIT

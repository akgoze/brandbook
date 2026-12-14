---
name: brandbook
description: Build a complete, verifiable brand guideline from a company's existing logo, or audit a brand guideline that an agency has delivered. Use it whenever someone has a logo and needs brand guidelines, a brand book, a design book or a visual identity system written around it, and whenever someone receives a brand guideline (PDF, Figma export, website) from an agency or designer and wants it reviewed, scored, checked against its own files, or turned into a revision list for the agency. Also use it to extend or repair an existing guideline chapter by chapter, and to generate the book's example imagery, wrong-use examples and mockups with the logo placed from its source files.
---

# brandbook

A brand guideline is only useful if a designer who never met the brand can apply it and get the same result. Two things break that: vague rules ("use plenty of space") and rules the book itself does not follow. This skill exists to remove both. Every rule it writes is a value that can be measured, and every page it produces is checked against those values before anyone sees it.

It has two modes:

| Mode | Start here when | You deliver |
|---|---|---|
| **Build** | There is a logo (final files) and the brand needs a guideline around it | A book in HTML and PDF, a `brand.json` that holds every value, the assets it uses, and the check reports |
| **Audit** | An agency or designer has delivered a guideline and the client wants to know if it is good enough to accept | A scored report, a page-by-page finding list, and a revision list ready to send to the agency |

## Check the setup first

Run `scripts/setup_check.py` once at the start of a job. An install with `npx skills add` copies the files only, so on a new machine the Python packages, Playwright's Chromium or poppler are often missing, and every check that renders a page would fail later. If it exits 1, put the install commands it prints into the intake message below, with the scripts each missing item blocks, and run them only after the person agrees. In an unattended run, list what is missing under **Assumptions** and say which checks did not run.

## Start with one intake question round

Before any work, look at what the person already gave (files, links, the request) and ask for everything still missing **in one message**, never piece by piece across the job. Use the question tool (a form or a card) where the session has one, otherwise one short list. Ask only what is missing, and say what happens if it stays missing. Write the questions, and everything else you say to the person, without em dashes: use a period, a comma or a colon.

- **Build:** the logo files in vector (required), the brand strategy, the live site URL, fonts and their licenses, existing colors, photography and renders, who decides brand questions.
- **Audit:** everything the agency delivered (book and all asset files), the brief or contract scope (which phase, which chapters were promised), what the client is deciding (accept, revise, compare agencies), the live site URL.

If no one answers (an unattended run), go on with the defaults each reference gives for a missing input, and put a short **Assumptions** list at the top of the first output: each missing input, the default used, and what would change if the real answer differs. Never score coverage against chapters the brief did not include; without a brief, say that coverage is scored against the full 14-chapter book.

If the request is unclear, ask which of the two it is, in the same round. A guideline that someone wants "improved" is usually an audit first, then a build of the chapters that fail.

## Principles that apply to both modes

These came out of real review rounds. Each one names the failure it prevents.

1. **The logo is never redrawn.** The logo files are the source of truth: place them, never trace, recolor or rebuild them. Record a checksum of every source file at the start and verify it at the end. A guideline that redraws its own logo teaches the reader that the logo is negotiable.
2. **Every rule is a number or a named file.** "Generous clear space" is not a rule; "clear space equals the cap height of the logotype on every side" is. If you cannot state a rule so that a script could check it, keep working on it or mark it as an open item.
3. **Whole pixels only.** Every size the book states for screen use (logo heights, minimums, icon sizes, spacing) is a whole pixel value. Decimals are produced by scaling, not by design, and nobody can apply 33.6 px.
4. **One value per decision, the same in every mode.** One minimum logo size, not one per background. One header logo size at the top of the page and one after scrolling, identical in dark and light. Two values for the same decision are two chances to be inconsistent.
5. **The book follows its own rules.** The composition rules, the colors, the type scale and the spacing scale that the book teaches apply to the book's own pages. This is checked, not assumed.
6. **Contrast is measured, not judged.** Every text and control pairing the book introduces is measured with WCAG 2 contrast and with APCA (`scripts/contrast.py`). Report both. A pairing that passes WCAG but reads poorly (for example dark text on a mid-tone green) is flagged by APCA; tell the person, and let them decide.
7. **Claims come from what is published.** Any factual claim the book uses as example copy (figures, certifications, locations, dates) must match what the organization publishes today, normally its live website. Read the live site yourself. Draft documents that disagree with the live site are recorded as conflicts, not silently followed. Never invent a figure to fill a layout.
8. **Wrong use is shown, never only described.** Every chapter that has rules has a wrong-use page in one consistent template (see `references/standards.md`). Empty boxes with labels teach nothing.
9. **Generated images are labeled and never carry the logo.** The skill can generate image-world examples, wrong-use examples and mockup scenes (`scripts/image_gen.py`), but the logo is always placed from its files (`scripts/place_logo.py`), never drawn by a model, and every generated image says so on the page. Generation spends the person's API credits: ask first.
10. **Report what you could not verify.** Say plainly which checks ran, which did not, and why. Never describe a check as passed if it was not run.
11. **A rule has an owner.** Every restriction the book prints (a ban, a limit, a wrong-use tile) is one of four things: decided by the person who owns the brand, the consequence of a measurement, stated in a source the brand supplied, or a proposal. Only the first three are rules. This skill's own defaults (which chart to use, where the logo sits on a slide, which forms are "never") are proposals: show them as options, record the answer in `brand.json` under `rules`, and print as a rule only what was decided. `scripts/rules_check.py` fails a restriction with no owner. A book that bans what the owner never banned gets overruled in the first review, and then nobody trusts its other rules.
12. **Legible and in the brand's style, both.** When a figure reads well but looks generic, or looks right but cannot be read, it is not finished: the answer is never to pick one. A reader takes every change of color and every extra line for a change in the data, so decoration that can be read as data (a gradient strong enough to look like segments, a highlight that looks like another series, a ground-colored gap that looks like a break) is a defect, and so is a legend the reader cannot match to the marks. `scripts/chart_check.py` and `scripts/icon_check.py` measure this; you still look at every figure yourself.
13. **Sizes are stated in the unit the reader meets.** Screen sizes in whole pixels, print in millimeters and points, slides in points at the slide's real size. A size picked by eye on a pixel canvas is easy to get badly wrong: 14 px on a 1280 px slide is 10.5 pt and reads as a footnote. State a reading floor per medium, measure the finished file against it, and record every exception with who decided it.
14. **One round, shown before it is applied.** Collect the directions the person gave, turn each into a value or a check, show the result of all of them together, and say which claims you verified and which you did not. A direction applied in fragments costs the person a review each time.

## Mode 1 · Build

Read these, in order, when you start a build:

1. `references/build/intake.md`: what to collect and measure before writing a single page. Start here.
2. `references/build/chapters.md`: the 14 chapters in four parts, what each must contain, and when a chapter can be skipped.
3. `references/standards.md`: the shared standards (wrong-use template, composition rules, tables, motion tokens, header standard, separators, imagery rule, where a rule comes from, charts, icons, slides and exported decks). Both modes use it.
4. `references/build/imagery.md`: the direction options for iconography, illustration and photography, then generating image-world examples, wrong-use examples and mockups, and placing the real logo on them. Read it before the direction options (loop step 2), Image world (chapter 11) and In use (chapter 13).
5. `references/build/production.md`: how the book is built (one `brand.json`, HTML pages from `assets/template/`, PDF export, the check loop) and how to deliver it.

The working loop for a build:

1. **Intake.** Collect the logo files and whatever else exists (strategy, existing site, fonts, colors). Run `scripts/logo_inspect.py --measure` on the logo folder (it measures the gap and the mark size of each lockup and flags files of one form drawn differently on dark and light ground; the book states these measured values, never values from a drawing) and `scripts/checksums.py create` on it. Write what you measured and what is missing into `brand.json` before designing anything.
2. **Direction options.** Before any chapter is written, show one options board (`scripts/direction_board.py`) with two or three directions each for iconography, illustration and photography, every one with a short reason tied to a measured logo trait or the stated audience. Ask for the picks in one round, like the intake; when no one answers, pick the best fit, say why at the top, and go on. The pick becomes the chapter's rules; the others go on its Considered directions page. Detail: `references/build/imagery.md`, Direction options.
3. **Decide with the person, then build.** For anything that is a judgment (a palette extension, a type choice, a brand element derived from the logo), show two or three options visually and let the person pick. Do not apply a decision they have not seen. Decisions go into `brand.json` with their date and reason.
4. **Build chapter by chapter.** Foundation first (it feeds everything else), then System, then Imagery and voice, then Application. After each chapter, run the checks. For imagery, write the image jobs from the chapter's rules, run `scripts/image_gen.py plan`, tell the person the count and the service, and generate only after they agree; with no API key, hand them the prompts.
5. **Check.** `scripts/layout_check.py` on the HTML, `scripts/system_check.py` (every rendered size, weight, spacing, duration and color against the tokens, the book states one version, and no custom property name is used for two kinds of value), `scripts/text_contrast.py` (every rendered text against the ground it sits on, embedded pages included), `scripts/claims_check.py` (every figure and status in example copy and mockups against what the organization publishes), `scripts/rules_check.py` (every printed restriction has an owner, the page prints what the record says, and the book declares the token values the record holds), `scripts/chart_check.py` (every chart draws data and nothing that only looks like data), `scripts/icon_check.py` (the icon folder is one family), `scripts/contrast.py --matrix` on the palette, `scripts/chart_palette.py` on the chart colors, `scripts/banned_words.py` on all text, `scripts/checksums.py verify` on the logo folder. Fix failures before showing the work. Where a fix would change wording or a brand decision, stop and ask instead.
6. **Audit your own book before delivery.** Run Mode 2 on the finished book, as if an agency had delivered it, with `scripts/audit_pdf.py` at the end. Fix every blocker and major the audit finds, or list it in chapter 14 with the person's decision. A book that breaks its own rules (a wrong-use page the cover violates, a stated value the files contradict) is not finished.
7. **A deck or document built from the book is checked against the book.** When the person asks for an applied piece (a deck, a report), it uses the book's approved examples as they are (the approved cover is the cover, not a simpler one) and adds a layout only where the content has no layout yet, shown to the person first. An exported file is compared with the approved design before it is sent: `scripts/deck_compare.py` reports missing text, slides that are one picture, the fonts the file needs, where the render differs, and how much text sits under the reading floor in points. Say which program rendered the comparison; LibreOffice is not PowerPoint.
8. **Show, then stop.** Send the person the pages that changed, the check results and the open questions. When the book goes to anyone else, send the share package from `scripts/share_package.py`, never `guidelines.html` alone: the HTML loads its pictures from folders beside it. Stop for their review at the end of every round; do not chain rounds on your own.

## Mode 2 · Audit

Read these when you start an audit:

1. `references/audit/process.md`: intake, how to read the book page by page, what to measure and how.
2. `references/audit/rubric.md`: the nine scored areas, the 0 to 4 scale with anchors, and the weights.
3. `references/standards.md`: the reference standard the delivered book is compared against.
4. `references/audit/outputs.md`: the exact structure of the three deliverables and the tone of the agency revision list.

The working loop for an audit:

1. **Collect everything the agency delivered**: the guideline (PDF, HTML or Figma export) and every asset file (logo files, fonts, color files, templates). The book and the files are audited together; most serious findings are mismatches between them.
2. **Extract.** `scripts/pdf_pages.py` renders every page and extracts its text. `scripts/logo_inspect.py` measures the delivered logo files.
3. **Read every page.** Look at each rendered page, not only the text. Record findings against the rubric as you go, each with its page number and evidence.
4. **Measure.** Contrast of every stated pairing, stated sizes against the files, stated rules against the book's own pages.
5. **Score and write the three outputs, then the visual PDF.** Scores must follow from the findings; a reader should be able to trace every point lost to a finding. Then run `scripts/audit_pdf.py`: one PDF with the report, every finding beside the page it is about with the problem outlined, and the revision request. Hand the person the PDF first; the Markdown files are the source.
6. **Separate taste from defects.** A finding is something the book gets wrong, leaves out, or contradicts. A preference is labeled as a preference and never costs points.

## What this skill does not do

- It does not design a logo, and it never asks an image model to draw one. If there is no final logo, say so; a guideline built on a draft logo will be rebuilt.
- It does not publish claims nobody has confirmed. Example copy uses the organization's published wording or is marked as a placeholder.
- It does not fill a book with general design advice. A sentence that would be true of any brand ("use plenty of white space", "avoid pie charts") is either turned into a value this brand decided, or left out.
- It does not judge brand strategy (positioning, naming, audience). It can note where the guideline and the stated strategy disagree.

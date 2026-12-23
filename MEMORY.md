# Decisions

Why things are the way they are, and what was rejected. Dates are 2026-12-21 unless stated.

## Rebuild around one full laptop study

**Why.** Edmond wants to show recruiters a complete LCA that grew out of his workbook.
**Rejected:** three equally deep studies (more data work, diluted story); keeping the Streamlit app (a
visitor would need to install it, and a public website reaches more people). Edmond approved both.
The first version is in the git history, commit `8f083c7`.

## Correct the workbook, but show every correction

The workbook values stay in `studies/original`. This replaces the 2026-12-12 decision to leave the
suspicious freight quantities as entered.
**Why.** A study built on a freight error that is two thirds of its result cannot be defended, and
silent corrections cannot be trusted.

## The starting point is 368.465, not the workbook's 371.465

Decided 2026-12-12 by Edmond. The workbook counted manufacturing lines twice. The formula is fixed in
the import, so the change log starts from the corrected sum.

## Public sources instead of ecoinvent and GaBi labels

The workbook cited paid databases that were never opened. Values now cite a source that was read, or
say "estimate".
**Rejected:** OEKOBAUDAT, a free building database: its own guidance says it is not meant for
assessing products.

## The chip factor is the middle of a range

2.8 kg CO2e per cm2 is the geometric middle of 1.65 and 4.73, both derived from the Fraunhofer report.
**Rejected:** the workbook's 5 (above the range); a single published value (none was found that covers
wafer production and packaging and could be read). The range itself drives the uncertainty, because
the quality scores alone gave a narrower one than the evidence supports.

## Known gaps are listed, not filled

Small electronic parts, connectors, cooling, soldering and milling losses are left out and named.
**Rejected:** taking the whole Framework mainboard, memory and storage results. That would push the
share borrowed from one study even higher and replace the workbook's own chip and board lines.

## Aluminium uses the world average, 14.8

**Rejected:** the UK government value of 9.1, which is for cans and foil. The world average suits a
laptop made in China better.

## Use happens in Germany

The workbook ships the laptop to Berlin, so use takes the German grid.

## Air freight excludes high-altitude effects

The baseline method counts greenhouse gases over 100 years. The government factor that includes
high-altitude warming is about 55% higher (1.03 instead of 0.67 with fuel production).

## Climate is the only full category

Free data for electronics does not support more. Energy and water stay as partial results.
**Rejected:** dropping them (the workbook had them) and filling gaps with guesses.

## Pedigree matrix for uncertainty, standard library only

Specialists know the method, and 10,000 runs take about a second without numpy. The higher "basic"
variance that ecoinvent uses for transport is not applied, because freight quantities have their own
range.

## The website draws its charts in Python

The script replays charts that are already complete, so the page works without it and a test can read
the numbers. Text uses fonts already on the reader's device.
**Rejected:** a chart library or web fonts from another server (tracking and breakage), and looping
background motion (it explains nothing).

## The laptop comes apart into layers as thick as their footprint

The opening is the result itself, not an illustration beside it. Charging and everything else are layers
too, so the stack adds up to the total.

## Excel for screening, the program for the full study

Edmond rejected two workbooks on 2026-12-21: a flat export that looked generated, and a plain formula
workbook that looked neither organised nor professional. The third has a start sheet, tinted input cells
and headline figures.
**Rejected:** macros (blocked by many companies), a Windows .exe (unsigned, so it triggers warnings), and
supplier scores in the workbook (see below).

## The program is a page in the browser, served by Python itself

Edmond asked for a general, editable program with motion. The browser gives the motion and the layout, and
the calculation stays in the tested Python code. The standard library's server is enough for one person.
**Rejected:** Streamlit (heavy, and it was retired), a desktop toolkit (plain looks, no web layout),
calculating in JavaScript (two versions of the same sums), and bundling Python (a large unsigned download).

## The program starts empty, with a kettle as example

It is for any product, so the laptop is not in the download. The kettle uses library factors only and is
the opposite case: use is 98% of it. Its quantities are labelled as estimates.

## Library factors for disposal cover collection only

That is what the UK government table counts for recycling and burning, and it matches the cut-off
approach. The names say so, to stop anyone reading them as the full impact of waste treatment.

## Supplier scores stay out of the public story

They rate real companies on unverified figures. The command remains because the workbook had it.
The scale mixes units across suppliers, as Edmond chose on 2026-12-12.

## Interpretation notes from the workbook are not imported

The new study has its own conclusions, and a test checks that they match the numbers.

## MIT licence, workbook as test file, ERRORS.md and CLAUDE.md kept out of git

Decided 2026-12-12. The workbook's hidden personal metadata was replaced with generic values.

## The website opens with a story that follows the scroll

Edmond could not follow the first page: it gave the answer before the question and used a new kind of
chart in every section. On 2026-12-22 he chose one drawing that changes as the text scrolls, over a Next
button (recommended, because each press makes one change) and over the old page with better pop-ups. The
design is in [docs/STORY.md](docs/STORY.md). The old page is kept as the full study.
**Rejected:** an animation library (too much for six simple changes), drawings tied to the exact scroll
position (a reader could stop halfway through a change), and letting readers make the corrections in any
order (the totals in between would be false).

## The story has materials, weight and arriving text

Edmond found the first version of the story plain and asked for more motion on 2026-12-22. Each layer got
its own material and colour, which also lets the eye follow it from part to stage of life. Text settles
once per section, which replaces the earlier rule against it on this page only. Still rejected: endless
loops, taking over the scroll, effects that follow the pointer, and an animation library.

## The story text waits for the reader

Edmond found that the text disappeared as he scrolled, on 2026-12-22. The text now holds still beside the
drawing and the scroll goes through the layers instead. This makes the page about half as long again.
Rejected: fading texts in and out in one place, because a reader who scrolls quickly sees none of them, and
locking the scroll.

On 2026-12-23 Edmond found that a fixed picture above scrolling text felt like two halves of a screen. On a
phone the two now share it. Rejected: text on top of the drawing, because labels and text would collide.

## Motion on the other pages answers the reader, and nothing slides in on scroll

Decided 2026-12-21. Movement is short and shows what changed: a marker, a highlight, a count. Rejected:
an animation library, section fade-ins, menus that hide on scroll and buttons that follow the pointer.
They add weight or hide things without helping anyone read the study.

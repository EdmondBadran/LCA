# Design: the website as a story

Status: approved by Edmond and published on 2026-12-22. The waiting text and the guide were added at his
request and published on 2026-12-23. The shared phone screen came after that and is not published yet.

## Why

Edmond read the live page and could not follow it. It gives the answer before the question, never says
what CO2e is at the start, uses a new kind of chart in every section, and plays animations that the
reader does not cause. The website should tell one story that a newcomer can follow by scrolling, with
pictures that answer when pressed, and end at the full study or the program.

**First reader:** a recruiter with no LCA knowledge and about two minutes (assumed, not yet confirmed).
Specialists reach the full study in one press from the first screen.

## What the reader sees

One laptop drawing stays in view. Each short text waits beside it until the next one pushes it away. When a text reaches the middle of the
screen, the drawing changes to match. On a wide screen the drawing is beside the text; on a phone
they share one screen: the drawing fills the space above the text, grows when a text has faded, and is
gently pushed back by the next one. A thin line of six points shows the progress; each point can
be pressed.

| Step | The text says | The drawing does | Pressing it |
|---|---|---|---|
| 1. Meet the laptop | How much climate pollution does one laptop cause? CO2e in one sentence. | A closed laptop | Opens it, by moving to step 2 |
| 2. Open it | Every part has a footprint. The thicker the layer, the bigger it is. Total: 135 kg. | Comes apart into its seven layers | A layer opens a card |
| 3. Follow its life | About 84% has happened before it is first switched on. | The layers regroup into five blocks: materials and parts, assembly, packing and shipping, use, disposal | A block opens a card |
| 4. Find the mistakes | The first spreadsheet said 368 kg. Four groups of fixes lead to 135. | A tall 368 block shrinks and grows. Each fix has its own short text, so the reader makes it by scrolling | A fix opens a card with the reason |
| 5. Change it yourself | What would help most? A longer life beats a cleaner material. | The layers get thinner or thicker | Buttons choose the scenario |
| 6. How sure are we? | Between 117 and 167 in 95% of test runs, and what is left out. | A band around 135 | A card explains the test runs |

The four groups in step 4 are: freight, battery size, what was missing (display, charger, modules, use,
disposal), and better factors. They play in that order only. The effect of a factor is worked out after
the quantities are corrected, so another order would show totals that are not true.

**The ending** has two choices: "See the full study" and "Try your own product".

**A card** holds the name, the kilograms and share, one plain sentence, the sum (quantity x factor), the
source or the word "estimate", and a link to the matching place in the full study. It closes with its
button, Escape or a press outside. On a phone it rises from the bottom.

## Pages

- `index.html`: the story.
- `study.html`: today's page with its charts, tables, method and sources. Its opening is shortened,
  because the story now has the drawing.
- `download.html` and `report.html`: unchanged, apart from links.

## Rules

- Scrolling is never taken over: no locking, no changed speed, no forced stops.
- Scrolling alone tells the whole story. Cards only add detail.
- A change plays once per arrival, takes one to two and a half seconds, and can be interrupted. Scrolling up
  leads back to the earlier drawing.
- Every layer keeps one material and colour through the story. Text is never invisible.
- In "Its parts" and "Its life" the scroll goes through the layers one by one, and a guide under the text
  names the layer it has reached. Coloured words in the text slide their layer out and open its card.
- Everything works by keyboard and touch. Things that can be pressed look like it.
- With reduced motion the drawing changes without movement. Without JavaScript each step shows its own
  finished picture, and the cards are ordinary text.
- One idea per step and at most about 50 words, with no unexplained term.
- Every number comes from the calculation. Python supplies the layers of each scenario.
- The page stays self-contained: one built-in script, no library, no tracking.

## Not included

Running the program online (visitors still download it), sound, video, 3D, a chosen order of fixes, and
any change to the study's numbers.

## Approaches

**How to move through it**

1. **Scrolling with a fixed drawing. Chosen by Edmond on 2026-12-22.** Familiar and good on phones. Fast
   readers can rush past a step, so each step must also make sense on its own.
2. A Next button. One press, one change, but it feels like a slideshow. It was the recommendation.
3. Today's page with better pop-ups. Least work, but it leaves the confusing order.

**How to build it** (proposed)

1. **A small script of our own, using the browser's built-in way to notice which step is in view.**
   Works in all current browsers and keeps the page self-contained.
2. An animation library such as GSAP. Smoother tools for complex scenes, but more weight than six simple
   changes need.
3. Animation tied to the scroll position in CSS. The reader could stop halfway through a change, and
   support in every browser is not confirmed.

## Done when

1. A person who does not know LCA can say, after one read, what was measured, what matters most, and
   what helps most. Edmond tests this.
2. The layers, the life blocks and the fixes each add up to the total in tests, for every scenario shown.
3. Every layer, block and fix opens a card by mouse, touch and keyboard, and focus returns afterwards.
4. The story reads correctly at 375 and 1280 pixels wide, with reduced motion, and without JavaScript.
5. Everything on today's page can still be reached.
6. Tests and code checks pass. `CONTEXT.md`, `README.md` and `MEMORY.md` match; the decision in
   `MEMORY.md` against motion on scroll is replaced with this one and its reason.
7. It goes live only after Edmond has seen it and says so.

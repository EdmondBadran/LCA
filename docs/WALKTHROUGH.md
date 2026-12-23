# Walkthrough of the laptop study

This explains the whole study in plain English: what was asked, how the number is made, how far to trust
it, and where to find each piece. No programming is needed. It takes about ten minutes.

## The short version

A life-cycle assessment (LCA) adds up the environmental impact of a product from raw material to waste.
This one asks where the climate impact of a 13-inch aluminium laptop comes from, and what would reduce it
most.

- The laptop causes **135 kg CO2e** over four years of use. In 95% of random test runs the answer lies
  between 117 and 167.
- About 83% comes from making it. The display and the chips alone are about half.
- Using it for six years instead of four saves the most, 35 kg.

CO2e means carbon dioxide equivalent: other greenhouse gases are converted to the amount of CO2 that
warms the climate as much over 100 years.

## Where it started

The starting point was an Excel workbook that gave 368 kg after a double count in its formulas was fixed.
Two inputs caused most of that:

- **Sea freight.** Freight is counted in tonne-kilometres, which is weight times distance. The workbook had
  20,000, which is only the distance. The laptop and its box weigh 3 kg, or 0.003 tonnes, so the right
  amount is 0.003 x 18,206 km = 54.6 tonne-km. This one cell added 239 kg.
- **The battery.** It was entered as 0.6 kWh. A laptop this size holds about 0.06 kWh. This added 43 kg.

The workbook also said it covered the whole life, but left out the display, the charger, four years of
charging and disposal. Adding those raised the total again. The report lists every correction with its
reason, and the steps add up from 368 to 135.

## The four phases

ISO 14040 and ISO 14044 are the international standards for LCA. They split a study into four phases,
and this one is structured following them. It does not claim to meet every requirement.

### 1. Goal and scope: what is being asked?

The result is for "4 years of use of one 13-inch laptop, delivered to Berlin". This is the **functional
unit**, the service everything is measured against. It is what makes comparisons fair: a laptop that lasts
six years is charged with only four sixths of its production.

The **system boundary** is cradle-to-grave: materials, parts, assembly, packaging, transport, use and
disposal.

### 2. Inventory: what does the laptop need?

The inventory is a list of 16 lines, such as 1.2 kg of aluminium or 15.4 kWh of electricity a year. Each
has a low and a high value, and a source or the label "estimate".

### 3. Impact assessment: how much does each line matter?

Each quantity is multiplied by a **factor**, the impact of one unit. The largest lines are:

| Part | Quantity | Factor (kg CO2e) | Result (kg CO2e) |
|---|---:|---:|---:|
| Display | 1 piece | 36.2 per piece | 36.2 |
| Chips | 12 cm2 | 2.8 per cm2 | 33.6 |
| Charging | 4 years x 15.4 kWh | 0.334 per kWh | 20.6 |
| Aluminium enclosure | 1.2 kg | 14.8 per kg | 17.8 |

Together these four are 80% of the total. The other twelve lines make up the rest.

### 4. Interpretation: what does it mean, and is it solid?

**What helps most.** Each option changes the laptop and calculates again.

| Option | Result (kg CO2e) | Change |
|---|---:|---:|
| As studied | 135 | |
| Six-year life, with one new battery | 100 | -35 |
| Recycled aluminium | 119 | -17 |
| Low-carbon assembly | 133 | -2.5 |
| Air freight instead of sea | 153 | +17 |

The lesson is that a longer life beats a cleaner material, because it spreads everything that went into
the laptop over more years.

**How certain it is.** No input is known exactly. The program calculates the total 10,000 times, each time
with slightly different quantities and factors. How far a factor may move depends on five quality scores:
how reliable, complete, recent, local and technically fitting the source is. The middle 95% of the answers
give the range of 117 to 167. The chip factor matters most: on its own it can move the total between 122
and 159.

**Whether it is plausible.** Apple published 161 kg for a similar laptop, and Fraunhofer IZM 200 kg for the
Framework Laptop. Both are higher, and the report explains why. The main reasons are air freight, small
electronic parts left out here, and five years of use on the US grid in the Framework study.

## Questions worth asking

**Why is it lower than the published studies?** Partly because this laptop travels by sea and is charged
for four years in Germany. Partly because small electronic parts, soldering and cooling are not counted.
Those gaps mean the true figure is more likely higher than lower.

**Is the comparison with Framework an independent check?** No. About three quarters of the result uses data
from that study.

**Which number is the weakest?** The chip factor. Free data on chips is thin, so 2.8 is the middle of a
range derived from a published report. It is labelled as an estimate.

**Why only climate change?** It is the only category with data for every line. Energy and water are shown
in the report as partial. A complete study would add categories such as toxicity and use of resources.

**Does recycling the laptop earn a credit?** No. The study uses the cut-off approach: the laptop carries
the cost of waste treatment, and the benefit of the recovered metal goes to the next product that uses it.

**Is it ISO certified?** No. It follows the structure of the standards. ISO 14044 requires an independent
critical review for comparisons shown to the public, and nobody has carried one out here.

**What would improve it?** Better data for chips and displays, the missing small parts, more impact
categories, and an outside review.

## Where to find things

| To see | Open |
|---|---|
| The two-minute story | [The website](https://edmondbadran.github.io/LCA/) |
| Every number, source and gap | [The report](https://edmondbadran.github.io/LCA/report.html) |
| The inventory and factors | [studies/laptop](../studies/laptop) |
| The corrections and their reasons | [changes.csv](../studies/laptop/changes.csv) |
| How to assess another product | [The program guide](PROGRAM.md) |

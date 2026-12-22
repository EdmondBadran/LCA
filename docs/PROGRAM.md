# LCA program

Make a life-cycle assessment of any product: list its parts, see the climate impact change as you
type, compare scenarios and get a written report. The program follows the four phases of ISO 14040
and 14044. It helps you cover what the standards ask for, but it cannot make a study compliant.

## Start

You need Python 3.10 or newer from <https://www.python.org/downloads/>.

1. Unzip the whole folder first. The program cannot start from inside the zip file.
2. Windows: double-click `start.bat`. Mac or Linux: open a terminal in the folder and run `sh start.sh`.
3. The first start takes a minute or two, because it fetches three small helper packages from the
   internet. After that it works offline.
4. Your browser opens with the program. Keep the other window open while you work; closing it stops
   the program.

Windows may warn that the file comes from the internet and is not signed. The code is all in this
folder, so you can read it before you decide.

## Work through a study

1. **Goal and scope.** Say why you do the study, what the product does and for how many years.
2. **Inventory.** Add each part, material, trip and use of energy. Pick from 86 factors with their sources or
   add your own with its source. For freight, enter weight and distance; the program multiplies them.
3. **Impact.** See which stage and which part matter most, and how sure the result is.
4. **Interpretation.** Try scenarios, note what is missing and write your conclusions. A list shows
   which points of the standards are still open.

New here? Press "Open the kettle example" on the first screen.

## Your files

Everything stays on your computer. Saved studies are plain text files in the `my-studies` folder.
"Save as Excel" gives a workbook that keeps calculating; "Open the report" gives a page you can
print. The same studies also work from the command line, for example:

    .venv\Scripts\python -m lca report my-studies\my-product

After unzipping a newer version over this one, run `.venv\Scripts\python -m pip install .` once before
using the command line. The start files do not need it.

Factors come from the UK government (Open Government Licence v3.0), Ember (CC BY 4.0) and the other
publications listed in `src/lca/library/sources.csv`. The program itself is under the MIT licence.

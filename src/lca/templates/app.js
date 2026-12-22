// The screens of the program. The form below holds everything typed; the server turns it into a
// result after each change, so there is only one place that calculates.
const start = JSON.parse(document.getElementById("start").textContent);
const still = matchMedia("(prefers-reduced-motion: reduce)");
const byId = (id) => document.getElementById(id);
const copy = (value) => JSON.parse(JSON.stringify(value));

let form = copy(start.empty);
let folder = null; // the saved study being edited; null until the first save
let result = null;
let step = 1;
let unsaved = false;
let library = {};

// Small helpers -----------------------------------------------------------------------------------

// Build an element. Text always goes in as text, never as HTML.
function make(tag, options = {}, ...children) {
  const element = document.createElement(tag);
  Object.entries(options).forEach(([key, value]) => {
    if (key.startsWith("on")) element.addEventListener(key.slice(2), value);
    else if (key in element && key !== "list") element[key] = value;
    else element.setAttribute(key, value);
  });
  element.append(...children.filter((child) => child !== null));
  return element;
}

function shape(tag, options, ...children) {
  const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
  Object.entries(options).forEach(([key, value]) => element.setAttribute(key, value));
  element.append(...children);
  return element;
}

function kilos(kg) {
  const size = Math.abs(kg);
  if (size >= 1000) return Math.round(kg).toLocaleString("en");
  if (size >= 100) return kg.toFixed(0);
  if (size >= 10) return kg.toFixed(1);
  if (size >= 0.01 || size === 0) return kg.toFixed(2);
  return size < 0.0001 ? "<0.0001" : kg.toFixed(4);
}

// Read a number by the server's rules (plain_number in form.py). NaN when it could be misread.
function readNumber(typed) {
  const text = typed.trim();
  if (/^\d{1,3}(,\d{3})+\.\d+$/.test(text)) return Number(text.replaceAll(",", ""));
  if (/^[1-9]\d{0,2},\d{3}$/.test(text) || !/^\d*[.,]?\d*$/.test(text) || !/\d/.test(text)) return NaN;
  return Number(text.replace(",", "."));
}

let messageTimer;
const hideMessage = () => (byId("message").hidden = true);
function hideMessageIn(seconds) {
  clearTimeout(messageTimer);
  messageTimer = setTimeout(hideMessage, seconds * 1000);
}
function say(text, undo = null) {
  const back = undo && button("Undo", () => { hideMessage(); undo(); });
  byId("message").replaceChildren(text, ...(back ? [" ", back] : []));
  byId("message").hidden = false;
  hideMessageIn(7);
}
// Pointing at the message or reaching it with the keyboard gives time to read it and to press Undo.
for (const event of ["pointerenter", "focusin"]) byId("message").addEventListener(event, () => clearTimeout(messageTimer));
for (const event of ["pointerleave", "focusout"]) byId("message").addEventListener(event, () => hideMessageIn(3));
// Take a row out of a list, and offer to put it back where it was.
let lastId = 0; // the highest part number ever used, so that a removed part can safely come back
const highestId = () => Math.max(lastId, ...form.lines.map((line) => Number(line.line_id) || 0));
function remove(list, row, name) {
  const byKeyboard = document.activeElement?.matches(":focus-visible");
  lastId = highestId();
  const [place, study] = [list.indexOf(row), form];
  list.splice(place, 1);
  changed();
  show();
  byId("work").focus({ preventScroll: true });
  say(`Removed ${name}.`, () => {
    if (form !== study) return; // another study was opened in the meantime
    list.splice(place, 0, row);
    changed();
    show();
    byId("work").focus({ preventScroll: true });
  });
  if (byKeyboard) byId("message").querySelector("button").focus(); // the message stays while it has focus
}

async function ask(path, body) {
  let answer;
  try {
    answer = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Token": start.token },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Error("The program has stopped. Start it again; what you typed is still in this window.");
  }
  if (answer.ok) return answer;
  const problem = await answer.json().catch(() => null);
  throw new Error(problem ? sentence(problem.error) : "The program was restarted. Save your text and reload this page.");
}
const sentence = (text) => `${text.charAt(0).toUpperCase()}${text.slice(1)}.`;

// Factors: the library plus the user's own ---------------------------------------------------------

function refreshLibrary() {
  library = Object.fromEntries(
    [...start.library, ...form.factors.map((row) => ({ ...row, group: "Your own factors" }))]
      .map((row) => [row.factor_id, row]),
  );
}
const usualStage = {
  Electronics: "Component", Electricity: "Use", "Heat, fuel and water": "Manufacturing",
  Transport: "Transport", "Waste and recycling": "End-of-Life",
};

let picked = null;
function chooseFactor(then) {
  picked = then;
  byId("search").value = "";
  listChoices();
  byId("picker").showModal();
  byId("search").focus();
}
function listChoices() {
  const words = byId("search").value.toLowerCase().split(/\s+/).filter(Boolean);
  const matches = Object.values(library).filter((row) => {
    const text = `${row.name} ${row.group} ${row.note} ${row.region}`.toLowerCase();
    return words.every((word) => text.includes(word));
  });
  const groups = [...new Set(matches.map((row) => row.group))];
  groups.sort((a, b) => (b === "Your own factors") - (a === "Your own factors"));
  byId("choices").replaceChildren(
    ...groups.flatMap((group) => [
      make("h3", { textContent: group }),
      ...matches.filter((row) => row.group === group).map((row) =>
        make("button", { type: "button", className: "option", onclick: () => finishChoice(row.factor_id) },
          make("span", { textContent: row.name }),
          make("span", { textContent: `${Number(row.climate).toPrecision(3)} kg CO2e per ${row.unit}` }),
          make("small", { textContent: [row.region, row.year, row.note].filter(Boolean).join(", ") })),
      ),
    ]),
  );
  if (!matches.length) byId("choices").append(make("p", { textContent: "Nothing found. Try another word, or add your own factor below." }));
}
function finishChoice(id) {
  byId("picker").close();
  picked(id);
}
byId("search").addEventListener("input", listChoices);
byId("picker").addEventListener("keydown", (event) => {
  const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
  if (!step) return;
  const stops = [byId("search"), ...byId("choices").querySelectorAll(".option")];
  event.preventDefault();
  stops[Math.min(Math.max(stops.indexOf(document.activeElement) + step, 0), stops.length - 1)].focus();
});
byId("search").addEventListener("keydown", (event) => {
  const first = byId("choices").querySelector(".option");
  if (event.key === "Enter" && first) { event.preventDefault(); first.click(); }
});
byId("own").addEventListener("click", () => {
  const maker = byId("maker").querySelector("form");
  maker.reset();
  maker.elements.name.value = byId("search").value;
  byId("maker-problem").textContent = "";
  byId("picker").close();
  byId("maker").showModal();
});
byId("maker").querySelector("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const number = Math.max(0, ...form.factors.map((row) => Number(String(row.factor_id).replace(/^OWN-/, "")) || 0));
  const own = { ...Object.fromEntries(new FormData(event.target)), factor_id: `OWN-${number + 1}`, note: "" };
  try {
    // The server reads the factor, so a wrong number is noticed here and not later.
    const answer = await (await ask("/calculate", { form: { ...start.empty, factors: [own] } })).json();
    if (answer.problems.length) throw new Error(sentence(answer.problems[0].text));
  } catch (error) {
    byId("maker-problem").textContent = error.message;
    return;
  }
  if (Number.isFinite(readNumber(own.climate))) own.climate = String(readNumber(own.climate));
  form.factors.push(own);
  refreshLibrary();
  byId("maker").close();
  picked(own.factor_id);
});

// Fields ------------------------------------------------------------------------------------------

function field(label, row, key, { hint = "", long = false, placeholder = "", numeric = false, then = () => {} } = {}) {
  const input = make(long ? "textarea" : "input", {
    value: row[key] ?? "", placeholder, autocomplete: "off",
    oninput: () => { row[key] = input.value; then(); changed(); },
  });
  if (numeric) input.inputMode = "decimal";
  if (row === form) input.dataset.field = key;
  return make("label", {}, label, input, hint ? make("small", { className: "hint", textContent: hint }) : null);
}
function picklist(label, options, value, then) {
  const select = make("select", { onchange: () => then(select.value) },
    ...options.map(([key, text]) => make("option", { value: key, textContent: text })));
  select.value = value;
  return make("label", {}, label, select);
}
const button = (text, onclick, className = "") => make("button", { type: "button", textContent: text, onclick, className });

// Phase 1 -----------------------------------------------------------------------------------------

function showGoal() {
  const empty = !form.lines.length && !form.goal;
  return [
    make("h1", { textContent: "What do you want to find out?" }),
    make("p", { textContent: "ISO 14040 starts here. The answers decide what you count, and they open your report." }),
    empty ? make("div", { className: "start" },
      make("p", { textContent: "First time here? Look at a finished study, change something and watch the result move." }),
      button("Open the kettle example", () => openStudy({ example: true }))) : null,
    make("div", { className: "stack-of-fields" },
      field("Goal", form, "goal", { long: true, hint: "Why you do this study, and which decision it should help with." }),
      field("Functional unit", form, "functional_unit", { placeholder: "5 years of boiling 3 litres of water a day in Germany", hint: "What the product does, how much and for how long. The result is for exactly this." }),
      make("div", { className: "two years" },
        field("Years of use the result covers", form, "service_years", { numeric: true }),
        field("Years one product lasts", form, "life_years", { numeric: true, hint: "If it lasts longer than the years covered, only part of it is counted." })),
      make("div", { className: "two" },
        field("Boundary", form, "boundary", { hint: "Cradle-to-grave covers everything. Cradle-to-gate stops at the factory door." }),
        field("Who is it for?", form, "audience")),
      make("div", { className: "two" },
        field("Author", form, "owner"),
        field("Shipped weight in kg", form, "shipped_mass_kg", { numeric: true, hint: "With packaging. Used to notice freight mistakes. Optional." })),
      field("How impacts are calculated", form, "method", { long: true, hint: "One point on each line. The text is a good default." }),
      field("Assumptions", form, "assumptions", { long: true, hint: "One on each line, for example where the product is made and used." }),
      field("Limitations", form, "limitations", { long: true, hint: "One on each line." })),
    make("p", { className: "add" }, button("Next: list the parts", () => go(2), "main")),
  ];
}

// Phase 2 -----------------------------------------------------------------------------------------

let fresh = null; // the line just added, which slides in
function showInventory() {
  const known = [...start.stages, ...new Set(form.lines.map((line) => line.stage).filter((s) => s && !start.stages.includes(s)))];
  const used = known.filter((stage) => form.lines.some((line) => line.stage === stage));
  const content = [
    make("h1", { textContent: "What does the product need over its life?" }),
    make("p", { textContent: "Add every material, part, trip and use of energy. Enter the amount for one product." }),
    ...used.map((stage) => make("section", { className: "stage" },
      make("h2", {}, stage, make("span", { "data-stage": stage })),
      ...form.lines.filter((line) => line.stage === stage).map(partRow))),
    make("p", { className: "add actions" }, button("Add a part", addPart, "main"),
      form.lines.length ? button("Next: see the impact", () => go(3)) : null),
  ];
  fresh = null;
  return content;
}
function addPart() {
  chooseFactor((id) => {
    const factor = library[id];
    lastId = highestId() + 1;
    const line = {
      line_id: lastId,
      stage: usualStage[factor.group] ?? "Raw Material", part: factor.name, factor_id: id,
      quantity: "", low: "", high: "", per: "unit", source: "", note: "",
    };
    form.lines.push(line);
    fresh = line.line_id;
    changed();
    show();
    const row = document.querySelector(`[data-line="${line.line_id}"]`);
    row.scrollIntoView({ block: "center", behavior: still.matches ? "auto" : "smooth" });
    row.querySelector(".amount input").focus({ preventScroll: true });
  });
}
function partRow(line) {
  const factor = library[line.factor_id];
  const quantity = field("Quantity", line, "quantity", { numeric: true, then: () => (line.unit = factor?.unit) });
  const box = quantity.querySelector("input");
  quantity.append(make("span", { className: "amount" }, box, make("span", { textContent: factor?.unit ?? "" })));
  const material = make("div", {},
    make("label", { textContent: "Material or service" }),
    make("button", { type: "button", className: "choose", textContent: factor?.name ?? "Choose one", "aria-label": `Material or service: ${factor?.name ?? "none"}. Change`, onclick: () => chooseFactor((id) => { line.factor_id = id; line.unit = library[id].unit; changed(); show(); }) }));
  const yearly = make("input", { type: "checkbox", checked: line.per === "year", onchange: () => { line.per = yearly.checked ? "year" : "unit"; changed(); } });
  const more = make("details", { open: Boolean(line.open), ontoggle: () => (line.open = more.open) },
    make("summary", { textContent: "Range, source and stage" }),
    make("div", { className: "two" },
      field("Lowest likely quantity", line, "low", { numeric: true }),
      field("Highest likely quantity", line, "high", { numeric: true }),
      field("Where does the quantity come from?", line, "source", { placeholder: "Weighed, supplier, bill of materials" }),
      field("Note", line, "note"),
      picklist("Life-cycle stage", start.stages.map((stage) => [stage, stage]), line.stage, (stage) => { line.stage = stage; changed(); show(); })),
    make("p", { className: "quiet", textContent: factor ? `Factor: ${factor.climate} kg CO2e per ${factor.unit}. ${sourceText(factor)}` : "" }),
    button("Remove this part", () => removePart(line)));
  return make("div", { className: `part${fresh === line.line_id ? " fresh" : ""}`, "data-line": line.line_id },
    make("div", { className: "row" }, field("Part", line, "part"), material, quantity,
      make("output", { className: "kg", "aria-label": "kg CO2e" })),
    make("div", { className: "meter" }, make("i", { style: "width:0" })),
    factor?.unit === "tonne-km" ? freightHelp(line, box) : null,
    make("p", { className: "problem" }),
    make("label", { className: "checkline", style: "margin-top:.6rem" }, yearly, "Needed every year of use"),
    more);
}
function sourceText(factor) {
  const source = start.sources[factor.source] ?? form.sources[factor.source];
  return `Source: ${source?.citation ?? factor.source}`;
}
// A distance typed as tonne-km is the easiest way to ruin a footprint, so the program multiplies.
function freightHelp(line, quantity) {
  const weight = make("input", { inputMode: "decimal", value: form.shipped_mass_kg });
  const distance = make("input", { inputMode: "decimal" });
  const hint = make("small", { role: "status" });
  const fill = () => {
    const [kg, km] = [readNumber(weight.value), readNumber(distance.value)];
    const amount = (kg * km) / 1000;
    const typed = weight.value.trim() && distance.value.trim();
    hint.textContent = !typed || amount > 0 ? "Fills in the quantity: weight x distance."
      : "Not filled in. Write both numbers without a sign for thousands, for example 18000.";
    if (!(amount > 0)) return;
    quantity.value = line.quantity = String(Number(amount.toPrecision(8)));
    line.unit = "tonne-km";
    if (!line.note || /^[\d.]+ kg x [\d.]+ km$/.test(line.note)) line.note = `${kg} kg x ${km} km`;
    changed();
  };
  weight.addEventListener("input", fill);
  distance.addEventListener("input", fill);
  hint.textContent = "Fills in the quantity: weight x distance.";
  return make("div", { className: "freight" }, make("label", {}, "Weight in kg", weight), make("label", {}, "Distance in km", distance),
    hint);
}
function removePart(line) {
  const touched = form.scenarios.filter((option) => option.lines.some((change) => change.line === line.line_id));
  if (touched.length) {
    say(`"${line.part}" is used in the scenario "${touched[0].name}". Remove it there first.`);
    return;
  }
  remove(form.lines, line, line.part || "the part");
}

// Phase 3 -----------------------------------------------------------------------------------------

const barRow = (name, className = "") => make("div", { className: `bar ${className}` },
  make("span", { textContent: name }), make("span", { className: "track" }, make("i", { style: "width:0" })), make("span", { className: "n" }));

function showImpact() {
  if (!result?.parts.length) return nothingYet("The impact appears here as soon as one part is complete.");
  const swings = result.swings;
  return [
    make("h1", { textContent: headline() }),
    make("p", { textContent: `Climate change, in kg CO2e, for: ${form.functional_unit || "one product (add a functional unit in phase 1)"}` }),
    ...result.warnings.filter((warning) => !warning.includes("% of the climate impact")).map((warning) => make("p", { className: "start", textContent: sentence(warning) })),
    make("h2", { textContent: "By life-cycle stage" }),
    make("div", { id: "stage-bars" }, ...Object.keys(result.stages).map((stage) => barRow(stage))),
    make("h2", { textContent: "By part" }),
    make("div", { id: "part-bars" }, ...result.parts.map((part) => barRow(part.part))),
    make("h2", { textContent: "How sure is it?" }),
    make("p", { textContent: rangeText() }),
    swings.length ? make("p", { textContent: "These inputs move the total most when they take their low or high value. The black line is your result." }) : null,
    make("div", { id: "swing-bars" }, ...swings.map((swing) => barRow(swing.name, "swing"))),
    make("p", { className: "add" }, button("Next: draw conclusions", () => go(4), "main")),
  ];
}
function headline() {
  const [first] = result.parts;
  const share = result.total > 0 ? Math.round((100 * first.kg) / result.total) : 0;
  return result.parts.length > 1 ? `${first.part} is ${share}% of the footprint` : `${first.part} is all there is so far`;
}
function rangeText() {
  if (result.low === result.high) return "There is no range yet. Give your parts a lowest and highest quantity in phase 2.";
  return `In 95% of 1,000 random runs the total lies between ${kilos(result.low)} and ${kilos(result.high)} kg CO2e. The runs vary your quantities within their ranges and the factors by how good their data is.`;
}
function nothingYet(text) {
  return [make("h1", { textContent: "Nothing to show yet" }), make("p", { textContent: text }), button("Go to the inventory", () => go(2), "main")];
}
function fillImpact() {
  const width = (kg, most) => `${most > 0 ? Math.max(0, (100 * kg) / most) : 0}%`;
  const fill = (id, values) => {
    const most = Math.max(...values);
    [...(byId(id)?.children ?? [])].forEach((row, index) => {
      row.querySelector("i").style.width = width(values[index], most);
      row.querySelector(".n").textContent = kilos(values[index]);
    });
  };
  fill("stage-bars", Object.values(result.stages));
  fill("part-bars", result.parts.map((part) => part.kg));
  const from = Math.min(...result.swings.map((swing) => swing.low));
  const span = Math.max(...result.swings.map((swing) => swing.high)) - from;
  [...(byId("swing-bars")?.children ?? [])].forEach((row, index) => {
    const swing = result.swings[index];
    const bar = row.querySelector("i");
    bar.style.left = `${(100 * (swing.low - from)) / span}%`;
    bar.style.width = `${(100 * (swing.high - swing.low)) / span}%`;
    const line = row.querySelector("b") ?? row.querySelector(".track").appendChild(document.createElement("b"));
    line.style.left = `${(100 * (result.total - from)) / span}%`;
    row.querySelector(".n").textContent = `±${kilos((swing.high - swing.low) / 2)}`;
  });
}

// Phase 4 -----------------------------------------------------------------------------------------

function showMeaning() {
  if (!form.lines.length) return nothingYet("Scenarios and conclusions need a product with at least one part.");
  return [
    make("h1", { textContent: "What does it mean?" }),
    make("h2", { textContent: "What if?" }),
    make("p", { textContent: "Try another material, another quantity or a longer life. Every scenario covers the same years of use, so the totals can be compared." }),
    make("div", { id: "versus" }),
    ...form.scenarios.map(scenarioCard),
    make("p", { className: "add" }, button("Add a scenario", () => {
      let number = form.scenarios.length + 1;
      while (form.scenarios.some((option) => option.name === `Scenario ${number}`)) number += 1;
      form.scenarios.push({ name: `Scenario ${number}`, description: "", life_years: "", lines: [{ line: form.lines[0].line_id, factor: "", quantity: "" }] });
      changed();
      show();
      [...document.querySelectorAll(".scenario")].pop().querySelector("input").select();
    })),
    make("h2", { textContent: "Is anything missing?" }),
    make("p", { textContent: "The completeness check: list what you left out, and why that is fine or not." }),
    ...checkRows("completeness", ["Included", "Partly included", "Left out"]),
    make("h2", { textContent: "Do the data fit together?" }),
    make("p", { textContent: "The consistency check: compare the age, place and technology of your data with your product." }),
    ...checkRows("consistency", ["Consistent", "Partly consistent", "Not consistent"]),
    make("h2", { textContent: "Conclusions" }),
    field("One on each line. Say only what the numbers support.", form, "conclusions", { long: true }),
    make("h2", { textContent: "What ISO 14040 and 14044 ask for" }),
    make("p", { textContent: "This list covers the main points. It does not prove that a study meets the standards. To compare products in public, you also need a review by independent experts." }),
    make("ul", { className: "points", id: "points" }),
  ];
}
function scenarioCard(option, index) {
  const parts = form.lines.map((line) => [line.line_id, line.part || "Unnamed part"]);
  const forget = (change) => () => { change.low = change.high = ""; }; // a range from the file no longer fits
  const free = parts.find(([id]) => !option.lines.some((change) => change.line === id));
  const changeRow = (change) => make("div", { className: "change" },
    picklist("Part to change", parts, change.line, (id) => { change.line = Number(id); forget(change)(); changed(); }),
    make("div", {}, make("label", { textContent: "New material or service" }),
      make("button", { type: "button", className: "choose", textContent: library[change.factor]?.name ?? "Keep the same", onclick: () => chooseFactor((id) => { change.factor = id; forget(change)(); changed(); show(); }) })),
    field("New quantity", change, "quantity", { numeric: true, placeholder: "same", then: forget(change) }),
    button("Remove", () => remove(option.lines, change, "the change")));
  return make("section", { className: "scenario", "data-scenario": index },
    make("div", { className: "two" }, field("Scenario", option, "name"), field("Years one product lasts", option, "life_years", { numeric: true, placeholder: `same (${form.life_years})` })),
    ...option.lines.map(changeRow),
    make("p", { className: "problem" }),
    make("p", { className: "actions", style: "margin-top:.9rem" },
      free ? button("Change another part", () => { option.lines.push({ line: free[0], factor: "", quantity: "" }); changed(); show(); }) : null,
      button("Remove the scenario", () => remove(form.scenarios, option, option.name || "the scenario"))));
}
function checkRows(key, choices) {
  return [
    ...form[key].map((row) => make("div", { className: "check" },
      field("What", row, "item"),
      picklist("Status", [...new Set([...choices, row.status])].filter(Boolean).map((text) => [text, text]), row.status, (status) => { row.status = status; changed(); }),
      field("Comment", row, "comment"),
      button("Remove", () => remove(form[key], row, row.item || "the point")))),
    make("p", { className: "add" }, button("Add a point", () => { form[key].push({ item: "", status: choices[key === "completeness" ? 2 : 0], comment: "" }); changed(); show(); })),
  ];
}
function fillMeaning() {
  const versus = byId("versus");
  if (!versus) return;
  const options = [{ name: "As it is now", total: result.total }, ...result.scenarios];
  const most = Math.max(...options.map((option) => option.total));
  if (versus.childElementCount !== options.length) {
    versus.replaceChildren(...options.map((option, index) => barRow("", index ? "versus" : "versus base")));
    versus.getBoundingClientRect(); // so that the bars start at zero and grow
  }
  versus.hidden = options.length === 1;
  [...versus.children].forEach((row, index) => {
    const { name, total } = options[index];
    row.firstChild.textContent = name;
    row.querySelector("i").style.width = `${most > 0 ? (100 * total) / most : 0}%`;
    row.querySelector(".n").textContent = kilos(total);
  });
  const points = byId("points");
  if (!points.childElementCount) {
    points.append(...result.checklist.map((point) => {
      const icon = shape("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }, shape("circle", { cx: 12, cy: 12, r: 10 }), shape("path", { d: "M7 12.5l3.5 3.5L17 9" }));
      return make("li", {}, icon, button(point.text, () => go(point.phase)), make("small", {}));
    }));
    points.getBoundingClientRect();
  }
  [...points.children].forEach((row, index) => {
    const { done } = result.checklist[index];
    row.className = done ? "done" : "";
    row.querySelector("small").textContent = done ? "done" : "open";
  });
}

// The stack: one plate for each life-cycle stage, as thick as its share of the footprint ------------

const signs = {
  "Raw Material": "M20 50L50 14L80 50Z", Component: "M34 20H66V50H34ZM34 28H22M34 42H22M66 28H78M66 42H78",
  Manufacturing: "M18 54V26L38 38V26L58 38V16H82V54Z", Packaging: "M22 16H78V54H22ZM22 30H78M50 30V40",
  Transport: "M14 46V18H56V46ZM56 28H74L86 38V46H56M26 52H34M66 52H74", "Resource Use": "M50 12C62 28 68 36 68 44A18 14 0 0 1 32 44C32 36 38 28 50 12Z",
  Use: "M56 10L34 38H50L44 60L68 30H52Z", "End-of-Life": "M26 40A24 20 0 1 1 40 54M26 40L16 30M26 40L38 32",
};
const thin = 5;
const room = 250; // height shared out between the stages
const spacing = 27;
const layers = start.stages.map((stage) => {
  const left = shape("polygon", { class: "left" });
  const right = shape("polygon", { class: "right" });
  const number = shape("tspan", { class: "kilos" });
  const tag = shape("text", { class: "tag", x: 252 }, number, ` ${stage}`);
  const group = shape("g", { class: "layer none" }, left, right,
    shape("g", { transform: "matrix(1.15 .46 -1.15 .46 0 0)" }, shape("rect", { class: "face", width: 100, height: 70 }), shape("path", { class: "sign", d: signs[stage] })), tag);
  group.addEventListener("click", () => showStage(stage));
  return { stage, group, left, right, number, tag, thick: thin, target: thin, y: 0 };
});
// Drawn from the bottom up, so that upper plates cover lower ones.
byId("stack").append(...layers.map((layer) => layer.group).reverse());

let shown = 0; // the total on the screen, which counts towards the real one
let spread = 0; // 0 = plates closed, 1 = apart
let frame;
function drawStack() {
  let y = 6;
  layers.forEach((layer) => {
    layer.y = y;
    y += layer.thick + spacing * spread;
    const low = 78.2 + layer.thick;
    layer.group.setAttribute("transform", `translate(86 ${layer.y})`);
    layer.left.setAttribute("points", `-80.5,32.2 34.5,78.2 34.5,${low} -80.5,${32.2 + layer.thick}`);
    layer.right.setAttribute("points", `34.5,78.2 115,46 115,${46 + layer.thick} 34.5,${low}`);
    layer.tag.setAttribute("x", 126);
    layer.tag.setAttribute("y", 44 + layer.thick / 2);
    layer.tag.style.opacity = Math.max(0, spread * 4 - 3);
  });
  byId("total").textContent = kilos(shown);
}
function moveStack() {
  cancelAnimationFrame(frame);
  const goal = result?.total ?? 0;
  if (still.matches) {
    layers.forEach((layer) => (layer.thick = layer.target));
    [shown, spread] = [goal, 1];
    drawStack();
    return;
  }
  let last = performance.now();
  const next = (now) => {
    const pull = 1 - Math.exp(-(now - last) / 130); // the same speed on every screen
    last = now;
    layers.forEach((layer) => (layer.thick += (layer.target - layer.thick) * pull));
    shown += (goal - shown) * pull;
    spread += (1 - spread) * pull * 0.6;
    const resting = Math.abs(goal - shown) <= Math.abs(goal) * 0.0005 && spread > 0.998 && layers.every((layer) => Math.abs(layer.target - layer.thick) < 0.1);
    if (resting) {
      layers.forEach((layer) => (layer.thick = layer.target));
      [shown, spread] = [goal, 1];
    }
    drawStack();
    if (!resting) frame = requestAnimationFrame(next);
  };
  frame = requestAnimationFrame(next);
}
function showStage(stage) {
  if (step !== 2) go(2);
  document.querySelector(`[data-stage="${stage}"]`)?.scrollIntoView({ block: "center", behavior: still.matches ? "auto" : "smooth" });
}

// The plate of the part being edited lights up, so the two halves of the screen belong together.
function light(event) {
  const editing = document.activeElement?.closest("[data-line]");
  const id = Number((event.target.closest?.("[data-line]") ?? editing)?.dataset.line);
  const stage = form.lines.find((line) => line.line_id === id)?.stage;
  layers.forEach((layer) => layer.group.classList.toggle("lit", layer.stage === stage));
}
byId("work").addEventListener("focusin", light);
byId("work").addEventListener("pointerover", light);
byId("work").addEventListener("pointerleave", light);

// Results and screens -----------------------------------------------------------------------------

let timer;
let asked = 0;
function changed() {
  unsaved = true;
  tellSaved();
  clearTimeout(timer);
  timer = setTimeout(calculate, 250);
}
async function calculate() {
  const mine = ++asked;
  try {
    const answer = await (await ask("/calculate", { form })).json();
    if (mine !== asked) return; // something newer is on its way
    const before = result ? shapeOf(result) : "";
    result = answer;
    if (step === 3 && before !== shapeOf(result)) show();
    fill();
  } catch (error) {
    if (mine === asked) say(error.message);
  }
}
const shapeOf = (r) => JSON.stringify([r.parts.map((p) => p.part), r.swings.map((s) => s.name), r.warnings]);

function fill() {
  const { total, stages, problems } = result;
  const most = Object.values(stages).reduce((sum, kg) => sum + Math.max(kg, 0), 0);
  layers.forEach((layer) => {
    const kg = stages[layer.stage];
    layer.target = thin + (most > 0 ? (room * Math.max(kg ?? 0, 0)) / most : 0);
    layer.group.classList.toggle("none", kg === undefined);
    layer.number.textContent = kg === undefined ? "" : kilos(kg);
  });
  byId("range").textContent = result.low < result.high ? `95% range: ${kilos(result.low)} to ${kilos(result.high)}` : "";
  byId("stack-text").textContent = result.parts.length
    ? "Each plate is a life-cycle stage, as thick as its share of the total."
    : "Eight empty plates, one for each life-cycle stage. They grow when you add parts.";
  moveStack();

  document.querySelectorAll("[data-line]").forEach((row) => {
    const id = Number(row.dataset.line);
    const part = result.parts.find((other) => other.line === id);
    const problem = problems.find((other) => other.line === id);
    row.querySelector(".kg").textContent = part ? kilos(part.kg) : "";
    row.querySelector(".meter i").style.width = `${part && total > 0 ? Math.max(0, (100 * part.kg) / total) : 0}%`;
    row.querySelector(".problem").textContent = problem ? `${sentence(problem.text)} Not counted yet.` : "";
  });
  document.querySelectorAll("[data-stage]").forEach((label) => {
    const kg = stages[label.dataset.stage];
    label.textContent = kg === undefined ? "" : `${kilos(kg)} kg`;
  });
  document.querySelectorAll("[data-scenario]").forEach((card) => {
    const problem = problems.find((other) => other.scenario === Number(card.dataset.scenario));
    card.querySelector(".problem").textContent = problem ? `${sentence(problem.text)} Not counted yet.` : "";
  });
  document.querySelectorAll("[data-field]").forEach((input) => {
    const problem = problems.find((other) => other.field === input.dataset.field);
    input.classList.toggle("wrong", Boolean(problem));
    input.title = problem ? sentence(problem.text) : "";
  });
  const fieldProblem = problems.find((other) => other.field);
  if (fieldProblem && step === 1) say(sentence(fieldProblem.text));
  fillImpact();
  fillMeaning();
  document.querySelectorAll(".steps button").forEach((tab) => {
    const points = result.checklist.filter((point) => point.phase === Number(tab.dataset.step));
    const done = points.filter((point) => point.done).length;
    tab.querySelector("small").textContent = done === points.length ? "complete" : `${done} of ${points.length} done`;
  });
  ["report", "excel"].forEach((id) => (byId(id).disabled = !result.parts.length));
}

const screens = { 1: showGoal, 2: showInventory, 3: showImpact, 4: showMeaning };
function show() {
  byId("work").replaceChildren(...screens[step]().filter(Boolean));
  if (byId("name").value !== form.name) byId("name").value = form.name;
  document.querySelectorAll(".steps button").forEach((tab) => {
    if (Number(tab.dataset.step) === step) tab.setAttribute("aria-current", "step");
    else tab.removeAttribute("aria-current");
  });
  if (result) fill();
}
function go(number, back = false) {
  const work = byId("work");
  work.style.setProperty("--from", number < step ? "-18px" : "18px");
  // The browser's Back button then leads to the previous phase, not out of the program.
  if (!back && number !== step) history.pushState({ step: number }, "");
  step = number;
  work.classList.remove("enter");
  show();
  work.getBoundingClientRect();
  work.classList.add("enter");
  if (scrollY > work.offsetTop) scrollTo({ top: work.offsetTop - 80 });
  work.focus({ preventScroll: true });
}
document.querySelectorAll(".steps button").forEach((tab) => tab.addEventListener("click", () => go(Number(tab.dataset.step))));
history.replaceState({ step: 1 }, "");
addEventListener("popstate", (event) => {
  document.querySelectorAll("dialog[open]").forEach((box) => box.close());
  go(event.state?.step ?? 1, true);
});
byId("work").addEventListener("animationend", () => byId("work").classList.remove("enter"));
byId("name").addEventListener("input", (event) => { form.name = event.target.value; changed(); });

// Files -------------------------------------------------------------------------------------------

function tellSaved(text) {
  byId("saved").textContent = text ?? (unsaved ? "Not saved yet" : "");
}
async function save() {
  if (!form.name.trim()) {
    say("Give your product a name first.");
    byId("name").focus();
    return;
  }
  if (byId("save").disabled) return;
  const sent = JSON.stringify(form);
  byId("save").disabled = true;
  try {
    const answer = await (await ask("/save", { form, folder })).json();
    folder = answer.folder;
    start.studies = answer.studies;
    unsaved = sent !== JSON.stringify(form);
    tellSaved(unsaved ? undefined : "Saved");
    byId("saved").title = answer.path;
    byId("save").classList.add("done");
    setTimeout(() => byId("save").classList.remove("done"), 1600);
  } catch (error) { say(error.message); }
  byId("save").disabled = false;
}
async function mayLeave() {
  if (!unsaved) return true;
  const box = byId("sure");
  box.returnValue = "stay";
  box.showModal();
  await new Promise((done) => box.addEventListener("close", done, { once: true }));
  return box.returnValue === "leave";
}
function begin(newForm, newFolder) {
  form = { ...copy(start.empty), ...newForm };
  folder = newFolder;
  unsaved = false;
  result = null;
  refreshLibrary();
  tellSaved();
  calculate();
}
async function openStudy(which) {
  byId("opener").close();
  if (!(await mayLeave())) return;
  try {
    const answer = await (await ask("/open", which)).json();
    begin(answer.form, answer.folder);
    go(2);
    if (answer.note) say(answer.note);
  } catch (error) { say(error.message); }
}
byId("new").addEventListener("click", async () => {
  if (!(await mayLeave())) return;
  begin({}, null);
  go(1);
  byId("name").focus();
});
byId("open").addEventListener("click", () => {
  byId("studies").replaceChildren(...start.studies.map((study) => make("li", {}, button(study.name, () => openStudy({ folder: study.folder })))));
  byId("place").textContent = start.studies.length ? `Saved in ${start.folder}` : "No saved studies yet. They will be listed here.";
  byId("opener").showModal();
});
byId("example").addEventListener("click", () => openStudy({ example: true }));
byId("save").addEventListener("click", save);
addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") { event.preventDefault(); save(); }
});
addEventListener("beforeunload", (event) => { if (unsaved) event.preventDefault(); });
document.querySelectorAll("[data-close]").forEach((close) => close.addEventListener("click", () => close.closest("dialog").close()));

["picker", "opener"].forEach((id) => byId(id).addEventListener("click", (event) => {
  if (event.target === byId(id)) byId(id).close(); // a click beside the window
}));

async function fetchFile(id, path, use) {
  const text = byId(id).textContent;
  byId(id).disabled = true;
  byId(id).textContent = "One moment";
  try {
    const address = URL.createObjectURL(await (await ask(path, { form })).blob());
    use(address);
    setTimeout(() => URL.revokeObjectURL(address), 60000);
  } catch (error) { say(error.message); }
  byId(id).textContent = text;
  byId(id).disabled = false;
}
const fileName = () => (form.name || "study").replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-|-$/g, "").toLowerCase() || "study";
byId("excel").addEventListener("click", () => fetchFile("excel", "/excel", (address) => make("a", { href: address, download: `${fileName()}.xlsx` }).click()));
byId("report").addEventListener("click", () => fetchFile("report", "/report", (address) => {
  if (!open(address, "_blank")) make("a", { href: address, download: `${fileName()}-report.html` }).click();
}));

refreshLibrary();
go(1);
calculate();

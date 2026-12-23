// The drawing follows the text: each part of the story has a scene, which says where every slab
// stands. This script moves the slabs from one scene to the next and opens the cards.
const data = JSON.parse(document.getElementById("data").textContent);
const still = matchMedia("(prefers-reduced-motion: reduce)");
const phone = matchMedia("(max-width: 48rem)");
const find = (query, inside = document) => [...inside.querySelectorAll(query)];
const ease = (t) => (t < 0.5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2);
const between = (from, to, t) => from + (to - from) * t;
// Same rounding as short() in site.py.
const kilos = (kg) => kg.toFixed(Math.abs(kg) >= 100 ? 0 : 1);

const drawing = document.getElementById("drawing");
const slabs = find(".slab", drawing).sort((a, b) => a.dataset.index - b.dataset.index);
const tower = document.getElementById("tower");
const labels = new Map(find(".label", drawing).map((label) => [label.dataset.id, label]));
const marks = find(".mark", drawing);
const total = document.getElementById("total");
const scenes = new Map(data.scenes.map((scene) => [scene.id, scene]));
const notes = {
  open: "for four years of use",
  life: "for four years of use",
  mistakes: "in the first spreadsheet (drawn smaller to fit)",
  change: "for four years of use",
  sure: "is our best answer",
};

let current = scenes.get("meet");
let option = 0; // the chosen "What if"
// What the reader sees now, so that a new scene can start from the middle of the last one.
const seen = {
  slabs: current.slabs.map(({ y, t }) => ({ y, t })),
  tower: { ...scenes.get("mistakes").tower },
  labels: new Map(),
  total: 0,
};
for (const name of ["life", "open"]) {
  for (const { id, y } of scenes.get(name).labels) seen.labels.set(id, y);
}

function shape(slab, { y, t }) {
  slab.setAttribute("transform", `translate(123 ${y})`);
  slab.querySelector(".left").setAttribute("points", `-119,50.4 51,122.4 51,${122.4 + t} -119,${50.4 + t}`);
  slab.querySelector(".right").setAttribute("points", `51,122.4 170,72 170,${72 + t} 51,${122.4 + t}`);
}

let frame;
function move(target, seconds) {
  cancelAnimationFrame(frame);
  const from = {
    slabs: seen.slabs.map((slab) => ({ ...slab })),
    tower: { ...seen.tower },
    labels: new Map(seen.labels),
    total: seen.total,
  };
  const draw = (t) => {
    seen.slabs = from.slabs.map((slab, index) => ({
      y: between(slab.y, target.slabs[index].y, t),
      t: between(slab.t, target.slabs[index].t, t),
    }));
    seen.slabs.forEach((slab, index) => shape(slabs[index], slab));
    if (target.tower) {
      seen.tower = { y: between(from.tower.y, target.tower.y, t), t: between(from.tower.t, target.tower.t, t) };
      shape(tower, seen.tower);
    }
    for (const { id, y } of target.labels ?? []) {
      seen.labels.set(id, between(from.labels.get(id), y, t));
      labels.get(id).setAttribute("transform", `translate(123 ${seen.labels.get(id) + 72})`);
    }
    if (target.total !== undefined) {
      seen.total = between(from.total, target.total, t);
      total.textContent = kilos(seen.total);
    }
  };
  if (still.matches || !seconds) {
    draw(1);
    return;
  }
  const start = performance.now();
  const step = (now) => {
    const t = Math.min(Math.max(now - start, 0) / (seconds * 1000), 1);
    draw(ease(t));
    if (t < 1) frame = requestAnimationFrame(step);
  };
  frame = requestAnimationFrame(step);
}

// Slabs higher up must be painted later. Only the order of the last few ever changes.
function stackInOrder(target) {
  const order = slabs.map((_, index) => index).sort((a, b) => target[b].y - target[a].y);
  const holder = document.getElementById("slabs");
  if (order.every((index, place) => holder.children[place] === slabs[index])) return;
  const focused = document.activeElement;
  order.forEach((index) => holder.append(slabs[index]));
  if (slabs.includes(focused)) focused.focus({ preventScroll: true });
}

function show(id, seconds = 1) {
  current = scenes.get(id);
  const chosen = id === "change" ? data.cases[option] : null;
  const target = chosen
    ? { ...current, ...current.options[option], total: chosen.climate }
    : current;
  // A tower of another scale must not shrink into view: it starts at its own height.
  if (target.tower && tower.classList.contains("away")) seen.tower = { ...target.tower };
  tower.classList.toggle("away", !target.tower);
  slabs.forEach((slab) => slab.classList.toggle("away", Boolean(target.tower)));
  const named = new Map((target.labels ?? []).map((label) => [label.id, label]));
  labels.forEach((label, key) => {
    label.classList.toggle("away", !named.has(key));
    if (named.has(key)) label.querySelector(".kg").textContent = kilos(named.get(key).kg);
  });
  marks.forEach((mark, index) => {
    const wanted = target.marks?.[index];
    mark.classList.toggle("away", !wanted);
    if (wanted) drawMark(mark, wanted);
  });
  total.closest("strong").classList.toggle("away", target.total === undefined);
  document.getElementById("readout-note").textContent =
    current.small && id !== "mistakes" ? "after this correction" : notes[id] ?? "";
  drawing.dataset.small = Boolean(current.small);
  stackInOrder(target.slabs);
  makePressable();
  move(target, seconds);
}

function drawMark(mark, { y, kg, text, left }) {
  mark.setAttribute("transform", `translate(123 ${y})`);
  const words = mark.querySelector("text");
  words.setAttribute("x", left ? -119 : 202);
  words.setAttribute("y", left ? 0 : 79);
  words.textContent = left ? text : `${kilos(kg)} ${text}`;
  find("path", mark)[1].style.display = left ? "none" : "";
}

// Pressing: in some scenes the slabs are buttons, one for each layer or stage of life.
let groups = []; // from top to bottom: { key, members }
function makePressable() {
  const field = current.id === "meet" ? "layer" : current.group;
  const byKey = new Map();
  if (field) {
    const top = (index) => current.slabs[index].y;
    slabs.map((_, index) => index).sort((a, b) => top(a) - top(b)).forEach((index) => {
      const key = current.id === "meet" ? "meet" : slabs[index].dataset[field];
      byKey.set(key, [...(byKey.get(key) ?? []), slabs[index]]);
    });
  }
  groups = [...byKey].map(([key, members]) => ({ key, members }));
  slabs.forEach((slab) => {
    slab.classList.remove("picked");
    slab.classList.toggle("pressable", Boolean(field));
    ["role", "tabindex", "aria-label"].forEach((name) => slab.removeAttribute(name));
    slab.setAttribute("aria-hidden", "true");
  });
  groups.forEach(({ key, members: [first] }, place) => {
    first.removeAttribute("aria-hidden");
    first.setAttribute("role", "button");
    first.setAttribute("tabindex", place === 0 ? 0 : -1);
    const label = current.labels?.find(({ id }) => id === key);
    first.setAttribute("aria-label", label ? `${label.name}: ${kilos(label.kg)} kg CO2e. Show details.` : "Open the laptop");
  });
  tower.classList.toggle("pressable", Boolean(current.tower) && current.id !== "mistakes");
}
const groupOf = (slab) => groups.find(({ members }) => members.includes(slab));
const light = (chosen) => groups.forEach((group) =>
  group.members.forEach((slab) => slab.classList.toggle("picked", group === chosen)));
function press(slab) {
  const group = groupOf(slab);
  if (!group) return;
  if (group.key === "meet") document.getElementById("open").scrollIntoView();
  else openCard(group.key, group.members[0]);
}
slabs.forEach((slab) => {
  slab.addEventListener("pointerenter", () => light(groupOf(slab)));
  slab.addEventListener("pointerleave", () => light(null));
  slab.addEventListener("focus", () => light(groupOf(slab)));
  slab.addEventListener("blur", () => light(null));
  slab.addEventListener("click", () => press(slab));
  slab.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      press(slab);
      return;
    }
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    const next = groups[groups.indexOf(groupOf(slab)) + step];
    if (!step) return;
    event.preventDefault();
    if (!next) return;
    slab.setAttribute("tabindex", -1);
    next.members[0].setAttribute("tabindex", 0);
    next.members[0].focus({ preventScroll: true });
  });
});
tower.addEventListener("click", () => {
  if (!tower.classList.contains("pressable")) return;
  openCard(current.id, document.querySelector(`[data-card="${current.id}"]`));
});

// Cards.
const card = document.getElementById("card");
let opener;
function openCard(id, from) {
  opener = from;
  const article = document.getElementById(`card-${id}`).cloneNode(true);
  article.removeAttribute("id");
  article.querySelector("h3").id = "card-title";
  card.querySelector(".inside").replaceChildren(article);
  card.showModal();
  card.scrollTop = 0;
}
find("[data-card]").forEach((button) =>
  button.addEventListener("click", () => openCard(button.dataset.card, button)));
card.querySelector(".close").addEventListener("click", () => card.close());
card.addEventListener("click", (event) => {
  const { left, right, top, bottom } = card.getBoundingClientRect();
  const outside = event.clientX < left || event.clientX > right || event.clientY < top || event.clientY > bottom;
  if (event.target === card && outside) card.close();
});
card.addEventListener("close", () => opener?.focus({ preventScroll: true }));

// What if.
find("input[name=case]").forEach((input) => input.addEventListener("change", () => {
  option = Number(input.value);
  const chosen = data.cases[option];
  const less = data.cases[0].climate - chosen.climate;
  const change = option === 0 ? "" : ` ${kilos(Math.abs(less))} kg ${less > 0 ? "less" : "more"}.`;
  document.getElementById("case-text").textContent = chosen.description + change;
  document.getElementById("case-spoken").textContent = `${chosen.name}: ${kilos(chosen.climate)} kg CO2e.${change}`;
  show("change", 0.7);
}));

// The last part of the text whose top has passed one line of the screen decides the scene. On a phone
// the line lies lower, because the drawing covers the top.
const beats = find(".beat");
const points = find(".path li a");
function mark(id) {
  const fixes = new Set(find(".fix").map((beat) => beat.id));
  const chapter = points.findIndex((point) => point.hash === `#${fixes.has(id) ? "mistakes" : id}`);
  points.forEach((point, index) => {
    point.toggleAttribute("aria-current", false);
    if (index === chapter) point.setAttribute("aria-current", "step");
    point.parentElement.classList.toggle("done", index < chapter);
  });
}
function follow(seconds) {
  const line = innerHeight * (phone.matches ? 0.72 : 0.55);
  const passed = beats.filter((beat) => beat.getBoundingClientRect().top < line);
  const { id } = passed.at(-1) ?? beats[0];
  if (id === current.id && seconds) return;
  show(id, seconds);
  mark(id);
}
let waiting = false;
function followSoon() {
  if (waiting) return;
  waiting = true;
  requestAnimationFrame(() => {
    waiting = false;
    follow(1);
  });
}
addEventListener("scroll", followSoon, { passive: true });
addEventListener("resize", followSoon);
follow(0);
setTimeout(() => drawing.classList.add("ready"), 100);

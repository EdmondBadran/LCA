// The drawing follows the text: each part of the story has a scene, which says where every slab
// stands. This script moves the slabs from one scene to the next and opens the cards.
const data = JSON.parse(document.getElementById("data").textContent);
const still = matchMedia("(prefers-reduced-motion: reduce)");
const phone = matchMedia("(max-width: 48rem)");
const find = (query, inside = document) => [...inside.querySelectorAll(query)];
const ease = (t) => (t < 0.5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2);
// Arrives a touch too far and settles, like something with weight.
const settle = (t) => 1 + 1.9 * (t - 1) ** 3 + 0.9 * (t - 1) ** 2;
// The stretch of an animation between two moments, as its own 0 to 1.
const during = (t, start, end) => Math.min(Math.max((t - start) / (end - start), 0), 1);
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

const lid = document.getElementById("lid");
const chunk = document.getElementById("chunk");
const floor = document.getElementById("floor");
const runs = document.getElementById("runs");
const WHOLE = [0, 0, 550, 640]; // the drawing seen in full
const OPEN = { angle: 104, lift: 0 }; // the screen standing up
const OFF = { angle: 180, lift: 1 }; // the screen lying on top as the first layer

let current = scenes.get("meet");
let option = 0; // the chosen "What if"
const bottoms = (list) => list.map(({ y, t }) => ({ bottom: y + t, t }));
// What the reader sees now, so that a new scene can start from the middle of the last one.
let seen = {
  slabs: bottoms(current.slabs),
  tower: { ...scenes.get("mistakes").tower },
  labels: new Map(),
  total: 0,
  lid: { angle: 0, lift: 0 },
  view: current.view,
  chunk: { x: 0, y: 0, opacity: 0 },
};
for (const name of ["life", "open"]) {
  for (const { id, y } of scenes.get(name).labels) seen.labels.set(id, y);
}

function shape(slab, { y, t }) {
  slab.setAttribute("transform", `translate(123 ${y})`);
  slab.querySelector(".left").setAttribute("points", `-119,50.4 51,122.4 51,${122.4 + t} -119,${50.4 + t}`);
  slab.querySelector(".right").setAttribute("points", `51,122.4 170,72 170,${72 + t} 51,${122.4 + t}`);
}

// The screen turns on the back edge of the case. Lifted off, it lies flat where the first layer is.
function turnLid({ angle, lift }) {
  const flat = lift === 1;
  lid.style.display = flat ? "none" : "";
  slabs[0].querySelector(".top").style.display = flat ? "" : "none";
  slabs[0].querySelector(".rim").style.display = flat ? "" : "none";
  if (flat) return;
  const turn = (angle * Math.PI) / 180;
  const down = [-1.7 * Math.cos(turn), 0.72 * Math.cos(turn) - 2.18 * Math.sin(turn)];
  const top = (index) => seen.slabs[index].bottom - seen.slabs[index].t;
  lid.setAttribute("transform", `translate(${123 - 119 * lift} ${between(top(1), top(0) + 50.4, lift)})`);
  lid.querySelector(".lid").setAttribute("transform", `matrix(1.7 0.72 ${down[0]} ${down[1]} 0 0)`);
  const facingUs = 1.7 * down[1] - 0.72 * down[0] < 0;
  lid.querySelector(".inner").setAttribute("display", facingUs ? "" : "none");
  lid.querySelector(".outer").setAttribute("display", facingUs ? "none" : "");
}

let frame;
function move(target, seconds) {
  cancelAnimationFrame(frame);
  const from = { ...seen, labels: new Map(seen.labels) };
  const goal = {
    slabs: bottoms(target.slabs),
    lid: target.id === "meet" ? OPEN : OFF,
    view: target.view ?? WHOLE,
  };
  const thickness = (list) => list.reduce((sum, { t }) => sum + t, 0);
  // Growing layers first spread out as thin sheets and then swell to the size of their footprint.
  const growing = thickness(goal.slabs) > thickness(from.slabs) + 60;
  const shrinking = thickness(goal.slabs) < thickness(from.slabs) - 60;
  const draw = (t) => {
    const mix = (a, b, way) => (t === 1 ? b : between(a, b, way));
    const steady = ease(t);
    seen = { ...seen };
    seen.slabs = from.slabs.map((slab, index) => {
      const wait = 0.025 * index;
      const place = settle(during(t, wait, growing ? 0.62 + wait : 0.75 + wait));
      const size = growing ? settle(during(t, 0.42 + wait, 0.75 + wait)) : ease(during(t, 0, shrinking ? 0.6 : 0.9));
      return {
        bottom: mix(slab.bottom, goal.slabs[index].bottom, place),
        t: Math.max(mix(slab.t, goal.slabs[index].t, size), 0),
      };
    });
    seen.slabs.forEach(({ bottom, t: thick }, index) => shape(slabs[index], { y: bottom - thick, t: thick }));
    const turning = ease(during(t, 0, 0.62));
    seen.lid = {
      angle: mix(from.lid.angle, goal.lid.angle, turning),
      lift: mix(from.lid.lift, goal.lid.lift, turning),
    };
    turnLid(seen.lid);
    seen.view = from.view.map((value, index) => mix(value, goal.view[index], steady));
    drawing.setAttribute("viewBox", seen.view.join(" "));
    if (target.tower) {
      seen.tower = { y: mix(from.tower.y, target.tower.y, steady), t: mix(from.tower.t, target.tower.t, steady) };
      shape(tower, seen.tower);
    }
    const lowest = target.tower ? 505 : Math.max(...seen.slabs.map(({ bottom }) => bottom));
    floor.setAttribute("transform", `translate(123 ${lowest})`);
    if (target.chunk) {
      const way = target.chunk.up ? settle(during(t, 0.1, 0.75)) : during(t, 0.22, 0.95) ** 2;
      const rest = target.chunk.up ? { x: 0, y: 0, opacity: 1 } : { x: 210, y: 30, opacity: 0 };
      seen.chunk = {
        x: mix(from.chunk.x, rest.x, way),
        y: mix(from.chunk.y, rest.y, way),
        opacity: mix(from.chunk.opacity, rest.opacity, target.chunk.up ? during(t, 0.05, 0.3) : during(t, 0.55, 0.95)),
      };
      shape(chunk, target.chunk);
      chunk.setAttribute("transform", `translate(${123 + seen.chunk.x} ${target.chunk.y + seen.chunk.y})`);
      chunk.style.opacity = seen.chunk.opacity;
    }
    if (target.runs) {
      const landed = Math.round(runs.children.length * during(t, 0.25, 1) ** 1.6);
      [...runs.children].forEach((line, index) => { line.style.opacity = index < landed ? 0.22 : 0; });
    }
    for (const { id, y } of target.labels ?? []) {
      seen.labels = new Map(seen.labels).set(id, mix(from.labels.get(id), y, steady));
      labels.get(id).setAttribute("transform", `translate(123 ${seen.labels.get(id) + 72})`);
    }
    if (target.total !== undefined) {
      seen.total = mix(from.total, target.total, steady);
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
    draw(t);
    if (t < 1) frame = requestAnimationFrame(step);
  };
  frame = requestAnimationFrame(step);
}

// The test runs the program really made, as lines around the tower.
for (const y of scenes.get("sure").runs) {
  const line = document.createElementNS("http://www.w3.org/2000/svg", "path");
  line.setAttribute("d", "M-119 50.4L51 122.4L170 72");
  line.setAttribute("transform", `translate(123 ${y})`);
  runs.append(line);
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

const pace = { open: 1.7, sure: 2.6 };
function show(id, seconds = pace[id] ?? 1.2) {
  const last = data.scenes.indexOf(current);
  current = scenes.get(id);
  // One correction after the other: the piece is cut off or put on. Otherwise only the size changes.
  const next = data.scenes.indexOf(current) === last + 1;
  const chosen = id === "change" ? data.cases[option] : null;
  const target = chosen
    ? { ...current, ...current.options[option], total: chosen.climate }
    : current;
  // A tower of another scale must not shrink into view: it starts at its own height.
  if (target.tower && tower.classList.contains("away")) seen.tower = { ...target.tower };
  if (target.chunk && next) {
    if (!target.chunk.up) seen.tower = { ...target.tower };
    seen.chunk = target.chunk.up ? { x: 0, y: -120, opacity: 0 } : { x: 0, y: 0, opacity: 1 };
  } else {
    seen.chunk = { x: 0, y: 0, opacity: 0 };
  }
  chunk.classList.toggle("away", !target.chunk);
  chunk.classList.toggle("up", Boolean(target.chunk?.up));
  chunk.style.opacity = target.chunk ? seen.chunk.opacity : 0;
  runs.style.display = target.runs ? "" : "none";
  drawing.classList.toggle("whole", id === "meet");
  drawing.parentElement.classList.toggle("wrong", Boolean(target.small));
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
  showDelta(chosen);
  stackInOrder(target.slabs);
  makePressable();
  move(target, seconds);
}

const delta = document.getElementById("delta");
function showDelta(chosen) {
  const change = chosen ? chosen.climate - data.cases[0].climate : 0;
  delta.hidden = true;
  if (!change) return;
  void delta.offsetWidth; // so that the next choice pops in again
  delta.hidden = false;
  delta.classList.toggle("more", change > 0);
  delta.textContent = `${change > 0 ? "+" : "\u2212"}${kilos(Math.abs(change))} kg`;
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
let toured = null; // the group the scroll has reached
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
  toured = null;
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
  // A slab that is no longer a button must not keep the keyboard's place.
  const focused = document.activeElement;
  if (slabs.includes(focused) && !focused.hasAttribute("role")) focused.blur();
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
  slab.addEventListener("pointerleave", () => light(toured));
  slab.addEventListener("focus", () => light(groupOf(slab)));
  slab.addEventListener("blur", () => light(toured));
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
find("[data-card]").forEach((button) => {
  // Words in the text are tied to the drawing: pointing at one slides its layer out.
  const point = () => light(groups.find(({ key }) => key === button.dataset.card) ?? toured);
  button.addEventListener("pointerenter", point);
  button.addEventListener("focus", point);
  button.addEventListener("pointerleave", () => light(toured));
  button.addEventListener("blur", () => light(toured));
  button.addEventListener("click", (event) => {
    event.preventDefault();
    openCard(button.dataset.card, button);
  });
});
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
  show("change", 0.8);
}));

// The last part of the text whose top has passed one line of the screen decides the scene. On a phone
// the line lies near the bottom, so that the drawing changes while it has the screen to itself.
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
  const line = innerHeight * (phone.matches ? 0.92 : 0.55);
  const passed = beats.filter((beat) => beat.getBoundingClientRect().top < line);
  const { id } = passed.at(-1) ?? beats[0];
  if (id === current.id && seconds !== 0) return;
  show(id, seconds);
  mark(id);
}
// How far the text of a part has waited, and how far it can.
const FADE = 110; // the last stretch of the wait, in which the text fades on a phone
function waited(beat) {
  const words = beat.querySelector(".words");
  const { paddingTop, paddingBottom } = getComputedStyle(beat);
  return {
    room: beat.clientHeight - parseFloat(paddingTop) - parseFloat(paddingBottom) - words.offsetHeight,
    moved: words.getBoundingClientRect().top - beat.getBoundingClientRect().top - parseFloat(paddingTop),
  };
}

// On a phone: the drawing takes all the space above the text. When one text has faded the drawing grows,
// and the next text gently pushes it back, so the two never cover each other.
const stage = document.querySelector(".stage");
function share() {
  const all = find(".words");
  if (!phone.matches) {
    stage.style.height = stage.style.transform = "";
    all.forEach((words) => { words.style.opacity = words.style.maskImage = words.style.pointerEvents = ""; });
    return;
  }
  const top = parseFloat(getComputedStyle(stage).top);
  const least = innerHeight * 0.34;
  let floor = innerHeight;
  let away = 0;
  all.forEach((words, index) => {
    const beat = words.parentElement;
    const place = words.getBoundingClientRect().top;
    const rest = innerHeight - words.offsetHeight - 16;
    const last = index === all.length - 1;
    const { room, moved } = waited(beat);
    const fade = last ? 0 : during(moved, room - FADE, room - 2); // heights are rounded
    words.style.opacity = 1 - fade;
    words.style.pointerEvents = fade > 0.6 ? "none" : "";
    if (last) away = Math.max(rest - place, 0); // the end of the story: both leave together
    const grown = during(rest - place, 0, 240);
    const line = fade < 1 ? Math.max(place, last ? rest : 0) : between(rest, innerHeight, grown ** 2 * (3 - 2 * grown));
    // With reduced motion the drawing only changes size when the scene does.
    if (still.matches) floor = beat.id === current.id ? rest : floor;
    else if (place < innerHeight) floor = Math.min(floor, line);
    // Text too tall for the screen dissolves below the drawing instead of covering it.
    const hidden = least - place - away;
    words.style.maskImage = hidden > 0 && fade < 1 && !away
      ? `linear-gradient(transparent ${hidden}px, #000 ${hidden + 28}px)` : "";
  });
  stage.style.height = `${Math.max(floor, least) - top - 8}px`;
  stage.style.transform = away ? `translateY(${-away}px)` : "";
}

// While the text waits, scrolling goes through the layers from top to bottom.
function tour() {
  const beat = document.getElementById(current.id);
  const guide = beat.querySelector(".tour");
  if (!guide) return;
  const { room, moved } = waited(beat);
  const place = Math.floor((moved / Math.max(room - (phone.matches ? FADE : 0), 1)) * groups.length);
  const reached = groups[Math.min(Math.max(place, 0), groups.length - 1)];
  if (reached === toured) return;
  toured = reached;
  light(toured);
  const { name, kg } = current.labels.find(({ id }) => id === toured.key);
  const part = (100 * kg) / current.labels.reduce((sum, label) => sum + label.kg, 0);
  guide.dataset.card = toured.key;
  guide.className = `tour is-${toured.key}`;
  guide.querySelector(".what").innerHTML = "<strong></strong> <span></span>";
  guide.querySelector("strong").textContent = name;
  guide.querySelector(".what span").textContent = `${kilos(kg)} kg, ${part.toFixed(0)}%. See why`;
  guide.querySelector("i").style.width = `${part}%`;
}
const measure = (words) => words.parentElement.style.setProperty("--tall", `${words.offsetHeight}px`);
const resized = new ResizeObserver((entries) => {
  entries.forEach(({ target }) => measure(target));
  followSoon();
});
let waiting = false;
find(".words").forEach((words) => {
  measure(words); // at once, so that nothing jumps before the first report
  resized.observe(words);
});

function followSoon() {
  if (waiting) return;
  waiting = true;
  requestAnimationFrame(() => {
    waiting = false;
    follow();
    share();
    tour();
    showProgress();
  });
}
addEventListener("scroll", followSoon, { passive: true });
addEventListener("resize", followSoon);
const fill = document.querySelector(".path .fill");
function showProgress() {
  const end = document.querySelector(".ending").offsetTop - innerHeight * 0.55;
  fill.style.transform = `scaleX(${Math.min(Math.max(scrollY / end, 0), 1)})`;
}
showProgress();
follow(0);
share();
tour();
setTimeout(() => drawing.classList.add("ready"), 100);

if (!still.matches) {
  // Text that is not on the screen yet will arrive with a short movement.
  const arrivals = new IntersectionObserver((entries) => entries.forEach((entry) => {
    if (!entry.isIntersecting) return;
    entry.target.classList.add("seen");
    arrivals.unobserve(entry.target);
  }), { rootMargin: "0px 0px -22% 0px" });
  [...beats, document.querySelector(".ending")].forEach((part) => arrivals.observe(part));
  document.documentElement.classList.add("moving");
  if (current.id === "meet") {
    // The laptop opens as a greeting.
    seen.lid = { angle: 0, lift: 0 };
    turnLid(seen.lid);
    setTimeout(() => { if (current.id === "meet") move(current, 1.9); }, 350);
  }
}

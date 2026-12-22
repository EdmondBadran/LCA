// The page arrives finished. This script replays how each chart came about, once, when the reader
// reaches it. Nothing plays if the reader has asked their device for less motion.
const data = JSON.parse(document.getElementById("data").textContent);
const still = matchMedia("(prefers-reduced-motion: reduce)");
const find = (query, inside = document) => [...inside.querySelectorAll(query)];
const ease = (t) => (t < 0.5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2);
// Same rounding as short() in site.py.
const kilos = (kg) => kg.toFixed(Math.abs(kg) >= 100 ? 0 : 1);

const running = {};
function animate(name, seconds, draw) {
  cancelAnimationFrame(running[name]);
  const start = performance.now();
  const step = (now) => {
    const t = Math.min(Math.max(now - start, 0) / (seconds * 1000), 1);
    draw(t);
    if (t < 1) running[name] = requestAnimationFrame(step);
  };
  draw(0);
  running[name] = requestAnimationFrame(step);
}

// Opening: a closed laptop comes apart, and each layer grows to the size of its footprint.
const drawing = document.getElementById("laptop");
const layers = find(".layer", drawing).reverse().map((group) => ({
  group,
  y: Number(group.dataset.y),
  thickness: Number(group.dataset.t),
  left: group.querySelector(".left"),
  right: group.querySelector(".right"),
  label: group.querySelector(".label"),
}));
function openLaptop(t) {
  const open = ease(t);
  const thin = 7;
  const middle = drawing.viewBox.baseVal.height / 2 - 90;
  layers.forEach((layer, index) => {
    const thick = thin + (layer.thickness - thin) * open;
    const closed = middle + index * thin;
    layer.group.setAttribute("transform", `translate(123 ${closed + (layer.y - closed) * open})`);
    layer.left.setAttribute("points", `-119,50.4 51,122.4 51,${122.4 + thick} -119,${50.4 + thick}`);
    layer.right.setAttribute("points", `51,122.4 170,72 170,${72 + thick} 51,${122.4 + thick}`);
    layer.label.setAttribute("transform", `translate(0 ${72 + thick / 2})`);
    layer.label.style.opacity = Math.max(0, (t - 0.75) * 4);
  });
  document.getElementById("count").textContent = Math.round(data.total * open);
}

// Change log: one correction after another, each starting where the last one ended.
const falls = find("#changes .fall").map((row) => {
  const bar = row.querySelector(".track i");
  return { row, bar, left: parseFloat(bar.style.left), width: parseFloat(bar.style.width) };
});
function dropTotal(t) {
  falls.forEach(({ row, bar, left, width }, index) => {
    const part = ease(Math.min(Math.max(t * falls.length - index, 0), 1));
    row.style.opacity = part > 0 ? 1 : 0.15;
    bar.style.width = `${width * part}%`;
    if (row.classList.contains("down")) bar.style.left = `${left + width * (1 - part)}%`;
  });
}

// Flow: one dot per kilogram travels from its part to its stage.
let dots = [];
const visibleFlow = () => find(".flow").find((svg) => svg.getBoundingClientRect().width > 0);
function sendDots() {
  dots.forEach(({ dot }) => dot.remove());
  const chart = visibleFlow();
  dots = find(".ribbon", chart).flatMap((path) => {
    const length = path.getTotalLength();
    const size = Number(path.getAttribute("stroke-width"));
    return Array.from({ length: Number(path.dataset.dots) }, (_, index) => {
      const dot = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      dot.setAttribute("class", "dot");
      dot.setAttribute("r", chart.classList.contains("wide") ? 3.2 : 2.4);
      chart.append(dot);
      const lane = (((index * 0.618) % 1) - 0.5) * Math.max(size - 6, 0);
      return { dot, path, length, lane, start: Math.random() * 0.6 };
    });
  });
  animate("flow", 6, (t) => {
    dots.forEach(({ dot, path, length, lane, start }) => {
      const way = Math.min(Math.max((t - start) / 0.4, 0), 1);
      const point = path.getPointAtLength(ease(way) * length);
      dot.setAttribute("cx", point.x);
      dot.setAttribute("cy", point.y + lane);
      dot.style.opacity = way === 0 || way === 1 ? 0 : 1;
    });
  });
}

// Uncertainty: drop the real runs into their bars, in the order the program made them.
const columns = find(".columns i");
const finished = columns.map((column) => column.style.height);
const tallest = Math.max(...columns.map((_, bin) => data.order.filter((b) => b === bin).length));
function countRuns() {
  const counts = columns.map(() => 0);
  let done = 0;
  animate("sure", 4, (t) => {
    // Slow at first, so single runs can be seen landing.
    const target = Math.round(data.order.length * t ** 3);
    for (; done < target; done++) counts[data.order[done]]++;
    columns.forEach((column, bin) => {
      column.style.height = t === 1 ? finished[bin] : `${(100 * counts[bin]) / tallest}%`;
    });
    document.getElementById("runs").textContent = done.toLocaleString("en");
  });
}

// What if: show the chosen option next to the laptop as studied.
const base = data.cases[0];
const widest = Math.max(...data.cases.flatMap((option) => option.stages.map(([, kg]) => kg)));
const bars = find(".outcome .bar");
function choose(index) {
  const option = data.cases[index];
  const change = option.climate - base.climate;
  document.getElementById("case-total").textContent = kilos(option.climate);
  document.getElementById("case-change").textContent =
    index === 0 ? "" : `${kilos(Math.abs(change))} kg ${change < 0 ? "less" : "more"}`;
  document.getElementById("case-text").textContent = option.description;
  bars.forEach((bar, row) => {
    const kg = option.stages[row][1];
    bar.querySelector("i").style.width = `${(100 * kg) / widest}%`;
    bar.querySelector("b").style.left = `${(100 * base.stages[row][1]) / widest}%`;
    bar.querySelector(".value").textContent = kilos(kg);
  });
}
find("input[name=case]").forEach((input) =>
  input.addEventListener("change", () => choose(Number(input.value))),
);
choose(Number(document.querySelector("input[name=case]:checked").value));
document.querySelector(".chooser").hidden = false;

const plays = {
  laptop: () => animate("laptop", 2.6, openLaptop),
  changes: () => animate("changes", 5, dropTotal),
  flow: sendDots,
  sure: countRuns,
};
if (!still.matches) {
  const targets = {
    laptop: drawing,
    changes: document.querySelector(".falls"),
    flow: visibleFlow(),
    sure: document.querySelector(".columns"),
  };
  const watcher = new IntersectionObserver((entries) => {
    entries.filter((entry) => entry.isIntersecting).forEach((entry) => {
      watcher.unobserve(entry.target);
      plays[Object.keys(targets).find((name) => targets[name] === entry.target)]();
    });
  }, { threshold: 0.35 });
  Object.values(targets).forEach((target) => watcher.observe(target));
  find("[data-replay]").forEach((button) => {
    button.hidden = false;
    button.addEventListener("click", () => plays[button.dataset.replay]());
  });
}

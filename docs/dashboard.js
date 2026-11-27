"use strict";

const data = window.QF600_RESULTS;
const metadata = {
  market: { label: "Market", color: "#c4d5e3" },
  base: { label: "Base Portfolio ML", color: "#7db2fb" },
  static: { label: "Static ML*", color: "#e8a47f" },
  it1: { label: "Iteration 1", color: "#51c7c7" },
  it2: { label: "Iteration 2", color: "#c6a9ff" },
  it3: { label: "Iteration 3", color: "#b7f18e" },
  fourier: { label: "Fourier + FFN", color: "#f4cf76" },
};
const chartMetrics = {
  cumulative: "Additive net excess return since January 2020.",
  active: "Cumulative net return minus the US high-cap Market.",
  drawdown: "Drop from each strategy’s additive net-return peak.",
};
const visible = new Set(["market", "base", "it3"]);
let metric = "cumulative";
let hoverIndex = null;
let scale = null;

const $ = (id) => document.getElementById(id);
const percent = (decimal) => (100 * decimal).toFixed(2) + "%";
const bp = (decimal) => (10000 * decimal).toFixed(2) + " bp";
const signed = (number, digits = 2) => (number > 0 ? "+" : "") + number.toFixed(digits);
const monthFormat = new Intl.DateTimeFormat("en", { month: "short", year: "numeric", timeZone: "UTC" });
const canvas = $("chart");
const context = canvas.getContext("2d");
const tooltip = $("chart-tooltip");
const legendButtons = new Map();

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function dot(color) {
  const marker = element("span", undefined, "series-dot");
  marker.style.setProperty("--series-color", color);
  return marker;
}

function additive(returns) {
  let total = 0;
  let peak = 0;
  const cumulative = [0];
  const drawdown = [0];
  for (const value of returns) {
    total += value;
    peak = Math.max(peak, total);
    cumulative.push(total * 100);
    drawdown.push((total - peak) * 100);
  }
  return { cumulative, drawdown };
}

const market = additive(data.series.market.net);
const paths = Object.fromEntries(Object.entries(data.series).map(([key, row]) => {
  const path = additive(row.net);
  path.active = path.cumulative.map((value, i) => value - market.cumulative[i]);
  return [key, path];
}));

function showSummary() {
  const final = data.series.it3;
  const benchmark = data.series.market;
  $("kpi-return").textContent = percent(final.annual);
  $("kpi-market").textContent = percent(benchmark.annual) + " Market";
  $("kpi-sharpe").textContent = final.sharpe.toFixed(3);
  $("kpi-market-sharpe").textContent = benchmark.sharpe.toFixed(3) + " Market";
  $("kpi-active").textContent = signed(10000 * (final.annual - benchmark.annual)) + " bp";
  $("kpi-cost").textContent = bp(final.cost);
  $("kpi-cost-context").textContent = bp(benchmark.cost) + " Market · annualized";

  data.decisions.forEach(({ reference, support, gated }, i) => {
    const name = i === 0 ? "Base" : reference;
    $("test-" + (i + 1)).textContent = percent(support) + " vs " + name +
      (gated ? " · passed 80% rule" : " · descriptive");
  });

  const { base, variant, delta, low, high } = data.overlay;
  const rows = [
    ["Annual net alpha", base.alpha.toFixed(2) + " bp", variant.alpha.toFixed(2) + " bp"],
    ["Market beta", base.beta.toFixed(4), variant.beta.toFixed(4)],
    ["Annual net excess return", percent(base.annual), percent(variant.annual)],
    ["Realized tracking error", percent(base.te), percent(variant.te)],
    ["Annual trading costs", bp(base.cost), bp(variant.cost)],
  ];
  for (const [label, ...values] of rows) {
    $("overlay-body").append(tableRow(label, values));
  }
  $("alpha-change").textContent = signed(delta) + " bp";
  $("alpha-interval").textContent =
    "95% paired block-bootstrap interval: " + signed(low) + " to " + signed(high) + " bp. The interval spans zero.";
}

function tableRow(label, values, color) {
  const row = element("tr");
  const heading = element("th");
  heading.scope = "row";
  if (color) heading.append(dot(color));
  heading.append(label);
  row.append(heading);
  for (const value of values) row.append(element("td", value));
  return row;
}

function showComparison(scope) {
  const rows = scope === "regional" ? data.regional : ["market", "static", "base", "it1", "it2", "it3"].map((key) => ({
    ...data.series[key], label: metadata[key].label, color: metadata[key].color, key,
  }));
  const body = $("comparison-body");
  body.replaceChildren();
  for (const row of rows) {
    const result = tableRow(row.label, [
      percent(row.annual), row.sharpe.toFixed(3),
      (100 * row.drawdown).toFixed(2) + " pp", bp(row.cost),
    ], row.color);
    if (row.key === "it3") result.classList.add("highlight-row");
    body.append(result);
  }
  for (const button of document.querySelectorAll("[data-comparison]")) {
    button.setAttribute("aria-pressed", String(button.dataset.comparison === scope));
  }
}

function selectedSeries() {
  return Object.keys(metadata).filter((key) => visible.has(key));
}

function updateLegend() {
  for (const [key, button] of legendButtons) {
    button.setAttribute("aria-pressed", String(visible.has(key)));
    button.disabled = visible.size === 1 && visible.has(key);
  }
}

function buildLegend() {
  for (const [key, { label, color }] of Object.entries(metadata)) {
    const button = element("button");
    button.type = "button";
    button.append(dot(color), label);
    button.addEventListener("click", () => {
      if (visible.has(key)) visible.delete(key);
      else visible.add(key);
      updateLegend();
      draw();
    });
    legendButtons.set(key, button);
    $("legend").append(button);
  }
  updateLegend();
}

function niceStep(range) {
  const target = range / 5;
  const unit = 10 ** Math.floor(Math.log10(target));
  return ([1, 2, 2.5, 5, 10].find((n) => n * unit >= target) || 10) * unit;
}

function draw() {
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  if (!width || !height) return;
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  context.setTransform(ratio, 0, 0, ratio, 0, 0);

  const series = selectedSeries();
  const values = series.flatMap((key) => paths[key][metric]);
  const min = Math.min(0, ...values);
  const max = Math.max(0, ...values);
  const step = niceStep(Math.max(max - min, 0.02));
  const floor = Math.floor(min / step) * step;
  const ceiling = Math.max(floor + step, Math.ceil(max / step) * step);
  const left = 49;
  const right = width - 17;
  const top = 15;
  const bottom = height - 27;
  const count = data.dates.length;
  const x = (i) => left + (right - left) * i / count;
  const y = (value) => bottom - (bottom - top) * (value - floor) / (ceiling - floor);
  scale = { x, y, left, right, top, bottom, count };

  context.font = '12px "Segoe UI", system-ui, sans-serif';
  context.lineWidth = 1;
  context.fillStyle = "#9daec1";
  context.textAlign = "right";
  context.textBaseline = "middle";
  const tickCount = Math.round((ceiling - floor) / step);
  for (let i = 0; i <= tickCount; i++) {
    const value = floor + i * step;
    const pos = y(value);
    context.strokeStyle = Math.abs(value) < 1e-8 ? "#4a6075" : "#29394b";
    context.beginPath();
    context.moveTo(left, pos);
    context.lineTo(right, pos);
    context.stroke();
    context.fillText(Number(value.toFixed(3)).toString(), left - 8, pos);
  }
  context.textAlign = "center";
  for (let i = 0; i < count; i += width < 430 ? 24 : 12) {
    const pos = x(i + 1);
    context.strokeStyle = "#29394b";
    context.beginPath();
    context.moveTo(pos, top);
    context.lineTo(pos, bottom);
    context.stroke();
    context.fillText(data.dates[i].slice(0, 4), pos, bottom + 16);
  }

  for (const key of series) {
    context.beginPath();
    context.strokeStyle = metadata[key].color;
    context.lineWidth = key === "it3" || key === "fourier" ? 2.4 : 1.65;
    context.setLineDash(key === "market" ? [5, 4] : []);
    paths[key][metric].forEach((value, i) => {
      if (i === 0) context.moveTo(x(i), y(value));
      else context.lineTo(x(i), y(value));
    });
    context.stroke();
  }
  context.setLineDash([]);
  if (hoverIndex !== null) drawCursor(hoverIndex);
}

function drawCursor(index) {
  const { x, y, top, bottom, right } = scale;
  const pos = x(index);
  context.beginPath();
  context.lineWidth = 1;
  context.strokeStyle = "#8197ae";
  context.moveTo(pos, top);
  context.lineTo(pos, bottom);
  context.stroke();
  const title = index ? monthFormat.format(new Date(data.dates[index - 1])) : "Start of test";
  tooltip.replaceChildren(element("strong", title));
  const announcement = [title];
  for (const key of selectedSeries()) {
    const value = paths[key][metric][index];
    const { color, label } = metadata[key];
    context.fillStyle = color;
    context.beginPath();
    context.arc(pos, y(value), 3.2, 0, Math.PI * 2);
    context.fill();
    const values = element("div");
    values.append(dot(color), element("span", label), element("span", signed(value) + " pp"));
    tooltip.append(values);
    announcement.push(label + " " + signed(value) + " percentage points");
  }
  tooltip.hidden = false;
  const tooltipWidth = tooltip.offsetWidth;
  tooltip.style.left = Math.max(0, pos + 12 + tooltipWidth < right ? pos + 12 : pos - 12 - tooltipWidth) + "px";
  if (document.activeElement === canvas) $("chart-announcement").textContent = announcement.join(". ");
}

function updateMetric(next) {
  metric = next;
  hoverIndex = null;
  tooltip.hidden = true;
  $("chart-note").textContent = chartMetrics[metric];
  for (const button of document.querySelectorAll("[data-metric]")) {
    button.setAttribute("aria-pressed", String(button.dataset.metric === metric));
  }
  draw();
}

for (const button of document.querySelectorAll("[data-metric]")) {
  button.addEventListener("click", () => updateMetric(button.dataset.metric));
}
for (const button of document.querySelectorAll("[data-comparison]")) {
  button.addEventListener("click", () => showComparison(button.dataset.comparison));
}
canvas.addEventListener("pointermove", (event) => {
  if (!scale) return;
  const { left, right, count } = scale;
  const position = (event.clientX - canvas.getBoundingClientRect().left - left) / (right - left);
  hoverIndex = Math.max(0, Math.min(count, Math.round(position * count)));
  draw();
});

function clearCursor() {
  if (hoverIndex === null) return;
  hoverIndex = null;
  tooltip.hidden = true;
  draw();
}
canvas.addEventListener("pointerleave", clearCursor);
canvas.addEventListener("blur", clearCursor);
canvas.addEventListener("keydown", (event) => {
  if (!scale || !["ArrowLeft", "ArrowRight", "Home", "End", "Escape"].includes(event.key)) return;
  event.preventDefault();
  if (event.key === "Escape") return clearCursor();
  const position = hoverIndex ?? scale.count;
  if (event.key === "Home") hoverIndex = 0;
  else if (event.key === "End") hoverIndex = scale.count;
  else hoverIndex = Math.max(0, Math.min(scale.count, position + (event.key === "ArrowRight" ? 1 : -1)));
  draw();
});

$("plot-fourier").addEventListener("click", () => {
  visible.clear();
  visible.add("market");
  visible.add("it3");
  visible.add("fourier");
  updateLegend();
  updateMetric("active");
  $("performance").scrollIntoView({ block: "start" });
  document.querySelector('[data-metric="active"]').focus({ preventScroll: true });
});

showSummary();
showComparison("chain");
buildLegend();
draw();
new ResizeObserver(draw).observe($("chart-wrap"));

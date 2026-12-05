"use strict";

const REFRESH_MS = 60_000;
const TAPE = ["0050", "MSTR", "BTC", "ETH", "ADA", "BNB", "CRO", "USD/TWD"];
// Quotes whose daily move compares with the previous close; the rest compare with 24 hours ago.
const CLOSE_BASED = ["0050", "MSTR", "USD/TWD"];
const CATEGORY = {
  cash: { name: "現金", color: "var(--blue)" },
  tw: { name: "台股", color: "var(--green)" },
  us: { name: "美股", color: "var(--violet)" },
  crypto: { name: "加密資產", color: "var(--amber)" },
};
// The badge drawn beside an asset's name.
const GLYPH = { BTC: "₿", ETH: "Ξ", BNB: "B", ADA: "A", CRO: "C", MSTR: "M", "0050": "50", 現金: "NT" };
// The three pages, reached through the bottom navigation and the address's #hash.
const PAGES = { overview: "資產總覽", rebalance: "再平衡", heatmap: "持倉熱圖" };

const $ = (id) => document.getElementById(id);

// Colour themes: key -> name. "" is the default palette in style.css; the others are its data-theme blocks.
const THEMES = { "": "黑金", graphite: "石墨", deep: "深海" };

// Viewer settings, kept in this browser. Each lists its choices as value -> name; the first is the default.
const SETTINGS = {
  theme: { label: "配色", choices: THEMES },
  currency: { label: "顯示幣別", choices: { TWD: "台幣", USD: "美金" } },
  range: { label: "走勢圖預設區間", choices: { all: "全部", "1y": "1 年", "6m": "6 月", "3m": "3 月" } },
};
// Choices made on a page rather than in the settings panel, remembered the same way.
const PAGE_CHOICES = {
  heatmap: { choices: { today: "今日漲跌", pnl: "持有報酬率" } },
};
// How many days of history each range choice shows; 0 is everything. The chart's own buttons use the same list.
const RANGE_DAYS = { all: 0, "1y": 365, "6m": 183, "3m": 92 };
const RANGE_BUTTONS = ["3m", "6m", "1y", "all"];
const settings = {};
for (const [key, { choices }] of Object.entries({ ...SETTINGS, ...PAGE_CHOICES })) {
  let saved = null;
  try {
    saved = localStorage.getItem(key);
  } catch (error) {
    // storage blocked: the defaults apply
  }
  settings[key] = saved in choices ? saved : Object.keys(choices)[0];
}

const esc = (text) => String(text).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const DASH = "—";
const icon = (name, cls = "ico") => `<svg class="${cls}" aria-hidden="true"><use href="#i-${name}"/></svg>`;
const cssVar = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

/* ---------- 動畫 ---------- */

// Durations and easing are the motion tokens in style.css, so CSS and Web Animations stay in step.
const MOTION = { fast: parseFloat(cssVar("--dur-fast")), base: parseFloat(cssVar("--dur")), slow: parseFloat(cssVar("--dur-slow")), count: parseFloat(cssVar("--dur-count")), ease: cssVar("--ease") };
// Under reduced motion every animation below ends where it would have finished, at once.
const STILL = matchMedia("(prefers-reduced-motion: reduce)");

function play(el, keyframes, options = {}) {
  return STILL.matches ? null : el.animate(keyframes, { duration: MOTION.base, easing: MOTION.ease, ...options });
}

// Calls step with the eased progress, 0 to 1, once a frame; an empty KeyframeEffect is the clock, so
// the easing is the same token the CSS uses. Cancel the returned Animation to stop early.
function tween(duration, step) {
  if (STILL.matches) return step(1);
  const clock = new Animation(new KeyframeEffect(null, null, { duration, easing: MOTION.ease }));
  const frame = () => {
    if (clock.playState === "idle") return;
    step(clock.effect.getComputedTiming().progress ?? 1);
    if (clock.playState === "running") requestAnimationFrame(frame);
  };
  clock.play();
  requestAnimationFrame(frame);
  return clock;
}

// The last number shown under each data-id, kept across redraws and pages. Numbers are whole TWD or
// prices, never display units, so a currency or theme change redraws without flashing.
const shownValues = new Map();
const num = (id, value) => ` data-id="${esc(id)}" data-num="${value}"`;

function flash(box) {
  const moved = new Map();
  for (const el of box.querySelectorAll("[data-num]")) {
    const id = el.dataset.id;
    if (!moved.has(id)) {
      const value = Number(el.dataset.num);
      const last = shownValues.get(id);
      moved.set(id, last === undefined || last === value ? "" : value > last ? "flash-up" : "flash-down");
      shownValues.set(id, value);
    }
    if (moved.get(id)) el.classList.add(moved.get(id));
  }
}

// Shimmering placeholders, one per container, until the first snapshot with numbers arrives.
const bars = (n, first = "") => `<span class="skeleton">${first}${"<i></i>".repeat(n)}</span>`;
const WAITING = {
  kpis: `<div class="kpi">${bars(1, '<i class="big"></i>')}</div>`.repeat(4),
  chart: '<span class="skeleton fill"><i></i></span>',
  alloc: bars(5, '<i class="big"></i>'),
  composition: bars(5),
  sources: bars(5),
  positions: bars(8),
  compare: bars(3),
  deviation: bars(8),
  todo: bars(3),
  "rebalance-detail": bars(5, '<i class="big"></i>'),
  map: '<span class="skeleton fill"><i></i></span>',
  "asset-detail": bars(5, '<i class="big"></i>'),
};
const showWaiting = (...ids) => ids.forEach((id) => ($(id).innerHTML = WAITING[id]));

// Where a shape sits inside its parent, and its colour.
function measure(el) {
  const box = el.getBoundingClientRect();
  const parent = el.parentElement.getBoundingClientRect();
  return { x: box.left - parent.left, y: box.top - parent.top, w: box.width, h: box.height, color: getComputedStyle(el).backgroundColor };
}

// Plays a shape from its old box and colour to its new ones. An absolutely placed shape (a tile, a
// deviation bar) moves by left/top/width/height; a flex item (a strip segment) by its flex basis.
function morph(el, from) {
  const to = measure(el);
  const start = {};
  const end = {};
  if (["x", "y", "w", "h"].some((k) => Math.abs(from[k] - to[k]) > 0.5)) {
    if (getComputedStyle(el).position === "absolute") {
      for (const [prop, k] of [["left", "x"], ["top", "y"], ["width", "w"], ["height", "h"]]) {
        start[prop] = `${from[k]}px`;
        end[prop] = `${to[k]}px`;
      }
    } else {
      start.flex = `0 0 ${from.w}px`;
      end.flex = `0 0 ${to.w}px`;
    }
  }
  if (from.color !== to.color) {
    start.backgroundColor = from.color;
    end.backgroundColor = to.color;
  }
  if (Object.keys(start).length) play(el, [start, end], { duration: MOTION.slow });
}

// Replaces a container's content, keeping elements' identity across it through data-id. One with
// data-num flashes when its number moved since it was last shown; any other is a shape that glides
// from its old box and colour. Content replacing a skeleton is the container's first data: it fades
// in and, unless grow is false, its shapes grow from zero width. The return value says whether that
// happened. Shapes on a hidden page have no box, so they neither glide nor grow when the page is shown again.
function swap(box, html, { grow = true } = {}) {
  const entering = !!box.querySelector(".skeleton");
  const shapes = "[data-id]:not([data-num])";
  const before = new Map();
  for (const el of box.querySelectorAll(shapes)) if (el.offsetParent) before.set(el.dataset.id, measure(el));
  box.innerHTML = html;
  flash(box);
  if (STILL.matches) return entering;
  for (const el of box.querySelectorAll(shapes)) {
    const from = before.get(el.dataset.id) || (entering && grow && { ...measure(el), w: 0 });
    if (from) morph(el, from);
  }
  if (entering) for (const child of box.children) play(child, [{ opacity: 0 }, { opacity: 1 }]);
  return entering;
}

// A detail panel's content slides in when the panel starts showing another item, not when the same
// item refreshes.
function swapDetail(box, item, html) {
  const changed = box.dataset.item !== item;
  box.dataset.item = item;
  if (!swap(box, html) && changed) for (const child of box.children) play(child, [{ opacity: 0, transform: "translateY(6px)" }, { opacity: 1, transform: "none" }]);
}

// Opens or closes a floating box (settings, the map key, the hover note) with a short fade. A box
// that is fading out is hidden at the end, unless it was asked to show again meanwhile.
const fading = new WeakMap();

function reveal(el, show) {
  const out = fading.get(el);
  if (show) {
    if (out) {
      out.cancel();
      fading.delete(el);
    } else if (el.hidden) {
      el.hidden = false;
      play(el, [{ opacity: 0, scale: 0.96 }, { opacity: 1, scale: 1 }], { duration: MOTION.fast });
    }
    return;
  }
  if (el.hidden || out) return;
  const fade = play(el, [{ opacity: 1 }, { opacity: 0 }], { duration: MOTION.fast });
  if (!fade) return void (el.hidden = true);
  fading.set(el, fade);
  fade.finished.then(
    () => {
      fading.delete(el);
      el.hidden = true;
    },
    () => {}
  );
}

// Rolls a printed amount up from zero, keeping its sign and separators.
function countUp(el) {
  const [, sign, digits] = el.textContent.match(/^(\D*)([\d,]+)$/) || [];
  if (!digits) return;
  const target = Number(digits.replaceAll(",", ""));
  tween(MOTION.count, (progress) => (el.textContent = sign + Math.round(target * progress).toLocaleString("en-US")));
}

// Hover notes. Any element with data-tip shows its text in one floating box; lines break on "\n".
const tip = (...lines) => {
  const text = lines.filter(Boolean).join("\n");
  return text ? ` data-tip="${esc(text)}"` : "";
};
const tipBox = document.body.appendChild(Object.assign(document.createElement("div"), { className: "tip", hidden: true }));
tipBox.setAttribute("role", "tooltip");
let tipAnchor = null;

function showTip(anchor) {
  tipAnchor = anchor;
  if (anchor) tipBox.textContent = anchor.dataset.tip;
  reveal(tipBox, !!anchor);
}

document.addEventListener("mousemove", (event) => {
  const anchor = event.target.closest("[data-tip]");
  if (anchor !== tipAnchor) showTip(anchor);
  if (!anchor) return;
  const gap = 14;
  const x = Math.min(event.clientX + gap, window.innerWidth - tipBox.offsetWidth - 8);
  const below = event.clientY + gap + tipBox.offsetHeight <= window.innerHeight - 8;
  const y = below ? event.clientY + gap : event.clientY - gap - tipBox.offsetHeight;
  tipBox.style.transform = `translate(${Math.max(8, x)}px, ${Math.max(8, y)}px)`;
});
document.addEventListener("mouseleave", () => showTip(null));

const whole = (v) => Math.round(v) || 0;
// Amounts arrive in TWD. render() sets the display currency and `fx`, the factor that turns TWD into it.
let currency = "TWD";
let fx = 1;
const shown = (twd) => twd * fx;
const money = (v) => Math.abs(whole(shown(v))).toLocaleString("en-US");
const signed = (v) => {
  const n = whole(shown(v));
  return (n > 0 ? "+" : n < 0 ? "−" : "") + money(v);
};
const pct = (fraction, digits = 1) => (fraction === null || fraction === undefined ? DASH : (fraction * 100).toFixed(digits) + "%");
const spct = (fraction, digits = 1) => (fraction === null || fraction === undefined ? DASH : (fraction > 0 ? "+" : fraction < 0 ? "−" : "") + pct(Math.abs(fraction), digits));
const qty = (v) => v.toLocaleString("en-US", { maximumFractionDigits: v < 1 ? 4 : v < 100 ? 2 : 0 });
const price = (key, v) => (key === "USD/TWD" ? v.toFixed(3) : v.toLocaleString("en-US", { maximumFractionDigits: v < 1 ? 5 : 2 }));
const amount = (v) => (whole(shown(v)) === 0 ? DASH : money(v));
const pp = (fraction) => {
  if (fraction === null) return DASH;
  const points = Math.round(fraction * 1000) / 10;
  return (points > 0 ? "+" : points < 0 ? "−" : "") + Math.abs(points).toFixed(1) + " pp";
};
const tone = (v) => (whole(v) > 0 ? "gain" : whole(v) < 0 ? "loss" : "muted");
const monthDay = (isoDate) => isoDate.slice(5, 10).replace("-", "/");
const clock = (iso) => iso.slice(11, 16);
const dot = (key) => `<i class="cat-dot" style="--cat:${CATEGORY[key].color}"></i>`;
const glyph = (symbol, category) => {
  const mark = GLYPH[symbol] || symbol.slice(0, 1);
  return `<span class="sym${mark.length > 1 ? " wide" : ""}" style="--cat:${CATEGORY[category].color}" aria-hidden="true">${mark}</span>`;
};
const field = (label, value, note = "") => `<div${tip(note)}><dt>${label}</dt><dd>${value}</dd></div>`;
const unit = (row) => (row.category === "crypto" ? row.symbol : "股");

function quoteTime(fetchedAt, updatedAt) {
  return fetchedAt.slice(0, 10) === updatedAt.slice(0, 10) ? clock(fetchedAt) : `${monthDay(fetchedAt)} ${clock(fetchedAt)}`;
}

function renderAlerts(errors) {
  const box = $("alerts");
  const appearing = box.hidden && errors.length > 0;
  box.replaceChildren(...errors.map((text) => Object.assign(document.createElement("div"), { textContent: text })));
  box.hidden = errors.length === 0;
  if (!appearing) return;
  // Opens from zero height so the page below moves down with it instead of jumping.
  const { marginTop, marginBottom } = getComputedStyle(box);
  play(box, [
    { height: "0px", marginTop: "0px", marginBottom: "0px", opacity: 0, overflow: "hidden" },
    { height: `${box.offsetHeight}px`, marginTop, marginBottom, opacity: 1, overflow: "hidden" },
  ]);
}

// The quotes stay on one row. When they do not fit, the row runs as a ticker; the track element is
// kept between refreshes so the movement does not restart every minute.
let tapeItems = "";

function fitTape(items = tapeItems) {
  tapeItems = items;
  const box = $("quotes");
  const track = box.firstElementChild;
  track.innerHTML = items;
  const run = track.scrollWidth > box.clientWidth + 1 && !STILL.matches;
  track.classList.toggle("run", run);
  if (run) {
    track.style.setProperty("--lap", `${Math.round(track.scrollWidth / 45)}s`);
    track.innerHTML = items + items.replaceAll('<div class="quote', '<div aria-hidden="true" class="quote');
  }
  flash(track);
}

new ResizeObserver(() => fitTape()).observe($("quotes"));

function renderTape(snap) {
  const quotes = TAPE.map((key) => [key, snap.quotes[key]]).filter(([, quote]) => quote);
  const items = quotes.map(([key, quote]) => {
    if (quote.value === null) return `<div class="quote stale"${tip("沒有報價", quote.error)}><b>${key}</b>${DASH}</div>`;
    const tag = quote.status === "stale" ? `<em>沿用 ${quoteTime(quote.fetched_at, snap.updated_at)}</em>` : "";
    const title = tip(
      `報價時間 ${quote.fetched_at.slice(11, 19)}`,
      quote.change === null ? "沒有抓到比較基準，不顯示漲跌" : `漲跌是和${CLOSE_BASED.includes(key) ? "昨日收盤" : " 24 小時前"}比`,
      quote.status === "stale" && `這一輪沒抓到，沿用舊值：${quote.error || ""}`
    );
    // 0.005% and smaller prints as 0.00%, so it counts as flat.
    const move = quote.change === null ? 0 : Math.round(quote.change * 10000);
    const side = quote.change === null ? "" : move > 0 ? "gain" : move < 0 ? "loss" : "muted";
    const change = quote.change === null ? "" : `<i class="${side}">${move > 0 ? "▲" : move < 0 ? "▼" : ""} ${(Math.abs(move) / 100).toFixed(2)}%</i>`;
    return `<div class="quote ${quote.status}"${title}><b>${key}</b><span${num(`tape:${key}`, quote.value)}>${price(key, quote.value)}</span>${change}${tag}</div>`;
  });
  fitTape(items.join(""));

  // A lamp and the time are enough while everything is fresh; the sentence is in the hover note and the settings panel.
  const lagging = quotes.filter(([, quote]) => quote.status !== "fresh").map(([key]) => key);
  const problem = !quotes.length ? "報價尚未就緒" : lagging.length ? `${lagging.length} 個報價沿用舊值` : "";
  const health = !quotes.length ? "報價尚未就緒" : lagging.length ? `${quotes.length - lagging.length}/${quotes.length} 報價正常，${lagging.join("、")} 沿用舊值` : `${quotes.length}/${quotes.length} 報價正常`;
  const detail = [health, "每 60 秒更新", `${snap.updated_at.slice(11, 19)} 更新`];
  if (settings.currency !== currency) detail.push("還沒有美金匯率，先用台幣顯示");
  // The lamp element stays between refreshes so its breathing does not restart every minute.
  $("lamp").hidden = false;
  $("lamp").classList.toggle("warn", !!problem);
  $("status-text").innerHTML = `${problem ? `<span class="warn">${problem}</span>` : ""}${clock(snap.updated_at)}`;
  $("status").dataset.tip = detail.join("\n");
  $("settings-note").textContent = detail.join("\n");
}

function renderSettings() {
  const rows = Object.entries(SETTINGS).map(([key, { label, choices }]) => {
    const buttons = Object.entries(choices).map(([value, name]) => `<button type="button" data-key="${key}" data-value="${value}" aria-pressed="${settings[key] === value}">${name}</button>`);
    // --n and --i place the sliding highlight: how many choices, and which one is chosen.
    return `<div class="row"><span>${label}</span><span class="seg" data-key="${key}" style="--n:${buttons.length};--i:${Object.keys(choices).indexOf(settings[key])}">${buttons.join("")}</span></div>`;
  });
  $("settings").innerHTML = `<h4>設定</h4>${rows.join("")}<div id="settings-note" class="note"></div>`;
}

function applySetting(key, value) {
  settings[key] = value;
  try {
    localStorage.setItem(key, value);
  } catch (error) {
    // storage blocked: the choice applies now, it just does not outlive a reload
  }
  // The chart takes its colours and its amounts when it is created, so it is rebuilt.
  if (key !== "heatmap" && pnlChart) {
    pnlChart.chart.remove();
    pnlChart = null;
  }
  for (const button of $("settings").querySelectorAll("button[data-key]")) button.setAttribute("aria-pressed", String(settings[button.dataset.key] === button.dataset.value));
  for (const seg of $("settings").querySelectorAll(".seg")) seg.style.setProperty("--i", Object.keys(SETTINGS[seg.dataset.key].choices).indexOf(settings[seg.dataset.key]));
  if (key === "theme") return applyTheme();
  if (lastSnap) render(lastSnap);
}

// The page draws its colours through CSS variables, so a theme change needs no redraw, and the
// elements staying in place can fade to the new colours. Only the chart and the tape, whose width
// follows the theme's font, are redone.
let themeFade = 0;

function applyTheme() {
  const root = document.documentElement;
  root.classList.add("theme-fade");
  root.dataset.theme = settings.theme;
  clearTimeout(themeFade);
  // The fade runs for --dur; the class stays a little longer so it is not cut off.
  themeFade = setTimeout(() => root.classList.remove("theme-fade"), MOTION.slow);
  fitTape();
  if (lastSnap && page === "overview") renderChart(lastSnap);
}

// The button's aria-expanded is the state; the box stays visible while it fades out.
const isOpen = (button) => $(button).getAttribute("aria-expanded") === "true";

function openSettings(open) {
  reveal($("settings"), open);
  $("settings-button").setAttribute("aria-expanded", String(open));
}

function openMapInfo(open) {
  reveal($("map-info"), open);
  $("map-info-button").setAttribute("aria-expanded", String(open));
}

renderSettings();
$("settings-button").onclick = () => openSettings(!isOpen("settings-button"));
$("map-info-button").onclick = () => openMapInfo(!isOpen("map-info-button"));
$("settings").onclick = (event) => {
  const button = event.target.closest("button[data-key]");
  if (button) applySetting(button.dataset.key, button.dataset.value);
};
$("map-mode").onclick = (event) => {
  const button = event.target.closest("button[data-value]");
  if (button) applySetting("heatmap", button.dataset.value);
};
document.addEventListener("click", (event) => {
  if (!event.target.closest("#settings, #settings-button")) openSettings(false);
  if (!event.target.closest("#map-info, #map-info-button")) openMapInfo(false);
  // Table rows and heatmap tiles open their page; a link inside a row handles itself.
  const row = event.target.closest("[data-route]");
  if (row && !event.target.closest("a")) location.hash = row.dataset.route;
});
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  openSettings(false);
  openMapInfo(false);
});

const TODAY_BASIS = "股票和匯率比昨日收盤，加密資產比 24 小時前";

// The parts of a row that its cells do not print, worded once for every pane's hover note.
const shareNote = (row) => `目前 ${pct(row.weight)}，目標 ${pct(row.target)}`;
const bandNote = (row) => `容許範圍 ${pct(row.band_low)} 到 ${pct(row.band_high)}`;
const relativeNote = (row) => (row.relative_deviation === null ? "目前占比是 0，沒有相對偏離" : `相對偏離 ${pct(row.relative_deviation)}，提示門檻 ${pct(row.judge_ratio, 0)}`);
const costNote = (row) => (whole(row.held_cost_twd) ? `持有成本 ${money(row.held_cost_twd)}` : "");

/* ---------- 資產總覽 ---------- */

function renderKpis(snap) {
  const d = snap.dashboard;
  const since = snap.history.length ? `${snap.history.length} 筆週紀錄，自 ${snap.history[0].date.slice(0, 4)} 年 ${+snap.history[0].date.slice(5, 7)} 月起` : "還沒有週紀錄";
  $("overview-info").dataset.tip = `${since}\n金額單位：${currency === "USD" ? "美金" : "新台幣"}`;
  if (!d) return showWaiting("kpis");
  const mark = (delta) => (whole(delta) === 0 ? "持平" : `${delta > 0 ? "▲" : "▼"} ${money(delta)}`);
  const change = snap.last_record && snap.pnl_change !== null ? `較 ${monthDay(snap.last_record.date)} 紀錄 <span class="${tone(snap.pnl_change)}">${mark(snap.pnl_change)}</span>` : "";
  const t = snap.today;
  // twd is the amount behind the big number, for the flash; null when the card shows a dash.
  const card = (label, name, big, twd, cls, note, hint, hero = "") =>
    `<div class="kpi${hero ? " hero" : ""}"${hero ? ` style="--accent:${hero}"` : ""}${tip(...hint)}><label>${label}${icon(name)}</label><div class="big ${cls}"${twd === null ? "" : num(`kpi:${name}`, whole(twd))}>${big}</div><div class="note">${note}</div></div>`;
  const html = [
    card("績效損益", "activity", signed(d.pnl), d.pnl, tone(d.pnl), `<b class="chip ${tone(d.pnl)}">${spct(d.pnl_ratio, 2)}</b>${change}`, ["投資部位 − 成本 + VISA 卡餘額", "報酬率 = 績效損益 ÷ 成本"], d.pnl < 0 ? "var(--red)" : "var(--green)"),
    card("總資產", "layers", money(d.total_assets), d.total_assets, "", `現金 ${money(d.cash)} · 投資 ${money(d.investments)}`, ["可用現金 + 投資部位，不扣負債"]),
    card("淨資產", "wallet", money(d.net_worth), d.net_worth, "", `負債 ${money(d.debt)} · 負債比 ${pct(d.debt_ratio)}`, ["總資產 − 總負債", "負債比 = 總負債 ÷ 總資產"]),
    t
      ? card("今日損益", "trend", signed(t.pnl_twd), t.pnl_twd, tone(t.pnl_twd), `<span class="${tone(t.pnl_twd)}">${spct(t.ratio, 2)}</span> 占總資產 · 匯率 ${signed(t.fx_twd)}`, [TODAY_BASIS, "匯率那項是美金現金和 VISA 餘額跟著匯率的增減"])
      : card("今日損益", "trend", DASH, null, "muted", "有持有的資產或匯率沒抓到比較基準", []),
  ].join("");
  if (swap($("kpis"), html)) $("kpis").querySelectorAll(".big").forEach(countUp);
}

// Pine's allocation strip: current weights, and the target weights as a thinner strip beneath.
function strip(d, field, cls = "", labelFrom = 1) {
  const keys = Object.keys(CATEGORY).filter((key) => d.categories[key][field] > 0);
  return `<div class="strip ${cls}">${keys
    .map((key) => {
      const row = d.categories[key];
      return `<i data-id="${field}:${key}"${tip(CATEGORY[key].name, shareNote(row), `偏離 ${pp(row.deviation)}`)} style="flex:${row[field]} 0 0;--cat:${CATEGORY[key].color}">${row[field] >= labelFrom ? pct(row[field]) : ""}</i>`;
    })
    .join("")}</div>`;
}

function renderAlloc(snap) {
  const d = snap.dashboard;
  if (!d) return showWaiting("alloc");
  const keys = Object.keys(CATEGORY).sort((a, b) => d.categories[b].weight - d.categories[a].weight);
  const lead = d.categories[keys[0]];
  const rows = keys.map((key) => {
    const row = d.categories[key];
    return `<a class="alloc-row" href="#rebalance/${key}"${tip(shareNote(row), bandNote(row))}><span class="name">${dot(key)}${CATEGORY[key].name}</span><b>${pct(row.weight)}</b><small class="${row.status === "ok" ? "muted" : "warn"}">${pp(row.deviation)}</small>${icon("next")}</a>`;
  });
  swap($("alloc"), `<div class="alloc-lead"><strong>${pct(lead.weight)}</strong><span class="sub">${CATEGORY[keys[0]].name}，目標 ${pct(lead.target)}</span></div>
    ${strip(d, "weight")}${strip(d, "target", "target")}<div class="alloc-list">${rows.join("")}</div>`);
}

// Two sums: cash plus investments is the total, less debt is the net worth; and where the pnl comes from.
function renderLedgers(snap) {
  const d = snap.dashboard;
  for (const label of document.querySelectorAll(".currency-label")) label.textContent = currency;
  if (!d) return showWaiting("composition", "sources");
  const meter = (parts) => `<span class="meter">${parts.map(([share, color]) => `<i style="width:${Math.min(Math.max(share || 0, 0), 1) * 100}%;background:${color}"></i>`).join("")}</span>`;
  // twd is the amount the value prints, for the flash.
  const term = (sign, label, twd, value, { cls = "", note = "", noteCls = "", parts = null, hint = [] } = {}) =>
    `<div${tip(...hint)}><i>${sign}</i><dt>${label}${note ? `<small class="${noteCls}">${note}</small>` : ""}</dt><dd class="${cls}"${num(`ledger:${label}`, whole(twd))}>${value}</dd>${parts ? meter(parts) : ""}</div>`;
  const sum = (label, twd, value, cls, hint) => `<div class="sum"${tip(hint)}><i>=</i><dt>${label}</dt><dd class="${cls}"${num(`ledger:${label}`, whole(twd))}>${value}</dd></div>`;
  const share = (key) => [d.categories[key].weight, CATEGORY[key].color];
  const cash = d.categories.cash;
  swap($("composition"), [
    term("", "可用現金", d.cash, money(d.cash), {
      note: cash.deviation === null ? "" : `距目標 ${pp(cash.deviation)}`,
      noteCls: cash.status === "over" ? "warn" : "",
      parts: [share("cash")],
      hint: ["四個銀行帳戶 + BITO 餘額 + 交易所美金餘額", `台幣 ${money(d.cash_bank_twd)}，美金 ${money(d.cash_usd_twd)}`, `目前占總資產 ${pct(cash.weight)}，目標 ${pct(cash.target)}`],
    }),
    term("+", "投資部位", d.investments, money(d.investments), { parts: ["tw", "us", "crypto"].map(share), hint: ["台股 + 美股 + 加密資產的市值"] }),
    sum("總資產", d.total_assets, money(d.total_assets), "", "可用現金 + 投資部位，不扣負債"),
    term("−", "總負債", d.debt, money(d.debt), { cls: "loss", note: `負債比 ${pct(d.debt_ratio)}`, parts: [[d.debt_ratio, "var(--red)"]], hint: ["試算表裡所有 DEBT 項目的加總", "負債比 = 總負債 ÷ 總資產"] }),
    sum("淨資產", d.net_worth, money(d.net_worth), "", "總資產 − 總負債"),
  ].join(""));
  swap($("sources"), [
    term("", "持有中", d.holding_pnl_total, signed(d.holding_pnl_total), { cls: tone(d.holding_pnl_total), hint: ["每個資產的現值 − 持有成本，加總"] }),
    term("+", "已實現", d.realized_total, signed(d.realized_total), { cls: tone(d.realized_total), hint: ["每個資產已賣出部分的損益，加總"] }),
    term("+", "未記錄", d.pnl_unrecorded, signed(d.pnl_unrecorded), { cls: tone(d.pnl_unrecorded), hint: ["績效損益 − 持有中 − 已實現", "沒有記進交易紀錄的買賣，例如開始記錄之前的操作和短線"] }),
    sum("績效損益", d.pnl, signed(d.pnl), tone(d.pnl), "投資部位 − 成本 + VISA 卡餘額"),
    term("", "成本", d.cost, money(d.cost), { cls: "muted", hint: ["目前還放在投資裡的本金", "台股成本 + 幣圈成本 − BITO 餘額 − 交易所美金餘額"] }),
  ].join(""));
}

// How much today's moves changed a row's value; the move as a percentage is in the hover note.
function todayCell(move, note, id) {
  if (!move || whole(shown(move.twd)) === 0) return `<td class="muted"${tip(note)}>${DASH}</td>`;
  return `<td class="${tone(move.twd)}"${tip(move.ratio === null ? "" : `今日 ${spct(move.ratio, 2)}`, note)}${num(id, whole(move.twd))}>${signed(move.twd)}</td>`;
}

// A category's today: its assets added up, or for cash the rate's effect on USD cash and the VISA balance.
function categoryToday(snap, row) {
  const t = snap.today;
  if (!t) return null;
  if (row.key === "cash") return { twd: t.fx_twd, ratio: null };
  const twd = Object.values(snap.dashboard.assets).filter((asset) => asset.category === row.key).reduce((sum, asset) => sum + t.assets[asset.symbol].twd, 0);
  return { twd, ratio: row.value_twd - twd ? twd / (row.value_twd - twd) : null };
}

function pnlCell(row, id) {
  if (row.pnl_ratio === null || row.pnl_ratio === undefined || whole(row.pnl_twd) === 0) return `<td class="muted">${DASH}</td>`;
  return `<td class="${tone(row.pnl_twd)}"${tip(costNote(row))}${num(id, whole(row.pnl_twd))}>${signed(row.pnl_twd)}<small class="${tone(row.pnl_twd)}">${spct(row.pnl_ratio)}</small></td>`;
}

const realizedCell = (v) => (v === null || whole(v) === 0 ? `<td class="muted">${DASH}</td>` : `<td class="${tone(v)}">${signed(v)}</td>`);
const weightCell = (row) => `<td${tip(bandNote(row))}>${pct(row.weight)} <span class="dim">/ ${pct(row.target)}</span></td>`;

function renderPositions(snap) {
  const d = snap.dashboard;
  if (!d) {
    $("positions-note").textContent = "";
    return showWaiting("positions");
  }
  const assets = Object.values(d.assets);
  const valueCell = (id, twd) => `<td${num(`pos:${id}:value`, whole(twd))}>${amount(twd)}</td>`;
  let rows = "";
  for (const key of Object.keys(CATEGORY)) {
    const cat = d.categories[key];
    rows += `<tr class="cat" style="--cat:${CATEGORY[key].color}" data-route="#rebalance/${key}"><td>${CATEGORY[key].name}</td><td></td>${valueCell(key, cat.value_twd)}${todayCell(categoryToday(snap, cat), key === "cash" ? "美金現金和 VISA 餘額跟著匯率的增減" : "", `pos:${key}:today`)}${weightCell(cat)}${pnlCell(cat, `pos:${key}:pnl`)}${realizedCell(cat.realized_twd)}<td>${icon("next", "ico caret")}</td></tr>`;
    if (key === "cash") {
      for (const [label, value] of [["台幣", d.cash_bank_twd], ["美金", d.cash_usd_twd]]) {
        rows += `<tr class="child"><td class="muted">${label}</td><td></td>${valueCell(`cash-${label}`, value)}<td class="muted">${DASH}</td><td>${d.total_assets > 0 ? pct(value / d.total_assets) : DASH}</td><td class="muted">${DASH}</td><td class="muted">${DASH}</td><td></td></tr>`;
      }
    }
    for (const row of assets.filter((asset) => asset.category === key)) {
      const route = `#heatmap/${encodeURIComponent(row.symbol)}`;
      const holding = row.position > 0 ? `持有數量 ${row.position.toLocaleString("en-US", { maximumFractionDigits: 8 })}` : "";
      const today = row.position > 0 && snap.today ? snap.today.assets[row.symbol] : null;
      rows += `<tr class="child" data-route="${route}"><td${tip(holding, costNote(row))}><a class="tick" href="${route}">${glyph(row.symbol, key)}${row.symbol}${row.position > 0 ? `<small>${qty(row.position)}</small>` : ""}</a></td><td class="muted">${price(row.symbol, row.price)}</td>${valueCell(row.symbol, row.value_twd)}${todayCell(today, "", `pos:${row.symbol}:today`)}${weightCell(row)}${pnlCell(row, `pos:${row.symbol}:pnl`)}${realizedCell(row.realized_twd)}<td>${icon("next", "ico caret")}</td></tr>`;
    }
  }
  $("positions-note").textContent = `${assets.filter((row) => row.position > 0).length} 檔持倉 · 4 類資產`;
  swap($("positions"), `<table class="detail"><thead><tr><th>資產</th><th>價格</th><th>現值</th><th${tip("今天的漲跌讓現值增減多少，含匯率，漲跌幅在滑鼠提示裡", TODAY_BASIS, "現金那列是美金現金和 VISA 餘額跟著匯率的增減")}>今日</th>
    <th${tip("占總資產的比例。分母是總資產，不是淨資產")}>目前 / 目標</th><th${tip("現值 − 持有成本，小字是持有報酬率")}>持有損益</th><th${tip("已經賣出的部分賺或賠多少")}>已實現</th><th></th></tr></thead>
    <tbody>${rows}</tbody></table>`);
}

/* ---------- 再平衡 ---------- */

const STATUS_LABEL = { over: "超標", watch: "注意", ok: "正常" };
// The row the rebalance page's detail shows, and the tile the heatmap's detail shows. The #hash sets them.
const picked = { rebalance: "crypto", heatmap: "BTC" };

// A category key or an asset symbol, with what the rebalance page needs to draw it.
function item(d, key) {
  if (d.categories[key]) return { kind: "category", key, row: d.categories[key], name: CATEGORY[key].name, category: key };
  const row = d.assets[key];
  return row ? { kind: "asset", key, row, name: key, category: row.category } : null;
}

function action(entry) {
  const { kind, row } = entry;
  if (whole(row.rebalance_twd) === 0) return null;
  if (kind === "category") return { verb: row.rebalance_twd > 0 ? "加碼" : "減碼", size: "" };
  return { verb: row.rebalance_twd > 0 ? "買" : "賣", size: row.rebalance_quantity === null ? "" : `${qty(row.rebalance_quantity)} ${unit(row)}` };
}

function todoItems(d) {
  return d.todo_categories.map((key) => item(d, key)).concat(d.todo_assets.map((key) => item(d, key)));
}

function todoRow(entry) {
  const act = action(entry);
  if (!act) return "";
  const hint = entry.kind === "asset" ? [shareNote(entry.row), relativeNote(entry.row)] : [shareNote(entry.row)];
  return `<a class="todo" href="#rebalance/${encodeURIComponent(entry.key)}"${tip(...hint)}><span><span class="verb">${act.verb}</span><b style="color:${CATEGORY[entry.category].color}">${entry.name}</b>${act.size ? ` <span class="dim">${act.size}</span>` : ""}</span><b>${money(entry.row.rebalance_twd)}</b></a>`;
}

function track(id, row, color) {
  const scale = 94 / Math.max(row.weight || 0, row.band_high, 0.01);
  return `<span class="track" style="--cat:${color}"><span class="band" style="left:${row.band_low * scale}%;width:${(row.band_high - row.band_low) * scale}%"></span><span class="now" data-id="${esc(id)}" style="width:${(row.weight || 0) * scale}%"></span><span class="tgt" style="left:${row.target * scale}%"></span></span>`;
}

function renderRebalance(snap) {
  const d = snap.dashboard;
  if (!d) {
    $("todo-count").textContent = "";
    return showWaiting("compare", "deviation", "todo", "rebalance-detail");
  }
  const legend = Object.keys(CATEGORY).map((key) => `<span>${dot(key)}${CATEGORY[key].name} ${pct(d.categories[key].weight)} → ${pct(d.categories[key].target)}</span>`);
  swap($("compare"), `<div class="bar-line"><b>目前</b>${strip(d, "weight", "", 0)}</div><div class="bar-line"><b>目標</b>${strip(d, "target", "", 0)}</div><div class="legend">${legend.join("")}</div>`);

  const row = (entry) => {
    const r = entry.row;
    const color = CATEGORY[entry.category].color;
    const badge = entry.kind === "category" ? dot(entry.key) : glyph(entry.key, entry.category);
    const hint = [shareNote(r), bandNote(r), entry.kind === "asset" && relativeNote(r)];
    return `<tr data-route="#rebalance/${encodeURIComponent(entry.key)}" class="${picked.rebalance === entry.key ? "selected" : ""}"${tip(...hint)}><td><span class="tick">${badge}${entry.name}</span></td><td style="text-align:left">${track(entry.key, r, color)}</td><td class="${r.status === "ok" ? "" : "warn"}">${pp(r.deviation)}</td><td><span class="status-chip ${r.status}">${STATUS_LABEL[r.status]}</span></td></tr>`;
  };
  swap($("deviation"), `<table class="detail deviation"><thead><tr><th>項目</th><th style="text-align:left">目前 vs 目標</th><th>偏離</th><th>狀態</th></tr></thead><tbody>
    <tr class="section"><td colspan="4">類別（容許 ±10 個百分點）</td></tr>${d.categories_by_deviation.map((key) => row(item(d, key))).join("")}
    <tr class="section"><td colspan="4">個別資產，依嚴重程度排序</td></tr>${d.assets_by_severity.map((key) => row(item(d, key))).join("")}</tbody></table>`);

  const todos = todoItems(d);
  $("todo-count").textContent = `${todos.length} 項`;
  swap($("todo"), todos.length ? todos.map(todoRow).join("") : `<div class="empty muted">配置接近目標</div>`);

  const entry = item(d, picked.rebalance) || item(d, "crypto");
  const r = entry.row;
  const act = action(entry);
  const children = entry.kind === "category" ? todos.filter((other) => other.kind === "asset" && other.category === entry.key) : [];
  const ledger = [
    field("現值", `${amount(r.value_twd)} ${currency}`),
    field("目前 / 目標", `${pct(r.weight)} / ${pct(r.target)}`),
    field("容許範圍", `${pct(r.band_low)} – ${pct(r.band_high)}`),
    field("偏離", pp(r.deviation)),
    entry.kind === "asset" ? field("相對偏離 / 門檻", r.relative_deviation === null ? "目前占比是 0" : `${pct(r.relative_deviation)} / ${pct(r.judge_ratio, 0)}`) : "",
  ];
  swapDetail($("rebalance-detail"), entry.key, `<div class="eyebrow">${entry.kind === "category" ? "選定類別" : "選定資產"}</div>
    <div class="detail-title">${entry.kind === "asset" ? glyph(entry.key, entry.category) : ""}<h2 style="color:${CATEGORY[entry.category].color}">${entry.name}</h2><span class="status-chip ${r.status}">${STATUS_LABEL[r.status]}</span></div>
    <div class="eyebrow">${act ? `${act.verb}多少回到目標` : "調整狀態"}</div>
    <div class="detail-big ${act ? "warn" : ""}">${act ? `${money(r.rebalance_twd)}<small>${currency}</small>` : "維持"}</div>
    ${act && act.size ? `<div class="sub">約 ${act.size}</div>` : ""}
    <div class="divider"></div><dl class="ledger plain">${ledger.join("")}</dl>
    ${children.length ? `<div class="divider"></div><div class="eyebrow">這個類別的資產待辦</div>${children.map(todoRow).join("")}` : ""}`);
}

/* ---------- 持倉熱圖 ---------- */

function treemap(items, x, y, w, h, out) {
  if (items.length === 1) return out.push({ ...items[0], x, y, w, h });
  const total = items.reduce((sum, entry) => sum + entry.size, 0);
  let cut = 1;
  let first = items[0].size;
  while (cut < items.length - 1 && first + items[cut].size <= total / 2) first += items[cut++].size;
  const share = first / total;
  if (w >= h) {
    treemap(items.slice(0, cut), x, y, w * share, h, out);
    treemap(items.slice(cut), x + w * share, y, w * (1 - share), h, out);
  } else {
    treemap(items.slice(0, cut), x, y, w, h * share, out);
    treemap(items.slice(cut), x, y + h * share, w, h * (1 - share), out);
  }
  return out;
}

// Tiles step through three shades a side: below the first move is the faintest,
// at or past the second is the deepest. Today's bands follow the crypto heatmaps'
// 24-hour scales (Coin360 turns strong at 5%, cryptoheatmap.app is fullest at 10%),
// since a 2-5% day is ordinary for a coin.
const TILE_STEPS = { today: [0.05, 0.1], pnl: [0.1, 0.3] };

function tileColor(ratio, [mid, deep]) {
  if (ratio === null || ratio === undefined || ratio === 0) return "var(--tile-flat)";
  const size = Math.abs(ratio);
  return `var(--tile-${ratio > 0 ? "gain" : "loss"}-${size >= deep ? 3 : size >= mid ? 2 : 1})`;
}

// What the colours mean, behind the map header's i button rather than on the panel.
function mapInfo([mid, deep], byDay) {
  const n = (v) => `${+(v * 100).toFixed(1)}%`;
  const rows = [
    ["gain-3", `≥ +${n(deep)}`], ["gain-2", `+${n(mid)} ~ +${n(deep)}`], ["gain-1", `0 ~ +${n(mid)}`],
    ["loss-1", `0 ~ −${n(mid)}`], ["loss-2", `−${n(mid)} ~ −${n(deep)}`], ["loss-3", `≤ −${n(deep)}`],
    ["flat", byDay ? "沒動或沒抓到比較基準" : "沒有報酬率"],
    ["cash", "現金，固定用藍色，不看漲跌"],
  ];
  const basis = byDay
    ? `今日漲跌：${TODAY_BASIS}。門檻參考加密貨幣熱圖的 24 小時色階（Coin360 在 5% 轉為強烈，cryptoheatmap.app 在 10% 最深），股票也套用同一組。`
    : "持有報酬率：現值比持有成本。";
  return `<h4>熱圖顏色 · 面積是現值</h4>${rows.map(([shade, label]) => `<div class="row"><i style="background:var(--tile-${shade})"></i>${label}</div>`).join("")}<div class="note">${basis}</div>`;
}

function renderMap(snap) {
  const d = snap.dashboard;
  const byDay = settings.heatmap === "today";
  $("map-mode").innerHTML = Object.entries(PAGE_CHOICES.heatmap.choices).map(([value, name]) => `<button type="button" data-value="${value}" aria-pressed="${settings.heatmap === value}">${name}</button>`).join("");
  $("map-info").innerHTML = mapInfo(TILE_STEPS[settings.heatmap], byDay);
  const box = $("map");
  if (!d) return showWaiting("map", "asset-detail");
  renderAssetDetail(snap);
  // Laid out in pixels so each split follows the panel's real proportions; a hidden page has none yet.
  const width = box.clientWidth;
  const height = box.clientHeight;
  if (!width || !height) return;
  box.dataset.size = `${width}x${height}`;
  const t = byDay ? snap.today : null;
  const cash = { id: "現金", category: "cash", size: d.cash, weight: d.categories.cash.weight, ratio: t ? t.cash.ratio : null, note: t ? `今日 ${signed(t.cash.twd)}，美金部分跟著匯率` : "" };
  const assets = Object.values(d.assets).map((row) => {
    if (!byDay) return { id: row.symbol, category: row.category, size: row.value_twd, weight: row.weight, ratio: row.pnl_ratio, note: `持有損益 ${signed(row.pnl_twd)}` };
    const move = t && t.assets[row.symbol];
    return { id: row.symbol, category: row.category, size: row.value_twd, weight: row.weight, ratio: move ? move.ratio : null, note: move ? `今日 ${signed(move.twd)}，含匯率` : "沒抓到比較基準" };
  });
  const items = [cash].concat(assets).filter((entry) => entry.size > 0).sort((a, b) => b.size - a.size);
  if (!items.length) {
    swap(box, `<div class="empty muted">沒有持倉</div>`);
    return;
  }
  // Tiles are redrawn on every pick, so the selection ring cannot use a CSS transition: the old
  // tile's ring fades out and the new one's fades in by hand.
  const wasPicked = box.querySelector('.tile[aria-pressed="true"]')?.dataset.id;
  // Tiles only fade in on first entry: growing from zero width reads as a wipe across the map.
  const entering = swap(box, treemap(items, 0, 0, width, height, [])
    .map((tile) => {
      const place = `left:${(100 * tile.x) / width}%;top:${(100 * tile.y) / height}%;width:${(100 * tile.w) / width}%;height:${(100 * tile.h) / height}%`;
      return `<button type="button" class="tile" data-id="${esc(tile.id)}" data-route="#heatmap/${encodeURIComponent(tile.id)}" aria-pressed="${picked.heatmap === tile.id}"${tip(`現值 ${money(tile.size)}`, tile.note)} style="${place};background:${tile.category === "cash" ? "var(--tile-cash)" : tileColor(tile.ratio, TILE_STEPS[settings.heatmap])}"><b>${tile.id}</b><span>${pct(tile.weight)}</span><small>${tile.ratio === null ? "" : spct(tile.ratio, byDay ? 2 : 1)}</small><i class="ring"></i></button>`;
    })
    .join(""), { grow: false });
  if (entering || wasPicked === picked.heatmap) return;
  for (const tile of box.querySelectorAll(".tile")) {
    const ring = tile.querySelector(".ring");
    if (tile.dataset.id === wasPicked) play(ring, [{ opacity: 1 }, { opacity: 0 }]);
    else if (tile.dataset.id === picked.heatmap) play(ring, [{ opacity: 0 }, { opacity: 1 }]);
  }
}

function renderAssetDetail(snap) {
  const d = snap.dashboard;
  const t = snap.today;
  if (picked.heatmap === "現金") {
    const cash = d.categories.cash;
    swapDetail($("asset-detail"), "現金", `<div class="eyebrow">持倉明細</div><div class="detail-title">${glyph("現金", "cash")}<h2>現金</h2></div>
      <div class="eyebrow">可用現金</div><div class="detail-big">${money(d.cash)}<small>${currency}</small></div><div class="divider"></div>
      <dl class="ledger plain">${field("台幣", amount(d.cash_bank_twd), "四個銀行帳戶 + BITO 餘額")}${field("美金", amount(d.cash_usd_twd), "交易所美金餘額")}${field("今日匯率影響", t ? `<span class="${tone(t.fx_twd)}">${signed(t.fx_twd)}</span>` : DASH, "美金現金和 VISA 餘額跟著匯率的增減")}${field("目前 / 目標", `${pct(cash.weight)} / ${pct(cash.target)}`)}${field("偏離", pp(cash.deviation))}</dl>
      <div class="divider"></div><a class="text-link" href="#rebalance/cash">看現金的再平衡 ${icon("arrow")}</a>`);
    return;
  }
  const row = d.assets[picked.heatmap] || Object.values(d.assets)[0];
  const move = t && row.position > 0 ? t.assets[row.symbol] : null;
  const act = action({ kind: "asset", row });
  const trade = !act || !act.size ? "維持" : `${act.verb} ${act.size}（約 ${money(row.rebalance_twd)}）`;
  swapDetail($("asset-detail"), row.symbol, `<div class="eyebrow">持倉明細</div>
    <div class="detail-title">${glyph(row.symbol, row.category)}<h2>${row.symbol}</h2><span class="sub">${CATEGORY[row.category].name} · ${price(row.symbol, row.price)} ${row.currency}</span></div>
    <div class="eyebrow">今日損益</div>
    <div class="detail-big ${move ? tone(move.twd) : "muted"}">${move && whole(shown(move.twd)) ? signed(move.twd) : DASH}<small>${move && move.ratio !== null ? spct(move.ratio, 2) : ""}</small></div>
    <div class="divider"></div>
    <dl class="ledger plain">${field("現值", `${amount(row.value_twd)} ${currency}`)}${field("持有數量", row.position > 0 ? `${qty(row.position)} ${unit(row)}` : DASH)}${field("持有成本", amount(row.held_cost_twd))}${field("持有損益", row.pnl_ratio === null ? DASH : `<span class="${tone(row.pnl_twd)}">${signed(row.pnl_twd)}（${spct(row.pnl_ratio)}）</span>`)}${field("已實現", whole(shown(row.realized_twd)) ? `<span class="${tone(row.realized_twd)}">${signed(row.realized_twd)}</span>` : DASH)}${field("目前 / 目標", `${pct(row.weight)} / ${pct(row.target)}`, bandNote(row))}${field("再平衡", `<span class="${row.status === "over" ? "warn" : ""}">${trade}</span>`, relativeNote(row))}</dl>
    <div class="divider"></div><a class="text-link" href="#rebalance/${encodeURIComponent(row.symbol)}">看 ${row.symbol} 的偏離 ${icon("arrow")}</a>`);
}

// Showing the page also counts as a resize, right after route() drew the map at that size; a second
// draw then would replace the tiles that are still fading in.
new ResizeObserver(() => {
  const box = $("map");
  if (lastSnap && page === "heatmap" && box.dataset.size !== `${box.clientWidth}x${box.clientHeight}`) renderMap(lastSnap);
}).observe($("map"));

/* ---------- 走勢圖 ---------- */

// The chart library takes colours as values, so read the page's palette (six-digit hex) once.
const chartColours = () => ({ up: cssVar("--green"), down: cssVar("--red"), grid: cssVar("--line"), muted: cssVar("--muted"), text: cssVar("--text"), band: cssVar("--band") });
// Axis labels for values already in the display currency: 萬 for TWD, k for USD, always to one
// decimal so the last-value label does not switch precision as pnl crosses 10 units.
const axisAmount = (v) => {
  if (whole(v) === 0) return "0";
  return currency === "USD" ? `${+(v / 1000).toFixed(1)}k` : `${+(v / 10000).toFixed(1)} 萬`;
};
const rgba = (hex, alpha) => `rgba(${[1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).join(",")},${alpha})`;
const isoDay = (ms) => new Date(ms).toISOString().slice(0, 10);

// Lightweight Charts spaces points by index, not by date. One empty point per calendar day
// between the records keeps the horizontal axis proportional to real time.
function dailySeries(records, lastDay) {
  const values = new Map(records.map((record) => [record.date, record.pnl_twd]));
  const points = [];
  for (let t = Date.parse(records[0].date); t <= Date.parse(lastDay); t += 86_400_000) {
    const time = isoDay(t);
    points.push(values.has(time) ? { time, value: shown(values.get(time)) } : { time });
  }
  return points;
}

function chartDay(time) {
  if (typeof time === "string") return time;
  if (typeof time === "number") return isoDay(time * 1000);
  return `${time.year}-${String(time.month).padStart(2, "0")}-${String(time.day).padStart(2, "0")}`;
}

let pnlChart = null;
// Share of the chart's width kept empty beside the data.
const CHART_MARGIN = 0.03;

function pressRange(key) {
  for (const button of $("ranges").children) button.setAttribute("aria-pressed", String(button.dataset.range === key));
}

$("ranges").innerHTML = RANGE_BUTTONS.map((key) => `<button type="button" data-range="${key}">${SETTINGS.range.choices[key]}</button>`).join("");
$("ranges").onclick = (event) => {
  const button = event.target.closest("button[data-range]");
  if (button && pnlChart) showRange(button.dataset.range);
};

function createPnlChart(box) {
  const LC = LightweightCharts;
  const CHART = chartColours();
  const chart = LC.createChart(box, {
    autoSize: true,
    layout: { background: { type: "solid", color: "transparent" }, textColor: CHART.muted, fontSize: 11, fontFamily: cssVar("--font") },
    grid: { vertLines: { visible: false }, horzLines: { color: CHART.grid } },
    rightPriceScale: { borderVisible: false },
    // One point per calendar day is far more points than pixels; the default minimum spacing of half a
    // pixel would stop fitContent short of the oldest records.
    timeScale: { borderVisible: false, minBarSpacing: 0.02 },
    crosshair: { vertLine: { labelBackgroundColor: CHART.band }, horzLine: { labelBackgroundColor: CHART.band } },
    localization: { locale: "zh-TW", dateFormat: "yyyy-MM-dd", priceFormatter: axisAmount },
  });
  // The dashboard's own daily records, faint and under the weekly line; added first so it draws beneath.
  const daily = chart.addSeries(LC.LineSeries, {
    lineWidth: 1,
    color: rgba(CHART.muted, 0.7),
    lastValueVisible: false,
    priceLineVisible: false,
    crosshairMarkerVisible: false,
  });
  const history = chart.addSeries(LC.BaselineSeries, {
    baseValue: { type: "price", price: 0 },
    lineWidth: 2,
    topLineColor: CHART.up,
    topFillColor1: rgba(CHART.up, 0.3),
    topFillColor2: rgba(CHART.up, 0),
    bottomLineColor: CHART.down,
    bottomFillColor1: rgba(CHART.down, 0),
    bottomFillColor2: rgba(CHART.down, 0.3),
    lastValueVisible: false,
    priceLineVisible: false,
  });
  history.createPriceLine({ price: 0, color: CHART.muted, lineStyle: LC.LineStyle.Dotted, lineWidth: 1, axisLabelVisible: false });
  const live = chart.addSeries(LC.LineSeries, {
    lineWidth: 2,
    lineStyle: LC.LineStyle.Dashed,
    priceLineVisible: false,
  });
  const pulse = box.appendChild(Object.assign(document.createElement("div"), { className: "pulse", hidden: true }));
  // The whole history, with CHART_MARGIN of the width left empty on each side: a little air before the
  // first record and room for the latest dot.
  const full = () => {
    const width = (state.count - 1) / (1 - 2 * CHART_MARGIN);
    return { from: -CHART_MARGIN * width, to: state.count - 1 + CHART_MARGIN * width };
  };
  const fit = () => chart.timeScale().setVisibleLogicalRange(full());
  box.ondblclick = () => showRange("all");
  // glide is the running range animation, if any.
  const state = { chart, history, daily, live, pulse, full, glide: null, colours: CHART, count: 0, latest: null, marks: LC.createSeriesMarkers(history, []), records: [], note: "" };
  // The first record is where the data starts. Zooming out stops at the whole history, and dragging right
  // stops with the same small margin before the first record at any zoom.
  chart.timeScale().subscribeVisibleLogicalRangeChange((range) => {
    if (!range || !state.count) return;
    const width = range.to - range.from;
    if (width > (state.count - 1) / (1 - 2 * CHART_MARGIN) + 1) return fit();
    const left = -CHART_MARGIN * width;
    if (range.from < left - 0.5) chart.timeScale().setVisibleLogicalRange({ from: left, to: left + width });
  });
  // The chart has no event for a price-scale drag, so the dot follows its point every frame.
  const follow = () => {
    if (pnlChart !== state) return;
    const x = state.latest && chart.timeScale().timeToCoordinate(state.latest.time);
    const y = state.latest && history.priceToCoordinate(state.latest.value);
    const inside = x !== null && y !== null && x >= 0 && x <= chart.timeScale().width() && y >= 0 && y <= box.clientHeight;
    pulse.hidden = !inside;
    if (inside) pulse.style.transform = `translate(${x}px, ${y}px)`;
    requestAnimationFrame(follow);
  };
  requestAnimationFrame(follow);
  chart.subscribeCrosshairMove((param) => {
    const note = $("chart-note");
    if (!param.time || !state.records.length) {
      note.innerHTML = state.note;
      return;
    }
    const at = Date.parse(chartDay(param.time));
    const near = state.records.reduce((a, b) => (Math.abs(Date.parse(b.date) - at) < Math.abs(Date.parse(a.date) - at) ? b : a));
    note.innerHTML = `${near.date.replaceAll("-", "/")} · 週紀錄<b class="${tone(near.pnl_twd)}">${signed(near.pnl_twd)}</b>`;
    // Most days are empty points, so the built-in magnet has nothing to hold on to there.
    // Move the crosshair onto the nearest record; the event that move raises stops here.
    if (chartDay(param.time) !== near.date) chart.setCrosshairPosition(shown(near.pnl_twd), near.date, history);
  });
  return state;
}

// Show the last `days` of history; the series holds one point per calendar day, so a number of days is a
// number of points, and a little room stays free on the right for the latest dot. The view glides there,
// except when the chart is first drawn.
function showRange(key, glide = true) {
  pressRange(key);
  const days = RANGE_DAYS[key];
  const count = pnlChart.count;
  const target = !days || days >= count ? pnlChart.full() : { from: count - 1 - days, to: count - 1 + days * 0.06 };
  const scale = pnlChart.chart.timeScale();
  const start = scale.getVisibleLogicalRange();
  pnlChart.glide?.cancel();
  if (!glide || !start) return scale.setVisibleLogicalRange(target);
  const state = pnlChart;
  state.glide = tween(MOTION.slow, (k) => {
    if (pnlChart !== state) return state.glide.cancel();
    scale.setVisibleLogicalRange({ from: start.from + (target.from - start.from) * k, to: start.to + (target.to - start.to) * k });
  });
}

function renderChart(snap) {
  const box = $("chart");
  $("chart-count").textContent = snap.history.length ? `· ${snap.history.length} 筆週紀錄${snap.daily.length ? ` · ${snap.daily.length} 筆每日紀錄` : ""}` : "";
  if (!snap.history.length) {
    if (pnlChart) pnlChart.chart.remove();
    pnlChart = null;
    $("chart-note").textContent = "";
    box.innerHTML = `<div class="empty muted">沒有損益紀錄</div>`;
    return;
  }
  const first = !pnlChart;
  if (first) {
    box.innerHTML = "";
    pnlChart = createPnlChart(box);
  }
  const CHART = pnlChart.colours;
  const last = snap.last_record;
  const today = snap.computed_at.slice(0, 10);
  const now = snap.dashboard && today > last.date ? { time: today, value: shown(snap.dashboard.pnl) } : null;
  pnlChart.records = snap.history;
  const latestTwd = now ? snap.dashboard.pnl : last.pnl_twd;
  pnlChart.note = `${(now ? today : last.date).replaceAll("-", "/")} · ${now ? "即時" : "最後一筆紀錄"}<b class="${tone(latestTwd)}">${signed(latestTwd)} ${currency}</b>`;
  const end = now ? today : last.date;
  const points = dailySeries(snap.history, end);
  pnlChart.history.setData(points);
  const days = snap.daily.filter((record) => record.date >= snap.history[0].date && record.date <= end);
  pnlChart.daily.setData(days.length ? dailySeries(days, end) : []);
  pnlChart.count = points.length;
  pnlChart.live.setData(now ? [{ time: last.date, value: shown(last.pnl_twd) }, now] : []);
  if (now) pnlChart.live.applyOptions({ color: now.value >= 0 ? CHART.up : CHART.down });
  pnlChart.latest = now || { time: last.date, value: shown(last.pnl_twd) };
  pnlChart.pulse.style.color = pnlChart.latest.value >= 0 ? CHART.up : CHART.down;
  pnlChart.marks.setMarkers(
    [
      { record: snap.history_high, label: "最高", position: "aboveBar", shape: "arrowDown", color: CHART.up },
      { record: snap.history_low, label: "最低", position: "belowBar", shape: "arrowUp", color: CHART.down },
    ]
      .map(({ record, label, position, shape, color }) => {
        const v = shown(record.pnl_twd);
        return { time: record.date, position, shape, color, text: `${label} ${whole(v) > 0 ? "+" : ""}${axisAmount(v)}` };
      })
      .sort((a, b) => a.time.localeCompare(b.time))
  );
  if (first) showRange(settings.range, false);
  $("chart-note").innerHTML = pnlChart.note;
}

/* ---------- 頁面 ---------- */

// null until the first route(), which then only fades its page in.
let page = null;

function placeNavPill() {
  const link = document.querySelector(`[data-nav="${page}"]`);
  const pill = $("nav-pill");
  pill.style.width = `${link.offsetWidth}px`;
  pill.style.transform = `translateX(${link.offsetLeft}px)`;
}

// Both fire after the first route() below has set the page.
new ResizeObserver(placeNavPill).observe(document.querySelector(".bottom-nav"));
document.fonts.ready.then(placeNavPill);

// #overview, #rebalance/<category or symbol>, #heatmap/<symbol or 現金>.
function route() {
  const [name, raw] = location.hash.slice(1).split("/");
  const previous = page;
  page = Object.hasOwn(PAGES, name) ? name : "overview";
  let key = null;
  try {
    key = raw ? decodeURIComponent(raw) : null;
  } catch (error) {
    key = null;
  }
  if (key && page !== "overview") picked[page] = key;
  for (const id of Object.keys(PAGES)) $(id).hidden = id !== page;
  for (const link of document.querySelectorAll("[data-nav]")) {
    if (link.dataset.nav === page) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  // The highlight jumps to its first page and slides from then on.
  if (previous) document.querySelector(".bottom-nav").classList.add("placed");
  placeNavPill();
  document.title = `${PAGES[page]} · 資產儀表板`;
  if (lastSnap) renderPage(lastSnap);
  if (previous === page) return;
  window.scrollTo(0, 0);
  // The new page comes in from the side its tab sits on, relative to the old one. The heatmap only
  // fades: sliding the whole map sideways is too much movement for one big picture.
  const order = Object.keys(PAGES);
  const side = previous && page !== "heatmap" ? Math.sign(order.indexOf(page) - order.indexOf(previous)) : 0;
  play($(page), [{ opacity: 0, transform: `translateX(${side * 20}px)` }, { opacity: 1, transform: "none" }]);
}

window.addEventListener("hashchange", route);

// Only the page on screen is drawn; the others are drawn when they are opened.
function renderPage(snap) {
  if (page === "overview") {
    renderKpis(snap);
    renderAlloc(snap);
    renderLedgers(snap);
    renderPositions(snap);
    renderChart(snap);
  } else if (page === "rebalance") {
    renderRebalance(snap);
  } else {
    renderMap(snap);
  }
}

let lastSnap = null;

function render(snap) {
  lastSnap = snap;
  // USD needs the rate; until one has arrived the page stays in TWD.
  const rate = snap.quotes["USD/TWD"] ? snap.quotes["USD/TWD"].value : null;
  currency = settings.currency === "USD" && rate ? "USD" : "TWD";
  fx = currency === "USD" ? 1 / rate : 1;
  renderAlerts(snap.errors);
  renderTape(snap);
  renderPage(snap);
  if (tipAnchor && !tipAnchor.isConnected) showTip(null);
}

async function load() {
  try {
    const response = await fetch("/api/snapshot", { cache: "no-store" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    render(await response.json());
  } catch (error) {
    renderAlerts([`無法取得資料，畫面停在上一次的結果：${error.message}`]);
  }
}

showWaiting(...Object.keys(WAITING));
route();
load();
setInterval(load, REFRESH_MS);

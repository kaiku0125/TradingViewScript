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

const $ = (id) => document.getElementById(id);

// Colour themes: key -> name. "" is the default palette in style.css; the others are its data-theme blocks.
const THEMES = { "": "黑金", graphite: "石墨" };

// Viewer settings, kept in this browser. Each lists its choices as value -> name; the first is the default.
const SETTINGS = {
  theme: { label: "配色", choices: THEMES },
  currency: { label: "顯示幣別", choices: { TWD: "台幣", USD: "美金" } },
  range: { label: "走勢圖預設區間", choices: { all: "全部", "1y": "1 年", "6m": "6 月", "3m": "3 月" } },
  summary: { label: "資產摘要", choices: { equation: "算式", cards: "卡片" } },
  heatmap: { label: "熱圖顏色", choices: { today: "今日漲跌", pnl: "持有報酬率" } },
};
// How many days of history each range choice opens the chart on; 0 is everything.
const RANGE_DAYS = { all: 0, "1y": 365, "6m": 183, "3m": 92 };
const settings = {};
for (const [key, { choices }] of Object.entries(SETTINGS)) {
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
  tipBox.hidden = !anchor;
  if (anchor) tipBox.textContent = anchor.dataset.tip;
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
const money = (v) => whole(shown(v)).toLocaleString("en-US");
const signed = (v) => (whole(shown(v)) > 0 ? "+" : "") + money(v);
const pct = (fraction, digits = 1) => (fraction === null ? DASH : (fraction * 100).toFixed(digits) + "%");
const spct = (fraction, digits = 1) => (fraction === null ? DASH : (fraction > 0 ? "+" : "") + pct(fraction, digits));
const qty = (v) => v.toLocaleString("en-US", { maximumFractionDigits: v < 1 ? 4 : v < 100 ? 2 : 0 });
const price = (key, v) => (key === "USD/TWD" ? v.toFixed(3) : v.toLocaleString("en-US", { maximumFractionDigits: v < 1 ? 5 : 2 }));
const amount = (v) => (whole(shown(v)) === 0 ? DASH : money(v));
const pp = (fraction) => {
  if (fraction === null) return DASH;
  const points = Math.round(fraction * 1000) / 10;
  return (points > 0 ? "+" : "") + points.toFixed(1) + " pp";
};
const mix = (base, accent, share) => `color-mix(in srgb, ${base} ${(100 - share * 100).toFixed(1)}%, ${accent})`;
const tone = (v) => (whole(v) > 0 ? "gain" : whole(v) < 0 ? "loss" : "muted");
const monthDay = (isoDate) => isoDate.slice(5, 10).replace("-", "/");
const clock = (iso) => iso.slice(11, 16);

function quoteTime(fetchedAt, updatedAt) {
  return fetchedAt.slice(0, 10) === updatedAt.slice(0, 10) ? clock(fetchedAt) : `${monthDay(fetchedAt)} ${clock(fetchedAt)}`;
}

function renderAlerts(errors) {
  const box = $("alerts");
  box.replaceChildren(...errors.map((text) => Object.assign(document.createElement("div"), { textContent: text })));
  box.hidden = errors.length === 0;
}

// The quotes stay on one row. When they do not fit, the row runs as a ticker; the track element is
// kept between refreshes so the movement does not restart every minute.
let tapeItems = "";

function fitTape(items = tapeItems) {
  tapeItems = items;
  const box = $("quotes");
  const track = box.firstElementChild;
  track.innerHTML = items;
  const run = track.scrollWidth > box.clientWidth + 1 && !matchMedia("(prefers-reduced-motion: reduce)").matches;
  track.classList.toggle("run", run);
  if (!run) return;
  track.style.setProperty("--lap", `${Math.round(track.scrollWidth / 45)}s`);
  track.innerHTML = items + items.replaceAll('<div class="quote', '<div aria-hidden="true" class="quote');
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
    const change = quote.change === null ? "" : `<i>${move > 0 ? "▲" : move < 0 ? "▼" : ""} ${(Math.abs(move) / 100).toFixed(2)}%</i>`;
    return `<div class="quote ${quote.status}"${title}><b>${key}</b><span class="${side}">${price(key, quote.value)}${change}</span>${tag}</div>`;
  });
  fitTape(items.join(""));

  // A lamp and the time are enough while everything is fresh; the sentence is in the hover note and the settings panel.
  const lagging = quotes.filter(([, quote]) => quote.status !== "fresh").map(([key]) => key);
  const problem = !quotes.length ? "報價尚未就緒" : lagging.length ? `${lagging.length} 個報價沿用舊值` : "";
  const health = !quotes.length ? "報價尚未就緒" : lagging.length ? `${quotes.length - lagging.length}/${quotes.length} 報價正常，${lagging.join("、")} 沿用舊值` : `${quotes.length}/${quotes.length} 報價正常`;
  const detail = [health, "每 60 秒更新", `${snap.updated_at.slice(11, 19)} 更新`];
  if (settings.currency !== currency) detail.push("還沒有美金匯率，先用台幣顯示");
  $("status").innerHTML = `<span class="lamp${problem ? " warn" : ""}"></span>${problem ? `<span class="warn">${problem}</span>` : ""}${clock(snap.updated_at)}`;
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
  document.documentElement.dataset.theme = settings.theme;
  // The chart takes its colours and its amounts when it is created, so it is rebuilt.
  if (pnlChart) pnlChart.chart.remove();
  pnlChart = null;
  for (const button of $("settings").querySelectorAll("button[data-key]")) button.setAttribute("aria-pressed", String(settings[button.dataset.key] === button.dataset.value));
  for (const seg of $("settings").querySelectorAll(".seg")) seg.style.setProperty("--i", Object.keys(SETTINGS[seg.dataset.key].choices).indexOf(settings[seg.dataset.key]));
  if (lastSnap) render(lastSnap);
}

function openSettings(open) {
  $("settings").hidden = !open;
  $("settings-button").setAttribute("aria-expanded", String(open));
}

function openMapInfo(open) {
  $("map-info").hidden = !open;
  $("map-info-button").setAttribute("aria-expanded", String(open));
}

renderSettings();
$("settings-button").onclick = () => openSettings($("settings").hidden);
$("map-info-button").onclick = () => openMapInfo($("map-info").hidden);
$("settings").onclick = (event) => {
  const button = event.target.closest("button[data-key]");
  if (button) applySetting(button.dataset.key, button.dataset.value);
};
document.addEventListener("click", (event) => {
  if (!event.target.closest("#settings, #settings-button")) openSettings(false);
  if (!event.target.closest("#map-info, #map-info-button")) openMapInfo(false);
});
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  openSettings(false);
  openMapInfo(false);
});

// The side column's figures, worded once for both layouts of the summary (settings.summary).
function summaryFigures(d) {
  const cash = d && d.categories.cash;
  const figure = (label, value, cls, note, sub = "", subCls = "muted") => ({ label, value: value || DASH, cls: d ? cls : "muted", note, sub, subCls });
  return {
    cash: figure("可用現金", d && money(d.cash), "", ["四個銀行帳戶 + BITO 餘額 + 交易所美金餘額", cash && `目前占總資產 ${pct(cash.weight)}，目標 ${pct(cash.target)}`],
      cash && cash.deviation !== null ? `距目標 ${pp(cash.deviation)}` : "", cash && cash.status === "over" ? "warn" : "muted"),
    investments: figure("投資部位", d && money(d.investments), "", ["台股 + 美股 + 加密資產的市值"]),
    debt: figure("總負債", d && money(d.debt), "loss", ["試算表裡所有 DEBT 項目的加總", "負債比 = 總負債 ÷ 總資產"], d ? `負債比 ${pct(d.debt_ratio)}` : ""),
    cost: figure("成本", d && money(d.cost), "", ["目前還放在投資裡的本金", "台股成本 + 幣圈成本 − BITO 餘額 − 交易所美金餘額"]),
    holding: figure("持有中", d && signed(d.holding_pnl_total), d && tone(d.holding_pnl_total), ["每個資產的現值 − 持有成本，加總"]),
    realized: figure("已實現", d && signed(d.realized_total), d && tone(d.realized_total), ["每個資產已賣出部分的損益，加總"]),
    unrecorded: figure("未記錄", d && signed(d.pnl_unrecorded), d && tone(d.pnl_unrecorded), ["績效損益 − 持有中 − 已實現", "沒有記進交易紀錄的買賣，例如開始記錄之前的操作和短線"]),
  };
}

// 卡片: the figures that explain a hero's number sit under it as three cells.
const cells = (figures) =>
  `<div class="cells">${figures.map((f) => `<div${tip(...f.note)}><label>${f.label}</label><b class="${f.cls}">${f.value}</b><small class="${f.subCls}">${f.sub}</small></div>`).join("")}</div>`;

function renderHeroes(snap) {
  const d = snap.dashboard;
  const cards = settings.summary === "cards";
  const f = summaryFigures(d);
  // 算式 states the total and the net worth in its own rows, so the total's hero steps aside.
  $("hero-total").hidden = !cards;
  $("hero-total").dataset.tip = "可用現金 + 投資部位，不扣負債\n淨資產 = 總資產 − 總負債";
  $("hero-pnl").dataset.tip = "投資部位 − 成本 + VISA 卡餘額\n報酬率 = 績效損益 ÷ 成本";
  $("hero-total").innerHTML = `<label>總資產 · ${currency}</label><div class="big">${d ? money(d.total_assets) : DASH}</div>
    <span class="muted">淨資產 ${d ? money(d.net_worth) : DASH}</span>${cells([f.cash, f.investments, f.debt])}`;

  const pnlHero = $("hero-pnl");
  pnlHero.style.setProperty("--accent", d && d.pnl < 0 ? "var(--red)" : "var(--green)");
  const mark = (delta) => (whole(delta) === 0 ? "持平" : `${delta > 0 ? "▲" : "▼"} ${money(Math.abs(delta))}`);
  let change = "";
  if (snap.last_record && snap.pnl_change !== null) {
    change = `較 ${monthDay(snap.last_record.date)} 紀錄 <span class="${tone(snap.pnl_change)}">${mark(snap.pnl_change)}</span>`;
  }
  const t = snap.today;
  const today = !d ? "" : t
    ? `<div class="muted"${tip(TODAY_BASIS, "百分比是占總資產的比例")}>今日 <span class="${tone(t.pnl_twd)}">${mark(t.pnl_twd)}</span> <small class="${tone(t.pnl_twd)}">${spct(t.ratio, 2)}</small></div>`
    : `<div class="muted"${tip("有持有的資產或匯率沒抓到比較基準")}>今日 ${DASH}</div>`;
  pnlHero.innerHTML = `<label>績效損益${cards ? `<em${tip(...f.cost.note)}>成本 ${f.cost.value}</em>` : ""}</label>
    <div class="big ${d ? tone(d.pnl) : "muted"}">${d ? signed(d.pnl) : DASH} <small>${d ? spct(d.pnl_ratio, 2) : ""}</small></div>
    ${today}<div class="muted">${change}</div>${cards ? cells([f.holding, f.realized, f.unrecorded]) : ""}`;
}

// Pine's allocation strip: current weights on top, target weights as a thinner bar beneath.
function renderAlloc(snap) {
  const d = snap.dashboard;
  if (!d) {
    $("alloc").innerHTML = `<div class="muted">等待報價</div>`;
    return;
  }
  const items = Object.keys(CATEGORY).map((key) => ({ ...CATEGORY[key], row: d.categories[key] }));
  const gap = ({ row }) => `偏離 ${pp(row.deviation)}`;
  const bar = (field) =>
    items
      .filter(({ row }) => row[field] > 0)
      .map((item) => `<i${tip(item.name, shareNote(item.row), gap(item))} style="flex-grow:${item.row[field]};background:${item.color}"></i>`)
      .join("");
  const legend = items.map((item) => `<span${tip(`目標 ${pct(item.row.target)}`, gap(item))}><i style="background:${item.color}"></i>${item.name}<b>${pct(item.row.weight)}</b></span>`);
  $("alloc").innerHTML = `<div class="legend">${legend.join("")}<em>上：目前 · 下：目標</em></div>
    <div class="bar">${bar("weight")}</div><div class="bar target">${bar("target")}</div>`;
}

// 算式: one pane that adds the figures up. Cash plus investments is the total, less debt is the net worth.
function renderAccounts(snap) {
  const d = snap.dashboard;
  const pane = $("accounts");
  pane.hidden = settings.summary === "cards";
  if (pane.hidden) return;
  const f = summaryFigures(d);
  const sub = (x) => (x.sub ? `<small class="${x.subCls}">${x.sub}</small>` : "");
  // A thin bar under a term: each part is [share of total assets, colour].
  const meter = (parts) => `<span class="meter">${parts.map(([share, color]) => `<i style="width:${Math.min(Math.max(share || 0, 0), 1) * 100}%;background:${color}"></i>`).join("")}</span>`;
  const term = (sign, x, value, parts) => `<div class="eq"${tip(...x.note)}><i>${sign}</i><span>${x.label}${sub(x)}</span><b class="${x.cls}">${value}</b>${d ? meter(parts) : ""}</div>`;
  const result = (label, value, note) => `<div class="eq sum"${tip(note)}><i>=</i><span>${label}</span><b>${d ? money(value) : DASH}</b></div>`;
  const share = (key) => [d.categories[key].weight, CATEGORY[key].color];
  const kv = (x) => `<div class="kv"${tip(...x.note)}><span>${x.label}</span><span class="${x.cls}">${x.value}</span></div>`;
  pane.innerHTML = [
    `<div class="grp"><span>資產怎麼組成</span><span>${currency}</span></div>`,
    term("", f.cash, f.cash.value, d && [share("cash")]),
    term("+", f.investments, f.investments.value, d && ["tw", "us", "crypto"].map(share)),
    result("總資產", d && d.total_assets, "可用現金 + 投資部位，不扣負債"),
    term("−", f.debt, d ? money(Math.abs(d.debt)) : DASH, d && [[d.debt_ratio, "var(--red)"]]),
    result("淨資產", d && d.net_worth, "總資產 − 總負債"),
    `<div class="grp"><span>損益怎麼來</span></div>`,
    ...[f.cost, f.holding, f.realized, f.unrecorded].map(kv),
  ].join("");
}

const TODAY_BASIS = "股票和匯率比昨日收盤，加密資產比 24 小時前";

// The parts of a row that its cells do not print, worded once for every pane's hover note.
const shareNote = (row) => `目前 ${pct(row.weight)}，目標 ${pct(row.target)}`;
const bandNote = (row) => `容許範圍 ${pct(row.band_low)} 到 ${pct(row.band_high)}`;
const relativeNote = (row) => (row.relative_deviation === null ? "目前占比是 0，沒有相對偏離" : `相對偏離 ${pct(row.relative_deviation)}，提示門檻 ${pct(row.judge_ratio, 0)}`);
const costNote = (row) => (whole(row.held_cost_twd) ? `持有成本 ${money(row.held_cost_twd)}` : "");
const moveNote = (row, buy, sell) => (whole(row.rebalance_twd) === 0 ? "" : `${row.rebalance_twd > 0 ? buy : sell}約 ${money(Math.abs(row.rebalance_twd))}，回到目標 ${pct(row.target)}`);

function renderTodo(snap) {
  const d = snap.dashboard;
  if (!d) {
    $("todo-count").textContent = "";
    $("todo").innerHTML = `<div class="todo-empty muted">${DASH}</div>`;
    return;
  }
  const categories = d.todo_categories.map((key) => {
    const row = d.categories[key];
    const { name, color } = CATEGORY[key];
    return `<div class="todo"${tip(shareNote(row))}><span>${row.rebalance_twd > 0 ? "加碼" : "減碼"} <b style="color:${color}">${name}</b></span><b>${money(Math.abs(row.rebalance_twd))}</b></div>`;
  });
  const assets = d.todo_assets.map((symbol) => {
    const row = d.assets[symbol];
    const amount = row.rebalance_quantity === null ? "" : ` <span class="muted">${qty(row.rebalance_quantity)}</span>`;
    return `<div class="todo"${tip(shareNote(row), relativeNote(row))}><span>${row.rebalance_twd > 0 ? "買" : "賣"} <b style="color:${CATEGORY[row.category].color}">${symbol}</b>${amount}</span><b>${money(Math.abs(row.rebalance_twd))}</b></div>`;
  });
  const items = categories.concat(assets);
  $("todo-count").textContent = `${items.length} 項`;
  $("todo").innerHTML = items.length ? items.join("") : `<div class="todo-empty muted">配置接近目標</div>`;
}

const STATUS_LABEL = { over: "超標", watch: "注意", ok: "正常" };
const DEVIATION_FULL = 0.1;
const PNL_FULL = 0.3;

const waiting = (id, note) => {
  $(note).textContent = "";
  $(id).innerHTML = `<div class="empty muted">等待報價</div>`;
};

function deviationCell(base, deviation, heat, note) {
  if (deviation === null) return `<td class="muted">${DASH}</td>`;
  const background = heat > 0 ? ` style="background:${mix(base, "var(--amber)", heat * 0.55)}"` : "";
  return `<td${background}${tip(note)}>${pp(deviation)}</td>`;
}

function pnlCell(base, row) {
  const { pnl_twd: pnl, pnl_ratio: ratio } = row;
  if (ratio === null || ratio === undefined) return `<td class="muted">${DASH}</td>`;
  const background = ratio === 0 ? "" : ` style="background:${mix(base, ratio > 0 ? "var(--green)" : "var(--red)", 0.12 + 0.45 * Math.min(Math.abs(ratio) / PNL_FULL, 1))}"`;
  return `<td class="${tone(pnl)}"${background}${tip(costNote(row))}>${whole(pnl) === 0 ? DASH : signed(pnl)}<small>${spct(ratio)}</small></td>`;
}

// How much today's moves changed a row's value, with the move as a percentage of yesterday's value.
function todayCell(move, note) {
  if (!move || whole(shown(move.twd)) === 0) return `<td class="muted"${tip(note)}>${DASH}</td>`;
  return `<td class="${tone(move.twd)}"${tip(note)}>${signed(move.twd)}${move.ratio === null ? "" : `<small>${spct(move.ratio, 2)}</small>`}</td>`;
}

// A category's today: its assets added up, or for cash the rate's effect on USD cash and the VISA balance.
function categoryToday(snap, row) {
  const t = snap.today;
  if (!t) return null;
  if (row.key === "cash") return { twd: t.fx_twd, ratio: null };
  const twd = Object.values(snap.dashboard.assets).filter((asset) => asset.category === row.key).reduce((sum, asset) => sum + t.assets[asset.symbol].twd, 0);
  return { twd, ratio: row.value_twd - twd ? twd / (row.value_twd - twd) : null };
}

function realizedCell(v) {
  if (v === null || whole(v) === 0) return `<td class="muted">${DASH}</td>`;
  return `<td class="${tone(v)}">${signed(v)}</td>`;
}

const weightCell = (row) => `<td${tip(bandNote(row))}>${pct(row.weight)} <span class="muted">/ ${pct(row.target)}</span></td>`;

function categoryRow(row, today) {
  const { name, color } = CATEGORY[row.key];
  const base = mix("var(--group)", color, 0.22);
  const heat = row.deviation === null ? 0 : Math.min(Math.abs(row.deviation) / DEVIATION_FULL, 1);
  const action = row.deviation === null ? DASH : Math.abs(row.deviation) <= 0.01 ? "維持" : row.deviation < 0 ? "增加配置" : "減少配置";
  return `<tr class="cat" style="background:${base}"><td style="color:${color}">${name}</td><td></td><td>${amount(row.value_twd)}</td>${todayCell(today, row.key === "cash" ? "美金現金和 VISA 餘額跟著匯率的增減" : "")}${weightCell(row)}
    ${deviationCell(base, row.deviation, heat, "類別容許目標上下 10 個百分點")}${pnlCell(base, row)}${realizedCell(row.realized_twd)}<td class="c"${tip(moveNote(row, "加碼", "減碼"))}>${action}</td></tr>`;
}

function cashRow(label, value, total) {
  return `<tr class="child"><td class="muted">${label}</td><td></td><td>${amount(value)}</td><td class="muted">${DASH}</td><td>${total > 0 ? pct(value / total) : DASH}</td>
    <td class="muted">${DASH}</td><td class="muted">${DASH}</td><td class="muted">${DASH}</td><td class="c muted">${DASH}</td></tr>`;
}

function assetRow(row, today) {
  const heat = row.relative_deviation === null ? 0 : Math.min(row.relative_deviation / row.judge_ratio, 1);
  const trade = whole(row.rebalance_twd) === 0 || row.rebalance_quantity === null ? DASH : `${row.rebalance_twd > 0 ? "買" : "賣"} ${qty(row.rebalance_quantity)}`;
  const action = row.status === "over" && trade !== DASH ? `<span class="flag">${trade}</span>` : `<span class="muted">${trade}</span>`;
  const held = row.position > 0 ? `<small>${qty(row.position)}</small>` : "";
  const holding = row.position > 0 ? `持有數量 ${row.position.toLocaleString("en-US", { maximumFractionDigits: 8 })}` : "";
  return `<tr class="child"><td${tip(holding, costNote(row))}>${row.symbol}${held}</td><td class="muted">${price(row.symbol, row.price)}</td><td>${amount(row.value_twd)}</td>${todayCell(row.position > 0 ? today : null, "")}${weightCell(row)}
    ${deviationCell("var(--panel)", row.deviation, heat, relativeNote(row))}${pnlCell("var(--panel)", row)}${realizedCell(row.realized_twd)}<td class="c"${tip(moveNote(row, "買進", "賣出"))}>${action}</td></tr>`;
}

function renderPositions(snap) {
  const d = snap.dashboard;
  if (!d) return waiting("positions", "positions-note");
  const assets = Object.values(d.assets);
  let rows = "";
  for (const key of Object.keys(CATEGORY)) {
    rows += categoryRow(d.categories[key], categoryToday(snap, d.categories[key]));
    if (key === "cash") rows += cashRow("台幣", d.cash_bank_twd, d.total_assets) + cashRow("美金", d.cash_usd_twd, d.total_assets);
    for (const row of assets.filter((asset) => asset.category === key)) rows += assetRow(row, snap.today && snap.today.assets[row.symbol]);
  }
  $("positions-note").textContent = `${assets.filter((row) => row.position > 0).length} 檔持倉 · 4 類資產`;
  $("positions").innerHTML = `<table class="detail"><thead><tr><th>資產</th><th>價格</th><th>現值</th><th${tip("今天的漲跌讓現值增減多少，含匯率，小字是漲跌幅", TODAY_BASIS, "現金那列是美金現金和 VISA 餘額跟著匯率的增減")}>今日</th><th${tip("占總資產的比例。分母是總資產，不是淨資產")}>目前 / 目標</th>
      <th${tip("目前占比 − 目標占比，單位是百分點", "底色愈深愈接近提示門檻，最深就是已經到了", "個別資產看相對偏離 ÷ 門檻，類別看偏離 ÷ 10 個百分點")}>偏離</th>
      <th${tip("現值 − 持有成本，小字是持有報酬率", "底色在報酬率正負 30% 時最深")}>持有損益</th><th${tip("已經賣出的部分賺或賠多少")}>已實現</th>
      <th class="c"${tip("回到目標占比要買賣的數量", "相對偏離達提示門檻時用琥珀色標出：加密資產 15%，股票 30%", "滑到各列看金額")}>再平衡</th></tr></thead>
    <tbody>${rows}</tbody></table>`;
}

function bullet(label, color, row, note) {
  const weight = row.weight || 0;
  const scale = 94 / Math.max(weight, row.band_high, 0.01);
  return `<div class="bullet"${tip(shareNote(row), bandNote(row), note)}><b style="color:${color}">${label}</b>
    <div class="track"><div class="band" style="left:${row.band_low * scale}%;width:${(row.band_high - row.band_low) * scale}%"></div>
      <div class="now" style="width:${weight * scale}%;background:${color}"></div><div class="tgt" style="left:${row.target * scale}%"></div></div>
    <span class="r">${pp(row.deviation)}</span><span class="chip ${row.status}">${STATUS_LABEL[row.status]}</span></div>`;
}

function renderDeviation(snap) {
  const d = snap.dashboard;
  if (!d) return waiting("deviation", "deviation-note");
  const categories = d.categories_by_deviation.map((key) => bullet(CATEGORY[key].name, CATEGORY[key].color, d.categories[key]));
  const assets = d.assets_by_severity.map((symbol) => bullet(symbol, CATEGORY[d.assets[symbol].category].color, d.assets[symbol], relativeNote(d.assets[symbol])));
  $("deviation-note").textContent = "白線 = 目標 · 灰帶 = 容許範圍";
  $("deviation").innerHTML = `<div class="sub">類別（±10 個百分點）</div>${categories.join("")}
    <div class="sub">個別資產（提示門檻內），依嚴重程度排序</div>${assets.join("")}`;
}

function treemap(items, x, y, w, h, out) {
  if (items.length === 1) return out.push({ ...items[0], x, y, w, h });
  const total = items.reduce((sum, item) => sum + item.size, 0);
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
    ["flat", byDay ? "沒動或沒抓到比較基準" : "沒有報酬率（現金）"],
  ];
  const basis = byDay
    ? `今日漲跌：${TODAY_BASIS}。門檻參考加密貨幣熱圖的 24 小時色階（Coin360 在 5% 轉為強烈，cryptoheatmap.app 在 10% 最深），股票也套用同一組。`
    : "持有報酬率：現值比持有成本。";
  return `<h4>熱圖顏色</h4>${rows.map(([shade, label]) => `<div class="row"><i style="background:var(--tile-${shade})"></i>${label}</div>`).join("")}<div class="note">${basis}</div>`;
}

function renderMap(snap) {
  const d = snap.dashboard;
  if (!d) return waiting("map", "map-note");
  const t = settings.heatmap === "today" ? snap.today : null;
  const byDay = settings.heatmap === "today";
  const cash = { label: "現金", size: d.cash, weight: d.categories.cash.weight, ratio: t ? t.cash.ratio : null, note: t ? `今日 ${signed(t.cash.twd)}，美金部分跟著匯率` : "" };
  const assets = Object.values(d.assets).map((row) => {
    if (!byDay) return { label: row.symbol, size: row.value_twd, weight: row.weight, ratio: row.pnl_ratio, note: `持有損益 ${signed(row.pnl_twd)}` };
    const move = t && t.assets[row.symbol];
    return { label: row.symbol, size: row.value_twd, weight: row.weight, ratio: move ? move.ratio : null, note: move ? `今日 ${signed(move.twd)}，含匯率` : "沒抓到比較基準" };
  });
  const items = [cash].concat(assets).filter((item) => item.size > 0).sort((a, b) => b.size - a.size);
  $("map-note").textContent = byDay ? "面積 = 現值 · 顏色 = 今日漲跌" : "面積 = 現值 · 顏色 = 持有報酬率";
  $("map-info").innerHTML = mapInfo(TILE_STEPS[settings.heatmap], byDay);
  if (!items.length) {
    $("map").innerHTML = `<div class="empty muted">沒有持倉</div>`;
    return;
  }
  const tiles = treemap(items, 0, 0, 100, 100, []).map((t) => {
    const lines = [pct(t.weight)].concat(t.ratio === null ? [] : [spct(t.ratio, byDay ? 2 : 1)]).join("<br>");
    return `<div class="tile"${tip(`現值 ${money(t.size)}`, t.note)} style="left:${t.x}%;top:${t.y}%;width:${t.w}%;height:${t.h}%;background:${tileColor(t.ratio, TILE_STEPS[settings.heatmap])}"><b>${t.label}</b>${lines}</div>`;
  });
  $("map").innerHTML = `<div class="map">${tiles.join("")}</div>`;
}

// The chart library takes colours as values, so read the page's palette (six-digit hex) once.
const palette = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const chartColours = () => ({ up: palette("--green"), down: palette("--red"), grid: palette("--line"), muted: palette("--muted"), text: palette("--text") });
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

function createPnlChart(box) {
  const LC = LightweightCharts;
  const CHART = chartColours();
  const chart = LC.createChart(box, {
    autoSize: true,
    layout: { background: { type: "solid", color: "transparent" }, textColor: CHART.muted, fontSize: 11, fontFamily: palette("--font") },
    grid: { vertLines: { color: CHART.grid }, horzLines: { color: CHART.grid } },
    rightPriceScale: { borderVisible: false },
    // One point per calendar day is far more points than pixels; the default minimum spacing of half a
    // pixel would stop fitContent short of the oldest records.
    timeScale: { borderVisible: false, minBarSpacing: 0.02 },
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
  const fit = () => {
    const width = (state.count - 1) / (1 - 2 * CHART_MARGIN);
    chart.timeScale().setVisibleLogicalRange({ from: -CHART_MARGIN * width, to: state.count - 1 + CHART_MARGIN * width });
  };
  $("chart-fit").onclick = fit;
  box.ondblclick = fit;
  const state = { chart, history, daily, live, pulse, fit, colours: CHART, count: 0, latest: null, marks: LC.createSeriesMarkers(history, []), records: [], note: "" };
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
      note.textContent = state.note;
      return;
    }
    const at = Date.parse(chartDay(param.time));
    const near = state.records.reduce((a, b) => (Math.abs(Date.parse(b.date) - at) < Math.abs(Date.parse(a.date) - at) ? b : a));
    note.innerHTML = `${near.date} <b class="${tone(near.pnl_twd)}">${signed(near.pnl_twd)}</b>`;
    // Most days are empty points, so the built-in magnet has nothing to hold on to there.
    // Move the crosshair onto the nearest record; the event that move raises stops here.
    if (chartDay(param.time) !== near.date) chart.setCrosshairPosition(shown(near.pnl_twd), near.date, history);
  });
  return state;
}

// Open the chart on the range chosen in the settings. The series holds one point per calendar day,
// so a number of days is a number of points; a little room stays free on the right for the latest dot.
function showDefaultRange(count) {
  const days = RANGE_DAYS[settings.range];
  const scale = pnlChart.chart.timeScale();
  if (!days || days >= count) return pnlChart.fit();
  scale.setVisibleLogicalRange({ from: count - 1 - days, to: count - 1 + days * 0.06 });
}

function renderChart(snap) {
  const box = $("chart");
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
  pnlChart.note = `${snap.history.length} 筆紀錄 · 最後 ${monthDay(last.date)}`;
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
      { record: snap.history_high, label: "最高", position: "aboveBar" },
      { record: snap.history_low, label: "最低", position: "belowBar" },
    ]
      .map(({ record, label, position }) => ({ time: record.date, position, shape: "circle", color: CHART.text, text: `${label} ${signed(record.pnl_twd)}` }))
      .sort((a, b) => a.time.localeCompare(b.time))
  );
  if (first) {
    showDefaultRange(points.length);
    $("chart-note").textContent = pnlChart.note;
  }
}

const RENDERERS = [renderTape, renderAlloc, renderHeroes, renderAccounts, renderTodo, renderPositions, renderDeviation, renderMap, renderChart];

let lastSnap = null;

function render(snap) {
  lastSnap = snap;
  // USD needs the rate; until one has arrived the page stays in TWD.
  const rate = snap.quotes["USD/TWD"] ? snap.quotes["USD/TWD"].value : null;
  currency = settings.currency === "USD" && rate ? "USD" : "TWD";
  fx = currency === "USD" ? 1 / rate : 1;
  renderAlerts(snap.errors);
  for (const renderer of RENDERERS) renderer(snap);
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

load();
setInterval(load, REFRESH_MS);

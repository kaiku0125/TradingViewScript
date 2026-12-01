"use strict";

const REFRESH_MS = 60_000;
const TAPE = ["0050", "MSTR", "BTC", "ETH", "ADA", "BNB", "CRO", "USD/TWD"];
const CATEGORY = {
  cash: { name: "現金", color: "var(--blue)" },
  tw: { name: "台股", color: "var(--green)" },
  us: { name: "美股", color: "var(--violet)" },
  crypto: { name: "加密資產", color: "var(--amber)" },
};

const $ = (id) => document.getElementById(id);
const esc = (text) => String(text).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const DASH = "—";

const whole = (v) => Math.round(v) || 0;
const money = (v) => whole(v).toLocaleString("en-US");
const signed = (v) => (whole(v) > 0 ? "+" : "") + money(v);
const pct = (fraction, digits = 1) => (fraction === null ? DASH : (fraction * 100).toFixed(digits) + "%");
const spct = (fraction, digits = 1) => (fraction === null ? DASH : (fraction > 0 ? "+" : "") + pct(fraction, digits));
const qty = (v) => v.toLocaleString("en-US", { maximumFractionDigits: v < 1 ? 4 : v < 100 ? 2 : 0 });
const price = (key, v) => (key === "USD/TWD" ? v.toFixed(3) : v.toLocaleString("en-US", { maximumFractionDigits: v < 1 ? 5 : 2 }));
const amount = (v) => (whole(v) === 0 ? DASH : money(v));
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

function renderTape(snap) {
  const quotes = TAPE.map((key) => [key, snap.quotes[key]]).filter(([, quote]) => quote);
  const items = quotes.map(([key, quote]) => {
    if (quote.value === null) return `<div class="quote stale" title="${esc(quote.error || "")}"><b>${key}</b>${DASH}</div>`;
    const tag = quote.status === "stale" ? `<em>沿用 ${quoteTime(quote.fetched_at, snap.updated_at)}</em>` : "";
    const title = quote.status === "stale" ? ` title="${esc(quote.error || "")}"` : "";
    return `<div class="quote ${quote.status}"${title}><b>${key}</b>${price(key, quote.value)}${tag}</div>`;
  });
  const lagging = quotes.filter(([, quote]) => quote.status !== "fresh").map(([key]) => key);
  const health = !quotes.length
    ? `<span class="warn">報價尚未就緒</span>`
    : lagging.length
      ? `<span class="warn">${quotes.length - lagging.length}/${quotes.length} 報價正常，${lagging.join("、")} 沿用舊值</span>`
      : `${quotes.length}/${quotes.length} 報價正常`;
  $("tape").innerHTML = items.join("") + `<div class="status">${health} · 每 60 秒更新 · ${snap.updated_at.slice(11, 19)} 更新</div>`;
}

function renderHeroes(snap) {
  const d = snap.dashboard;
  $("hero-total").innerHTML = `<label>總資產 · TWD</label><div class="big">${d ? money(d.total_assets) : DASH}</div>
    <span class="muted">淨資產 ${d ? money(d.net_worth) : DASH}</span>`;

  const pnlHero = $("hero-pnl");
  pnlHero.style.setProperty("--accent", d && d.pnl < 0 ? "var(--red)" : "var(--green)");
  let change = "";
  if (snap.last_record && snap.pnl_change !== null) {
    const delta = snap.pnl_change;
    const mark = whole(delta) === 0 ? "持平" : `${delta > 0 ? "▲" : "▼"} ${money(Math.abs(delta))}`;
    change = `較 ${monthDay(snap.last_record.date)} 紀錄 <span class="${tone(delta)}">${mark}</span>`;
  }
  pnlHero.innerHTML = `<label>績效損益</label>
    <div class="big ${d ? tone(d.pnl) : "muted"}">${d ? signed(d.pnl) : DASH} <small>${d ? spct(d.pnl_ratio, 2) : ""}</small></div>
    <span class="muted">${change}</span>`;
}

function renderAccounts(snap) {
  const d = snap.dashboard;
  const rows = [
    ["可用現金", d && money(d.cash)],
    ["投資部位", d && money(d.investments)],
    ["成本", d && money(d.cost)],
    ["持有損益合計", d && signed(d.holding_pnl_total), d && tone(d.holding_pnl_total)],
    ["已實現合計", d && signed(d.realized_total), d && tone(d.realized_total)],
    ["總負債", d && money(d.debt), "loss"],
    ["負債比", d && pct(d.debt_ratio)],
  ];
  $("accounts").innerHTML = rows
    .map(([label, value, cls]) => `<div class="kv"><span>${label}</span><span class="${d ? cls || "" : "muted"}">${value || DASH}</span></div>`)
    .join("");
}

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
    return `<div class="todo"><span>${row.rebalance_twd > 0 ? "加碼" : "減碼"} <b style="color:${color}">${name}</b></span><b>${money(Math.abs(row.rebalance_twd))}</b></div>`;
  });
  const assets = d.todo_assets.map((symbol) => {
    const row = d.assets[symbol];
    const amount = row.rebalance_quantity === null ? "" : ` <span class="muted">${qty(row.rebalance_quantity)}</span>`;
    return `<div class="todo"><span>${row.rebalance_twd > 0 ? "買" : "賣"} <b style="color:${CATEGORY[row.category].color}">${symbol}</b>${amount}</span><b>${money(Math.abs(row.rebalance_twd))}</b></div>`;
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

function deviationCell(base, deviation, heat) {
  if (deviation === null) return `<td class="muted">${DASH}</td>`;
  const background = heat > 0 ? ` style="background:${mix(base, "var(--amber)", heat * 0.55)}"` : "";
  return `<td${background}>${pp(deviation)}</td>`;
}

function pnlCell(base, pnl, ratio) {
  if (ratio === null || ratio === undefined) return `<td class="muted">${DASH}</td>`;
  const background = ratio === 0 ? "" : ` style="background:${mix(base, ratio > 0 ? "var(--green)" : "var(--red)", 0.12 + 0.45 * Math.min(Math.abs(ratio) / PNL_FULL, 1))}"`;
  return `<td class="${tone(pnl)}"${background}>${whole(pnl) === 0 ? DASH : signed(pnl)}<small>${spct(ratio)}</small></td>`;
}

function realizedCell(v) {
  if (v === null || whole(v) === 0) return `<td class="muted">${DASH}</td>`;
  return `<td class="${tone(v)}">${signed(v)}</td>`;
}

const weightCell = (row) => `<td>${pct(row.weight)} <span class="muted">/ ${pct(row.target)}</span></td>`;

function categoryRow(row) {
  const { name, color } = CATEGORY[row.key];
  const base = mix("var(--group)", color, 0.22);
  const heat = row.deviation === null ? 0 : Math.min(Math.abs(row.deviation) / DEVIATION_FULL, 1);
  const action = row.deviation === null ? DASH : Math.abs(row.deviation) <= 0.01 ? "維持" : row.deviation < 0 ? "增加配置" : "減少配置";
  return `<tr class="cat" style="background:${base}"><td style="color:${color}">${name}</td><td></td><td>${amount(row.value_twd)}</td>${weightCell(row)}
    ${deviationCell(base, row.deviation, heat)}${pnlCell(base, row.pnl_twd, row.pnl_ratio)}${realizedCell(row.realized_twd)}<td class="c">${action}</td></tr>`;
}

function cashRow(label, value, total) {
  return `<tr class="child"><td class="muted">${label}</td><td></td><td>${amount(value)}</td><td>${total > 0 ? pct(value / total) : DASH}</td>
    <td class="muted">${DASH}</td><td class="muted">${DASH}</td><td class="muted">${DASH}</td><td class="c muted">${DASH}</td></tr>`;
}

function assetRow(row) {
  const heat = row.relative_deviation === null ? 0 : Math.min(row.relative_deviation / row.judge_ratio, 1);
  const trade = whole(row.rebalance_twd) === 0 || row.rebalance_quantity === null ? DASH : `${row.rebalance_twd > 0 ? "買" : "賣"} ${qty(row.rebalance_quantity)}`;
  const action = row.status === "over" && trade !== DASH ? `<span class="flag">${trade}</span>` : `<span class="muted">${trade}</span>`;
  const held = row.position > 0 ? `<small>${qty(row.position)}</small>` : "";
  return `<tr class="child"><td>${row.symbol}${held}</td><td class="muted">${price(row.symbol, row.price)}</td><td>${amount(row.value_twd)}</td>${weightCell(row)}
    ${deviationCell("var(--panel)", row.deviation, heat)}${pnlCell("var(--panel)", row.pnl_twd, row.pnl_ratio)}${realizedCell(row.realized_twd)}<td class="c">${action}</td></tr>`;
}

function renderPositions(snap) {
  const d = snap.dashboard;
  if (!d) return waiting("positions", "positions-note");
  const assets = Object.values(d.assets);
  let rows = "";
  for (const key of Object.keys(CATEGORY)) {
    rows += categoryRow(d.categories[key]);
    if (key === "cash") rows += cashRow("台幣", d.cash_bank_twd, d.total_assets) + cashRow("美金", d.cash_usd_twd, d.total_assets);
    for (const row of assets.filter((asset) => asset.category === key)) rows += assetRow(row);
  }
  $("positions-note").textContent = `${assets.filter((row) => row.position > 0).length} 檔持倉 · 4 類資產`;
  $("positions").innerHTML = `<table class="detail"><thead><tr><th>資產</th><th>價格</th><th>現值</th><th>目前 / 目標</th><th>偏離</th><th>持有損益</th><th>已實現</th><th class="c">再平衡</th></tr></thead>
    <tbody>${rows}</tbody></table>`;
}

function bullet(label, color, row) {
  const weight = row.weight || 0;
  const scale = 94 / Math.max(weight, row.band_high, 0.01);
  return `<div class="bullet"><b style="color:${color}">${label}</b>
    <div class="track"><div class="band" style="left:${row.band_low * scale}%;width:${(row.band_high - row.band_low) * scale}%"></div>
      <div class="now" style="width:${weight * scale}%;background:${color}"></div><div class="tgt" style="left:${row.target * scale}%"></div></div>
    <span class="r">${pp(row.deviation)}</span><span class="chip ${row.status}">${STATUS_LABEL[row.status]}</span></div>`;
}

function renderDeviation(snap) {
  const d = snap.dashboard;
  if (!d) return waiting("deviation", "deviation-note");
  const categories = d.categories_by_deviation.map((key) => bullet(CATEGORY[key].name, CATEGORY[key].color, d.categories[key]));
  const assets = d.assets_by_severity.map((symbol) => bullet(symbol, CATEGORY[d.assets[symbol].category].color, d.assets[symbol]));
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

function tileColor(ratio) {
  if (ratio === null) return "#26334A";
  return ratio >= 0 ? mix("#23303A", "#1F8F74", Math.min(ratio / 0.3, 1)) : mix("#3A2530", "#B5384C", Math.min(-ratio / 0.5, 1));
}

function renderMap(snap) {
  const d = snap.dashboard;
  if (!d) return waiting("map", "map-note");
  const items = [{ label: "現金", size: d.cash, weight: d.categories.cash.weight, ratio: null }]
    .concat(Object.values(d.assets).map((row) => ({ label: row.symbol, size: row.value_twd, weight: row.weight, ratio: row.pnl_ratio })))
    .filter((item) => item.size > 0)
    .sort((a, b) => b.size - a.size);
  $("map-note").textContent = "面積 = 現值 · 顏色 = 持有報酬率";
  if (!items.length) {
    $("map").innerHTML = `<div class="empty muted">沒有持倉</div>`;
    return;
  }
  const tiles = treemap(items, 0, 0, 100, 100, []).map((t) => {
    const lines = [pct(t.weight)].concat(t.ratio === null ? [] : [spct(t.ratio)]).join("<br>");
    return `<div class="tile" style="left:${t.x}%;top:${t.y}%;width:${t.w}%;height:${t.h}%;background:${tileColor(t.ratio)}"><b>${t.label}</b>${lines}</div>`;
  });
  $("map").innerHTML = `<div class="map">${tiles.join("")}</div>`;
}

const CHART = { left: 58, right: 92, top: 26, bottom: 24, up: "#5CDDBA", down: "#FF8294", grid: "#293446" };
const DAY_MS = 86_400_000;
const wan = (v) => `${+(v / 10000).toFixed(Math.abs(v) < 100000 ? 1 : 0)} 萬`;

function niceStep(span) {
  const raw = span / 5;
  const power = 10 ** Math.floor(Math.log10(raw));
  return [1, 2, 5, 10].map((m) => m * power).find((step) => step >= raw);
}

function chartSvg(snap, width, height) {
  const { left, right, top, bottom, up, down, grid } = CHART;
  const points = snap.history.map((record) => ({ t: Date.parse(record.date), v: record.pnl_twd, date: record.date }));
  const d = snap.dashboard;
  const now = d ? { t: Math.max(Date.parse(snap.computed_at), points[points.length - 1].t), v: d.pnl } : null;
  const t0 = points[0].t;
  const t1 = Math.max(now ? now.t : points[points.length - 1].t, t0 + DAY_MS);
  const values = points.map((p) => p.v).concat(now ? [now.v] : [], [0]);
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const pad = (hi - lo || 1) * 0.1;
  const x = (t) => left + ((t - t0) / (t1 - t0)) * (width - left - right);
  const y = (v) => top + ((hi + pad - v) / (hi - lo + 2 * pad)) * (height - top - bottom);
  const f = (n) => n.toFixed(1);
  const zero = y(0);
  const zeroAt = (((zero - top) / (height - top - bottom)) * 100).toFixed(2);
  const line = points.map((p, i) => `${i ? "L" : "M"}${f(x(p.t))},${f(y(p.v))}`).join("");
  const last = points[points.length - 1];
  const area = `${line}L${f(x(last.t))},${f(zero)}L${f(x(t0))},${f(zero)}Z`;

  let svg = `<svg width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"><defs>
    <linearGradient id="pnl-stroke" gradientUnits="userSpaceOnUse" x1="0" y1="${top}" x2="0" y2="${height - bottom}">
      <stop offset="${zeroAt}%" stop-color="${up}"/><stop offset="${zeroAt}%" stop-color="${down}"/></linearGradient>
    <linearGradient id="pnl-fill" gradientUnits="userSpaceOnUse" x1="0" y1="${top}" x2="0" y2="${height - bottom}">
      <stop offset="0%" stop-color="${up}" stop-opacity=".3"/><stop offset="${zeroAt}%" stop-color="${up}" stop-opacity="0"/>
      <stop offset="${zeroAt}%" stop-color="${down}" stop-opacity="0"/><stop offset="100%" stop-color="${down}" stop-opacity=".3"/></linearGradient></defs>`;
  const step = niceStep(hi - lo || 1);
  for (let k = Math.ceil((lo - pad) / step); k * step <= hi + pad; k++) {
    const v = k * step;
    if (k === 0) continue;
    svg += `<line x1="${left}" x2="${width - right}" y1="${f(y(v))}" y2="${f(y(v))}" stroke="${grid}"/><text x="${left - 8}" y="${f(y(v) + 4)}" text-anchor="end">${wan(v)}</text>`;
  }
  for (let year = new Date(t0).getUTCFullYear() + 1; Date.UTC(year, 0, 1) < t1; year++) {
    const xx = f(x(Date.UTC(year, 0, 1)));
    svg += `<line x1="${xx}" x2="${xx}" y1="${top}" y2="${height - bottom}" stroke="${grid}"/><text x="${+xx + 4}" y="${height - 8}">${year}</text>`;
  }
  svg += `<line x1="${left}" x2="${width - right}" y1="${f(zero)}" y2="${f(zero)}" stroke="var(--muted)" stroke-dasharray="2 4"/>
    <text x="${left - 8}" y="${f(zero + 4)}" text-anchor="end">0</text>
    <path d="${area}" fill="url(#pnl-fill)"/><path d="${line}" fill="none" stroke="url(#pnl-stroke)" stroke-width="2" stroke-linejoin="round"/>`;

  const extremes = [[snap.history_high, "最高", -9], [snap.history_low, "最低", 17]];
  for (const [record, label, dy] of extremes) {
    const px = x(Date.parse(record.date));
    const py = y(record.pnl_twd);
    const anchor = px < left + 120 ? "start" : px > width - right - 120 ? "end" : "middle";
    svg += `<circle cx="${f(px)}" cy="${f(py)}" r="3" class="mark"/>
      <text x="${f(px)}" y="${f(py + dy)}" text-anchor="${anchor}" class="mark">${label} ${signed(record.pnl_twd)} · ${record.date}</text>`;
  }
  if (now) {
    const color = now.v >= 0 ? up : down;
    svg += `<line x1="${f(x(last.t))}" y1="${f(y(last.v))}" x2="${f(x(now.t))}" y2="${f(y(now.v))}" stroke="${color}" stroke-width="2" stroke-dasharray="3 3"/>
      <circle cx="${f(x(now.t))}" cy="${f(y(now.v))}" r="4" fill="${color}"/>
      <text x="${f(x(now.t) + 8)}" y="${f(y(now.v) + 4)}" class="mark">現在 ${wan(now.v)}</text>`;
  }
  return svg + "</svg>";
}

let lastSnap = null;

function renderChart(snap) {
  const box = $("chart");
  if (!snap.history.length) {
    $("chart-note").textContent = "";
    box.innerHTML = `<div class="empty muted">沒有損益紀錄</div>`;
    return;
  }
  $("chart-note").textContent = `${snap.history.length} 筆紀錄 · 最後 ${monthDay(snap.last_record.date)}`;
  box.innerHTML = chartSvg(snap, box.clientWidth, box.clientHeight);
}

const RENDERERS = [renderTape, renderHeroes, renderAccounts, renderTodo, renderPositions, renderDeviation, renderMap, renderChart];

function render(snap) {
  lastSnap = snap;
  renderAlerts(snap.errors);
  for (const renderer of RENDERERS) renderer(snap);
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
window.addEventListener("resize", () => lastSnap && renderChart(lastSnap));

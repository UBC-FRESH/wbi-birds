/* WBI Birds portal — static data contract + ECharts + MapLibre. */
const DATA = "data/";
const state = { manifest: null, landbase: null, fits: null, frontiers: null, sweep: null, map: null, mapTsa: null, layer: "managed" };
const $ = (sel) => document.querySelector(sel);
const fmt = (x, d = 0) => (x === null || x === undefined || Number.isNaN(x)) ? "—" : Number(x).toLocaleString(undefined, { maximumFractionDigits: d, minimumFractionDigits: d });
const pct = (x, d = 1) => `${Number(x).toFixed(d)}%`;
const Mha = (x) => `${(x / 1e6).toFixed(2)} Mha`;

async function getJSON(name) {
  // a timestamp query defeats browser and edge caches, so a reload always shows current data
  const res = await fetch(`${DATA}${name}?t=${Date.now()}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`${name}: ${res.status}`);
  return res.json();
}

const charts = {};
function chart(id) {
  const el = document.getElementById(id);
  if (!el) return null;
  if (charts[id]) charts[id].dispose();
  charts[id] = echarts.init(el, null, { renderer: "canvas" });
  return charts[id];
}
const PALETTE = { aspatial: "#b5651d", spatial: "#1f6f8b", forest: "#1f5c46", moss: "#8fb3a0", sand: "#e7e0cf", clay: "#b5651d" };
const baseText = { fontFamily: "IBM Plex Sans, system-ui, sans-serif", color: "#3d4d45" };

function renderOverview() {
  const lb = state.landbase.tsas;
  const sp = state.fits.species;
  const pts = state.frontiers.points;
  metrics("overview-metrics", [
    { k: "Timber supply areas", v: lb.length, s: lb.map(t => t.name).join(" · ") },
    { k: "Bird species", v: sp.length, s: "nine-species ensemble" },
    { k: "Converged curve points", v: (state.frontiers.curves || []).reduce((n, c) => n + Object.values(c.modes || {}).reduce((m, a) => m + a.length, 0), 0), s: state.frontiers.status },
    { k: "Anticipation models", v: 2, s: "aspatial vs spatial-local" },
  ]);
  $("#overview-caveats").innerHTML = state.manifest.caveats.map(c => `<p class="note" style="margin:8px 0">${c}</p>`).join("");

  const ratio = chart("chart-thlb-ratio");
  ratio.setOption({
    grid: { left: 92, right: 28, top: 16, bottom: 28 },
    tooltip: { trigger: "axis", valueFormatter: v => `${Number(v).toFixed(3)}×` },
    xAxis: { type: "value", max: 2.0, min: 0, axisLabel: { ...baseText }, splitLine: { lineStyle: { color: "#eee9dd" } } },
    yAxis: { type: "category", data: lb.map(t => t.name), axisLabel: { ...baseText } },
    series: [{
      type: "bar", data: lb.map(t => t.ratio_weighted_tsr), barWidth: 16,
      itemStyle: { color: p => lb[p.dataIndex].ratio_weighted_tsr > 1.1 ? PALETTE.clay : PALETTE.forest, borderRadius: [0, 6, 6, 0] },
      label: { show: true, position: "right", formatter: p => `${Number(p.value).toFixed(2)}×`, color: "#3d4d45", fontSize: 11 },
      markLine: { silent: true, symbol: "none", lineStyle: { color: "#999", type: "dashed" }, data: [{ xAxis: 1.0 }] },
    }],
  });

  const impact = state.frontiers.impact;
  const mini = chart("chart-impact-mini");
  mini.setOption({
    grid: { left: 74, right: 28, top: 16, bottom: 30 },
    tooltip: { trigger: "axis", valueFormatter: v => `${Number(v).toFixed(1)}%` },
    legend: { data: ["aspatial", "spatial"], top: 0, textStyle: { ...baseText } },
    xAxis: { type: "value", axisLabel: { ...baseText, formatter: "{value}%" }, splitLine: { lineStyle: { color: "#eee9dd" } } },
    yAxis: { type: "category", data: impact.map(r => r.species.toUpperCase()), axisLabel: { ...baseText, fontSize: 10 } },
    series: [
      { name: "aspatial", type: "bar", data: impact.map(r => r.aspatial_pct), itemStyle: { color: PALETTE.aspatial }, barWidth: 7 },
      { name: "spatial", type: "bar", data: impact.map(r => r.spatial_pct), itemStyle: { color: PALETTE.spatial }, barWidth: 7 },
    ],
  });
}

function metrics(id, items) {
  document.getElementById(id).innerHTML = items.map(m => `
    <div class="metric"><div class="k">${m.k}</div><div class="v">${m.v}</div><div class="s">${m.s || ""}</div></div>`).join("");
}

function renderLandbase() {
  const lb = state.landbase.tsas;
  $("#landbase-table").innerHTML = `<table><thead><tr>
      <th>TSA</th><th class="num">Total (ha)</th><th class="num">Managed, full (ha)</th><th class="num">Managed, weighted (ha)</th>
      <th class="num">TSR THLB (ha)</th><th class="num">Ratio</th><th class="num">Threshold</th><th class="num">AAC (m³/yr)</th></tr></thead><tbody>
      ${lb.map(t => `<tr>
        <td><b>${t.name}</b> <span class="pill">${t.tsa}</span><div style="color:var(--muted);font-size:.74rem">${t.tsr_source}</div></td>
        <td class="num">${fmt(t.total_ha)}</td><td class="num">${fmt(t.managed_full_ha)}</td>
        <td class="num">${fmt(t.managed_weighted_ha)}</td><td class="num">${fmt(t.tsr_thlb_ha)}</td>
        <td class="num"><span class="pill ${t.ratio_weighted_tsr > 1.1 ? "warn" : ""}">${t.ratio_weighted_tsr.toFixed(3)}×</span></td>
        <td class="num">${t.threshold}</td><td class="num">${fmt(t.aac_m3_yr)}</td></tr>`).join("")}
      </tbody></table>`;

  const area = chart("chart-area");
  area.setOption({
    grid: { left: 70, right: 24, top: 30, bottom: 34 },
    tooltip: { trigger: "axis", valueFormatter: v => `${Number(v).toFixed(2)} Mha` },
    legend: { data: ["managed (weighted)", "unmanaged matrix"], top: 0, textStyle: baseText },
    xAxis: { type: "category", data: lb.map(t => t.name), axisLabel: { ...baseText, interval: 0, rotate: 20 } },
    yAxis: { type: "value", axisLabel: { ...baseText, formatter: v => `${v} Mha` }, splitLine: { lineStyle: { color: "#eee9dd" } } },
    series: [
      { name: "managed (weighted)", type: "bar", stack: "a", data: lb.map(t => +(t.managed_weighted_ha / 1e6).toFixed(2)), itemStyle: { color: PALETTE.forest } },
      { name: "unmanaged matrix", type: "bar", stack: "a", data: lb.map(t => +((t.total_ha - t.managed_weighted_ha) / 1e6).toFixed(2)), itemStyle: { color: "#cfd8cf" } },
    ],
  });

  const ratio = chart("chart-ratio");
  ratio.setOption({
    grid: { left: 60, right: 24, top: 30, bottom: 34 },
    tooltip: { trigger: "axis", valueFormatter: v => `${Number(v).toFixed(3)}×` },
    xAxis: { type: "category", data: lb.map(t => t.name), axisLabel: { ...baseText, interval: 0, rotate: 20 } },
    yAxis: { type: "value", min: 0, max: 2, axisLabel: baseText, splitLine: { lineStyle: { color: "#eee9dd" } } },
    series: [{
      type: "bar", barWidth: 34, data: lb.map(t => ({ value: t.ratio_weighted_tsr, itemStyle: { color: t.ratio_weighted_tsr > 1.1 ? PALETTE.clay : PALETTE.forest } })),
      label: { show: true, position: "top", formatter: p => `${p.value.toFixed(2)}×`, color: "#3d4d45", fontSize: 11 },
      markLine: { silent: true, symbol: "none", lineStyle: { color: "#999", type: "dashed" }, data: [{ yAxis: 1 }, { yAxis: 0.95 }] },
    }],
  });

  const sel = $("#age-tsa");
  sel.innerHTML = lb.map(t => `<option value="${t.tsa}">${t.name}</option>`).join("");
  sel.onchange = () => renderAge(sel.value);
  renderAge(lb[0].tsa);
}

function renderAge(tsa) {
  const t = state.landbase.tsas.find(x => x.tsa === tsa);
  const c = chart("chart-age");
  c.setOption({
    grid: { left: 60, right: 24, top: 34, bottom: 40 },
    tooltip: { trigger: "axis" },
    legend: { data: ["managed", "unmanaged"], top: 0, textStyle: baseText },
    xAxis: { type: "category", data: t.age_bins.map(b => `${b}`), name: "stand age (years)", nameLocation: "middle", nameGap: 26, axisLabel: baseText },
    yAxis: { type: "value", name: "polygons", axisLabel: baseText, splitLine: { lineStyle: { color: "#eee9dd" } } },
    series: [
      { name: "managed", type: "bar", data: t.age_managed, itemStyle: { color: PALETTE.forest } },
      { name: "unmanaged", type: "bar", data: t.age_unmanaged, itemStyle: { color: "#c9d3c9" } },
    ],
  });
}

function coefTable(block, title) {
  const rows = Object.entries(block).map(([k, v]) => `<tr><td class="mono">${k}</td><td class="num">${Number(v).toFixed(4)}</td></tr>`).join("");
  return `<table><thead><tr><th>Coefficient</th><th class="num">estimate</th></tr></thead><tbody>${rows}</tbody></table>`;
}

function etaAspatial(c, age, soft, hard) {
  return c.intercept + c.softwood * Math.log1p(soft) + c.hardwood * Math.log1p(hard) + c.age * age;
}
function etaSpatial(c, age, soft, hard, edge, early, forest = 1.0) {
  return c.intercept + c.log1p_softwood * Math.log1p(soft) + c.log1p_hardwood * Math.log1p(hard)
    + c.age * age + c.pct_forest_1km * forest + c.edge_1km * edge + c.pct_early_500m * early;
}

function renderModels() {
  const fits = state.fits;
  const cov = fits.covariates || {};
  $("#cov-table").innerHTML = `<table><thead><tr><th>covariate</th><th class="num">mean</th><th class="num">p05</th><th class="num">p50</th><th class="num">p95</th></tr></thead><tbody>
    ${Object.entries(cov).map(([k, v]) => `<tr><td class="mono">${k}</td><td class="num">${v.mean}</td><td class="num">${v.p05}</td><td class="num">${v.p50}</td><td class="num">${v.p95}</td></tr>`).join("")}
  </tbody></table>`;

  const sel = $("#model-species");
  sel.innerHTML = fits.species.map(s => `<option value="${s.code}">${s.label} (${s.code})</option>`).join("");
  sel.onchange = () => renderSpecies(sel.value);
  renderSpecies(fits.species[0].code);

  $("#diag-table").innerHTML = `<table><thead><tr><th>species</th><th class="num">AIC aspatial</th><th class="num">AIC spatial</th><th class="num">ΔAIC</th><th class="num">dispersion a</th><th class="num">dispersion s</th></tr></thead><tbody>
    ${fits.species.map(s => {
      const da = s.aspatial.aic, ds = s.spatial.aic;
      return `<tr><td>${s.label} <span class="pill">${s.code}</span></td><td class="num">${fmt(da)}</td><td class="num">${fmt(ds)}</td>
        <td class="num">${da && ds ? fmt(ds - da) : "—"}</td><td class="num">${s.aspatial.dispersion?.toFixed(3) ?? "—"}</td><td class="num">${s.spatial.dispersion?.toFixed(3) ?? "—"}</td></tr>`;
    }).join("")}</tbody></table>`;
}

function renderSpecies(code) {
  const s = state.fits.species.find(x => x.code === code);
  const a = s.aspatial.coefficients, p = s.spatial.coefficients;
  $("#coef-aspatial").innerHTML = coefTable(a);
  $("#coef-spatial").innerHTML = coefTable(p);

  const ages = Array.from({ length: 301 }, (_, i) => i);
  const soft = 140, hard = 60;
  const capA = s.aspatial.eta_cap ?? 30, capS = s.spatial.eta_cap ?? 30;
  const curve = (eta, cap) => ages.map(x => Math.exp(Math.min(eta(x), cap)));

  const ca = chart("chart-age-response");
  ca.setOption({
    grid: { left: 58, right: 20, top: 30, bottom: 38 },
    tooltip: { trigger: "axis", valueFormatter: v => Number(v).toFixed(3) },
    legend: { data: ["aspatial", "spatial"], top: 0, textStyle: baseText },
    xAxis: { type: "category", data: ages, name: "stand age", nameLocation: "middle", nameGap: 26, axisLabel: { ...baseText, interval: 49 } },
    yAxis: { type: "value", name: "birds / unit", axisLabel: baseText, splitLine: { lineStyle: { color: "#eee9dd" } } },
    series: [
      { name: "aspatial", type: "line", showSymbol: false, data: curve(x => etaAspatial(a, x, soft, hard), capA), lineStyle: { color: PALETTE.aspatial, width: 2.5 } },
      { name: "spatial", type: "line", showSymbol: false, data: curve(x => etaSpatial(p, x, soft, hard, 0, 0), capS), lineStyle: { color: PALETTE.spatial, width: 2.5 } },
    ],
  });

  const ce = chart("chart-edge-response");
  ce.setOption({
    grid: { left: 58, right: 20, top: 30, bottom: 38 },
    tooltip: { trigger: "axis", valueFormatter: v => Number(v).toFixed(3) },
    legend: { data: ["spatial, no harvest nearby", "spatial, edge 0.35 / early 0.25"], top: 0, textStyle: { ...baseText, fontSize: 10 } },
    xAxis: { type: "category", data: ages, name: "stand age", nameLocation: "middle", nameGap: 26, axisLabel: { ...baseText, interval: 49 } },
    yAxis: { type: "value", axisLabel: baseText, splitLine: { lineStyle: { color: "#eee9dd" } } },
    series: [
      { name: "spatial, no harvest nearby", type: "line", showSymbol: false, data: curve(x => etaSpatial(p, x, soft, hard, 0, 0), capS), lineStyle: { color: PALETTE.spatial, width: 2.5 } },
      { name: "spatial, edge 0.35 / early 0.25", type: "line", showSymbol: false, data: curve(x => etaSpatial(p, x, soft, hard, 0.35, 0.25), capS), lineStyle: { color: PALETTE.clay, width: 2.5, type: "dashed" } },
    ],
  });
}


// The app must not depend on the HTML version: a cached older index.html will lack these
// containers, which previously left the page blank. Build them at runtime if absent.
function ensureTradeoffDom() {
  const page = document.getElementById("page-tradeoffs");
  if (!page) return;
  if (document.getElementById("frontier-grid") && document.getElementById("frontier-legend")) return;
  if (document.getElementById("frontier-grid")) {
    const grid = document.getElementById("frontier-grid");
    const legend = document.createElement("div");
    legend.id = "frontier-legend";
    legend.style.margin = "6px 0 10px";
    grid.parentNode.insertBefore(legend, grid);
    return;
  }
  const card = document.createElement("div");
  card.className = "card";
  card.style.marginTop = "16px";
  card.innerHTML = '<h3>Tradeoff curves: every indicator, every TSA</h3>' +
    '<p class="hint">Harvest (horizontal, M m³/yr) against period-20 abundance as a share of ' +
    "each model's own attainable maximum (vertical). Rows are indicators, columns are TSAs. " +
    'Three series per panel: deposited aspatial, deposited spatial-local, and the native-AF sweep.</p>' +
    '<div id="frontier-legend" style="margin:6px 0 10px"></div>' +
    '<div id="frontier-grid" style="overflow:auto"></div>';
  page.appendChild(card);
}

function ensureSweepDom() {
  if (document.getElementById("sweep-metrics")) return;
  const main = document.querySelector("main");
  if (!main) return;
  const sec = document.createElement("section");
  sec.id = "page-sweep";
  sec.innerHTML = '<div class="page-head"><div><h2>Native-AF sweep check</h2>' +
    '<p>Every rung of the 1,536-scenario ladder, the deposit against the native-anticipation sweep.</p></div></div>' +
    '<div class="grid grid-4" id="sweep-metrics"></div>' +
    '<div class="card" style="margin-top:16px"><div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin-bottom:10px">' +
    '<label class="hint">TSA <select id="sweep-tsa"><option value="">all</option></select></label>' +
    '<label class="hint">Mode <select id="sweep-mode"><option value="">all</option><option value="aspatial">aspatial</option><option value="spatial">spatial</option></select></label>' +
    '<label class="hint">Status <select id="sweep-status"><option value="problems">problems only</option><option value="">all</option>' +
    '<option value="ok">ok</option><option value="short">short</option><option value="shortfall">shortfall</option><option value="missing">missing</option></select></label>' +
    '<span class="hint" id="sweep-count"></span></div>' +
    '<div style="max-height:70vh;overflow:auto"><table id="sweep-table" style="width:100%;border-collapse:collapse;font-size:12px"><thead></thead><tbody></tbody></table></div>' +
    '<p class="note" id="sweep-caveat" style="margin-top:10px"></p></div>';
  main.appendChild(sec);
  const nav = document.getElementById("nav");
  if (nav && !nav.querySelector('[data-page="sweep"]')) {
    const b = document.createElement("button");
    b.dataset.page = "sweep";
    b.textContent = "Sweep check";
    nav.appendChild(b);
    wireNav();
  }
}

function renderTradeoffs() {
  ensureTradeoffDom();
  const fr = state.frontiers || {};
  const curves = fr.curves || [];
  const statusEl = $("#tradeoff-status");
  if (!curves.length) {
    if (statusEl) statusEl.innerHTML = "<b>No curve data.</b> frontiers.json is missing.";
    return;
  }
  if (statusEl) statusEl.innerHTML =
    `<b>${curves.length} curves.</b> ${[...new Set(curves.map(c => c.tsa))].length} TSAs × ` +
    `${[...new Set(curves.map(c => c.indicator))].length} indicators. ` +
    `Deposit: aspatial and spatial-local. Third series: native-AF sweep.`;

  const SERIES = [
    ["aspatial", "#b5651d", "aspatial"],
    ["spatial", "#1f6f8b", "spatial (raster)"],
    ["spatial_native", "#2e7d32", "spatial (native AF)"],
  ];
  const legendEl = $("#frontier-legend");
  if (legendEl) legendEl.innerHTML = SERIES.map(([, c, label]) =>
    `<span style="display:inline-flex;align-items:center;margin-right:16px;font-size:12px">` +
    `<span style="width:14px;height:3px;background:${c};display:inline-block;margin-right:6px"></span>${label}</span>`).join("");

  const tsas = [...new Set(curves.map(c => c.tsa))].sort();
  const byTsaInd = new Map(curves.map(c => [c.tsa + "|" + c.indicator, c]));
  const inds = [...new Set(curves.map(c => c.indicator))].sort((a, b) => {
    const ka = (curves.find(c => c.indicator === a) || {}).kind;
    const kb = (curves.find(c => c.indicator === b) || {}).kind;
    return ka === kb ? a.localeCompare(b) : (ka === "species" ? -1 : 1);
  });

  const W = 190, H = 96, PAD = 6;
  function panel(curve) {
    if (!curve) return `<div style="width:${W}px;height:${H}px;background:#faf8f3;border:1px solid #eee9dd"></div>`;
    const pts = SERIES.flatMap(([m]) => curve.modes[m] || []);
    if (!pts.length) return `<div style="width:${W}px;height:${H}px;background:#faf8f3;border:1px solid #eee9dd"></div>`;
    const xs = pts.map(p => p.harvest), ys = pts.map(p => p.relative);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    const sx = v => PAD + (W - 2 * PAD) * (x1 === x0 ? 0.5 : (v - x0) / (x1 - x0));
    const sy = v => H - PAD - (H - 2 * PAD) * (y1 === y0 ? 0.5 : (v - y0) / (y1 - y0));
    const lines = SERIES.map(([m, colour]) => {
      const rows = (curve.modes[m] || []).slice().sort((a, b) => a.harvest - b.harvest);
      if (!rows.length) return "";
      return `<polyline fill="none" stroke="${colour}" stroke-width="1.6" points="` +
        rows.map(p => `${sx(p.harvest).toFixed(1)},${sy(p.relative).toFixed(1)}`).join(" ") + `"/>`;
    }).join("");
    return `<svg width="${W}" height="${H}" style="background:#fff;border:1px solid #eee9dd">` +
      `<text x="${PAD}" y="11" font-size="8" fill="#8a8a8a">${x0.toFixed(2)}–${x1.toFixed(2)} M m³/yr</text>` +
      lines + `</svg>`;
  }

  const head = `<div style="display:grid;grid-template-columns:120px repeat(${tsas.length}, ${W}px);gap:4px;align-items:end">` +
    `<div></div>` + tsas.map(t => `<div style="font-size:11px;font-weight:600;text-align:center">${t.replace("tsa", "TSA ")}</div>`).join("") + `</div>`;
  const rows = inds.map(ind => {
    const label = (curves.find(c => c.indicator === ind) || {}).label || ind.toUpperCase();
    const cells = tsas.map(t => panel(byTsaInd.get(t + "|" + ind))).join("");
    return `<div style="display:grid;grid-template-columns:120px repeat(${tsas.length}, ${W}px);gap:4px;align-items:center;margin-top:4px">` +
      `<div style="font-size:11px;text-align:right;padding-right:6px">${label}</div>${cells}</div>`;
  }).join("");
  const gridEl = $("#frontier-grid");
  if (gridEl) gridEl.innerHTML = head + rows;

  const v = fr.verdict || {};
  const verdictEl = $("#verdict");
  if (verdictEl) verdictEl.innerHTML = `<p><b>${v.result || ""}</b></p><p class="hint">${v.rule || ""}</p>`;
}

const SWEEP_COLOUR = { ok: "#1f5c46", short: "#b5651d", shortfall: "#8b1e1e", missing: "#777" };

function sweepStatus(row) {
  const st = row.status || "";
  if (st.startsWith("shortfall")) return "shortfall";
  return st;
}

function renderSweep() {
  ensureSweepDom();
  const s = state.sweep;
  if (!s) return;
  const counts = s.status_counts || {};
  metrics("sweep-metrics", [
    { k: "Rungs", v: s.rungs, s: "deposited campaign × native AF" },
    { k: "At or above floor", v: counts.ok || 0, s: "within −0.1 %" },
    { k: "Short", v: counts.short || 0, s: "within the 5 % ceiling tolerance" },
    { k: "Shortfall", v: (counts.shortfall || 0) + (counts["shortfall (preserved, re-running)"] || 0), s: "more than 5 % below, re-running" },
  ]);
  $("#sweep-caveat").textContent = s.caveat || "";

  const tsaSel = $("#sweep-tsa");
  if (tsaSel && !tsaSel.dataset.wired) {
    [...new Set(s.rows.map(r => r.tsa))].sort().forEach(t => {
      const o = document.createElement("option"); o.value = t; o.textContent = t; tsaSel.appendChild(o);
    });
    tsaSel.dataset.wired = "1";
  }

  const cols = [
    ["TSA", r => r.tsa], ["Mode", r => r.mode], ["Bird", r => r.bird],
    ["f", r => Number(r.fraction).toFixed(2)], ["ε", r => fmt(r.epsilon, 0)],
    ["Dep bird", r => fmt(r.deposit_bird, 0)], ["Ours bird", r => fmt(r.our_bird, 0)],
    ["floor %", r => r.floor_pct === undefined || r.floor_pct === null ? "—" : r.floor_pct.toFixed(2)],
    ["Dep harvest", r => fmt(r.deposit_harvest, 3)], ["Ours harvest", r => fmt(r.our_harvest, 3)],
    ["harv %", r => r.harvest_pct === undefined || r.harvest_pct === null ? "—" : r.harvest_pct.toFixed(2)],
    ["AF", r => r.spatial_af || "—"],
    ["band", r => r.band_relative_range === undefined || r.band_relative_range === null ? "—" : r.band_relative_range.toFixed(3)],
    ["status", r => sweepStatus(r)],
  ];
  const draw = () => {
    const tsa = $("#sweep-tsa").value, mode = $("#sweep-mode").value, status = $("#sweep-status").value;
    const rows = s.rows.filter(r => (!tsa || r.tsa === tsa) && (!mode || r.mode === mode) &&
      (!status || (status === "problems" ? ["short", "shortfall", "missing"].includes(sweepStatus(r)) : sweepStatus(r) === status)));
    const head = "<tr>" + cols.map(([h]) => `<th style="text-align:left;padding:3px 6px;border-bottom:1px solid #ccc;position:sticky;top:0;background:#fff">${h}</th>`).join("") + "</tr>";
    const body = rows.map(r => {
      const c = SWEEP_COLOUR[sweepStatus(r)] || "#333";
      return "<tr>" + cols.map(([, f]) => `<td style="padding:3px 6px;border-bottom:1px solid #eee;color:${c}">${f(r)}</td>`).join("") + "</tr>";
    }).join("");
    $("#sweep-table thead").innerHTML = head;
    $("#sweep-table tbody").innerHTML = body;
    $("#sweep-count").textContent = `${rows.length} of ${s.rows.length} rungs shown`;
  };
  ["#sweep-tsa", "#sweep-mode", "#sweep-status"].forEach(id => { const el = $(id); if (el) el.onchange = draw; });
  draw();
}

function renderMaps() {
  const lb = state.landbase.tsas;
  const sel = $("#map-tsa");
  sel.innerHTML = lb.map(t => `<option value="${t.tsa}">${t.name}</option>`).join("");
  sel.onchange = () => loadMap(sel.value);
  document.querySelectorAll("#map-layer button").forEach(b => b.onclick = () => {
    document.querySelectorAll("#map-layer button").forEach(x => x.classList.remove("active"));
    b.classList.add("active");
    state.layer = b.dataset.layer;
    paintLayer();
  });
  state.map = new maplibregl.Map({
    container: "map",
    style: {
      version: 8,
      sources: { osm: { type: "raster", tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"], tileSize: 256, attribution: "© OpenStreetMap contributors" } },
      layers: [{ id: "bg", type: "background", paint: { "background-color": "#eef1ea" } }, { id: "osm", type: "raster", source: "osm", paint: { "raster-opacity": 0.35 } }],
    },
    center: [-122.5, 55.5], zoom: 5,
  });
  state.map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
  state.map.on("load", () => loadMap(lb[0].tsa));
  state.map.on("zoomend", () => { $("#map-count").textContent = `vector tiles · z${state.map.getZoom().toFixed(1)}`; });
}

async function loadMap(tsa) {
  const map = state.map;
  state.mapTsa = tsa;
  if (map.getLayer("blocks-fill")) map.removeLayer("blocks-fill");
  if (map.getSource("blocks")) map.removeSource("blocks");
  map.addSource("blocks", {
    type: "vector",
    tiles: [`${location.origin}/tiles/${tsa}/{z}/{x}/{y}.pbf`],
    minzoom: 5,
    maxzoom: 14,
  });
  map.addLayer({
    id: "blocks-fill", type: "fill", source: "blocks", "source-layer": "blocks",
    paint: { "fill-color": "#8fb3a0", "fill-opacity": 0.85, "fill-outline-color": "rgba(255,255,255,0.35)" },
  });
  if (!state.mapClickBound) {
    state.mapClickBound = true;
    map.on("click", "blocks-fill", (e) => {
      const p = e.features[0].properties;
      new maplibregl.Popup({ closeButton: false }).setLngLat(e.lngLat)
        .setHTML(`<b>Block ${p.b}</b><br>${Number(p.m) ? "managed" : "unmanaged"}<br>age ${p.a}<br>${Number(p.y) >= 0 ? `harvest ${p.y}` : "not scheduled"}`).addTo(map);
    });
    map.on("mouseenter", "blocks-fill", () => map.getCanvas().style.cursor = "pointer");
    map.on("mouseleave", "blocks-fill", () => map.getCanvas().style.cursor = "");
  }
  const bounds = (state.bounds && state.bounds[tsa]) ? state.bounds[tsa].bbox : null;
  state.lastBounds = bounds ? [[bounds[0], bounds[1]], [bounds[2], bounds[3]]] : null;
  if (state.lastBounds) map.fitBounds(state.lastBounds, { padding: 24, duration: 400 });
  paintLayer();
  $("#map-count").textContent = `vector tiles · z${map.getZoom().toFixed(1)}`;
}

function paintLayer() {
  const map = state.map;
  if (!map || !map.getLayer("blocks-fill")) return;
  if (state.layer === "managed") {
    map.setPaintProperty("blocks-fill", "fill-color", ["match", ["get", "m"], 1, "#14532d", "#dce5da"]);
    map.setPaintProperty("blocks-fill", "fill-opacity", 0.85);
    $("#map-legend").innerHTML = `<span><i style="background:${PALETTE.forest}"></i>managed (harvestable)</span><span><i style="background:#c7d2c6"></i>unmanaged matrix</span>`;
  } else {
    map.setPaintProperty("blocks-fill", "fill-color", [
      "case", ["<", ["get", "y"], 0], "#e3e6dd",
      ["interpolate", ["linear"], ["get", "y"], 0, "#e8d9b5", 40, "#d9a441", 80, "#c06a2a", 120, "#8f3d2a", 160, "#5c2432", 199, "#2d1b33"],
    ]);
    map.setPaintProperty("blocks-fill", "fill-opacity", 0.92);
    $("#map-legend").innerHTML = `<span><i style="background:#e3e6dd"></i>not scheduled</span><span><i style="background:#e8d9b5"></i>0–40</span><span><i style="background:#d9a441"></i>40–80</span><span><i style="background:#c06a2a"></i>80–120</span><span><i style="background:#8f3d2a"></i>120–160</span><span><i style="background:#2d1b33"></i>160–199</span>`;
  }
}

function wireNav() {
  document.querySelectorAll("#nav button").forEach(b => b.onclick = () => {
    document.querySelectorAll("#nav button").forEach(x => x.classList.remove("active"));
    b.classList.add("active");
    document.querySelectorAll("main section").forEach(s => s.classList.remove("active"));
    document.getElementById(`page-${b.dataset.page}`).classList.add("active");
    setTimeout(() => {
      Object.values(charts).forEach(c => c.resize());
      if (b.dataset.page === "maps" && state.map) {
        state.map.resize();
        if (state.lastBounds) state.map.fitBounds(state.lastBounds, { padding: 24, duration: 0 });
      }
    }, 80);
  });
  window.addEventListener("resize", () => Object.values(charts).forEach(c => c.resize()));
}

(async function boot() {
  try {
    const [manifest, landbase, fits, frontiers, bounds] = await Promise.all([
      getJSON("manifest.json"), getJSON("landbase.json"), getJSON("fits.json"), getJSON("frontiers.json"),
      getJSON("tsa_bounds.json").catch(() => ({})),
    ]);
    state.sweep = await getJSON("sweep.json").catch(() => null);
    state.bounds = bounds;
    Object.assign(state, { manifest, landbase, fits, frontiers });
    $("#stat-tsas").textContent = manifest.tsas.length;
    $("#stat-species").textContent = manifest.species.length;
    $("#stat-generated").textContent = manifest.generated_at.slice(0, 10);
    $("#footer-generated").textContent = manifest.generated_at;
    $("#status-text").textContent = manifest.campaign_status;
    $("#status-badge").classList.toggle("is-warn", manifest.campaign_status.includes("in progress") || manifest.campaign_status.includes("pilot"));
    wireNav();
    const pages = [["overview", renderOverview], ["landbase", renderLandbase],
                   ["models", renderModels], ["tradeoffs", renderTradeoffs],
                   ["maps", renderMaps], ["sweep", renderSweep]];
    const failed = [];
    for (const [name, fn] of pages) {
      try { fn(); } catch (e) { failed.push(`${name}: ${e.message}`); console.error(name, e); }
    }
    if (failed.length) {
      $("#status-text").textContent = "partial load — " + failed.join("; ");
      $("#status-badge").classList.add("is-warn");
    }
  } catch (err) {
    console.error(err);
    $("#status-text").textContent = "data contract failed to load";
    $("#status-badge").classList.add("is-warn");
  }
})();

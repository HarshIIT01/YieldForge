import { YieldForgeApiClient } from "./apiClient.js";
import {
  BOND_PRESETS,
  MARKET_CURVES,
  addDaysIso,
  priceBondClient,
} from "./engine.js";

const $ = (id) => document.getElementById(id);
const api = new YieldForgeApiClient();

let lastBatchRows = [];
let baseResultCache = null;

function showError(msg) {
  const el = $("error-banner");
  el.textContent = msg;
  el.classList.remove("hidden");
}

function clearError() {
  const el = $("error-banner");
  el.textContent = "";
  el.classList.add("hidden");
}

function readBids() {
  return $("demand-bids-input").value
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter((l) => l && !l.startsWith("#"))
    .map((l) => {
      const [y, q] = l.split(",").map((v) => Number(v.trim()));
      return { bidYield: y, quantity: q };
    })
    .filter((b) => Number.isFinite(b.bidYield) && Number.isFinite(b.quantity));
}

function getTermSheet() {
  const cpnPct = Number($("ts-coupon-pct").value.trim() || "0");
  return {
    isin: $("ts-isin").value.trim(),
    faceValue: $("ts-face").value.trim(),
    couponRate: (cpnPct / 100).toFixed(6),
    structure: $("ts-structure").value,
    frequency: Number($("ts-freq").value),
    dayCount: $("ts-dc").value,
    businessDay: $("ts-bdc").value,
    calendar: $("ts-cal").value,
    endOfMonth: true,
    issueDate: $("ts-issue").value,
    datedDate: $("ts-dated").value,
    maturityDate: $("ts-maturity").value,
    firstStubDate: $("ts-first-stub").value || null,
    lastStubDate: $("ts-last-stub").value || null,
    stubRule: "SHORT_FIRST",
    redemptionPct: "100",
    exDividendDays: Number($("ts-ex-div").value || "0"),
  };
}

function applyTermSheetToForm(ts) {
  $("ts-isin").value = ts.isin || "";
  $("ts-face").value = ts.faceValue;
  $("ts-coupon-pct").value = (Number(ts.couponRate) * 100).toFixed(4);
  $("ts-structure").value = ts.structure;
  $("ts-freq").value = String(ts.frequency);
  $("ts-dc").value = ts.dayCount;
  $("ts-bdc").value = ts.businessDay;
  $("ts-cal").value = ts.calendar;
  $("ts-issue").value = ts.issueDate;
  $("ts-dated").value = ts.datedDate || ts.issueDate;
  $("ts-maturity").value = ts.maturityDate;
  $("ts-first-stub").value = ts.firstStubDate || "";
  $("ts-last-stub").value = ts.lastStubDate || "";
  $("ts-ex-div").value = String(ts.exDividendDays || 0);
}

function getMarketSnapshot() {
  const curveKey = $("mkt-curve-select").value;
  const curve = MARKET_CURVES[curveKey] || MARKET_CURVES.UST_PAR_20251231;
  return {
    snapshotId: $("mkt-snap-id").value.trim(),
    valuationDate: $("mkt-val-date").value,
    settlementDate: $("mkt-settle-date").value,
    curveId: curve.id,
    curvePoints: curve.points,
    parallelShiftBps: Number($("shock-slider").value || "0"),
  };
}

function renderKpis(res, baseRes) {
  const box = $("kpi-matrix");
  box.replaceChildren();
  const deltaStr = (cur, prev, dp = 4, suffix = "") => {
    if (!baseRes || Number($("shock-slider").value) === 0) return { text: "BASE (0 bps)", cls: "delta-flat" };
    const d = cur - prev;
    const sign = d >= 0 ? "+" : "";
    return {
      text: `${sign}${d.toFixed(dp)}${suffix} vs base`,
      cls: d > 1e-9 ? "delta-pos" : d < -1e-9 ? "delta-neg" : "delta-flat",
    };
  };

  const items = [
    ["CLEAN PRICE", res.cleanPrice, deltaStr(Number(res.cleanPrice), Number(baseRes?.cleanPrice ?? res.cleanPrice), 4)],
    ["DIRTY PRICE", res.dirtyPrice, deltaStr(Number(res.dirtyPrice), Number(baseRes?.dirtyPrice ?? res.dirtyPrice), 4)],
    ["ACCRUED INT", res.accruedInterest, { text: `EX-DIV ${$("ts-ex-div").value || 0}d`, cls: Number(res.accruedInterest) < 0 ? "delta-neg" : "delta-flat" }],
    ["YTM (%)", `${(res.ytm * 100).toFixed(4)}%`, deltaStr(res.ytm * 100, (baseRes?.ytm ?? res.ytm) * 100, 3, "%")],
    ["MACAULAY DUR", `${res.macaulayDuration.toFixed(4)} y`, deltaStr(res.macaulayDuration, baseRes?.macaulayDuration ?? res.macaulayDuration, 4)],
    ["MODIFIED DUR", `${res.modifiedDuration.toFixed(4)} y`, deltaStr(res.modifiedDuration, baseRes?.modifiedDuration ?? res.modifiedDuration, 4)],
    ["CONVEXITY", res.convexity.toFixed(2), deltaStr(res.convexity, baseRes?.convexity ?? res.convexity, 2)],
    ["DV01", res.dv01, deltaStr(Number(res.dv01), Number(baseRes?.dv01 ?? res.dv01), 6)],
    ["ELASTICITY (εd)", res.elasticityEpsilon !== null ? res.elasticityEpsilon.toFixed(4) : "—", { text: "LOG-LOG OLS", cls: "delta-flat" }],
  ];

  for (const [label, value, delta] of items) {
    const card = document.createElement("div");
    card.className = "kpi-card";
    const lbl = document.createElement("div");
    lbl.className = "kpi-label";
    lbl.textContent = label;
    const val = document.createElement("div");
    val.className = "kpi-value";
    val.textContent = value;
    const dlt = document.createElement("div");
    dlt.className = `kpi-delta ${delta.cls}`;
    dlt.textContent = delta.text;
    card.append(lbl, val, dlt);
    box.appendChild(card);
  }
}

function renderSchedule(schedule) {
  const tbody = $("schedule-table").querySelector("tbody");
  tbody.replaceChildren();
  $("sched-summary").textContent = `${schedule.length} periods`;
  for (const row of schedule) {
    const tr = document.createElement("tr");
    const cells = [
      row.periodIndex,
      row.accrualStart,
      row.accrualEnd,
      row.paymentDate,
      row.yearFraction.toFixed(6),
      row.couponAmount,
      row.principalAmount,
      row.discountFactor.toFixed(6),
      row.presentValue,
    ];
    for (const c of cells) {
      const td = document.createElement("td");
      td.textContent = String(c);
      tr.appendChild(td);
    }
    const statusTd = document.createElement("td");
    const badge = document.createElement("span");
    badge.className = `status-badge status-${row.status}`;
    badge.textContent = row.status;
    statusTd.appendChild(badge);
    tr.appendChild(statusTd);
    tbody.appendChild(tr);
  }
}

function renderCurveSvg(mkt) {
  const box = $("curve-svg-box");
  box.replaceChildren();
  const pts = mkt.curvePoints;
  const shift = mkt.parallelShiftBps / 10_000;
  const w = 380, h = 215, padL = 38, padR = 14, padT = 14, padB = 26;
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 ${w} ${h}`);

  const maxT = Math.max(...pts.map((p) => p.tenorYears));
  const rates = pts.flatMap((p) => [p.zeroRate, p.zeroRate + shift]);
  const minR = Math.min(...rates) - 0.002;
  const maxR = Math.max(...rates) + 0.002;
  const xMap = (t) => padL + (t / maxT) * (w - padL - padR);
  const yMap = (r) => h - padB - ((r - minR) / Math.max(1e-6, maxR - minR)) * (h - padT - padB);

  for (let g = 0; g <= 4; g += 1) {
    const y = padT + (g / 4) * (h - padT - padB);
    const grid = document.createElementNS(ns, "line");
    grid.setAttribute("x1", String(padL));
    grid.setAttribute("x2", String(w - padR));
    grid.setAttribute("y1", String(y));
    grid.setAttribute("y2", String(y));
    grid.setAttribute("stroke", "#1F2937");
    svg.appendChild(grid);
    const lbl = document.createElementNS(ns, "text");
    lbl.setAttribute("x", "4");
    lbl.setAttribute("y", String(y + 3));
    lbl.setAttribute("fill", "#9CA3AF");
    lbl.setAttribute("font-size", "9");
    const rVal = maxR - (g / 4) * (maxR - minR);
    lbl.textContent = `${(rVal * 100).toFixed(2)}%`;
    svg.appendChild(lbl);
  }

  const makePath = (arr, color, dashed) => {
    const path = document.createElementNS(ns, "path");
    const d = arr.map((p, i) => `${i === 0 ? "M" : "L"}${xMap(p.tenorYears).toFixed(1)},${yMap(p.r).toFixed(1)}`).join(" ");
    path.setAttribute("d", d);
    path.setAttribute("fill", "none");
    path.setAttribute("stroke", color);
    path.setAttribute("stroke-width", "2");
    if (dashed) path.setAttribute("stroke-dasharray", "4 3");
    svg.appendChild(path);
  };

  makePath(pts.map((p) => ({ tenorYears: p.tenorYears, r: p.zeroRate })), "#38BDF8", false);
  if (shift !== 0) {
    makePath(pts.map((p) => ({ tenorYears: p.tenorYears, r: p.zeroRate + shift })), "#F59E0B", true);
  }
  box.appendChild(svg);

  const tbody = $("curve-nodes-table").querySelector("tbody");
  tbody.replaceChildren();
  for (const p of pts) {
    const shocked = p.zeroRate + shift;
    const df = Math.exp(-shocked * p.tenorYears);
    const tr = document.createElement("tr");
    for (const c of [p.tenorYears.toFixed(2), `${(p.zeroRate * 100).toFixed(3)}%`, `${(shocked * 100).toFixed(3)}%`, df.toFixed(6)]) {
      const td = document.createElement("td");
      td.textContent = c;
      tr.appendChild(td);
    }
    tbody.appendChild(tr);
  }
}

function renderDemandSvg(demand) {
  const box = $("demand-svg-box");
  box.replaceChildren();
  if (!demand || !demand.points.length) return;

  const pts = demand.points;
  const w = 380, h = 215, padL = 44, padR = 14, padT = 14, padB = 26;
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 ${w} ${h}`);

  const prices = pts.map((p) => p.price);
  const minP = Math.min(...prices);
  const maxP = Math.max(...prices);
  const maxQ = Math.max(...pts.map((p) => p.cumulativeQuantity));
  const xMap = (p) => padL + ((p - minP) / Math.max(1e-6, maxP - minP)) * (w - padL - padR);
  const yMap = (q) => h - padB - (q / Math.max(1e-6, maxQ)) * (h - padT - padB);

  const poly = document.createElementNS(ns, "polyline");
  poly.setAttribute("fill", "none");
  poly.setAttribute("stroke", "#10B981");
  poly.setAttribute("stroke-width", "2");
  poly.setAttribute("points", pts.map((p) => `${xMap(p.price).toFixed(1)},${yMap(p.cumulativeQuantity).toFixed(1)}`).join(" "));
  svg.appendChild(poly);

  if (demand.epsilon !== null) {
    const tLine = document.createElementNS(ns, "line");
    const q1 = Math.exp(demand.intercept - demand.epsilon * Math.log(minP));
    const q2 = Math.exp(demand.intercept - demand.epsilon * Math.log(maxP));
    tLine.setAttribute("x1", String(xMap(minP)));
    tLine.setAttribute("y1", String(Math.max(padT, Math.min(h - padB, yMap(q1)))));
    tLine.setAttribute("x2", String(xMap(maxP)));
    tLine.setAttribute("y2", String(Math.max(padT, Math.min(h - padB, yMap(q2)))));
    tLine.setAttribute("stroke", "#F59E0B");
    tLine.setAttribute("stroke-dasharray", "4 3");
    tLine.setAttribute("stroke-width", "1.5");
    svg.appendChild(tLine);
  }

  for (const p of pts) {
    const dot = document.createElementNS(ns, "circle");
    dot.setAttribute("cx", String(xMap(p.price)));
    dot.setAttribute("cy", String(yMap(p.cumulativeQuantity)));
    dot.setAttribute("r", "3");
    dot.setAttribute("fill", "#38BDF8");
    svg.appendChild(dot);
  }
  box.appendChild(svg);
}

function recalculate(useTargetPrice = false) {
  clearError();
  const ts = getTermSheet();
  const mkt = getMarketSnapshot();
  const bids = readBids();
  const targetSize = Number($("demand-target").value || "0");
  const reqBase = {
    termSheet: ts,
    marketSnapshot: { ...mkt, parallelShiftBps: 0 },
    targetYield: useTargetPrice ? undefined : Number($("inp-ytm-pct").value) / 100,
    targetCleanPrice: useTargetPrice ? $("inp-clean-target").value.trim() : undefined,
    bids,
    targetSize,
  };
  baseResultCache = priceBondClient(reqBase);
  if (useTargetPrice) $("inp-ytm-pct").value = (baseResultCache.ytm * 100).toFixed(4);
  else $("inp-clean-target").value = baseResultCache.cleanPrice;

  const shocked = mkt.parallelShiftBps === 0
    ? baseResultCache
    : priceBondClient({ ...reqBase, marketSnapshot: mkt });

  $("tele-latency").textContent = `${shocked.latencyUs} µs`;
  $("tele-hash").textContent = shocked.determinismHash;
  $("ts-json-editor").value = JSON.stringify(ts, null, 2);

  renderKpis(shocked, baseResultCache);
  renderSchedule(shocked.schedule);
  renderCurveSvg(mkt);
  renderDemandSvg(shocked.demandAnalysis);
}

function loadPreset(key) {
  const p = BOND_PRESETS[key] || BOND_PRESETS.UST_10Y;
  applyTermSheetToForm(p);
  $("inp-ytm-pct").value = (p.defaultYield * 100).toFixed(4);
  $("shock-slider").value = "0";
  $("shock-readout").textContent = "0 bps";
  recalculate(false);
}

async function run10kBatchSimulation() {
  const total = 10_000;
  const chunk = 500;
  const tsBase = getTermSheet();
  const mkt = getMarketSnapshot();
  const dcs = ["ACT_ACT_ICMA", "ACT_365F", "ACT_360", "THIRTY_360_US", "THIRTY_E_30"];
  lastBatchRows = [];
  const t0 = performance.now();
  let sumClean = 0;
  let sumDv01 = 0;

  for (let start = 0; start < total; start += chunk) {
    for (let i = start; i < start + chunk; i += 1) {
      const dc = dcs[i % dcs.length];
      const cpn = (0.02 + (i % 45) * 0.001).toFixed(4);
      const ytm = 0.03 + (i % 35) * 0.0008;
      const res = priceBondClient({
        termSheet: { ...tsBase, isin: `SIM${String(i + 1).padStart(6, "0")}`, couponRate: cpn, dayCount: dc },
        marketSnapshot: mkt,
        targetYield: ytm,
      });
      sumClean += Number(res.cleanPrice);
      sumDv01 += Number(res.dv01);
      lastBatchRows.push({
        index: i + 1,
        isin: `SIM${String(i + 1).padStart(6, "0")}`,
        convention: dc,
        cleanPrice: res.cleanPrice,
        dirtyPrice: res.dirtyPrice,
        modifiedDuration: res.modifiedDuration.toFixed(4),
        dv01: res.dv01,
      });
    }
    $("batch-progress-bar").style.width = `${((start + chunk) / total) * 100}%`;
    await new Promise((r) => setTimeout(r, 0));
  }

  const elapsedMs = Math.max(1, performance.now() - t0);
  const opsPerSec = Math.round((total / elapsedMs) * 1000);
  $("tele-throughput").textContent = `${opsPerSec.toLocaleString()} /s`;
  $("btn-export-csv").disabled = false;
  $("btn-export-json").disabled = false;

  const statsBox = $("batch-stats");
  statsBox.replaceChildren();
  for (const [lbl, val] of [
    ["BONDS PRICED", "10,000"],
    ["ELAPSED", `${elapsedMs.toFixed(0)} ms`],
    ["THROUGHPUT", `${opsPerSec.toLocaleString()} ops/s`],
    ["AVG CLEAN / DV01", `${(sumClean / total).toFixed(2)} / ${(sumDv01 / total).toFixed(4)}`],
  ]) {
    const card = document.createElement("div");
    card.className = "kpi-card";
    const l = document.createElement("div");
    l.className = "kpi-label";
    l.textContent = lbl;
    const v = document.createElement("div");
    v.className = "kpi-value";
    v.textContent = val;
    card.append(l, v);
    statsBox.appendChild(card);
  }

  const tbody = $("batch-preview-table").querySelector("tbody");
  tbody.replaceChildren();
  for (const r of lastBatchRows.slice(0, 50)) {
    const tr = document.createElement("tr");
    for (const c of [r.index, r.isin, r.convention, r.cleanPrice, r.dirtyPrice, r.modifiedDuration, r.dv01]) {
      const td = document.createElement("td");
      td.textContent = String(c);
      tr.appendChild(td);
    }
    tbody.appendChild(tr);
  }
}

function downloadBlob(filename, mime, content) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

async function init() {
  try {
    const h = await api.health();
    $("health-pill").textContent = `ONLINE v${h.version}`;
    $("health-pill").className = "tele-val badge-ok";
  } catch {
    $("health-pill").textContent = "CLIENT OFFLINE";
    $("health-pill").className = "tele-val badge-warn";
  }

  loadPreset("UST_10Y");

  $("api-key-input").addEventListener("input", (e) => api.setApiKey(e.target.value));
  $("preset-select").addEventListener("change", (e) => loadPreset(e.target.value));
  $("mkt-curve-select").addEventListener("change", () => recalculate(false));
  $("mkt-settle-date").addEventListener("change", () => recalculate(false));

  $("btn-t1").addEventListener("click", () => {
    $("mkt-settle-date").value = addDaysIso($("mkt-val-date").value, 1);
    $("btn-t1").classList.add("active");
    $("btn-t2").classList.remove("active");
    recalculate(false);
  });
  $("btn-t2").addEventListener("click", () => {
    $("mkt-settle-date").value = addDaysIso($("mkt-val-date").value, 2);
    $("btn-t2").classList.add("active");
    $("btn-t1").classList.remove("active");
    recalculate(false);
  });

  $("shock-slider").addEventListener("input", (e) => {
    $("shock-readout").textContent = `${e.target.value} bps`;
    recalculate(false);
  });
  $("btn-shock-reset").addEventListener("click", () => {
    $("shock-slider").value = "0";
    $("shock-readout").textContent = "0 bps";
    recalculate(false);
  });

  $("btn-price-ytm").addEventListener("click", () => recalculate(false));
  $("btn-solve-ytm").addEventListener("click", () => recalculate(true));
  $("btn-run-demand").addEventListener("click", () => recalculate(false));

  $("btn-sync-api").addEventListener("click", async () => {
    try {
      clearError();
      const y = Number($("inp-ytm-pct").value) / 100;
      const res = await api.priceYield(getTermSheet(), getMarketSnapshot(), y);
      $("tele-hash").textContent = res.manifest.output_hash.slice(0, 18);
      $("inp-clean-target").value = res.clean_price;
    } catch (err) {
      showError(err.message);
    }
  });

  $("mode-form").addEventListener("click", () => {
    $("mode-form").classList.add("active");
    $("mode-json").classList.remove("active");
    $("ts-form-wrap").classList.remove("hidden");
    $("ts-json-wrap").classList.add("hidden");
  });
  $("mode-json").addEventListener("click", () => {
    $("mode-json").classList.add("active");
    $("mode-form").classList.remove("active");
    $("ts-json-wrap").classList.remove("hidden");
    $("ts-form-wrap").classList.add("hidden");
  });
  $("btn-apply-json").addEventListener("click", () => {
    try {
      const parsed = JSON.parse($("ts-json-editor").value);
      applyTermSheetToForm(parsed);
      recalculate(false);
    } catch (err) {
      showError(`Invalid Term-Sheet JSON: ${err.message}`);
    }
  });

  $("viz-tab-curve").addEventListener("click", () => {
    $("viz-tab-curve").classList.add("active");
    $("viz-tab-demand").classList.remove("active");
    $("viz-panel-curve").classList.remove("hidden");
    $("viz-panel-demand").classList.add("hidden");
  });
  $("viz-tab-demand").addEventListener("click", () => {
    $("viz-tab-demand").classList.add("active");
    $("viz-tab-curve").classList.remove("active");
    $("viz-panel-demand").classList.remove("hidden");
    $("viz-panel-curve").classList.add("hidden");
  });

  const toggleDrawer = (open) => {
    $("batch-drawer").classList.toggle("hidden", !open);
    $("batch-backdrop").classList.toggle("hidden", !open);
  };
  $("btn-open-batch").addEventListener("click", () => toggleDrawer(true));
  $("btn-close-batch").addEventListener("click", () => toggleDrawer(false));
  $("batch-backdrop").addEventListener("click", () => toggleDrawer(false));
  $("btn-run-10k").addEventListener("click", run10kBatchSimulation);

  $("btn-export-csv").addEventListener("click", () => {
    const sanitizeCsvCell = (v) => {
      const s = String(v);
      return /^[=+\-@\t\r]/.test(s) ? `'${s}` : s;
    };
    const header = "index,isin,convention,clean_price,dirty_price,modified_duration,dv01\n";
    const body = lastBatchRows
      .map((r) =>
        [r.index, r.isin, r.convention, r.cleanPrice, r.dirtyPrice, r.modifiedDuration, r.dv01]
          .map(sanitizeCsvCell)
          .join(","),
      )
      .join("\n");
    downloadBlob("yieldforge_10k_stress.csv", "text/csv", header + body);
  });
  $("btn-export-json").addEventListener("click", () => {
    downloadBlob("yieldforge_10k_stress.json", "application/json", JSON.stringify(lastBatchRows, null, 2));
  });

  $("btn-upload-csv").addEventListener("click", async () => {
    try {
      clearError();
      const fileInput = $("batch-csv-file");
      if (!fileInput.files || !fileInput.files.length) {
        showError("Select a .csv file to upload to /v1/batch/csv.");
        return;
      }
      const csvText = await fileInput.files[0].text();
      const data = await api.batchCsv(csvText, "fast", 1);
      $("tele-hash").textContent = data.manifest.output_hash.slice(0, 18);
      const tbody = $("batch-preview-table").querySelector("tbody");
      tbody.replaceChildren();
      for (const r of data.results.slice(0, 50)) {
        const tr = document.createElement("tr");
        for (const c of [r.index, "-", "API", r.clean_price, r.dirty_price, r.modified_duration, r.dv01]) {
          const td = document.createElement("td");
          td.textContent = String(c);
          tr.appendChild(td);
        }
        tbody.appendChild(tr);
      }
    } catch (err) {
      showError(err.message);
    }
  });
}

document.addEventListener("DOMContentLoaded", init);

"use strict";

function $(id) {
  return document.getElementById(id);
}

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

function getTermSheet() {
  return {
    face_value: $("ts-face").value.trim(),
    coupon_rate: $("ts-coupon").value.trim(),
    structure: $("ts-structure").value,
    frequency: Number($("ts-freq").value),
    day_count: $("ts-dc").value,
    business_day: $("ts-bdc").value,
    calendar: "WEEKENDS",
    end_of_month: $("ts-eom").value === "true",
    issue_date: $("ts-issue").value,
    maturity_date: $("ts-maturity").value,
    stub: $("ts-stub").value,
    redemption_pct: $("ts-redemption").value.trim(),
    ex_coupon_days: Number($("ts-ex-coupon") ? $("ts-ex-coupon").value : 0),
  };
}

function renderMetrics(containerId, items) {
  const box = $(containerId);
  box.replaceChildren();
  for (const [label, value] of items) {
    const card = document.createElement("div");
    card.className = "metric";
    const lbl = document.createElement("div");
    lbl.className = "metric-label";
    lbl.textContent = label;
    const val = document.createElement("div");
    val.className = "metric-value";
    val.textContent = String(value);
    card.append(lbl, val);
    box.appendChild(card);
  }
}

function renderRows(tableId, rows) {
  const tbody = $(tableId).querySelector("tbody");
  tbody.replaceChildren();
  for (const row of rows) {
    const tr = document.createElement("tr");
    for (const cell of row) {
      const td = document.createElement("td");
      td.textContent = String(cell);
      tr.appendChild(td);
    }
    tbody.appendChild(tr);
  }
}

async function apiPost(path, body) {
  clearError();
  const headers = { "Content-Type": "application/json" };
  const apiKey = $("api-key-input") ? $("api-key-input").value.trim() : "";
  if (apiKey) {
    headers["X-API-Key"] = apiKey;
  }
  const res = await fetch(path, {
    method: "POST",
    headers,
    body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) {
    const msg = data.error ? `${data.error.code}: ${data.error.message}` : JSON.stringify(data);
    throw new Error(msg);
  }
  return data;
}

function renderDemandSvg(points, cutoffPrice) {
  const box = $("demand-chart");
  box.replaceChildren();
  if (!points.length) return;

  const w = 480, h = 220, pad = 34;
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
  svg.setAttribute("width", "100%");

  const ps = points.map((p) => Number(p.price));
  const ds = points.map((p) => Number(p.cumulative_quantity));
  const minP = Math.min(...ps), maxP = Math.max(...ps);
  const maxD = Math.max(...ds);
  const spanP = maxP - minP || 1;

  const sx = (p) => pad + ((p - minP) / spanP) * (w - 2 * pad);
  const sy = (d) => h - pad - (d / (maxD || 1)) * (h - 2 * pad);

  const pathPts = points.map((pt, i) => `${i === 0 ? "M" : "L"}${sx(Number(pt.price)).toFixed(1)},${sy(Number(pt.cumulative_quantity)).toFixed(1)}`).join(" ");
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", pathPts);
  path.setAttribute("fill", "none");
  path.setAttribute("stroke", "#38bdf8");
  path.setAttribute("stroke-width", "2.5");
  svg.appendChild(path);

  if (cutoffPrice) {
    const cx = sx(Number(cutoffPrice));
    const line = document.createElementNS(ns, "line");
    line.setAttribute("x1", cx.toFixed(1));
    line.setAttribute("x2", cx.toFixed(1));
    line.setAttribute("y1", String(pad));
    line.setAttribute("y2", String(h - pad));
    line.setAttribute("stroke", "#22c55e");
    line.setAttribute("stroke-dasharray", "4 3");
    svg.appendChild(line);
  }

  const label = document.createElementNS(ns, "text");
  label.setAttribute("x", String(pad));
  label.setAttribute("y", "18");
  label.setAttribute("fill", "#94a3b8");
  label.setAttribute("font-size", "11");
  label.textContent = `Demand D(P): P=[${minP.toFixed(2)}, ${maxP.toFixed(2)}]`;
  svg.appendChild(label);

  box.appendChild(svg);
}

document.addEventListener("DOMContentLoaded", async () => {
  for (const btn of document.querySelectorAll(".tab")) {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      $("panel-" + btn.dataset.tab).classList.add("active");
    });
  }

  try {
    const h = await (await fetch("/health")).json();
    $("health-pill").textContent = `API ${h.status.toUpperCase()} · v${h.version}`;
    $("health-pill").classList.add("ok");
  } catch {
    $("health-pill").textContent = "API Offline";
  }

  $("load-ust-btn").addEventListener("click", () => {
    $("ts-face").value = "100.00";
    $("ts-coupon").value = "0.01125";
    $("ts-structure").value = "FIXED";
    $("ts-freq").value = "2";
    $("ts-dc").value = "ACT_ACT_ICMA";
    $("ts-bdc").value = "FOLLOWING";
    $("ts-issue").value = "2025-12-31";
    $("ts-maturity").value = "2030-10-15";
    $("ts-settle").value = "2026-02-02";
    $("inp-yield").value = "0.01433";
  });

  $("btn-price").addEventListener("click", async () => {
    try {
      const data = await apiPost("/v1/price", {
        term_sheet: getTermSheet(),
        settlement_date: $("ts-settle").value,
        yield: $("inp-yield").value.trim(),
      });
      $("inp-clean").value = data.clean_price;
      renderMetrics("price-metrics", [
        ["Clean Price", data.clean_price],
        ["Dirty Price", data.dirty_price],
        ["Accrued", data.accrued_interest],
        ["Mod Duration", data.risk.modified_duration],
        ["Convexity", data.risk.convexity],
        ["DV01", data.risk.dv01],
      ]);
      renderRows("pv-table", data.pv_table.map((r) => [r.date, r.amount, r.t, r.df, r.pv]));
    } catch (err) {
      showError(err.message);
    }
  });

  $("btn-yield").addEventListener("click", async () => {
    try {
      const data = await apiPost("/v1/yield", {
        term_sheet: getTermSheet(),
        settlement_date: $("ts-settle").value,
        clean_price: $("inp-clean").value.trim(),
      });
      $("inp-yield").value = data.yield;
      renderMetrics("price-metrics", [
        ["Solved Yield", data.yield],
        ["Iterations", data.iterations],
        ["Residual", data.residual],
        ["Price Check", data.price_check],
      ]);
    } catch (err) {
      showError(err.message);
    }
  });

  $("btn-schedule").addEventListener("click", async () => {
    try {
      const data = await apiPost("/v1/schedule", { term_sheet: getTermSheet() });
      $("schedule-hash").textContent = `input_hash: ${data.input_hash}`;
      renderRows(
        "schedule-table",
        data.periods.map((p) => [
          p.index, p.accrual_start, p.accrual_end, p.payment_date,
          p.dcf, p.coupon_amount, p.principal, p.outstanding_before,
        ])
      );
    } catch (err) {
      showError(err.message);
    }
  });

  function buildSampleBatch() {
    const base = getTermSheet();
    const dcs = ["ACT_ACT_ICMA", "ACT_365F", "ACT_360", "THIRTY_360_BOND", "ACT_ACT_ISDA"];
    return dcs.map((dc, i) => ({
      term_sheet: { ...base, day_count: dc },
      settlement_date: $("ts-settle").value,
      yield: (0.012 + i * 0.005).toFixed(4),
    }));
  }

  $("btn-batch-csv").addEventListener("click", async () => {
    try {
      clearError();
      const fileInput = $("batch-csv-file");
      if (!fileInput || !fileInput.files || !fileInput.files.length) {
        showError("Select a .csv batch file first.");
        return;
      }
      const csvText = await fileInput.files[0].text();
      const headers = { "Content-Type": "text/csv" };
      const apiKey = $("api-key-input") ? $("api-key-input").value.trim() : "";
      if (apiKey) headers["X-API-Key"] = apiKey;
      const res = await fetch("/v1/batch/csv?engine=fast&workers=1", {
        method: "POST",
        headers,
        body: csvText,
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error ? `${data.error.code}: ${data.error.message}` : JSON.stringify(data));
      }
      renderMetrics("batch-metrics", [
        ["Status", data.status],
        ["Items", data.n_items],
        ["Errors", data.n_errors],
        ["Output Hash", data.manifest.output_hash.slice(0, 19) + "..."],
      ]);
      renderRows(
        "batch-table",
        data.results.map((r) => [
          r.index, r.clean_price, r.dirty_price, r.accrued_interest,
          r.yield, r.modified_duration, r.dv01,
        ])
      );
    } catch (err) {
      showError(err.message);
    }
  });

  $("btn-batch").addEventListener("click", async () => {
    try {
      const data = await apiPost("/v1/batch", { items: buildSampleBatch(), engine: "fast", workers: 1 });
      renderMetrics("batch-metrics", [
        ["Status", data.status],
        ["Items", data.n_items],
        ["Errors", data.n_errors],
        ["Output Hash", data.manifest.output_hash.slice(0, 19) + "..."],
      ]);
      renderRows(
        "batch-table",
        data.results.map((r) => [
          r.index, r.clean_price, r.dirty_price, r.accrued_interest,
          r.yield, r.modified_duration, r.dv01,
        ])
      );
    } catch (err) {
      showError(err.message);
    }
  });

  $("btn-verify").addEventListener("click", async () => {
    try {
      const data = await apiPost("/v1/batch/verify", { items: buildSampleBatch() });
      renderMetrics("batch-metrics", [
        ["Parity Passed", String(data.passed)],
        ["Max Rel Error", data.max_rel_error],
        ["p99 Rel Error", data.p99_rel_error],
        ["Tolerance", data.tolerance],
      ]);
    } catch (err) {
      showError(err.message);
    }
  });

  $("btn-demand").addEventListener("click", async () => {
    try {
      const bids = $("inp-bids").value
        .split(/\r?\n/)
        .map((l) => l.trim())
        .filter((l) => l && !l.startsWith("#"))
        .map((l) => {
          const [bid_yield, quantity] = l.split(",").map((x) => x.trim());
          return { bid_yield, quantity };
        });
      const data = await apiPost("/v1/demand/elasticity", {
        term_sheet: getTermSheet(),
        settlement_date: $("ts-settle").value,
        bids,
        target_size: $("inp-target").value.trim(),
        n_bootstrap: Number($("inp-boot").value),
      });
      renderMetrics("demand-metrics", [
        ["Epsilon", data.elasticity.epsilon ?? "DEGENERATE"],
        ["R²", data.elasticity.r_squared ?? "—"],
        ["Cut-Off Yield", data.cutoff.yield],
        ["Cut-Off Price", data.cutoff.price],
        ["Allotted", data.cutoff.allotted],
        ["Oversubscription", data.cutoff.oversubscription],
      ]);
      renderDemandSvg(data.demand_curve, data.cutoff.price);
    } catch (err) {
      showError(err.message);
    }
  });

  function getCurvePayload() {
    const points = $("curve-points").value
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter((l) => l && !l.startsWith("#"))
      .map((l) => {
        const [tenor_years, zero_rate] = l.split(",").map((x) => x.trim());
        return { tenor_years, zero_rate };
      });
    return {
      as_of: $("curve-as-of").value,
      interpolation: $("curve-interp").value,
      flat_extrapolation: $("curve-flat").value === "true",
      points,
    };
  }

  $("btn-price-curve").addEventListener("click", async () => {
    try {
      const data = await apiPost("/v1/price/curve", {
        term_sheet: getTermSheet(),
        settlement_date: $("ts-settle").value,
        curve: getCurvePayload(),
        z_spread: $("curve-z-spread").value.trim(),
      });
      renderMetrics("curve-metrics", [
        ["Clean Price", data.clean_price],
        ["Dirty Price", data.dirty_price],
        ["Accrued Interest", data.accrued_interest],
        ["Accrual Days", data.accrual_days],
      ]);
      renderRows(
        "curve-pv-table",
        data.pv_table.map((r) => [r.date, r.amount, r.t, r.df, r.pv])
      );
    } catch (err) {
      showError(err.message);
    }
  });

  $("btn-solve-spread").addEventListener("click", async () => {
    try {
      const data = await apiPost("/v1/spread", {
        term_sheet: getTermSheet(),
        settlement_date: $("ts-settle").value,
        curve: getCurvePayload(),
        clean_price: $("curve-clean-price").value.trim(),
      });
      $("curve-z-spread").value = data.z_spread;
      renderMetrics("curve-metrics", [
        ["Solved Z-Spread", data.z_spread],
        ["Residual", data.residual],
      ]);
    } catch (err) {
      showError(err.message);
    }
  });
});

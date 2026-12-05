/**
 * Browser ES6 deterministic fixed-income engine (mirrors ui/ts/engine.ts).
 * Runs offline in-browser with zero external dependencies under CSP default-src 'self'.
 */

const US_FEDERAL_HOLIDAYS = new Set([
  "2025-01-01", "2025-01-20", "2025-02-17", "2025-05-26", "2025-06-19",
  "2025-07-04", "2025-09-01", "2025-10-13", "2025-11-11", "2025-11-27", "2025-12-25",
  "2026-01-01", "2026-01-19", "2026-02-16", "2026-05-25", "2026-06-19",
  "2026-07-03", "2026-09-07", "2026-10-12", "2026-11-11", "2026-11-26", "2026-12-25",
]);

export const BOND_PRESETS = {
  UST_10Y: {
    label: "US Treasury 1.125% 2030 (91282CPH8)",
    isin: "US91282CPH80",
    faceValue: "100.00",
    couponRate: "0.01125",
    structure: "FIXED",
    frequency: 2,
    dayCount: "ACT_ACT_ICMA",
    businessDay: "FOLLOWING",
    calendar: "US_FEDERAL",
    endOfMonth: true,
    issueDate: "2025-12-31",
    datedDate: "2025-12-31",
    maturityDate: "2030-10-15",
    firstStubDate: "2026-04-15",
    lastStubDate: "",
    stubRule: "SHORT_FIRST",
    redemptionPct: "100",
    exDividendDays: 0,
    defaultYield: 0.0418,
  },
  BUND_10Y: {
    label: "German Bund 2.50% Aug 2035 (DE000BU2Z015)",
    isin: "DE000BU2Z015",
    faceValue: "100.00",
    couponRate: "0.0250",
    structure: "FIXED",
    frequency: 1,
    dayCount: "ACT_ACT_ICMA",
    businessDay: "FOLLOWING",
    calendar: "WEEKENDS",
    endOfMonth: false,
    issueDate: "2025-08-15",
    datedDate: "2025-08-15",
    maturityDate: "2035-08-15",
    firstStubDate: "",
    lastStubDate: "",
    stubRule: "SHORT_FIRST",
    redemptionPct: "100",
    exDividendDays: 0,
    defaultYield: 0.0242,
  },
  IN_GSEC_2033: {
    label: "Indian G-Sec 7.18% 2033 (IN0020230085)",
    isin: "IN0020230085",
    faceValue: "100.00",
    couponRate: "0.0718",
    structure: "FIXED",
    frequency: 2,
    dayCount: "THIRTY_E_30",
    businessDay: "MODIFIED_FOLLOWING",
    calendar: "WEEKENDS",
    endOfMonth: false,
    issueDate: "2023-08-14",
    datedDate: "2023-08-14",
    maturityDate: "2033-08-14",
    firstStubDate: "",
    lastStubDate: "",
    stubRule: "SHORT_FIRST",
    redemptionPct: "100",
    exDividendDays: 7,
    defaultYield: 0.0685,
  },
  CORP_STUB: {
    label: "Corp Note 5.40% Short-First Stub (US037833EP12)",
    isin: "US037833EP12",
    faceValue: "1000.00",
    couponRate: "0.0540",
    structure: "FIXED",
    frequency: 4,
    dayCount: "THIRTY_360_US",
    businessDay: "MODIFIED_FOLLOWING",
    calendar: "US_FEDERAL",
    endOfMonth: false,
    issueDate: "2025-11-10",
    datedDate: "2025-11-10",
    maturityDate: "2029-06-30",
    firstStubDate: "2025-12-31",
    lastStubDate: "",
    stubRule: "SHORT_FIRST",
    redemptionPct: "100",
    exDividendDays: 5,
    defaultYield: 0.0515,
  },
};

export const MARKET_CURVES = {
  UST_PAR_20251231: {
    id: "UST_PAR_20251231",
    label: "UST Zero Curve (2025-12-31)",
    points: [
      { tenorYears: 0.25, zeroRate: 0.0367 },
      { tenorYears: 0.5, zeroRate: 0.0359 },
      { tenorYears: 1.0, zeroRate: 0.0348 },
      { tenorYears: 2.0, zeroRate: 0.0347 },
      { tenorYears: 5.0, zeroRate: 0.0373 },
      { tenorYears: 10.0, zeroRate: 0.0418 },
      { tenorYears: 20.0, zeroRate: 0.0462 },
    ],
  },
  CORP_AA_SPREAD: {
    id: "CORP_AA_SPREAD",
    label: "US AA Corporate Zero (+85 bps)",
    points: [
      { tenorYears: 0.25, zeroRate: 0.0452 },
      { tenorYears: 0.5, zeroRate: 0.0444 },
      { tenorYears: 1.0, zeroRate: 0.0433 },
      { tenorYears: 2.0, zeroRate: 0.0432 },
      { tenorYears: 5.0, zeroRate: 0.0458 },
      { tenorYears: 10.0, zeroRate: 0.0503 },
      { tenorYears: 20.0, zeroRate: 0.0547 },
    ],
  },
  FLAT_400BP: {
    id: "FLAT_400BP",
    label: "Flat 4.00% Benchmark Curve",
    points: [
      { tenorYears: 0.25, zeroRate: 0.04 },
      { tenorYears: 1.0, zeroRate: 0.04 },
      { tenorYears: 5.0, zeroRate: 0.04 },
      { tenorYears: 10.0, zeroRate: 0.04 },
      { tenorYears: 20.0, zeroRate: 0.04 },
    ],
  },
};

function parseUtcDate(iso) {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}

function formatUtcDate(dt) {
  return dt.toISOString().slice(0, 10);
}

export function addDaysIso(iso, days) {
  const dt = parseUtcDate(iso);
  dt.setUTCDate(dt.getUTCDate() + days);
  return formatUtcDate(dt);
}

export function diffDaysIso(startIso, endIso) {
  return Math.round((parseUtcDate(endIso).getTime() - parseUtcDate(startIso).getTime()) / 86_400_000);
}

function isLeapYear(year) {
  return (year % 4 === 0 && year % 100 !== 0) || year % 400 === 0;
}

function isLastDayOfFeb(dt) {
  const m = dt.getUTCMonth() + 1;
  const d = dt.getUTCDate();
  const y = dt.getUTCFullYear();
  return m === 2 && (d === 29 || (d === 28 && !isLeapYear(y)));
}

function addMonths(anchorIso, months, eom) {
  const anchor = parseUtcDate(anchorIso);
  const y = anchor.getUTCFullYear();
  const m = anchor.getUTCMonth();
  const d = anchor.getUTCDate();
  const totalMonths = y * 12 + m + months;
  const ty = Math.floor(totalMonths / 12);
  const tm = ((totalMonths % 12) + 12) % 12;
  const lastDay = new Date(Date.UTC(ty, tm + 1, 0)).getUTCDate();
  const isAnchorEom = d === new Date(Date.UTC(y, m + 1, 0)).getUTCDate();
  const day = eom && isAnchorEom ? lastDay : Math.min(d, lastDay);
  return formatUtcDate(new Date(Date.UTC(ty, tm, day)));
}

function isBusinessDay(iso, calendar) {
  const dow = parseUtcDate(iso).getUTCDay();
  if (dow === 0 || dow === 6) return false;
  if (calendar === "US_FEDERAL" && US_FEDERAL_HOLIDAYS.has(iso)) return false;
  return true;
}

function adjustDate(iso, bdc, calendar) {
  if (bdc === "UNADJUSTED" || isBusinessDay(iso, calendar)) return iso;
  const origMonth = parseUtcDate(iso).getUTCMonth();
  if (bdc === "PRECEDING") {
    let cur = addDaysIso(iso, -1);
    while (!isBusinessDay(cur, calendar)) cur = addDaysIso(cur, -1);
    return cur;
  }
  let cur = addDaysIso(iso, 1);
  while (!isBusinessDay(cur, calendar)) cur = addDaysIso(cur, 1);
  if (bdc === "MODIFIED_FOLLOWING" && parseUtcDate(cur).getUTCMonth() !== origMonth) {
    cur = addDaysIso(iso, -1);
    while (!isBusinessDay(cur, calendar)) cur = addDaysIso(cur, -1);
  }
  return cur;
}

export function yearFraction(startIso, endIso, convention, frequency = 2) {
  if (startIso >= endIso) return 0;
  const s = parseUtcDate(startIso);
  const e = parseUtcDate(endIso);
  const actDays = diffDaysIso(startIso, endIso);

  if (convention === "ACT_365F") return actDays / 365;
  if (convention === "ACT_360") return actDays / 360;
  if (convention === "THIRTY_E_30") {
    const d1 = Math.min(s.getUTCDate(), 30);
    const d2 = Math.min(e.getUTCDate(), 30);
    return (360 * (e.getUTCFullYear() - s.getUTCFullYear()) + 30 * (e.getUTCMonth() - s.getUTCMonth()) + (d2 - d1)) / 360;
  }
  if (convention === "THIRTY_360_BOND") {
    const d1 = Math.min(s.getUTCDate(), 30);
    const d2 = e.getUTCDate() === 31 && d1 === 30 ? 30 : e.getUTCDate();
    return (360 * (e.getUTCFullYear() - s.getUTCFullYear()) + 30 * (e.getUTCMonth() - s.getUTCMonth()) + (d2 - d1)) / 360;
  }
  if (convention === "THIRTY_360_US") {
    let d1 = s.getUTCDate();
    let d2 = e.getUTCDate();
    const sFeb = isLastDayOfFeb(s);
    const eFeb = isLastDayOfFeb(e);
    if (sFeb && eFeb) d2 = 30;
    if (sFeb || d1 === 31) d1 = 30;
    if (d2 === 31 && d1 === 30) d2 = 30;
    return (360 * (e.getUTCFullYear() - s.getUTCFullYear()) + 30 * (e.getUTCMonth() - s.getUTCMonth()) + (d2 - d1)) / 360;
  }
  if (convention === "ACT_ACT_ISDA") {
    let total = 0;
    for (let yr = s.getUTCFullYear(); yr <= e.getUTCFullYear(); yr += 1) {
      const ys = yr === s.getUTCFullYear() ? startIso : `${yr}-01-01`;
      const ye = yr === e.getUTCFullYear() ? endIso : `${yr + 1}-01-01`;
      if (ys < ye) total += diffDaysIso(ys, ye) / (isLeapYear(yr) ? 366 : 365);
    }
    return total;
  }
  const nominalDays = 365 / frequency;
  return actDays / (frequency * nominalDays);
}

export function generateSchedule(ts) {
  const stepMonths = 12 / ts.frequency;
  const startDate = ts.datedDate || ts.issueDate;
  const boundaries = [startDate];

  if (ts.firstStubDate && ts.firstStubDate > startDate && ts.firstStubDate < ts.maturityDate) {
    boundaries.push(ts.firstStubDate);
  }
  const endAnchor = ts.lastStubDate && ts.lastStubDate > boundaries[boundaries.length - 1] && ts.lastStubDate < ts.maturityDate
    ? ts.lastStubDate
    : ts.maturityDate;
  const anchorStart = boundaries[boundaries.length - 1];
  let k = 1;
  while (k < 1200) {
    const nextDt = addMonths(anchorStart, k * stepMonths, ts.endOfMonth);
    if (nextDt >= endAnchor) break;
    boundaries.push(nextDt);
    k += 1;
  }
  if (endAnchor > boundaries[boundaries.length - 1]) boundaries.push(endAnchor);
  if (ts.maturityDate > boundaries[boundaries.length - 1]) boundaries.push(ts.maturityDate);

  const face = Number(ts.faceValue);
  const coupon = ts.structure === "ZERO" ? 0 : Number(ts.couponRate);
  const redemption = face * (Number(ts.redemptionPct) / 100);
  const expectedDays = 365 / ts.frequency;

  return boundaries.slice(0, -1).map((aStart, idx) => {
    const aEnd = boundaries[idx + 1];
    const pDate = adjustDate(aEnd, ts.businessDay, ts.calendar);
    const dcf = yearFraction(aStart, aEnd, ts.dayCount, ts.frequency);
    const days = diffDaysIso(aStart, aEnd);
    const isStub = Math.abs(days - expectedDays) > 7;
    return {
      index: idx + 1,
      accrualStart: aStart,
      accrualEnd: aEnd,
      paymentDate: pDate,
      dcf,
      couponAmount: face * coupon * dcf,
      principalAmount: idx === boundaries.length - 2 ? redemption : 0,
      isStub,
    };
  });
}

export function solveYtmBrent(ts, periods, settlementDate, targetCleanPrice, accrued) {
  const targetDirty = targetCleanPrice + accrued;
  const f = ts.frequency;
  const evalDirty = (y) => {
    const base = 1 + y / f;
    let pv = 0;
    for (const p of periods) {
      if (p.accrualEnd <= settlementDate) continue;
      const exDiv = ts.exDividendDays > 0 && diffDaysIso(settlementDate, p.paymentDate) <= ts.exDividendDays;
      const amt = exDiv ? p.principalAmount : p.couponAmount + p.principalAmount;
      if (amt === 0) continue;
      const tau = yearFraction(settlementDate, p.accrualEnd, ts.dayCount, f);
      pv += amt * Math.pow(base, -f * tau);
    }
    return pv - targetDirty;
  };

  let a = -0.5 * f + 1e-4;
  let b = 1.5;
  let fa = evalDirty(a);
  let fb = evalDirty(b);
  if (fa * fb > 0) return 0.04;
  let c = a;
  let fc = fa;
  for (let iter = 0; iter < 80; iter += 1) {
    if (Math.abs(fb) < 1e-11 || Math.abs(b - a) < 1e-12) return b;
    if (fa * fb > 0) {
      a = c;
      fa = fc;
    }
    if (Math.abs(fa) < Math.abs(fb)) {
      [a, b] = [b, a];
      [fa, fb] = [fb, fa];
    }
    const mid = 0.5 * (a + b);
    c = b;
    fc = fb;
    b = mid;
    fb = evalDirty(b);
  }
  return b;
}

export function buildDemandAnalysis(bids, ts, settlementDate, targetSize = 0) {
  if (!bids.length) return { points: [], epsilon: null, intercept: 0, cutoffPrice: null, cutoffYield: null };
  const periods = generateSchedule(ts);
  const f = ts.frequency;
  const sorted = [...bids].sort((a, b) => a.bidYield - b.bidYield);
  let cum = 0;
  const points = [];
  for (const b of sorted) {
    cum += b.quantity;
    const base = 1 + b.bidYield / f;
    let dirty = 0;
    for (const per of periods) {
      if (per.accrualEnd <= settlementDate) continue;
      const tau = yearFraction(settlementDate, per.accrualEnd, ts.dayCount, f);
      dirty += (per.couponAmount + per.principalAmount) * Math.pow(base, -f * tau);
    }
    points.push({ price: dirty, yield: b.bidYield, cumulativeQuantity: cum });
  }
  const valid = points.filter((p) => p.price > 0 && p.cumulativeQuantity > 0);
  let epsilon = null;
  let intercept = 0;
  if (valid.length >= 2) {
    const xs = valid.map((p) => Math.log(p.price));
    const ys = valid.map((p) => Math.log(p.cumulativeQuantity));
    const mx = xs.reduce((s, v) => s + v, 0) / xs.length;
    const my = ys.reduce((s, v) => s + v, 0) / ys.length;
    let num = 0;
    let den = 0;
    for (let i = 0; i < xs.length; i += 1) {
      num += (xs[i] - mx) * (ys[i] - my);
      den += (xs[i] - mx) * (xs[i] - mx);
    }
    if (den > 0) {
      const slope = num / den;
      epsilon = -slope;
      intercept = my - slope * mx;
    }
  }
  let cutoffPoint = points[points.length - 1];
  if (targetSize > 0) {
    const hit = points.find((p) => p.cumulativeQuantity >= targetSize);
    if (hit) cutoffPoint = hit;
  }
  return {
    points,
    epsilon,
    intercept,
    cutoffPrice: cutoffPoint.price,
    cutoffYield: cutoffPoint.yield,
  };
}

function fnv1aHash(payload) {
  let h = 0x811c9dc5;
  for (let i = 0; i < payload.length; i += 1) {
    h ^= payload.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  return `fnv1a:${(h >>> 0).toString(16).padStart(8, "0")}`;
}

export function priceBondClient(req) {
  const t0 = performance.now();
  const { termSheet: ts, marketSnapshot: mkt } = req;
  const settle = mkt.settlementDate;
  const periods = generateSchedule(ts);
  const f = ts.frequency;

  let accrued = 0;
  for (const p of periods) {
    if (settle > p.accrualStart && settle < p.accrualEnd && ts.structure !== "ZERO") {
      const exDiv = ts.exDividendDays > 0 && diffDaysIso(settle, p.paymentDate) <= ts.exDividendDays;
      accrued = exDiv
        ? -(Number(ts.faceValue) * Number(ts.couponRate) * yearFraction(settle, p.accrualEnd, ts.dayCount, f))
        : Number(ts.faceValue) * Number(ts.couponRate) * yearFraction(p.accrualStart, settle, ts.dayCount, f);
      break;
    }
  }

  const baseYtm =
    req.targetYield !== undefined
      ? req.targetYield
      : req.targetCleanPrice !== undefined
        ? solveYtmBrent(ts, periods, settle, Number(req.targetCleanPrice), accrued)
        : 0.04;
  const shockedYtm = baseYtm + mkt.parallelShiftBps / 10_000;
  const base = 1 + shockedYtm / f;

  let dirty = 0;
  let macNum = 0;
  let convNum = 0;
  const schedule = periods.map((p) => {
    const settled = p.accrualEnd <= settle;
    const exDiv = !settled && ts.exDividendDays > 0 && diffDaysIso(settle, p.paymentDate) <= ts.exDividendDays;
    const status = settled ? "SETTLED" : exDiv ? "EX-DIV" : p.isStub ? "STUB" : "ACTIVE";
    if (settled) {
      return {
        periodIndex: p.index,
        accrualStart: p.accrualStart,
        accrualEnd: p.accrualEnd,
        paymentDate: p.paymentDate,
        yearFraction: p.dcf,
        couponAmount: p.couponAmount.toFixed(4),
        principalAmount: p.principalAmount.toFixed(4),
        discountFactor: 0,
        presentValue: "0.0000",
        status,
      };
    }
    const amt = exDiv ? p.principalAmount : p.couponAmount + p.principalAmount;
    const tau = yearFraction(settle, p.accrualEnd, ts.dayCount, f);
    const df = Math.pow(base, -f * tau);
    const pv = amt * df;
    dirty += pv;
    macNum += tau * pv;
    convNum += pv * tau * (tau + 1 / f);
    return {
      periodIndex: p.index,
      accrualStart: p.accrualStart,
      accrualEnd: p.accrualEnd,
      paymentDate: p.paymentDate,
      yearFraction: p.dcf,
      couponAmount: p.couponAmount.toFixed(4),
      principalAmount: p.principalAmount.toFixed(4),
      discountFactor: df,
      presentValue: pv.toFixed(4),
      status,
    };
  });

  const clean = dirty - accrued;
  const macDur = dirty > 0 ? macNum / dirty : 0;
  const modDur = macDur / (1 + shockedYtm / f);
  const conv = dirty > 0 ? convNum / (dirty * Math.pow(1 + shockedYtm / f, 2)) : 0;
  const dv01 = (dirty * modDur) / 10_000;
  const demand = req.bids ? buildDemandAnalysis(req.bids, ts, settle, req.targetSize || 0) : null;
  const latencyUs = Math.max(1, Math.round((performance.now() - t0) * 1000));

  return {
    cleanPrice: clean.toFixed(4),
    dirtyPrice: dirty.toFixed(4),
    accruedInterest: accrued.toFixed(4),
    ytm: shockedYtm,
    macaulayDuration: macDur,
    modifiedDuration: modDur,
    convexity: conv,
    dv01: dv01.toFixed(6),
    elasticityEpsilon: demand ? demand.epsilon : null,
    demandAnalysis: demand,
    latencyUs,
    determinismHash: fnv1aHash(JSON.stringify({ ts, settle, ytm: shockedYtm.toFixed(10) })),
    schedule,
  };
}

/**
 * Deterministic client-side fixed-income pricing, schedule, Brent YTM, and elasticity engine.
 */

import type {
  BusinessDayConvention,
  CashFlowStatus,
  DayCountConvention,
  IBidLevel,
  IBondTermSheet,
  ICashFlow,
  ICurveNode,
  IPricingRequest,
  IPricingResult,
} from "./types";

const US_FEDERAL_HOLIDAYS = new Set<string>([
  "2025-01-01", "2025-01-20", "2025-02-17", "2025-05-26", "2025-06-19",
  "2025-07-04", "2025-09-01", "2025-10-13", "2025-11-11", "2025-11-27", "2025-12-25",
  "2026-01-01", "2026-01-19", "2026-02-16", "2026-05-25", "2026-06-19",
  "2026-07-03", "2026-09-07", "2026-10-12", "2026-11-11", "2026-11-26", "2026-12-25",
]);

function parseUtcDate(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}

function formatUtcDate(dt: Date): string {
  return dt.toISOString().slice(0, 10);
}

function diffDays(startIso: string, endIso: string): number {
  return Math.round((parseUtcDate(endIso).getTime() - parseUtcDate(startIso).getTime()) / 86_400_000);
}

function addDays(iso: string, days: number): string {
  const dt = parseUtcDate(iso);
  dt.setUTCDate(dt.getUTCDate() + days);
  return formatUtcDate(dt);
}

function isLeapYear(year: number): boolean {
  return (year % 4 === 0 && year % 100 !== 0) || year % 400 === 0;
}

function isLastDayOfFeb(dt: Date): boolean {
  const m = dt.getUTCMonth() + 1;
  const d = dt.getUTCDate();
  const y = dt.getUTCFullYear();
  return m === 2 && (d === 29 || (d === 28 && !isLeapYear(y)));
}

function addMonths(anchorIso: string, months: number, eom: boolean): string {
  const anchor = parseUtcDate(anchorIso);
  const y = anchor.getUTCFullYear();
  const m = anchor.getUTCMonth();
  const d = anchor.getUTCDate();
  const totalMonths = y * 12 + m + months;
  const ty = Math.floor(totalMonths / 12);
  const tm = ((totalMonths % 12) + 12) % 12;
  const lastDay = new Date(Date.UTC(ty, tm + 1, 0)).getUTCDate();
  const day = eom && d === new Date(Date.UTC(y, m + 1, 0)).getUTCDate() ? lastDay : Math.min(d, lastDay);
  return formatUtcDate(new Date(Date.UTC(ty, tm, day)));
}

function isBusinessDay(iso: string, calendar: "WEEKENDS" | "US_FEDERAL"): boolean {
  const dow = parseUtcDate(iso).getUTCDay();
  if (dow === 0 || dow === 6) return false;
  if (calendar === "US_FEDERAL" && US_FEDERAL_HOLIDAYS.has(iso)) return false;
  return true;
}

function adjustDate(
  iso: string,
  bdc: BusinessDayConvention,
  calendar: "WEEKENDS" | "US_FEDERAL",
): string {
  if (bdc === "UNADJUSTED" || isBusinessDay(iso, calendar)) return iso;
  const origMonth = parseUtcDate(iso).getUTCMonth();
  if (bdc === "PRECEDING") {
    let cur = addDays(iso, -1);
    while (!isBusinessDay(cur, calendar)) cur = addDays(cur, -1);
    return cur;
  }
  let cur = addDays(iso, 1);
  while (!isBusinessDay(cur, calendar)) cur = addDays(cur, 1);
  if (bdc === "MODIFIED_FOLLOWING" && parseUtcDate(cur).getUTCMonth() !== origMonth) {
    cur = addDays(iso, -1);
    while (!isBusinessDay(cur, calendar)) cur = addDays(cur, -1);
  }
  return cur;
}

export function yearFraction(
  startIso: string,
  endIso: string,
  convention: DayCountConvention,
  frequency = 2,
): number {
  if (startIso >= endIso) return 0;
  const s = parseUtcDate(startIso);
  const e = parseUtcDate(endIso);
  const actDays = diffDays(startIso, endIso);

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
      if (ys < ye) total += diffDays(ys, ye) / (isLeapYear(yr) ? 366 : 365);
    }
    return total;
  }
  const nominalDays = 365 / frequency;
  return actDays / (frequency * nominalDays);
}

interface RawPeriod {
  readonly index: number;
  readonly accrualStart: string;
  readonly accrualEnd: string;
  readonly paymentDate: string;
  readonly dcf: number;
  readonly couponAmount: number;
  readonly principalAmount: number;
  readonly isStub: boolean;
}

export function generateSchedule(ts: IBondTermSheet): readonly RawPeriod[] {
  const stepMonths = 12 / ts.frequency;
  const startDate = ts.datedDate || ts.issueDate;
  const boundaries: string[] = [startDate];

  if (ts.firstStubDate && ts.firstStubDate > startDate && ts.firstStubDate < ts.maturityDate) {
    boundaries.push(ts.firstStubDate);
  }
  const endAnchor = ts.lastStubDate && ts.lastStubDate < ts.maturityDate ? ts.lastStubDate : ts.maturityDate;
  const anchorStart = boundaries[boundaries.length - 1];
  let k = 1;
  while (true) {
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
  const nominalMonths = stepMonths * 28;

  return boundaries.slice(0, -1).map((aStart, idx) => {
    const aEnd = boundaries[idx + 1];
    const pDate = adjustDate(aEnd, ts.businessDay, ts.calendar);
    const dcf = yearFraction(aStart, aEnd, ts.dayCount, ts.frequency);
    const days = diffDays(aStart, aEnd);
    const isStub = Math.abs(days - nominalMonths * 1.08) > 10 && Math.abs(days - 365 / ts.frequency) > 6;
    const cpn = face * coupon * dcf;
    const prin = idx === boundaries.length - 2 ? redemption : 0;
    return {
      index: idx + 1,
      accrualStart: aStart,
      accrualEnd: aEnd,
      paymentDate: pDate,
      dcf,
      couponAmount: cpn,
      principalAmount: prin,
      isStub,
    };
  });
}

export function interpolateZeroRate(curve: readonly ICurveNode[], tenorYears: number): number {
  if (!curve.length) return 0;
  if (tenorYears <= curve[0].tenorYears) return curve[0].zeroRate;
  const last = curve[curve.length - 1];
  if (tenorYears >= last.tenorYears) return last.zeroRate;
  for (let i = 0; i < curve.length - 1; i += 1) {
    const a = curve[i];
    const b = curve[i + 1];
    if (tenorYears >= a.tenorYears && tenorYears <= b.tenorYears) {
      const w = (tenorYears - a.tenorYears) / (b.tenorYears - a.tenorYears);
      return a.zeroRate + w * (b.zeroRate - a.zeroRate);
    }
  }
  return last.zeroRate;
}

export function solveYtmBrent(
  ts: IBondTermSheet,
  periods: readonly RawPeriod[],
  settlementDate: string,
  targetCleanPrice: number,
  accrued: number,
): number {
  const targetDirty = targetCleanPrice + accrued;
  const f = ts.frequency;
  const evalDirty = (y: number): number => {
    const base = 1 + y / f;
    let pv = 0;
    for (const p of periods) {
      if (p.accrualEnd <= settlementDate) continue;
      const exDiv = ts.exDividendDays > 0 && diffDays(settlementDate, p.paymentDate) <= ts.exDividendDays;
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

export function computeElasticity(bids: readonly IBidLevel[], ts: IBondTermSheet, settlementDate: string): number | null {
  if (bids.length < 2) return null;
  const periods = generateSchedule(ts);
  const f = ts.frequency;
  const sorted = [...bids].sort((x, y) => x.bidYield - y.bidYield);
  let cum = 0;
  const pts: { p: number; q: number }[] = [];
  for (const b of sorted) {
    cum += b.quantity;
    const base = 1 + b.bidYield / f;
    let dirty = 0;
    for (const per of periods) {
      if (per.accrualEnd <= settlementDate) continue;
      const tau = yearFraction(settlementDate, per.accrualEnd, ts.dayCount, f);
      dirty += (per.couponAmount + per.principalAmount) * Math.pow(base, -f * tau);
    }
    if (dirty > 0 && cum > 0) pts.push({ p: dirty, q: cum });
  }
  if (pts.length < 2) return null;
  const xs = pts.map((pt) => Math.log(pt.p));
  const ys = pts.map((pt) => Math.log(pt.q));
  const mx = xs.reduce((s, v) => s + v, 0) / xs.length;
  const my = ys.reduce((s, v) => s + v, 0) / ys.length;
  let num = 0;
  let den = 0;
  for (let i = 0; i < xs.length; i += 1) {
    num += (xs[i] - mx) * (ys[i] - my);
    den += (xs[i] - mx) * (xs[i] - mx);
  }
  return den === 0 ? null : -(num / den);
}

function fnv1aHash(payload: string): string {
  let h = 0x811c9dc5;
  for (let i = 0; i < payload.length; i += 1) {
    h ^= payload.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  return `fnv1a:${(h >>> 0).toString(16).padStart(8, "0")}`;
}

export function priceBondClient(req: IPricingRequest): IPricingResult {
  const t0 = performance.now();
  const { termSheet: ts, marketSnapshot: mkt } = req;
  const settle = mkt.settlementDate;
  const periods = generateSchedule(ts);
  const f = ts.frequency;

  let accrued = 0;
  for (const p of periods) {
    if (settle > p.accrualStart && settle < p.accrualEnd && ts.structure !== "ZERO") {
      const exDiv = ts.exDividendDays > 0 && diffDays(settle, p.paymentDate) <= ts.exDividendDays;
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
  const schedule: ICashFlow[] = periods.map((p) => {
    const settled = p.accrualEnd <= settle;
    const exDiv = !settled && ts.exDividendDays > 0 && diffDays(settle, p.paymentDate) <= ts.exDividendDays;
    const status: CashFlowStatus = settled ? "SETTLED" : exDiv ? "EX-DIV" : p.isStub ? "STUB" : "ACTIVE";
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
  const epsilon = req.bids ? computeElasticity(req.bids, ts, settle) : null;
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
    elasticityEpsilon: epsilon,
    latencyUs,
    determinismHash: fnv1aHash(JSON.stringify({ ts, settle, ytm: shockedYtm.toFixed(10) })),
    schedule,
  };
}

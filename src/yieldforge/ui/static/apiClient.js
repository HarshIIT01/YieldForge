/**
 * Browser ES6 frontend-to-engine REST integration client (mirrors ui/ts/apiClient.ts).
 */

export function toApiTermSheet(ts) {
  return {
    external_ref: ts.isin || null,
    face_value: String(ts.faceValue),
    coupon_rate: String(ts.couponRate),
    structure: ts.structure,
    frequency: Number(ts.frequency),
    day_count: ts.dayCount,
    business_day: ts.businessDay,
    calendar: ts.calendar,
    end_of_month: Boolean(ts.endOfMonth),
    issue_date: ts.datedDate || ts.issueDate,
    first_coupon_date: ts.firstStubDate || null,
    maturity_date: ts.maturityDate,
    stub: ts.stubRule || "SHORT_FIRST",
    redemption_pct: String(ts.redemptionPct || "100"),
    ex_coupon_days: Number(ts.exDividendDays || 0),
  };
}

export class YieldForgeApiClient {
  constructor(baseUrl = "", apiKey = "") {
    this.baseUrl = baseUrl;
    this.apiKey = apiKey;
  }

  setApiKey(key) {
    this.apiKey = (key || "").trim();
  }

  async request(path, init = {}) {
    const headers = { ...(init.headers || {}) };
    if (this.apiKey) headers["X-API-Key"] = this.apiKey;
    const res = await fetch(`${this.baseUrl}${path}`, { ...init, headers });
    const data = await res.json();
    if (!res.ok) {
      const err = data.error;
      throw new Error(err ? `${err.code}: ${err.message}` : JSON.stringify(data));
    }
    return data;
  }

  health() {
    return this.request("/health");
  }

  priceYield(ts, mkt, yieldDecimal) {
    return this.request("/v1/price", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        term_sheet: toApiTermSheet(ts),
        settlement_date: mkt.settlementDate,
        yield: yieldDecimal.toFixed(10),
      }),
    });
  }

  solveYield(ts, mkt, cleanPrice) {
    return this.request("/v1/yield", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        term_sheet: toApiTermSheet(ts),
        settlement_date: mkt.settlementDate,
        clean_price: String(cleanPrice),
      }),
    });
  }

  demandElasticity(ts, mkt, bids, targetSize) {
    return this.request("/v1/demand/elasticity", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        term_sheet: toApiTermSheet(ts),
        settlement_date: mkt.settlementDate,
        bids: bids.map((b) => ({ bid_yield: String(b.bidYield), quantity: String(b.quantity) })),
        target_size: String(targetSize),
        n_bootstrap: 200,
      }),
    });
  }

  batchCsv(csvText, engine = "fast", workers = 1) {
    return this.request(`/v1/batch/csv?engine=${engine}&workers=${workers}`, {
      method: "POST",
      headers: { "Content-Type": "text/csv" },
      body: csvText,
    });
  }
}

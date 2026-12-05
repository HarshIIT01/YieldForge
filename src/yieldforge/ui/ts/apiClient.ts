/**
 * Typed frontend-to-engine REST integration client for YieldForge FastAPI (/v1/*).
 */

import type { IBidLevel, IBondTermSheet, IMarketSnapshot } from "./types";

export interface ApiTermSheetPayload {
  readonly external_ref: string | null;
  readonly face_value: string;
  readonly coupon_rate: string;
  readonly structure: "FIXED" | "ZERO";
  readonly frequency: number;
  readonly day_count: string;
  readonly business_day: string;
  readonly calendar: string;
  readonly end_of_month: boolean;
  readonly issue_date: string;
  readonly first_coupon_date: string | null;
  readonly maturity_date: string;
  readonly stub: string;
  readonly redemption_pct: string;
  readonly ex_coupon_days: number;
}

export function toApiTermSheet(ts: IBondTermSheet): ApiTermSheetPayload {
  return {
    external_ref: ts.isin,
    face_value: ts.faceValue,
    coupon_rate: ts.couponRate,
    structure: ts.structure,
    frequency: ts.frequency,
    day_count: ts.dayCount,
    business_day: ts.businessDay,
    calendar: ts.calendar,
    end_of_month: ts.endOfMonth,
    issue_date: ts.datedDate || ts.issueDate,
    first_coupon_date: ts.firstStubDate || null,
    maturity_date: ts.maturityDate,
    stub: ts.stubRule,
    redemption_pct: ts.redemptionPct,
    ex_coupon_days: ts.exDividendDays,
  };
}

export class YieldForgeApiClient {
  private readonly baseUrl: string;
  private apiKey: string;

  constructor(baseUrl = "", apiKey = "") {
    this.baseUrl = baseUrl;
    this.apiKey = apiKey;
  }

  setApiKey(key: string): void {
    this.apiKey = key.trim();
  }

  private async request<T>(path: string, init?: RequestInit): Promise<T> {
    const headers: Record<string, string> = {
      ...(init?.headers as Record<string, string> | undefined),
    };
    if (this.apiKey) headers["X-API-Key"] = this.apiKey;
    const res = await fetch(`${this.baseUrl}${path}`, { ...init, headers });
    const data = (await res.json()) as Record<string, unknown>;
    if (!res.ok) {
      const err = data.error as { code?: string; message?: string } | undefined;
      throw new Error(err ? `${err.code}: ${err.message}` : JSON.stringify(data));
    }
    return data as T;
  }

  health(): Promise<{ status: string; version: string; commit: string }> {
    return this.request("/health");
  }

  priceYield(ts: IBondTermSheet, mkt: IMarketSnapshot, yieldDecimal: number): Promise<Record<string, unknown>> {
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

  solveYield(ts: IBondTermSheet, mkt: IMarketSnapshot, cleanPrice: string): Promise<Record<string, unknown>> {
    return this.request("/v1/yield", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        term_sheet: toApiTermSheet(ts),
        settlement_date: mkt.settlementDate,
        clean_price: cleanPrice,
      }),
    });
  }

  demandElasticity(
    ts: IBondTermSheet,
    mkt: IMarketSnapshot,
    bids: readonly IBidLevel[],
    targetSize: string,
  ): Promise<Record<string, unknown>> {
    return this.request("/v1/demand/elasticity", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        term_sheet: toApiTermSheet(ts),
        settlement_date: mkt.settlementDate,
        bids: bids.map((b) => ({ bid_yield: String(b.bidYield), quantity: String(b.quantity) })),
        target_size: targetSize,
        n_bootstrap: 200,
      }),
    });
  }
}

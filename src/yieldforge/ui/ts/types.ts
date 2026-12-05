/**
 * Strict immutable TypeScript contracts for the YieldForge Fixed-Income Terminal.
 * Currency, coupon, and price quantities use fixed-point decimal strings;
 * analytical risk/curve metrics use IEEE-754 numbers.
 */

export type DayCountConvention =
  | "ACT_360"
  | "ACT_365F"
  | "ACT_ACT_ISDA"
  | "ACT_ACT_ICMA"
  | "THIRTY_360_US"
  | "THIRTY_360_BOND"
  | "THIRTY_E_30";

export type BusinessDayConvention =
  | "FOLLOWING"
  | "MODIFIED_FOLLOWING"
  | "PRECEDING"
  | "UNADJUSTED";

export type CouponFrequency = 1 | 2 | 4 | 12;

export type BondStructure = "FIXED" | "ZERO";

export type StubRule = "SHORT_FIRST" | "LONG_FIRST" | "SHORT_LAST" | "LONG_LAST";

export type CashFlowStatus = "SETTLED" | "EX-DIV" | "STUB" | "ACTIVE";

export interface IBondTermSheet {
  readonly isin: string;
  readonly faceValue: string;
  readonly couponRate: string;
  readonly structure: BondStructure;
  readonly frequency: CouponFrequency;
  readonly dayCount: DayCountConvention;
  readonly businessDay: BusinessDayConvention;
  readonly calendar: "WEEKENDS" | "US_FEDERAL";
  readonly endOfMonth: boolean;
  readonly issueDate: string;
  readonly datedDate: string;
  readonly maturityDate: string;
  readonly firstStubDate: string | null;
  readonly lastStubDate: string | null;
  readonly stubRule: StubRule;
  readonly redemptionPct: string;
  readonly exDividendDays: number;
}

export interface ICurveNode {
  readonly tenorYears: number;
  readonly zeroRate: number;
}

export interface IMarketSnapshot {
  readonly snapshotId: string;
  readonly valuationDate: string;
  readonly settlementDate: string;
  readonly curveId: string;
  readonly curvePoints: readonly ICurveNode[];
  readonly parallelShiftBps: number;
}

export interface ICashFlow {
  readonly periodIndex: number;
  readonly accrualStart: string;
  readonly accrualEnd: string;
  readonly paymentDate: string;
  readonly yearFraction: number;
  readonly couponAmount: string;
  readonly principalAmount: string;
  readonly discountFactor: number;
  readonly presentValue: string;
  readonly status: CashFlowStatus;
}

export interface IBidLevel {
  readonly bidYield: number;
  readonly quantity: number;
}

export interface IPricingRequest {
  readonly termSheet: IBondTermSheet;
  readonly marketSnapshot: IMarketSnapshot;
  readonly targetYield?: number;
  readonly targetCleanPrice?: string;
  readonly bids?: readonly IBidLevel[];
}

export interface IPricingResult {
  readonly cleanPrice: string;
  readonly dirtyPrice: string;
  readonly accruedInterest: string;
  readonly ytm: number;
  readonly macaulayDuration: number;
  readonly modifiedDuration: number;
  readonly convexity: number;
  readonly dv01: string;
  readonly elasticityEpsilon: number | null;
  readonly latencyUs: number;
  readonly determinismHash: string;
  readonly schedule: readonly ICashFlow[];
}

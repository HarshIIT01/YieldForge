# Public Market Data Provenance

All datasets in `data/sample/` are sourced from official U.S. government open-data publications:

1. **`bonds.csv` (148 U.S. Treasury Notes & Bonds):** Retrieved from the U.S. Department of the Treasury Fiscal Data Auctions API (`https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/auctions_query`), containing real CUSIPs, issue dates, maturity dates, coupon rates (`int_rate`), and auction high yields (`high_yield`) for securities issued 2023–2025 and maturing after `2026-02-02`.
2. **`curve.csv` (2025-12-31 U.S. Treasury Yield Curve):** Retrieved from `home.treasury.gov` Daily Treasury Par Yield Curve Rates (`12/31/2025`), converted from semi-annual par yields to continuously compounded zero rates.
3. **`bidbook.csv` (U.S. Treasury Auction Tranches, CUSIP `91282CPH8`):** Derived from the published Fiscal Data auction summary (`low_yield`, `avg_med_yield`, `high_yield` paired with `direct_bidder_tendered`, `indirect_bidder_tendered`, and `primary_dealer_tendered` amounts). Individual investor-level bid tickets are not publicly disclosed by the Treasury.
4. **`holidays_sample.csv` (2025–2026 U.S. Federal Holidays):** Official holiday dates published by the U.S. Office of Personnel Management (`opm.gov`).

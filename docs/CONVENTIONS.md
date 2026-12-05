# CONVENTIONS.md — YieldForge Financial & Date Conventions

All rules in this document govern `dates/`, `pricing/`, and `curves/`. Never guess or silently alter a convention; changes require an ADR in `docs/DECISIONS_LOG.md`.

---

## 1. Day-Count Conventions (`dates/daycount.py`)

For start date $d_1 = (Y_1, M_1, D_1)$ and end date $d_2 = (Y_2, M_2, D_2)$ with $d_1 \le d_2$:

1. **`ACT_365F` (Actual/365 Fixed):**
   $$\text{DCF}(d_1, d_2) = \frac{(d_2 - d_1).\text{days}}{365}$$

2. **`ACT_360` (Actual/360):**
   $$\text{DCF}(d_1, d_2) = \frac{(d_2 - d_1).\text{days}}{360}$$

3. **`THIRTY_360_BOND` (ISDA 30/360 Bond Basis):**
   - Let $D_1' = \min(D_1, 30)$.
   - Let $D_2' = 30$ if $D_2 = 31$ and $D_1' = 30$, else $D_2$.
   - $$\text{DCF}(d_1, d_2) = \frac{360(Y_2 - Y_1) + 30(M_2 - M_1) + (D_2' - D_1')}{360}$$
   *(Note: US-NASD February EOM rule is not implemented; documented limitation per ADR-011.)*

4. **`THIRTY_E_360` (30E/360 Eurobond Basis):**
   - Let $D_1' = \min(D_1, 30)$ and $D_2' = \min(D_2, 30)$.
   - $$\text{DCF}(d_1, d_2) = \frac{360(Y_2 - Y_1) + 30(M_2 - M_1) + (D_2' - D_1')}{360}$$

5. **`ACT_ACT_ISDA` (Actual/Actual ISDA):**
   - Split $[d_1, d_2)$ by calendar year boundaries. For each calendar year $y$ overlapped:
     $$\text{DCF}(d_1, d_2) = \sum_{y} \frac{\text{days\_in\_year}(d_1, d_2, y)}{\text{year\_length}(y)}$$
     where $\text{year\_length}(y) = 366$ if $y$ is a leap year, else $365$.

6. **`ACT_ACT_ICMA` (Actual/Actual ICMA — PROPOSED ADR-022):**
   Requires coupon frequency $f \in \{1, 2, 4, 12\}$ (months per period $m = 12 / f$) and the unadjusted accrual period $[p_{\text{start}}, p_{\text{end}}]$ (plus stub/EOM metadata when $[p_{\text{start}}, p_{\text{end}}]$ is a stub).
   - **Regular period:** When $p_{\text{end}} = \text{add\_months}(p_{\text{start}}, m, \text{eom})$:
     $$\text{DCF}(t_1, t_2; [p_{\text{start}}, p_{\text{end}}]) = \frac{(t_2 - t_1).\text{days}}{f \cdot (p_{\text{end}} - p_{\text{start}}).\text{days}}$$
     For the full regular period ($t_1 = p_{\text{start}}, t_2 = p_{\text{end}}$), this equals $1 / f$ exactly.
   - **Stub periods (quasi-coupon reference periods):**
     - All quasi-coupon boundaries $q_i$ are **unadjusted** dates stepping by $m = 12/f$ months while honoring `end_of_month`.
     - **First stub (`SHORT_FIRST` / `LONG_FIRST`):** Step **backward** from $p_{\text{end}}$ in $m$-month steps to generate $q_k = p_{\text{end}}, q_{k-1}, \dots, q_0$ until $q_0 \le p_{\text{start}}$.
       - *Short first stub* ($k=1$, $q_0 < p_{\text{start}} < q_1 = p_{\text{end}}$): single quasi-coupon reference period $[q_0, q_1]$; $\text{DCF}(t_1, t_2) = \frac{(t_2 - t_1).\text{days}}{f \cdot (q_1 - q_0).\text{days}}$.
       - *Long first stub* ($k \ge 2$, e.g. $q_0 \le p_{\text{start}} < q_1 < q_2 = p_{\text{end}}$): sum over each quasi-coupon period $[q_i, q_{i+1}]$ overlapping $(t_1, t_2)$:
         $$\text{DCF}(t_1, t_2) = \sum_{i=0}^{k-1} \frac{\max(0, (\min(t_2, q_{i+1}) - \max(t_1, q_i)).\text{days})}{f \cdot (q_{i+1} - q_i).\text{days}}$$
     - **Last stub (`SHORT_LAST` / `LONG_LAST`):** Step **forward** from $p_{\text{start}}$ in $m$-month steps to generate $q_0 = p_{\text{start}}, q_1, \dots, q_k$ until $q_k \ge p_{\text{end}}$.
       - *Short last stub* ($k=1$, $q_0 = p_{\text{start}} < p_{\text{end}} < q_1$): single quasi-coupon reference period $[q_0, q_1]$.
       - *Long last stub* ($k \ge 2$, e.g. $q_0 = p_{\text{start}} < q_1 < p_{\text{end}} \le q_2$): sum over each quasi-coupon period $[q_i, q_{i+1}]$ overlapping $(t_1, t_2)$ using the same formula above.

---

## 2. Business-Day Conventions (`dates/business_day.py`)

A business day is a Monday–Friday date not in the calendar's holiday set.
- `UNADJUSTED`: return date unchanged.
- `FOLLOWING`: advance forward 1 day at a time until a business day is reached.
- `PRECEDING`: step backward 1 day at a time until a business day is reached.
- `MODIFIED_FOLLOWING`: apply `FOLLOWING`; if the resulting month differs from the original date's month, apply `PRECEDING` instead.

---

## 3. End-of-Month (EOM) & Schedule Generation (`dates/eom.py`, `dates/schedule.py`)

- **EOM rule:** If `end_of_month=True` and the anchor date is the last calendar day of its month, stepping by $m$ months lands on the last calendar day of the target month. Otherwise, clamp to the target month's last day only if the anchor day exceeds it.
- **Unadjusted vs. adjusted dates:**
  - `accrual_start` and `accrual_end` are **unadjusted** schedule dates; `payment_date` is `adjust(accrual_end, business_day, calendar)`.
  - First period starts at `issue_date`; last `accrual_end` equals `maturity_date`; `payment_date` of the last period is `adjust(maturity_date, business_day, calendar)`.
- **Backward vs. explicit first coupon:**
  - Without `first_coupon_date`: step backward from `maturity_date` by $m$ months until reaching/passing `issue_date`. If `issue_date` is not aligned with the grid:
    - `SHORT_FIRST`: first period is `[issue_date, grid_date_1]`.
    - `LONG_FIRST`: merge `[issue_date, grid_date_1]` and `[grid_date_1, grid_date_2]` into `[issue_date, grid_date_2]`.
    - `SHORT_LAST` / `LONG_LAST` without `first_coupon_date`: step forward from `issue_date` by $m$ months until reaching/passing `maturity_date`, applying short/long stub at the maturity end.
  - With `first_coupon_date`: first period is `[issue_date, first_coupon_date]`, and remaining periods step backward from `maturity_date` to `first_coupon_date` (or forward if `SHORT_LAST`/`LONG_LAST` is specified and `first_coupon_date` aligns with `issue_date`).

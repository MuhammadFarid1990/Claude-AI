# FRED series glossary

For each indicator: FRED id, units, frequency, revision behavior, and when to
use it instead of a near substitute. Check units and dates with series_info
before charting; FRED is the authority if this file disagrees.

## Labor market

- UNRATE: civilian unemployment rate. Percent, monthly, seasonally adjusted,
  from 1948. Revisions are small (seasonal factors are revised each January).
  The default unemployment measure. Use UNRATE, not UNRATENSA (not seasonally
  adjusted), for comparisons across months.
- U6RATE: unemployment plus marginally attached and part-time for economic
  reasons. Percent, monthly, SA, from 1994 only, so it cannot cover episodes
  before 1994. Use UNRATE for longer comparisons.
- PAYEMS: total nonfarm payroll employment. Thousands of persons, monthly, SA,
  from 1939. Revised in the two following months and benchmarked each year, so
  recent months can move. Use for job growth (monthly change) rather than the
  rate of unemployment.
- ICSA: initial unemployment insurance claims. Number, weekly (week ending
  Saturday), SA. Earliest signal of layoffs but noisy; resample to monthly
  before comparing with monthly series.
- JTSJOL: job openings, total nonfarm (JOLTS). Level in thousands, monthly, SA,
  from December 2000 only. Cannot cover episodes before 2001.
- CIVPART: labor force participation rate. Percent, monthly, SA, from 1948.
- LNS12300060: employment-population ratio, ages 25-54. Percent, monthly, SA.
  Less affected by aging than CIVPART or the overall ratio (EMRATIO).
- SAHMREALTIME: Sahm rule recession indicator computed with real-time data.
  Percentage points, monthly. Signals at 0.50.
- NROU: CBO estimate of the noncyclical rate of unemployment. Percent,
  quarterly. Revised whenever CBO updates its projections.

## Inflation

- CPIAUCSL: CPI for all urban consumers, all items. Index 1982-1984=100,
  monthly, SA. Headline CPI. Compute inflation as the 12-month percent change.
- CPILFESL: CPI less food and energy ("core CPI"). Index 1982-1984=100,
  monthly, SA, from 1957. The usual answer to "core inflation" in news coverage.
  Not revised except for seasonal factors.
- PCEPI: PCE price index, headline. Index 2017=100, monthly, SA. Revised with
  the national accounts.
- PCEPILFE: PCE price index excluding food and energy ("core PCE"). Index
  2017=100, monthly, SA, from 1959. The Fed's 2% target is stated in terms of
  PCE inflation; prefer core PCE when the question is about the Fed's view.
  Revised with the national accounts, so recent values can change.
- Both index series must be transformed (12-month percent change) before
  being called inflation. Label the chart "Percent change from year ago".

## Policy rates and markets

- FEDFUNDS: effective federal funds rate. Percent, monthly average, from 1954.
  Not revised. Use for long monthly comparisons.
- DFF: effective federal funds rate. Percent, daily (7-day), from 1954. Use for
  the latest reading; resample to monthly for comparisons with monthly data.
- DFEDTARU and DFEDTARL: upper and lower bound of the target range. Percent,
  daily, from 2008-12-16 only.
- DFEDTAR: federal funds target (single rate). Percent, daily, 1982-09-27 to
  2008-12-15.
- DGS10 and DGS2: 10-year and 2-year Treasury constant maturity yields.
  Percent, daily. Monthly versions: GS10, GS2.
- T10Y2Y: 10-year minus 2-year Treasury spread. Percent, daily, from 1976.
  T10Y3M: 10-year minus 3-month spread, from 1982.
- DFII10: 10-year TIPS yield (real). Percent, daily, from 2003.

## Activity

- GDPC1: real GDP. Billions of chained 2017 dollars, quarterly, seasonally
  adjusted annual rate. Revised heavily (advance, second, third estimates, then
  annual and comprehensive revisions). Quarterly: it cannot be aligned to a
  monthly frequency without inventing values.
- INDPRO: industrial production index. Index 2017=100, monthly, SA.
- USREC: NBER recession indicator. 1 or 0, monthly.

<!-- TODO: FEDTARMDLR (FOMC longer-run median fed funds projection) is believed
to exist on FRED; confirm id and units with series_info before relying on it. -->

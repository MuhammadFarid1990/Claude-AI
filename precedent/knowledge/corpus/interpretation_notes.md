# Notes on interpretation

## Lags between policy and the labor market

- Monetary policy acts with "long and variable lags" (Milton Friedman's
  phrase). A common rule of thumb is that the peak effect of a rate change on
  activity and unemployment arrives roughly 12 to 24 months later. Estimates
  vary widely across studies and episodes, so state the lag as a range.
- Unemployment typically keeps falling, or stays near its low, during the early
  part of a hiking cycle. Hiking cycles start when the labor market is strong.
- In past cycles unemployment has often bottomed near the end of the hiking
  cycle or shortly after, then risen, sometimes into recession (2006-2007 led
  into the 2007-2009 recession) and sometimes not (1994-1995 was a "soft
  landing").
- Use a window of at least 24 months after the first hike, and preferably 36,
  to see the labor market response. Use 12 months before the first hike for
  context.

## Is policy restrictive?

- A common approach compares the real policy rate (nominal fed funds minus
  inflation) with an estimate of the neutral real rate (r-star). Policy is
  called restrictive when the real rate is above neutral.
- Measure inflation with core PCE (PCEPILFE, 12-month percent change), or a
  measure of expected inflation. Using realized inflation is a simplification;
  say so.
- Neutral-rate estimates are model-based, uncertain, and move over time. The
  FOMC's longer-run median projection of the nominal funds rate is one public
  reference. <!-- TODO: confirm the FRED id for the longer-run projection
  (believed to be FEDTARMDLR) before citing it. -->
- Do not claim a precise neutral rate. Report the real rate and the range of
  common estimates as uncertainty.

## Comparing labor markets across episodes

- Compare levels (unemployment rate, participation, openings) and momentum
  (3-month average payroll growth, the change in unemployment over 12 months).
- JOLTS data (JTSJOL) start in December 2000 and cannot be used for episodes
  before 2001.
- The population has aged since the 2000s, which lowers overall participation.
  The prime-age employment-population ratio (LNS12300060) is cleaner for
  comparisons across decades.

## Core inflation

- Core excludes food and energy because they are volatile, not because they
  are unimportant.
- Report the 12-month percent change, and if relevant a 3-month or 6-month
  annualized rate to show momentum.
- Core CPI (CPILFESL) usually runs above core PCE (PCEPILFE), partly because
  shelter has a larger weight in CPI.

## Revisions and data vintages

- Payrolls, GDP and PCE prices are revised; the unemployment rate and CPI are
  revised little. Cite the observation date (as_of) and note that recent
  readings of revised series can change.

## Yield curve inversions

- The 10-year minus 2-year Treasury spread (T10Y2Y) is negative, or
  "inverted", when short-term yields are above long-term yields. That usually
  means markets expect the Fed to cut rates later.
- Inversions have preceded each US recession since the late 1970s. The lead
  time has varied widely, commonly from roughly six months to two years, so an
  inversion does not date a recession.
- There have been false or early signals: a brief inversion in 1998 was not
  followed by a recession. The inversion that began in mid-2022 lasted about two
  years, longer than earlier ones. <!-- TODO: check nber.org for any recession
  dated after the 2022-2024 inversion before drawing a conclusion from it. -->
- Read the spread as a historical warning sign, not a forecast. Shade NBER
  recessions (USREC) on the chart to show the precedent.

## Reading payroll growth

- The monthly change in payrolls (first difference of PAYEMS) is noisy and is
  revised in each of the next two months and again in an annual benchmark. One
  month says little; use a three-month average.
- The monthly gain needed to keep unemployment steady (the "breakeven") depends
  on population and labor-force growth, including immigration, so estimates
  differ and change over time. <!-- TODO: add a sourced breakeven range instead
  of a single number. -->
- Several consecutive months of falling payrolls have occurred mainly around
  recessions; a single negative month can come from strikes, weather or
  revisions.

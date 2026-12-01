# Federal Reserve hiking cycles (federal funds target)

Dates are FOMC decision dates. Start = first increase of the cycle, end = last
increase. Levels are the federal funds target (a single rate before December
2008, a target range since). Use these start dates as event_dates for
event_window when a question asks about rate-hike cycles.

## The last three hiking cycles (most recent first)

- 2022-2023 cycle: start 2022-03-16, end 2023-07-26. Target range raised from
  0-0.25% to 5.25-5.50% in 11 increases, including four 75 basis point moves in
  2022 (June, July, September, November).
- 2015-2018 cycle: start 2015-12-16, end 2018-12-19. Target range raised from
  0-0.25% to 2.25-2.50% in 9 increases of 25 basis points. The cycle was slow:
  one hike in 2015, one in 2016, three in 2017, four in 2018.
- 2004-2006 cycle: start 2004-06-30, end 2006-06-29. Target raised from 1.00%
  to 5.25% in 17 consecutive increases of 25 basis points.

So "the last three rate-hike cycles" means event dates 2004-06-30, 2015-12-16
and 2022-03-16.

## Earlier hiking cycles

- 1999-2000 cycle: start 1999-06-30, end 2000-05-16. Target raised from 4.75%
  to 6.50% (the final move was 50 basis points).
- 1994-1995 cycle: start 1994-02-04, end 1995-02-01. Target raised from 3.00%
  to 6.00%, including a 75 basis point move on 1994-11-15.
- 1988-1989 cycle: roughly March 1988 to May 1989, funds rate from about 6.5%
  to about 9.75%. <!-- TODO: verify exact start and end dates; the Fed did not
  announce targets publicly before 1994, so dates for this cycle are inferred
  from the funds rate and differ between sources. -->

## Notes

- Before 1994 the FOMC did not announce its target, so cycle dates before 1994
  are reconstructions.
- FRED series for the target: DFEDTAR (single target, ends 2008-12-15),
  DFEDTARU and DFEDTARL (upper and lower bounds of the range, from 2008-12-16).
  For one continuous history use FEDFUNDS (monthly effective rate) or DFF
  (daily effective rate).

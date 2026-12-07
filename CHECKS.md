# WDI integrity audit: pre-registered checks (written before downloading data)

**Data:** World Bank World Development Indicators, from the bulk CSV (WDI_CSV.zip) plus the series and country metadata, snapshot 2026-12. Values are compared at their published precision.

**Classes:**
- **ERROR**: impossible.
- **LIKELY ERROR**: a recognisable error signature plus a second signal.
- **ANOMALY**: suspicious but plausibly legitimate. Never counted as an error.

Every identity check states its tolerance, and every flag records which series and source organisation are involved. WDI compiles data from many producers, so we attribute errors to the WDI record and name the stated source.

## A. Domain
- **A1** Shares of a whole above 100 or below 0: series whose unit is "% of total", "% of population", "% of females/males …", "% of children …" and similar. Excludes "% of GDP", "annual %", "% of exports", ratios and indices, which can legitimately exceed 100 (the series list is pre-built from the unit text and published with the results).
- **A2** Counts, populations and areas below 0. Life expectancy outside (0, 100]. Rates "per 1,000" outside [0, 1000].

## B. Exact identities (ERROR when beyond rounding/float tolerance; LIKELY ERROR when beyond tolerance but under 2%)
- **B1** Sex additivity for counts: X.TOTL = X.MA + X.FE (population SP.POP.TOTL, labour force, etc.; the pairs are listed explicitly).
- **B2** Shares of a whole sum to 100:
  - SP.POP.0014.TO.ZS + SP.POP.1564.TO.ZS + SP.POP.65UP.TO.ZS = 100
  - SP.URB.TOTL.IN.ZS + SP.RUR.TOTL.ZS = 100
  - employment shares by sector (SL.AGR/IND/SRV.EMPL.ZS) = 100, also by sex
  - other families listed explicitly
- **B3** Per-capita identities: NY.GDP.PCAP.CD ≈ NY.GDP.MKTP.CD / SP.POP.TOTL, and the same for the constant-price, LCU, PPP and GNI variants. Tolerance 0.5%, because WDI uses midyear population.
- **B4** Count = share × total: e.g. SP.URB.TOTL ≈ SP.URB.TOTL.IN.ZS × SP.POP.TOTL / 100 (tolerance 0.5%).
- **B5** Sex bounds for means and rates: the total lies between male and female (life expectancy, labour participation, literacy, etc.) within 1 display unit.

## C. Aggregates (regions, income groups, World)
- **C1** Additive series: the aggregate is at least the sum of the reporting members and at most the sum plus the published imputation. Flagged only when the aggregate is below the member sum, which is impossible if members are a subset (ERROR).
- **C2** Shares and rates: the aggregate lies within the member min–max when ≥ 90% of the members (population-weighted) report (ANOMALY).

## D. Time series (ANOMALY unless confirmed)
- **D1** 10ⁿ jumps that revert.
- **D2** Values frozen across many years where the source updates annually.

## Guards
- **Live re-check** of every ERROR and LIKELY ERROR flag through the API (api.worldbank.org/v2).
- **Independent hand verification** of a random sample per check against the stated original source (UN WPP, ILO, UNESCO UIS, IMF, etc.) where reachable.
- **Precision** published per check.
- **Corrections dataset** for mechanically derivable fixes.

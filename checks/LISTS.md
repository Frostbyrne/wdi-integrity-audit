# Explicit lists and implementation rules

All lists are built by `scripts/build_lists.py` from series **metadata only** (codes, names, units),
never from data values. Anything not covered by the wording of `CHECKS.md` carries a `posthoc`
column / `posthoc_note` and is reported separately.

## A1 `share_series.csv` (399 series)
Rule: a name parenthetical matches the share-of-a-whole pattern `% of <population group | total | firms |
households | births | land area | employment | labour force | enrollment | teachers | ...>` or `% female`,
`% ages 15-24`, and no parenthetical matches the exclusion pattern
(`GDP, GNI, annual, growth, change, exports, imports, revenue, expense, expenditure, reserves,
relevant age group, gross, cohort, internal resources, welfare of beneficiary, sales, per capita,
energy use, total taxes, merchandise, service, debt service`). Shares of current health expenditure are
re-allowed. Explicit exclusions: `FI.RES.TOTL.DT.ZS` (reserves are not part of debt), `SH.DTH.OCVD.ZS`
(net excess-mortality component, can be negative).
Bare `%` units, `% gross`/`% net` enrolment, `% of relevant age group` (completion, intake) and
`% of cohort` are excluded because they can legitimately exceed 100 or their denominator is ambiguous.

**Correction after the first run (transparency):** the pattern `% of working-age population` also
matched the age dependency ratios (`SP.POP.DPND*`), which are ratios and therefore excluded by the
wording of CHECKS.md A1. They produced 1,436 spurious flags in the first run and were removed.

## A2 `domain_series.csv`
`count` (population, labour force, pupils, teachers, out-of-school children, migrants, IDPs,
battle deaths, `(number)`), `area` (`sq. km`, `hectares`), `life_expectancy`, `per_1000`
(`per 1,000 ...`). Excluded a priori: `FB.CBK.*` (accounts per 1,000 adults, people hold several accounts).

## B1 / B5 `sex_pairs.csv`
Every code containing `.FE` with a `.MA` twin and a total (`.FE` removed or replaced by `.TO`),
plus the population totals (`SP.POP.TOTL`, `SP.POP.{0014,1564,65UP}.TO`). Counts -> B1, rates/means -> B5.
`SE.LPV.PRIM` (learning poverty, a non-linear composite) is excluded from B5; age-standardised rates
carry a note (total is guaranteed between the sexes only if one sex dominates at every age).
`posthoc_additive.csv` (reported under B1, labelled post-hoc): age groups sum to total population
(total and by sex), secondary pupils = general + vocational, urban + rural = total population.

## B2 `sum100_families.csv`
Pre-registered: population by 3 age groups (total, F, M), 17 five-year age groups (F, M), population by
sex, urban + rural, employment by sector (total, F, M). "Other families listed explicitly": employment
status (wage + self-employed = 100), children in employment (study & work + work only = 100), income
quintile shares, cause of death (communicable + injury + NCD [+ other COVID-19 outcomes from 2020]),
health financing (government + domestic private + external = 100).
Post-hoc (labelled): bounded families (`le`: child status and sector shares, electricity source
shares <= 100), fossil electricity = coal + gas + oil, out-of-pocket <= domestic private.

## B3 `percapita_pairs.csv`
GDP and GNI per capita (US$, constant US$, LCU, constant LCU, PPP current and constant) vs aggregate /
`SP.POP.TOTL`; GNI per capita Atlas vs Atlas GNI. Post-hoc: population density, arable hectares per person.

## B4 `count_share_pairs.csv`
Urban/rural population, population by sex and by age (total, F, M), female secondary teachers,
agricultural/forest/arable land.

## C `aggregate_series.csv`, `data/aggregate_membership.csv`
C1: aggregation method `Sum` or `Gap-filled total`. C2: weighted/unweighted/population-weighted
averages, medians, `Weighted average using ... as weights`. Membership from API v2
`/region|incomelevel|lendingtype/<code>/country`; WLD = all 217 economies; IBT = IBD+IDB+IDX and
IDA = IDB+IDX. Membership validated: member sums of `SP.POP.TOTL` reproduce every aggregate exactly,
except EAS, HIC and WLD which include Taiwan, China (not a WDI economy). Regional IDA & IBRD totals
(TEA, TEC, TLA, TMN, TSA, TSS) have no published membership rule and are not checked.
C1 is evaluated only for aggregate-years whose reporting members are all >= 0 (otherwise "aggregate >=
member sum" does not follow).

## D2 `d2_eligible_series.csv`
Series with Annual periodicity in which, among country-series with >= 10 consecutive-year steps,
the median share of unchanged steps is 0 (i.e. the source normally updates every year); >= 20 such
country-series required. A flag is a run of >= 5 identical consecutive values.

## Precision handling
- `decimals` = digits after the decimal point in the published CSV string; `hu = 0.5 * 10^-decimals`.
- Effective decimals: a country-series with >= 5 non-zero values, >= 99% of them integer multiples of
  10^k, gets `decimals = -k` (GNI per capita Atlas is rounded to $10; FAO areas come in 1,000 ha).
- **Post-hoc precision floor (labelled):** most WDI values are published as full doubles (13-17 digits)
  although they were computed from rounded source data, so the pre-registered rounding tolerance is
  ~1e-14 relative. In A1, B1, B2 and C1 the flags with |relative deviation| < 1e-4 (0.01%) are kept but
  marked `below_precision_floor` (a clear gap separates them from larger deviations in the deviation
  histogram). `flags_summary.csv` shows counts before and after the floor.

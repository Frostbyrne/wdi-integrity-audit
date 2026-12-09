# WDI Integrity Audit

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25011716.svg)](https://doi.org/10.5281/zenodo.25011716)

**We checked all 9,053,064 values in the World Bank's World Development Indicators (1,498 series; 217 economies and 48 regional and income aggregates; release of 2026-11-11). We found 8 confirmed root causes of error, verified against the original sources (IEA, UNESCO UIS, ILOSTAT, WHO GHED, FAO AQUASTAT) and the live API. The audit includes a machine-readable corrections dataset.**

**Report:** https://frostbyrne.github.io/wdi-integrity-audit/ · **Corrections:** [corrections/](corrections/) · **Evidence:** [verify/CONFIRMED.md](verify/CONFIRMED.md)

## Findings (live on api.worldbank.org, 2026-12-07)

Attribution: **WDI** means the error arises in WDI processing, or WDI disagrees with the current source. **UPSTREAM** means the impossible value is already in the source agency's own data.

| # | Problem | Extent | Attribution | Fix (corrections dataset) |
|---|---|---|---|---|
| RC1 | **Negative electricity production.** `EG.ELC.RNWX.ZS/.KH` (non-hydro renewables) is computed as RNEW − HYRO from mismatched inputs. Luxembourg 1990: **−53.74%**; IEA reports 0 GWh of non-hydro renewables. | 628 negative values (453 in 77 economies); 794 country-years whose listed source shares sum to more than 100%; 999 country-years more than 1 pp from IEA | WDI | 1,058 shares and 1,058 kWh values replaced from IEA; 350 negative aggregate values withdrawn; 497 flagged |
| RC2 | **Gas-fired electricity that IEA does not report.** Chad 2015: gas **77.81%** next to oil = 100%; IEA: all 290 GWh from oil. | 67 country-years, 8 economies | WDI vs source | 67 withdrawn; 43 dependent fossil shares flagged |
| RC3 | **Secondary enrolment total and components from two UIS vintages.** El Salvador 2013: total **623,872**; UIS 636,553 = general + vocational. | 170 economy cells (51 economies); 275 totals differ from current UIS | WDI | 189 replaced (98 totals, 91 components); 177 flagged |
| RC4 | **Constant-price GNI per capita ≠ GNI ÷ population.** Germany 1984: **22,300** vs 24,618 (−9.4%). GDP per capita satisfies the identity. | 1,116 KD + 1,139 KN country-years in 45 economies; maximum 128% (Iran) | WDI | flagged with the identity-implied value; not replaced (which series is wrong is undetermined) |
| RC5 | **Aggregates below the sum of their own members.** Western and Central Africa forest area 2020: **1,792,581 km²** vs 1,927,758 for its 22 of 22 members. | 7,336 values, 42 aggregates, 75 series | WDI | 2,072 replaced by the member sum (all members report); 5,264 flagged as lower-bound violations |
| RC6 | **Values that no longer match the current source.** Mauritius 1984 male + female labour-force "rates" = the total rate exactly (wrong denominator). | 5 sampled confirmations; not quantified data-wide | WDI | 18 flagged (refresh from the source) |
| RC7 | **Impossible values already in the source.** ILOSTAT (Paraguay 1993: total 5.062 outside male 2.995 and female 2.75), UIS (Montenegro 2006), WHO GHED (Azerbaijan 2002: out-of-pocket above domestic private spending), AQUASTAT (Brunei: municipal above total withdrawal, so a 150–168% domestic share). | 5 cases plus 29 AQUASTAT cells | UPSTREAM | 43 flagged; report to the sources |
| RC8 | **Bolivia's water withdrawal understated six-fold.** `ER.H2O.FWTL.K3` 2020: **0.368 km³** (2019: 2.20); AQUASTAT ≈ 2.2 km³, so the agricultural share is 521.9%. | Bolivia, 2020–2022 | WDI vs source | 9 flagged, with the AQUASTAT value cited |

Every example above was fetched live and returned the cited value: [docs/link_check.txt](docs/link_check.txt). No prior public report was found for RC1–RC8 (web, Data Help Desk, WDI release notes, GitHub and OWID's `wdi.corrections.yml`, searched 2026-12-07).

## Corrections dataset

`corrections/corrections.csv.gz` has 13,541 cells: 4,377 `replace`, 417 `withdraw`, 8,747 `flag`. Columns: `root_cause_id, country_code, series_code, year, published_value, corrected_value, action, rule, evidence`. Only mechanical or source-derived fixes are `replace`. Rules, counts and validation are in [corrections/SUMMARY.md](corrections/SUMMARY.md) and [corrections/validation.json](corrections/validation.json).

```sh
.venv/bin/python -I corrections/apply_corrections.py data/wdi.parquet data/wdi_corrected.parquet [--keep-rows] [--annotate]
```

`apply_corrections.py` changes a cell only if its current value equals `published_value`; otherwise it reports `mismatch`. Running it twice gives the same result as running it once. Unit tests: `.venv/bin/python -I corrections/test_apply_corrections.py`.

Validation (checks re-run on the corrected data, before → after):

- A1 negative RNWX: 594 → 0.
- B2 listed electricity shares > 100 (economies): 485 → 59. The rest are coal, oil or hydro shares that differ from IEA by small amounts; they are flagged.
- B1 secondary pupils (economies): 170 → 0.
- B3 GNI per capita, economies: KD 1,116 → 197 and KN 1,139 → 200; those left are flagged as coverage conventions or GDP-control failures. GDP per capita (the control) is unchanged at 241.
- C1: 7,951 → 5,878.

Corrected RNWX values equal IEA, and corrected enrolment totals equal UIS, by construction. RC4 is flag-only: the identity is violated, but an independent plausibility test can't tell which series is wrong, so the implied value is given as evidence, not applied.

## Fix tracker

[![Fix tracker: are the reported errors fixed?](https://img.shields.io/badge/fix%20tracker-weekly%20live%20check-1c5cab)](https://frostbyrne.github.io/agency-fix-tracker/)

The errors confirmed here were reported to the publishing agency. The [Agency Accountability Tracker](https://frostbyrne.github.io/agency-fix-tracker/) re-queries the agency's live API every week and tests mechanically whether each reported error is still present: still wrong, partially fixed, fixed, or regressed. It records the date a fix was first seen and keeps an append-only history. Probes are samples of each issue, so a fixed probe does not mean every affected record is fixed. Issue IDs on the tracker are `WDI-RCnn` for this audit's root causes. Source: [Frostbyrne/agency-fix-tracker](https://github.com/Frostbyrne/agency-fix-tracker).

## Method

1. **Snapshot.** WDI bulk CSV, database `lastupdated` 2026-11-11, downloaded 2026-12-07 ([data/SNAPSHOT.md](data/SNAPSHOT.md), sha256 recorded).
2. **Pre-registered checks.** [CHECKS.md](CHECKS.md) was written before the data were downloaded. Checks: A domain; B identities (sex additivity, sum-to-100, per capita, count = share × total, total between male and female); C aggregates; D time series. The series lists come from metadata only ([checks/LISTS.md](checks/LISTS.md)). Tolerances are precision-aware, and post-hoc additions are labelled. Code: `checks/run_checks.py`, with unit tests.
3. **Live re-check** of flags through `api.worldbank.org/v2`.
4. **Independent verification.** A seeded random sample of 310 verdicts, 74 of them with an original-source value. Full-coverage comparisons: all electricity shares vs IEA (5,190 country-years), all `SE.SEC.ENRL` vs UIS (7,567), and the sampled aggregates re-fetched live with live member values ([verify/](verify/)).
5. **Precision per check** ([verify/precision.csv](verify/precision.csv)). Precision is high for A1 (1.00), B2 ERROR (0.95), B3 (1.00) and C1 (1.00). It is **low for B1 (0.10 / 0.00), B4 (0.00) and B5 (~0.29)**: there, aggregates whose totals and components cover different reporting members dominate. Those flags are not evidence of errors on their own. The rejected convention families are listed in CONFIRMED.md and in the report.

## Limitations

- AQUASTAT values (RC7 water, RC8) were read through the Our World in Data mirror, not the FAO portal.
- The cause of RC5 is inferred (an older vintage of member data, or totals imported with a different membership). The aggregation code is not public.
- RC6 is confirmed on sampled cells only and is not quantified data-wide.
- RC4: we can show the identity fails, but not which of GNI or GNI per capita is wrong. Only 55% of identity-implied values move closer to an independent current-price benchmark, so RC4 cells are flagged, not corrected.
- RC1 replacements use IEA generation excluding waste. Cells where WDI lies within the IEA waste share are flagged, not replaced. The IEA data browser may be a later vintage than WDI's input.
- Aggregates without published membership (IDA/IBRD regional totals) cannot be checked. EAS, HIC and WLD include Taiwan, China, which is not a WDI economy.

## Reproduce

```sh
python3 -m venv .venv && .venv/bin/pip install pandas pyarrow requests
mkdir -p data/raw && curl -L -o data/raw/WDI_CSV.zip https://databank.worldbank.org/data/download/WDI_CSV.zip
.venv/bin/python -I scripts/convert.py data/raw/WDI_CSV.zip data/
.venv/bin/python -I scripts/fetch_membership.py data/
.venv/bin/python -I scripts/build_lists.py
.venv/bin/python -I checks/run_checks.py
.venv/bin/python -I corrections/build_corrections.py     # uses the committed CSV evidence in verify/
.venv/bin/python -I site/link_check.py && .venv/bin/python -I site/build.py
```

The bulk file is replaced at each WDI release, so a later download will not match the audited snapshot. The scripts in `verify/` query live APIs (IEA, UIS, ILOSTAT, WHO, World Bank) and cache the responses in `verify/cache/`, which is not committed. `verify/export_evidence.py` writes the small CSV evidence files that the corrections build reads.

Code is MIT; outputs are CC-BY-4.0. WDI data © World Bank, licensed CC-BY-4.0. This is an independent audit, not affiliated with the World Bank. Rebuttals and corrections are welcome as issues.

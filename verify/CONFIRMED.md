# WDI audit: independent verification (2026-12-07)

Snapshot: WDI bulk CSV, release 2026-11-11. Live re-checks were made against api.worldbank.org/v2 on 2026-12-07.

## How the sample was drawn

- **Population.** Flags classed ERROR or LIKELY ERROR (C2, D1 and D2 are ANOMALY flags) that are above the precision floor and are not annotated as a convention. "Convention" means the repo's `EXPLAINED` regex minus `placeholder`: an aggregate published as 0 is still a wrong value.
- **Seed.** `random_state=20261207`. Sampling is done by `verify/sample.py`.
- **Sample size.** 40 flags per check, split 20/20 when a check has both classes. C2, D1 and D2 get 10 each. Total 310 verdicts in `verify/verdicts.csv`.
- **Source comparisons.** 74 sampled verdicts carry an original-source value. Full-coverage source comparisons were also run (see below).

**Precision:** see `precision.csv`.

| check | class | n | true | false | uncertain | precision T/(T+F) | population |
|---|---|---|---|---|---|---|---|
| A1 | ERROR | 40 | 40 | 0 | 0 | 1.00 | 627 |
| B1 | ERROR | 20 | 2 | 18 | 0 | 0.10 | 1044 |
| B1 | LIKELY ERROR | 20 | 0 | 20 | 0 | 0.00 | 1236 |
| B2 | ERROR | 20 | 19 | 1 | 0 | 0.95 | 475 |
| B2 | LIKELY ERROR | 20 | 5 | 15 | 0 | 0.25 | 1414 |
| B3 | ERROR | 20 | 16 | 0 | 4 | 1.00 | 1371 |
| B3 | LIKELY ERROR | 20 | 15 | 0 | 5 | 1.00 | 1205 |
| B4 | ERROR | 20 | 0 | 20 | 0 | 0.00 | 782 |
| B4 | LIKELY ERROR | 20 | 0 | 14 | 6 | 0.00 | 86 |
| B5 | ERROR | 20 | 5 | 12 | 3 | 0.29 | 204 |
| B5 | LIKELY ERROR | 20 | 5 | 13 | 2 | 0.28 | 132 |
| C1 | ERROR | 40 | 39 | 0 | 1 | 1.00 | 7338 |
| C2 | ANOMALY | 10 | 1 | 1 | 8 | 0.50 | 252 |
| D1 | ANOMALY | 10 | 1 | 0 | 9 | 1.00 | 1565 |
| D2 | ANOMALY | 10 | 0 | 7 | 3 | 0.00 | 881 |

Caveats on precision:

- **B1 and B4 aggregates.** Precision there is low because the flags are aggregates whose components cover different members. B1 country-level flags are 170 of 2,280, and every one of them is a true error (RC3, see below).
- **B5.** Precision depends on aggregate versus economy. Aggregates are false positives (coverage). Economy-level flags are mostly true, but some of those errors sit in the upstream source.

Full-coverage source comparisons, beyond the sample:

| comparison | rows | output file |
|---|---|---|
| All WDI electricity shares vs IEA | 5,140 country-years, 150+ economies | `elec_full.parquet` |
| All WDI `SE.SEC.ENRL` vs UIS indicator 20082 | 7,567 country-years | `sec_enrl_all.parquet` |
| Live re-check of all 40 sampled C1 aggregates, with live member values | 40 | `c1_live.csv` |
| Member coverage for the B4 aggregates | — | `b4_coverage.csv` |

---

## Confirmed root causes

Attribution key:

- **WDI**: the error arises in WDI processing (derivation, ingestion or aggregation), or WDI is inconsistent with the current source.
- **UPSTREAM**: the impossible value is already present in the source agency's own data.

### RC1. Non-hydro renewable electricity is derived by subtracting mismatched inputs (WDI)

**What's wrong.**

- `EG.ELC.RNWX.ZS` equals `EG.ELC.RNEW.ZS − EG.ELC.HYRO.ZS` exactly: the maximum difference over 7,323 country-years is 2e-14. `EG.ELC.RNWX.KH` is derived the same way.
- `HYRO` matches IEA. `RNEW` does not: 937 of 4,491 country-years are more than 1 percentage point off IEA's hydro + renewables. It excludes pumped storage and/or comes from a different vintage.
- The subtraction therefore produces two kinds of impossible value:
  - negative production, including negative kWh (all 628 negative cells also have negative `RNWX.KH`);
  - source shares that sum to more than 100%.

**Extent.**

- **A1 flags.** 594 cells, 73 economies, 23 aggregates.
- **B2 flags.** 794 cells (sum of shares > 100), 70 economies, 35 aggregates.
- **Data-wide against IEA:**
  - 999 country-years in 97 economies differ from IEA non-hydro renewables by more than 1 percentage point;
  - 453 country-level values are negative (77 economies);
  - 628 values are negative including aggregates.

**Best examples.**

- **Luxembourg 1990.** WDI value: −53.74% (RNEW 6.03 − HYRO 59.77).
  - IEA source: total production 1,377 GWh, of which hydro 823 GWh (Vianden pumped storage), with no wind, solar, geothermal or tide (`https://api.iea.org/stats/?year=1990&countries=LUXEMBOU&series=ELECTRICITYANDHEAT`).
  - Live API: https://api.worldbank.org/v2/country/LUX/indicator/EG.ELC.RNWX.ZS?date=1990&format=json
  - Web: https://data.worldbank.org/indicator/EG.ELC.RNWX.ZS?locations=LU
- **Equatorial Guinea 2008.** WDI −3.35%. IEA shows 209 GWh in total, hydro 6.70%, and 0% non-hydro renewables (`https://api.iea.org/stats/indicator/ElecGenByFuel?countries=EQGUINEA`).
- **Togo 2004.** WDI RNWX is 83.3%, while IEA shows 0 GWh non-hydro. WDI's listed shares sum to 213.9% (B2).
- **Guatemala 2005.** WDI RNWX 22.8% vs IEA 11.0%; the listed shares sum to 111.8%.

**Why it isn't a convention.** Metadata defines RNWX as geothermal + solar + tides + wind + biomass + biofuels. That cannot be negative. The derivation is not documented. The HYRO note "shares may not sum to 100" covers sums below 100, not above.

**Correction.**

- No mechanical fix exists inside WDI.
- A source-derived fix is available: recompute from the IEA ElecGenByFuel API as (wind + solar PV + solar thermal + geothermal + tide + biofuels) / total. This is a corrections dataset built from source, not from an identity.
- Minimum mechanical step: set negative RNWX values to "not available".

### RC2. Gas shares that IEA does not report (WDI vs source)

**What's wrong.** `EG.ELC.NGAS.ZS` is positive where IEA reports no gas-fired generation. Oil and the total match IEA exactly. The phantom gas also inflates `EG.ELC.FOSL.ZS`.

**Extent.** 67 country-years in 8 economies: AGO, ECU, GHA, NER, SEN, TCD, TGO, TJK.

**Best examples.**

- **Chad 2015.** WDI oil = 100% and gas = 77.81%. IEA: 290 GWh, all oil.
  - Live API: https://api.worldbank.org/v2/country/TCD/indicator/EG.ELC.NGAS.ZS?date=2015&format=json
- **Togo 2013.** WDI gas = 37.58%, the same as the oil share. IEA gas = 0.
- **Angola 2000–2015.** Gas between 12.5% and 1.9% every year. IEA gas = 0.

**Likely cause.** A stale or erroneous gas column, probably from an earlier IEA vintage. This is not provable from here.

**Correction.** Not mechanical. Set gas to the IEA value, which is 0 in every case found.

### RC3. Secondary enrolment total and its components come from two different UIS vintages (WDI)

**What's wrong.**

- `SE.SEC.ENRL` comes from the UIS Data API. `SE.SEC.ENRL.GC` and `SE.SEC.ENRL.VO` come from the older UIS Bulk Data Download Service.
- UIS no longer publishes general/vocational enrolment counts.
- In every one of the 170 economy-level B1 flags (51 economies), exactly one side matches UIS indicator 20082:
  - 98 cases: WDI total ≠ UIS total, while GC + VO = UIS total exactly (years 2010–2018);
  - 72 cases: total = UIS, and GC/VO do not add up.

**Extent.**

- **Flags.** 170 economy cells.
- **Data-wide.** 275 of 7,567 WDI `SE.SEC.ENRL` country-years (44 economies) differ from current UIS.

**Best examples.**

- **El Salvador 2013.** WDI total 623,872. UIS total 636,553 = GC 522,021 + VO 114,532.
  - UIS API: `https://api.uis.unesco.org/api/public/data/indicators?indicator=20082&geoUnit=SLV&start=2013&end=2013`
  - Live API: https://api.worldbank.org/v2/country/SLV/indicator/SE.SEC.ENRL?date=2013&format=json
- **Cabo Verde 2013.** WDI 60,799. UIS 62,297 = 60,482 + 1,815.
- **San Marino 2008.** Total 1,462 = UIS. GC 1,710 + VO 513 = 2,223, more than the total. UIS vocational share is 3.21%; WDI `SE.SEC.ENRL.VO.ZS` is 23.08%.

**Correction.**

- **Mechanical** for the 98 stale totals: total = GC + VO, which reproduces UIS exactly.
- For the 72 cases, VO = total × UIS `GTVP.2T3.V` / 100 and GC = total − VO.
- Supports a corrections dataset.

**Aggregates.** The 2,059 B1 aggregate flags are not separately confirmed; they are coverage differences (see FP families). They inherit this root cause.

### RC4. Constant-price GNI per capita is inconsistent with constant-price GNI divided by population (WDI)

**What's wrong.**

- `NY.GNP.PCAP.KD` and `NY.GNP.PCAP.KN` each match their own growth series (`*.KD.ZG`) exactly, and so does `NY.GNP.MKTP.KD/KN`.
- But PCAP × `SP.POP.TOTL` / MKTP drifts smoothly away from 1 over time: it equals 1.0000 in the KN base year (2020) and reaches ±10–50% decades earlier.
- GDP per capita satisfies the identity exactly (ratio 1.0000) for the same economies.
- Neither series equals GNI(current) deflated by the GDP deflator. They are two independent chains.

**Extent.**

- **Flags.** 1,896 above the floor and not annotated as convention (40 economies, 1,045 cells). 2,696 flags including those already annotated.
- **Data-wide.** 1,116 KD and 1,139 KN country-years off by more than 0.5% (45 economies). Maximum 128% (Iran).

**Best examples.**

- **Germany 1984.** `NY.GNP.PCAP.KD` = 22,300. GNI KD / population = 1.9167e12 / 77.86m = 24,618 (−9.4%).
  - Live API: https://api.worldbank.org/v2/country/DEU/indicator/NY.GNP.PCAP.KD?date=1984&format=json
- **Iran 1992.** Implied ratio 1.54.
- **New Zealand 1973.** −6.6%.
- **Denmark 1994.** −7.1%.

**Why it isn't a convention.** The metadata says per-capita GNI is GNI "divided by midyear population". Population-vintage notes cannot explain a drift that disappears in the base year and grows with distance from it.

**Correction.** Mechanical recompute PCAP = MKTP / `SP.POP.TOTL`. This assumes the aggregate chain is the authoritative one; the source does not tell us which chain is right. Supports a corrections dataset.

**Aggregates.** The 441 aggregate flags are UNCERTAIN.

### RC5. Additive aggregates below the sum of their reporting members (WDI aggregation)

**What's wrong.** "Sum" and "Gap-filled total" aggregates are published below the plain sum of members that report in the same release. This is often the case even when every member reports.

- All 40 sampled flags were reproduced live, with member values fetched live.
- 39 of 40 are true errors. The exception is `IP.JRN.ARTC.SC`, a 0.7% gap, left uncertain because of fractional article counts.
- The gaps are not explained by any single member or pair of members, i.e. not by a membership slip.
- The gaps vary smoothly over time, which is consistent with aggregates computed from an older vintage of member data (e.g. forest after a FRA revision) or imported from the source with a different membership.

**Extent.** 7,336 flags; 42 aggregates; 75 series; 2,154 aggregate-years. Leading series:

| series | flags |
|---|---|
| `AG.LND.FRST.K2` | 1,162 |
| `AG.LND.AGRI.K2` | 1,126 |
| `IT.MLT.MAIN` | 614 |
| `IT.CEL.SETS` | 327 |
| `DT.NFL.UNTA/UNCR` | 467 |
| `DC.DAC.*` (OECD DAC) | ~1,000 |
| `SH.DTH.*` / `SH.MMR.DTHS` (UN IGME/MMEIG) | — |

**Best examples.**

- **Western & Central Africa (AFW) forest area, 2020.** 1,792,581 km², while its 22 of 22 members sum to 1,927,758 (−7.0%).
  - Live API: https://api.worldbank.org/v2/country/AFW/indicator/AG.LND.FRST.K2?date=2020&format=json
- **Low income (LIC) neonatal deaths, 2020.** 527,086, while its 25 of 25 members sum to 630,832 (−16.4%).
  - https://api.worldbank.org/v2/country/LIC/indicator/SH.DTH.NMRT?date=2020&format=json
  - Likely an imported UN IGME income-group total.
- **Middle East & North Africa (MNA) fixed telephone subscriptions, 2000.** −11.4% with 15 of 15 members reporting.
- **Pacific island small states (PST) `DC.DAC.ISLL.CD`, 2020.** Published as 0 although a member reports 1,207.

**Why it isn't a convention.** Help Desk article 198549 says sums use available data, and gap-filled totals impute missing members upward. Neither rule allows a total below the sum of reported members.

**Correction.** Mechanical: aggregate = Σ members, where the member set comes from the API membership endpoint. Only applicable where all members report; otherwise this gives a lower bound. Supports a corrections dataset (lower-bound flag or recompute).

### RC6. WDI values that no longer match the current source (WDI, stale ingestion)

**What's wrong.** Sex-disaggregated education and labour values in WDI differ from the current UIS or ILOSTAT values. The current source values are internally consistent.

Sampled confirmations (5 TRUE among B5 economy flags):

| economy and year | series | WDI | current source |
|---|---|---|---|
| Mongolia 2005 | `SE.PRM.TENR` | total 93.29, male 91.81, female 93.09 | UIS `NERT.1.CP` 90.68 / 90.73 / 90.62 |
| Gambia 2013 | `SE.SEC.CMPT.LO.MA.ZS` | 54.47 | UIS 53.70 |
| Aruba 2014 | `SE.PRM.ENRR.MA` | 117.55 | UIS 115.92 |
| Dominican Republic 2013 | `SE.SEC.UNER.LO.ZS` | 0.98 | UIS 2.31 |
| Mauritius 1984 | `SL.TLF.CACT.NE.ZS` | total 55.041 | no 1984 observation in ILOSTAT |

Mauritius 1984 detail: WDI male 40.839 + female 14.202 = total 55.041 exactly. The "rates" by sex are contributions to the total, i.e. the wrong denominator.

Live API for Mauritius: https://api.worldbank.org/v2/country/MUS/indicator/SL.TLF.CACT.MA.NE.ZS?date=1984&format=json

**Extent.** Not quantified data-wide. There are 152 economy-level B5 flags (81 economies), and RC6/RC7 explain the confirmed share of them.

**Correction.** Refresh from the source. Not mechanical, except Mauritius 1984, which can be deleted or recomputed.

### RC7. Impossible values already in the source (UPSTREAM)

These are faithfully copied by WDI:

- **ILOSTAT.** `UNE_DEAP_SEX_AGE_RT_A`:
  - Paraguay 1993: total 5.062, male 2.995, female 2.75.
  - Singapore 2005: total 3.4, male 4.97, female 6.475.
  - Puerto Rico 2002 (ages 15–24): total 23.267, male 23.967, female 23.457.
  - URL pattern: `https://rplumber.ilo.org/data/indicator/?id=UNE_DEAP_SEX_AGE_RT_A&ref_area=PRY&timefrom=1993&timeto=1993&format=.csv`
- **UIS.** Montenegro 2006 `ROFST.1`: total 3.30 (national estimate), male 4.30, female 5.31 (UIS estimates).
- **WHO GHED.** Azerbaijan 2002: out-of-pocket spending 72.339% of current health expenditure, above domestic private spending 72.105%, of which it is a part.
  - `https://ghoapi.azureedge.net/api/GHED_PVT-DCHE_SHA2011`
- **FAO AQUASTAT** (via the OWID mirror, last resort). Brunei municipal withdrawal 2004–2023 is 0.139–0.155 km³, while total withdrawal is ~0.092 km³ (200–215 m³ per capita). WDI `ER.H2O.FWDM.ZS` = 150–168% follows from this (19 flags). Maldives and Malta (8 flags) have the same pattern but were not source-checked.

**Correction.** None by WDI. Report these to the source agencies.

### RC8. Bolivia's total water withdrawal of 0.36–0.37 km³ for 2020–2022 (WDI vs source)

**What's wrong.** `ER.H2O.FWTL.K3` drops from 2.20 km³ (2019) to 0.368 km³ (2020), 0.360 km³ (2021) and 0.360 km³ (2022). As a result the agricultural share is 521.9% and 533.2%.

- AQUASTAT (OWID mirror):
  - per-capita withdrawal 186.96 m³ (2020) and 184.71 m³ (2021), i.e. ≈2.2 km³ in total;
  - agricultural withdrawal 1.92 km³ (`https://ourworldindata.org/grapher/agricultural-water-withdrawals.csv`).
- The 2022 WDI shares are back near 87% even though WDI's 2022 total is still 0.360. So the shares and the total are internally inconsistent within WDI as well.

**Extent.** Bolivia, 3 years. Flags: FWAG 2, plus `FWDM`/`FWIN` effects. Namibia `FWAG` (2 flags) was not checked.

**Live API.** https://api.worldbank.org/v2/country/BOL/indicator/ER.H2O.FWTL.K3?date=2019:2022&format=json

**Correction.** Restore the total from AQUASTAT (≈2.2 km³).

### Other (single cases, low confidence)

- **Cameroon 2011 `TX.VAL.FUEL.ZS.UN`.** Fuel exports as % of merchandise exports go 49.5 → 0.55 → 55.5. A ×10⁻² collapse in a stable oil-export share (D1). Source (UN Comtrade/WITS) was not checked.
- **East Asia & Pacific (EAP) 2002 `NE.GDI.TOTL.KD.ZG`.** 401.7%, while members range from −79.4 to 31.8 (C2). Impossible as a weighted average, so a WDI aggregation error.

---

## False-positive and convention families (rejected)

1. **Aggregate coverage mismatch (B1, B2, B4 and B5 aggregates).**
   - Totals and components are aggregated separately over different reporting members.
   - B4: agricultural share aggregates equal the share recomputed over members reporting both area series. The flag arises because land area is missing for many members in early years; e.g. ECA 1965 has land area for 2 of 18 members.
   - B2 fossil and health-financing aggregates are off by ≤1%. B5 sex aggregates come from different reporting sets.
   - Documented in Help Desk article 198549.
2. **Rounding.** Tiny sex prevalences (GBR wasting 0.4 vs 0.3/0.3), 1-decimal ILO values (BTN), sums at 99.99/99.989 (SLB health financing, STP employment status), and aggregates published at 4 significant figures (LMC `SE.PRM.UNER`).
3. **Unknown-sex victims.** UNODC homicide totals (LBN) include victims of unknown sex.
4. **Ratio aggregates.** GPI aggregates are ratios of aggregates, so they need not lie in the member range.
5. **Frozen values (D2) as source practice.**
   - JMP flat extrapolation (BIH, LUX).
   - IDMC unchanged stock (BGD IDPs).
   - Round-number FAO, WTO and ICAO estimates (JOR fish catch, STP imports, GNQ departures).
   - WPP constant migration assumption (GRD).
   - DZA fertilizer and OMN remittances are uncertain (likely carry-forward imputation).
6. **D1 jumps in small or volatile flows.** DAC bilateral aid, FDI, small trade shares, current account: 9 of 10 uncertain, plausibly real.
7. **Internet users by sex (ITU; Qatar, Slovakia) and UK homicide by sex.** Total and sex rows use different age scopes or constituent coverage. Marked uncertain, not proven errors: this is a definition mismatch not documented in WDI.
8. **IDA/IBRD regional totals (TEC and others).** No published membership, so uncheckable (B4 uncertain).

## Prior reports (searched 2026-12-07)

No prior public report was found for RC1–RC8. The search covered the web, the Data Help Desk knowledge base and errata page (article 906522), WDI release notes 2025–2026, GitHub (wbgapi, vincentarelbundock/WDI, owid/etl and global issue search), and OWID's `wdi.corrections.yml`, which lists other WB aggregate errors but none of these.

Related precedents:

- The Nov-2026 release note fixed `AG.PRD.*.XD` aggregation errors, so the World Bank does publish aggregate fixes.
- The errata page has past corrections to constant GNI and GNI per capita (2015/2016) and to aggregate forest indicators (May 2016).

## Reporting channels

| body | channel | verified on |
|---|---|---|
| World Bank WDI | data@worldbank.org (subject "WDI Website Query"); Data Help Desk "Contact support" modal at https://datahelpdesk.worldbank.org/ | Nov-2026 release note "Contact us" |
| IEA (RC1, RC2) | stats@iea.org | help-centre contacts, via search snippet |
| FAO AQUASTAT (RC7, RC8) | aquastat@fao.org | — |
| FAO FRA (forest, RC5) | fra@fao.org | — |
| FAOSTAT (agricultural land) | FAO-Statistics@fao.org | — |
| UNESCO UIS (RC3, RC6, RC7) | uis.datarequests@unesco.org | — |
| ILOSTAT (RC6, RC7) | contact form at https://ilostat.ilo.org/about/contact/ | — |
| ITU | indicators@itu.int | — |
| UN IGME | data@unicef.org | — |
| OECD DAC | dac.contact@oecd.org | — |
| WHO GHED | not verified; use the WHO GHED feedback route | — |

## Files

| file | contents |
|---|---|
| `sample.py`, `sample.parquet` | seeded sample |
| `verdicts.py`, `verdicts.csv` | verdicts |
| `precision.csv` | precision table |
| `population.csv` | eligible population per check × class |
| `vlib.py` | API helpers; cache in `verify/cache` |
| `elec.py`, `elec_full.py`, `elec_compare.csv`, `elec_full.parquet` | electricity vs IEA |
| `sec_enrl.py`, `sec_enrl_all.py`, `sec_enrl_compare.csv`, `sec_enrl_all.parquet` | secondary enrolment vs UIS |
| `c1_live.py`, `c1_live.csv` | live C1 re-check |
| `b4_coverage.csv` | B4 member coverage |
| `extent.py` | root-cause extent over the full flag set |

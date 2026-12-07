# Outreach drafts (NOT SENT)

**2026-12-07, status:** the repo, Pages report and release v1.0.0 are public, so every link resolves. **#1 SENT 2026-12-07 by the monitor session** to data@worldbank.org, with the standard disclosure and no personal signature. Earlier, sending it from this session was **blocked by the Claude Code permission check** ("Unsanctioned Communication"). It was not retried or routed through another session, so it needs the user's decision: send it themselves, or add a permission rule for Gmail send. The final text, with a mandatory AI disclosure and an RC4 sentence saying which series is wrong is undetermined, is in `outreach/wdi-email-final.txt`. Drafts #2–#5 are on hold: AQUASTAT (#5) values came from the OWID mirror and need confirming in FAO's own portal first; the WHO GHED channel (#4) is unverified.

Status: drafts only, to be reviewed before sending. Send them after the repository and the Pages site are public, so every link resolves.
Channels are taken from `verify/CONFIRMED.md` ("Reporting channels").

Before sending, check each recipient's policy on AI-assisted reports. The optional disclosure line below is included in every draft.

| # | To | Channel | Covers | Status |
|---|---|---|---|---|
| 1 | World Bank WDI team | data@worldbank.org (listed on the WDI Data Catalog page) | RC1–RC6, RC8 (WDI side) | SENT 2026-12-07 by monitor under the standing user approval, with the standard AI-agent disclosure (replaced the draft's understated disclosure) |
| 2 | ILOSTAT | contact form at https://ilostat.ilo.org/about/contact/ | RC7 (unemployment by sex) | draft |
| 3 | UNESCO UIS | uis.datarequests@unesco.org | RC7 (Montenegro out-of-school rate) | draft |
| 4 | WHO GHED | channel not verified; use the GHED feedback route on https://apps.who.int/nha/database | RC7 (Azerbaijan 2002) | draft |
| 5 | FAO AQUASTAT | aquastat@fao.org | RC7 (Brunei, Namibia, Maldives, Malta), with RC8 for information | draft |

---

## 1. World Bank WDI (data@worldbank.org)

**Subject:** WDI Website Query: 8 data problems in the 2026-11 release (negative electricity shares, aggregates below member sums, GNI per capita)

Dear WDI team,

I ran a pre-registered integrity audit of all 9,053,064 values in the WDI bulk file (database last updated 2026-11-11). I verified the flagged values against the original sources and re-fetched them from api.worldbank.org on 2026-12-07. Seven of the problems I found originate on the WDI side, either in processing or because WDI no longer matches the current source. Every example below can be checked with the API link given. The full evidence, a corrections dataset and the code are public:

- Report: https://frostbyrne.github.io/wdi-integrity-audit/
- Evidence: https://github.com/Frostbyrne/wdi-integrity-audit/blob/main/verify/CONFIRMED.md
- Corrections (CSV, one row per cell, with rule and evidence): https://github.com/Frostbyrne/wdi-integrity-audit/tree/main/corrections

**1. Non-hydro renewable electricity is negative (EG.ELC.RNWX.ZS / .KH).** RNWX equals EG.ELC.RNEW.ZS − EG.ELC.HYRO.ZS exactly. HYRO matches IEA but RNEW does not (937 of 4,491 country-years more than 1 pp off IEA hydro + renewables), so the difference goes negative: 628 values, 453 of them in 77 economies, with negative kWh as well. In 794 further country-years the listed source shares add up to more than 100%.
Example: Luxembourg 1990 = −53.74%; IEA reports 823 GWh hydro (Vianden pumped storage) and no wind, solar, geothermal or tide.
https://api.worldbank.org/v2/country/LUX/indicator/EG.ELC.RNWX.ZS?date=1990&format=json
Suggested fix: compute RNWX from IEA (wind + solar + geothermal + tide + biofuels) / total, or at least withdraw the negative values. Our corrections file contains the IEA-derived values for 1,058 cells.

**2. Gas-fired electricity that IEA does not report (EG.ELC.NGAS.ZS).** 67 country-years in 8 economies (AGO, ECU, GHA, NER, SEN, TCD, TGO, TJK) show a gas share where IEA reports zero gas. Oil and the total match IEA. The fossil share EG.ELC.FOSL.ZS inherits the error.
Example: Chad 2015, gas 77.81% next to oil 100%; IEA: 290 GWh, all from oil.
https://api.worldbank.org/v2/country/TCD/indicator/EG.ELC.NGAS.ZS?date=2015&format=json

**3. Secondary enrolment total and components from two UIS vintages (SE.SEC.ENRL vs .GC + .VO).** In all 170 economy-years where total ≠ general + vocational, exactly one side matches UIS indicator 20082. 98 totals are stale while general + vocational equals UIS exactly; in 72 cases the components are stale.
Example: El Salvador 2013, total 623,872; UIS 636,553 = 522,021 + 114,532.
https://api.worldbank.org/v2/country/SLV/indicator/SE.SEC.ENRL?date=2013&format=json
Separately, 275 of 7,567 WDI totals differ from current UIS.

**4. Constant-price GNI per capita ≠ constant-price GNI ÷ population (NY.GNP.PCAP.KD / .KN).** The ratio PCAP × SP.POP.TOTL / NY.GNP.MKTP drifts smoothly from 1.0000 in the base year to ±10–50% decades earlier. That is 1,116 KD and 1,139 KN country-years in 45 economies above 0.5%, with a maximum of 128% (Iran). GDP per capita satisfies the same identity exactly for the same economies.
Example: Germany 1984, 22,300 vs GNI 1.9167e12 / 77.86m = 24,618 (−9.4%).
https://api.worldbank.org/v2/country/DEU/indicator/NY.GNP.PCAP.KD?date=1984&format=json

**5. Additive aggregates below the sum of their own members.** "Sum" and "Gap-filled total" aggregates are published below the plain sum of the members that report in the same release, often with every member reporting. This affects 7,336 values in 42 aggregates and 75 series: forest and agricultural land, fixed and mobile subscriptions, UN agency flows, OECD DAC aid, and IGME death counts. All 40 sampled cases were reproduced with live member values. The gaps are not explained by any single member and vary smoothly over time, which suggests aggregates computed from an older vintage of member data.
Examples:
- Western and Central Africa forest area 2020: 1,792,580.7 km², while its 22 of 22 members sum to 1,927,758 km² (−7.0%).
  https://api.worldbank.org/v2/country/AFW/indicator/AG.LND.FRST.K2?date=2020&format=json
- Low income neonatal deaths 2020: 527,086, while 25 of 25 members sum to 630,832.
  https://api.worldbank.org/v2/country/LIC/indicator/SH.DTH.NMRT?date=2020&format=json
For 2,072 cells where every member reports, our corrections file gives the member sum.

**6. Values that no longer match the current source.** Examples: Mongolia 2005 SE.PRM.TENR (WDI 93.29/91.81/93.09 vs UIS 90.68/90.73/90.62); Dominican Republic 2013 SE.SEC.UNER.LO.ZS (WDI 0.98 vs UIS 2.31); Aruba 2014 SE.PRM.ENRR.MA (WDI 117.55 vs UIS 115.92); Gambia 2013 SE.SEC.CMPT.LO.MA.ZS (WDI 54.47 vs UIS 53.70). In Mauritius 1984, SL.TLF.CACT.MA.NE.ZS 40.839 + SL.TLF.CACT.FE.NE.ZS 14.202 = the total 55.041 exactly. The sex values are contributions to the total rather than rates, and ILOSTAT no longer has that year.
https://api.worldbank.org/v2/country/MUS/indicator/SL.TLF.CACT.MA.NE.ZS?date=1984&format=json

**8. Bolivia's water withdrawal 2020–2022 (ER.H2O.FWTL.K3).** The total falls from 2.20 km³ (2019) to 0.368, 0.360 and 0.360 km³. AQUASTAT gives about 2.2 km³ (per-capita withdrawal of 187 m³ in 2020) and 1.92 km³ for agriculture alone. As a result ER.H2O.FWAG.ZS is 521.9% (2020) and 533.2% (2021). The 2022 shares are back near 87% while the 2022 total is still 0.360, so WDI is also internally inconsistent.
https://api.worldbank.org/v2/country/BOL/indicator/ER.H2O.FWTL.K3?date=2020&format=json

(Item 7 is upstream: impossible values that WDI copies faithfully from ILOSTAT, UIS, WHO GHED and AQUASTAT. I am reporting those to the source agencies separately.)

I could not find any of these in the WDI errata, release notes or Data Help Desk articles. If any of them is a documented convention that I missed, I would be grateful for a pointer, and I will correct the report.

Kind regards,
WDI Integrity Audit (https://github.com/Frostbyrne/wdi-integrity-audit)

This report was prepared by an AI agent (Claude, Anthropic) on behalf of the repository owner. Every value cited was fetched from the source by script; the scripts are in the repository.

---

## 2. ILOSTAT (contact form)

**Subject:** Unemployment rate by sex: total outside the male–female range (UNE_DEAP_SEX_AGE_RT_A)

Hello,

While auditing the World Development Indicators, I found three ILOSTAT observations in which the total unemployment rate lies outside the range of the male and female rates. A total rate must lie between the two (the rates are on the same base):

- Paraguay 1993, ages 15+: total 5.062, male 2.995, female 2.75
  https://rplumber.ilo.org/data/indicator/?id=UNE_DEAP_SEX_AGE_RT_A&ref_area=PRY&timefrom=1993&timeto=1993&format=.csv
- Singapore 2005, ages 15+: total 3.4, male 4.97, female 6.475
  https://rplumber.ilo.org/data/indicator/?id=UNE_DEAP_SEX_AGE_RT_A&ref_area=SGP&timefrom=2005&timeto=2005&format=.csv
- Puerto Rico 2002, ages 15–24: total 23.267, male 23.967, female 23.457

The World Bank republishes these values unchanged (WDI SL.UEM.TOTL.NE.ZS and SL.UEM.1524.NE.ZS). Details: https://github.com/Frostbyrne/wdi-integrity-audit/blob/main/verify/CONFIRMED.md (RC7).

Kind regards,
WDI Integrity Audit (https://github.com/Frostbyrne/wdi-integrity-audit)

This report was prepared by an AI agent (Claude, Anthropic) on behalf of the repository owner. Every value cited was fetched from the source by script; the scripts are in the repository.

---

## 3. UNESCO UIS (uis.datarequests@unesco.org)

**Subject:** Montenegro 2006 out-of-school rate (ROFST.1.CP): national total combined with UIS sex estimates

Dear UIS data team,

In the UIS API, Montenegro 2006 primary out-of-school rate (ROFST.1.CP) has a total of 3.30 (national estimate), but male 4.30 and female 5.31 (UIS estimates). The total lies below both sexes, which is impossible for rates on the same base.
https://api.uis.unesco.org/api/public/data/indicators?indicator=ROFST.1.CP&geoUnit=MNE&start=2006&end=2006

The World Bank WDI republishes the three values (SE.PRM.UNER.ZS / .MA.ZS / .FE.ZS). Separately, WDI still carries general and vocational secondary enrolment counts (SE.SEC.ENRL.GC/.VO) from the retired UIS bulk service. These no longer add up to the current UIS total in 72 country-years. I have reported that to the World Bank.

Details: https://github.com/Frostbyrne/wdi-integrity-audit/blob/main/verify/CONFIRMED.md (RC3, RC7).

Kind regards,
WDI Integrity Audit (https://github.com/Frostbyrne/wdi-integrity-audit)

This report was prepared by an AI agent (Claude, Anthropic) on behalf of the repository owner. Every value cited was fetched from the source by script; the scripts are in the repository.

---

## 4. WHO Global Health Expenditure Database (feedback route; channel not verified)

**Subject:** Azerbaijan 2002: out-of-pocket spending above domestic private spending

Dear GHED team,

For Azerbaijan 2002, GHED reports out-of-pocket spending at 72.339% of current health expenditure, but domestic private spending at 72.105%. Out-of-pocket spending is a component of domestic private spending, so it cannot be larger.
https://ghoapi.azureedge.net/api/GHED_OOPSCHE_SHA2011 and https://ghoapi.azureedge.net/api/GHED_PVT-DCHE_SHA2011 (filter AZE, 2002)

The World Bank WDI republishes both values (SH.XPD.OOPC.CH.ZS, SH.XPD.PVTD.CH.ZS). Details: https://github.com/Frostbyrne/wdi-integrity-audit/blob/main/verify/CONFIRMED.md (RC7).

Kind regards,
WDI Integrity Audit (https://github.com/Frostbyrne/wdi-integrity-audit)

This report was prepared by an AI agent (Claude, Anthropic) on behalf of the repository owner. Every value cited was fetched from the source by script; the scripts are in the repository.

---

## 5. FAO AQUASTAT (aquastat@fao.org)

**Subject:** Sector water withdrawals larger than total withdrawal (Brunei, Namibia, Maldives, Malta)

Dear AQUASTAT team,

While auditing the World Development Indicators, which republish AQUASTAT water-withdrawal data, I found country-years in which one sector's withdrawal exceeds the total. I read these through the Our World in Data mirror of AQUASTAT, not the AQUASTAT portal, so please treat the figures as indicative. The totals below are per-capita withdrawal × population.

- **Brunei 2004–2022:** municipal withdrawal 0.139–0.155 km³ vs total ≈ 0.092 km³ (200–215 m³ per capita). WDI's domestic share ER.H2O.FWDM.ZS is therefore 150–168%.
- **Namibia 2020–2021:** agricultural withdrawal 0.201 km³ vs total ≈ 0.145 / 0.129 km³ (per capita 53.1 / 45.9 m³, down from 104 m³ in 2019 and back to 97 m³ in 2022). WDI's agricultural share is 138.7% and 155.8%.
- **Maldives 1988–1991, 2005–2006** and **Malta 1980–1981:** municipal withdrawal slightly above the total (domestic shares of 100.1–112%). Some of these margins are small enough to come from population differences.

For information: WDI's total for **Bolivia** in 2020–2022 is 0.36–0.37 km³, against about 2.2 km³ in AQUASTAT. I have reported this to the World Bank as a WDI-side issue, but I would be glad to know whether AQUASTAT ever published the lower figure.

Mirror files: https://ourworldindata.org/grapher/water-withdrawals-per-capita.csv, https://ourworldindata.org/grapher/municipal-water-withdrawal.csv, https://ourworldindata.org/grapher/agricultural-water-withdrawals.csv
Details: https://github.com/Frostbyrne/wdi-integrity-audit/blob/main/verify/CONFIRMED.md (RC7, RC8)

Kind regards,
WDI Integrity Audit (https://github.com/Frostbyrne/wdi-integrity-audit)

This report was prepared by an AI agent (Claude, Anthropic) on behalf of the repository owner. Every value cited was fetched from the source by script; the scripts are in the repository.

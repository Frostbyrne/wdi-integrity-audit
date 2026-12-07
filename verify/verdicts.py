"""Assign verdicts to the seeded sample, using evidence files produced by elec.py, sec_enrl.py, c1_live.py, b4_coverage
(and hand checks noted in MANUAL)."""
import sys, pandas as pd, numpy as np
sys.path.insert(0, 'verify'); import vlib
S = pd.read_parquet('verify/sample.parquet')
el = pd.read_csv('verify/elec_compare.csv').set_index('flag_id')
c1 = pd.read_csv('verify/c1_live.csv').set_index('flag_id')
b4 = pd.read_csv('verify/b4_coverage.csv').set_index('flag_id')
sec = pd.read_csv('verify/sec_enrl_compare.csv').set_index(['country', 'year'])
T, F, U = 'TRUE ERROR', 'FALSE POSITIVE', 'UNCERTAIN'
IEA = 'IEA data browser api.iea.org/stats/indicator/ElecGenByFuel'

# hand-checked items: flag_id -> (verdict, attribution, root_cause, source_url, source_value, reason)
ILO = 'https://rplumber.ilo.org/data/indicator/?id={}&ref_area={}&timefrom={}&timeto={}&format=.csv'
UISU = 'https://api.uis.unesco.org/api/public/data/indicators?indicator={}&geoUnit={}&start={}&end={}'
MANUAL = {
 50372: (U, 'definition', 'U-definition', 'ITU (WDI footnote: ITU estimate); ITU gender rows use survey age scope (e.g. 15-74)', 'n/a', 'total is an ITU estimate for whole population, sex rows from survey with different age scope; undocumented in WDI but not provably an error'),
 50660: (T, 'upstream ILOSTAT', 'RC7', ILO.format('UNE_DEAP_SEX_AGE_RT_A', 'PRY', 1993, 1993), 'T=5.062 M=2.995 F=2.75 (15+)', 'ILOSTAT itself publishes total above both sexes; WDI copies faithfully'),
 50686: (F, 'convention', 'FP-unknown-sex', 'UNODC victims by sex', 'n/a', 'total victims include victims of unknown sex; total rate may exceed both sex-specific rates'),
 50682: (F, 'convention', 'FP-unknown-sex', 'UNODC victims by sex', 'n/a', 'as above (unknown-sex victims)'),
 50677: (U, 'definition', 'U-definition', 'WDI country-series note GBR VC.IHR.PSRC.P5', 'note: rates computed from E&W + NI + Scotland counts', 'composite UK rate; sex rates may cover different constituent coverage; cannot verify'),
 50564: (F, 'rounding', 'FP-rounding', 'UNICEF/WHO/WB JME', '0.4 vs 0.3/0.3 at 1 decimal', 'values at 1 decimal near 0; within rounding of prevalence estimates by sex from separate models'),
 50565: (F, 'rounding', 'FP-rounding', 'JME', 'same', 'same as GBR 2014'),
 50661: (T, 'upstream ILOSTAT', 'RC7', ILO.format('UNE_DEAP_SEX_AGE_RT_A', 'SGP', 2005, 2005), 'T=3.4 M=4.97 F=6.475', 'ILOSTAT publishes total below both sexes'),
 50414: (U, 'unverified', 'U-definition', 'UIS/WB learning poverty', 'n/a', 'schooling-deprivation component; not reachable in UIS API by code'),
 50455: (T, 'upstream UIS', 'RC7', UISU.format('ROFST.1.CP', 'MNE', 2006, 2006), 'T=3.30 (NAT_EST) M=4.30 F=5.31 (UIS_EST)', 'UIS mixes national total with UIS-estimated sex values; impossible combination is in source'),
 50585: (T, 'WDI (stale, not in source)', 'RC6', ILO.format('EAP_DWAP_SEX_AGE_RT_A', 'MUS', 1983, 1985), '1984 absent from ILOSTAT; WDI M 40.839 + F 14.202 = T 55.041 exactly', 'sex values are contributions to the total (wrong denominator); the year no longer exists in ILOSTAT'),
 50548: (T, 'WDI (stale vs source)', 'RC6', UISU.format('ROFST.2.CP', 'DOM', 2013, 2013), 'UIS T=2.311 vs WDI 0.978', 'WDI total differs from current UIS'),
 50572: (U, 'unverified', 'U-definition', 'JME', 'n/a', 'survey-based total 0.2 above both sexes; could be missing-sex records; not resolved'),
 50597: (T, 'upstream ILOSTAT', 'RC7', ILO.format('UNE_DEAP_SEX_AGE_RT_A', 'PRI', 2002, 2002), 'T=23.267 M=23.967 F=23.457 (15-24)', 'impossible in source at 3 decimals'),
 50447: (T, 'WDI (stale vs source)', 'RC6', UISU.format('NERT.1.CP', 'MNG', 2005, 2005), 'UIS T=90.68 M=90.73 F=90.62 vs WDI 93.29/91.81/93.09', 'WDI values differ from current UIS (which is consistent)'),
 50445: (T, 'WDI + upstream UIS', 'RC6', UISU.format('NERT.1.CP', 'MNE', 2005, 2005), 'UIS T=99.95 M=98.23 F=97.47 vs WDI 100/97.12/98.78', 'WDI sex values differ from UIS; UIS itself also has total above both sexes'),
 50561: (F, 'rounding', 'FP-rounding', 'JME', '36.1 vs 36.2 at 1 decimal', 'one display unit, rounding'),
 50428: (T, 'WDI (stale vs source)', 'RC6', UISU.format('GER.1', 'ABW', 2014, 2014), 'UIS M=115.92 vs WDI M=117.55; UIS T=116.26 F=116.51', 'WDI male value differs from current UIS'),
 50506: (T, 'WDI (stale vs source)', 'RC6', UISU.format('AIR.2.GPV.GLAST', 'GMB', 2013, 2013), 'UIS M=53.70 vs WDI M=54.47', 'WDI male value differs from current UIS'),
 50381: (U, 'definition', 'U-definition', 'ITU/Eurostat (16-74 survey)', 'n/a', 'sex values from Eurostat survey age 16-74, total may be ITU estimate'),
 50582: (F, 'rounding', 'FP-rounding', ILO.format('EAP_DWAP_SEX_AGE_RT_A', 'BTN', 2006, 2006), 'T=40.6 M=40.7 F=42.7', 'published at 1 decimal; 0.1 below male is within rounding'),
 245: (T, 'upstream AQUASTAT', 'RC7', 'AQUASTAT via OWID mirror: ourworldindata.org/grapher/municipal-water-withdrawal.csv and water-withdrawals-per-capita.csv', 'BRN 2009 municipal 0.1515 km3; total ~0.092 km3 (205.6 m3/cap)', 'municipal withdrawal exceeds total withdrawal in AQUASTAT itself; WDI share 164.7% follows'),
 # B2 special
 38177: (F, 'rounding', 'FP-rounding', 'ILO modelled estimates', '99.989', 'sum 0.011 short of 100; rounding of modelled components'),
 41972: (F, 'rounding', 'FP-rounding', 'WHO GHED', '99.99', 'rounding'),
 44620: (T, 'upstream WHO GHED', 'RC7', 'https://ghoapi.azureedge.net/api/GHED_OOPSCHE_SHA2011 and GHED_PVT-DCHE_SHA2011 (AZE 2002)', 'OOP 72.339 > domestic private 72.105 in WHO GHO', 'component exceeds its parent in the source'),
 # C2
 64039: (F, 'convention', 'FP-ratio-aggregate', '', '', 'gender parity index aggregate is a ratio of aggregates, need not lie within member range'),
 62921: (U, 'aggregate', 'RC5', '', '', 'weighted average above member max with 22/23 reporting; missing member could be large-weight imputation'),
 62965: (U, 'aggregate', 'RC5', '', '', '2/3 members; GNI-weighted; missing member Bermuda imputed?'),
 64145: (U, 'aggregate', 'RC5', '', '', 'UIS regional average with 90% coverage; imputation for missing member'),
 64167: (U, 'aggregate', 'RC5', '', '', 'as above'),
 64242: (U, 'aggregate', 'RC5', '', '', 'JMP aggregate, small deviation'),
 64284: (U, 'aggregate', 'RC5', '', '', 'JMP regional aggregate outside member range at 100% pop coverage: suspicious, unresolved'),
 64211: (U, 'aggregate', 'RC5', '', '', 'UIS regional estimate'),
 64274: (U, 'aggregate', 'RC5', '', '', 'as 64284'),
 62891: (T, 'WDI aggregate', 'RC5', '', 'EAP GDI growth 401.7% vs member range [-79.4, 31.8]', 'impossible weighted average; aggregate computation error'),
 # D1
 65792: (T, 'unclear (WDI/UN Comtrade-WITS)', 'other', '', 'CMR fuel exports % merch: 49.5, 0.55, 55.5', 'one-year x10^-2 collapse in a stable, large share; Cameroon exports mostly oil'),
 # D2
 65936: (U, 'FAO imputation', 'other', '', '', 'identical ratio to 15 decimals for 9 years: carried-forward imputation'),
 68229: (F, 'source estimate', 'FP-carry', '', '', 'ICAO/source estimate held constant'),
 66375: (U, 'aggregate', 'other', '', '', ''),
 67980: (F, 'FAO estimate', 'FP-carry', '', '', 'FAO round-number estimate held'),
 71078: (F, 'UN WPP modelled', 'FP-carry', '', '', 'WPP migration assumption constant for small country'),
 66373: (U, 'IMF BoP', 'other', '', '', 'identical to 7 decimals for 9 years: likely fill, unverified'),
 71047: (F, 'IDMC', 'FP-carry', '', '', 'IDMC reports unchanged stock'),
 70630: (F, 'JMP', 'FP-carry', '', '', 'JMP flat extrapolation without new surveys'),
 71249: (F, 'WTO historical', 'FP-carry', '', '', 'rounded historical estimate'),
 70448: (F, 'JMP', 'FP-carry', '', '', 'JMP flat extrapolation'),
}
rows = []
for r in S.itertuples():
    fid = r.flag_id; v = attr = rc = src = sval = reason = ''
    if fid in MANUAL:
        v, attr, rc, src, sval, reason = MANUAL[fid]
    elif r.check == 'A1' and r.series == 'EG.ELC.RNWX.ZS':
        v, attr, rc = T, 'WDI derivation', 'RC1'
        if fid in el.index:
            e = el.loc[fid]
            src, sval = f'{IEA}?countries={vlib.iea_code(r.country)}', f'IEA {r.year}: hydro {e.iea_HYRO}% (WDI {e.HYRO}), non-hydro renewables {e.iea_RNWX}% (WDI {e.RNWX})'
            reason = 'production share cannot be negative; WDI RNWX = RNEW - HYRO exactly; IEA non-hydro renewables >= 0'
        else:
            reason = 'negative weighted average of member shares; inherits negative member values (RC1)'
    elif r.check == 'B2' and 'EG.ELC.RNWX.ZS' in r.series and not r.is_aggregate:
        e = el.loc[fid]
        v, attr = T, 'WDI derivation/ingestion'
        gas = abs(e.NGAS - e.iea_NGAS) > 1
        rc = 'RC2' if gas else 'RC1'
        src = f'{IEA}?countries={vlib.iea_code(r.country)}'
        sval = f'IEA: gas {e.iea_NGAS}% (WDI {e.NGAS}), oil {e.iea_PETR}% (WDI {e.PETR}), hydro {e.iea_HYRO}% (WDI {e.HYRO}), non-hydro RE {e.iea_RNWX}% (WDI {e.RNWX})'
        reason = 'listed sources exceed 100%; IEA shares sum <= 100; WDI ' + ('gas share not in IEA' if gas else 'non-hydro renewables share differs from IEA')
    elif r.check == 'B2' and r.is_aggregate and 'EG.ELC' in r.series:
        if 'FOSL' in r.series:
            v, attr, rc, reason = F, 'aggregate coverage', 'FP-agg-coverage', 'separately weighted aggregates over different reporting members; country-level FOSL = COAL+NGAS+PETR'
        else:
            v, attr, rc, reason = T, 'WDI derivation (inherited)', 'RC1', 'aggregate of RNWX inherits member derivation error; sum of listed sources >100'
    elif r.check == 'B2' and r.is_aggregate and 'SH.XPD' in r.series:
        v, attr, rc, reason = F, 'aggregate coverage', 'FP-agg-coverage', 'three weighted averages over different reporting members; deviation <=1%'
    elif r.check == 'B1' and r.series.startswith('SE.SEC.ENRL.GC'):
        if r.is_aggregate:
            v, attr, rc, reason = F, 'aggregate coverage', 'FP-agg-coverage', 'component aggregates (GC/VO from older UIS bulk vintage) cover different members/years than the total; member-level cause is RC3'
        else:
            s = sec.loc[(r.country, r.year)]
            v, attr, rc = T, 'WDI (mixed UIS vintages)', 'RC3'
            src = UISU.format('20082', r.country, r.year, r.year); sval = f'UIS total {s.uis_tot:.0f}; WDI total {s.wdi_tot:.0f}; WDI GC+VO {s.wdi_gc + s.wdi_vo:.0f}'
            reason = 'WDI total differs from UIS (GC+VO match UIS)' if not s.tot_eq_uis else 'WDI GC/VO (old bulk vintage) do not add to UIS total'
    elif r.check == 'B1':
        v, attr, rc, reason = F, 'rounding', 'FP-rounding', 'aggregate published at 4 significant figures (rel 2e-4)'
    elif r.check == 'B3':
        if r.is_aggregate:
            v, attr, rc, reason = U, 'aggregate', 'RC4', 'aggregate per-capita inherits member inconsistency and coverage differences; not separable'
        else:
            v, attr, rc = T, 'WDI derivation', 'RC4'
            reason = 'GNI per capita (constant) is chained from its own growth series and drifts from GNI(constant)/population; GDP per capita satisfies the identity exactly; no documented convention (metadata: "divided by total population")'
            if r.country == 'SYC':
                reason += '; SYC 1987 also population break'
    elif r.check == 'B4':
        if fid in b4.index and pd.notna(b4.loc[fid].get('n_land')):
            b = b4.loc[fid]
            v, attr, rc = F, 'aggregate coverage', 'FP-agg-coverage'
            reason = f'AGRI.K2 sum over {int(b.n_agri)} members, TOTL.K2 over {int(b.n_land)}; share aggregate = recomputed share over common members ({b.agg_zs:.2f} vs {b.recomp_zs:.2f})'
        else:
            v, attr, rc, reason = U, 'aggregate', 'n/a', 'IDA/IBRD regional total without published membership'
    elif r.check == 'B5':
        if r.is_aggregate:
            v, attr, rc, reason = F, 'aggregate coverage', 'FP-agg-coverage', 'total and sex aggregates are weighted averages over different reporting members'
        else:
            v, attr, rc, reason = U, 'unverified', 'U-definition', 'not hand-checked'
    elif r.check == 'C1':
        c = c1.loc[fid]
        if r.series == 'IP.JRN.ARTC.SC':
            v, attr, rc, reason = U, 'aggregate', 'RC5', 'fractional article counts; small (0.7%) shortfall'
        else:
            v, attr, rc = T, 'WDI aggregate', 'RC5'
            reason = f'live API: aggregate below sum of {int(c.n_rep)}/{int(c.n_mem)} reporting members by {abs(r.rel_dev) * 100:.2f}%; a Sum/Gap-filled total cannot be below the sum of reporting members'
            if r.series.startswith('SH.DTH') or r.series.startswith('SH.MMR'):
                reason += '; likely imported UN IGME/MMEIG group totals (different membership/vintage)'
            if c.live_agg == 0:
                rc = 'RC5'; reason = 'aggregate published as 0 although a member reports (placeholder)'
    elif r.check == 'D1':
        v, attr, rc, reason = U, 'unverified', 'other', 'plausible volatility in small flows; no source check'
    if not v:
        v, reason = U, 'no rule'
    rows.append(dict(flag_id=fid, check=r.check, cls=r._2, country=r.country, series=r.series, year=r.year,
                     values=r.values, verdict=v, attribution=attr, root_cause=rc, source_url=src, source_value=sval, reason=reason,
                     api_url=' '.join(vlib.api_url(r.country, s, r.year) for s in r.series.split(';')[:3])))
o = pd.DataFrame(rows)
o.to_csv('verify/verdicts.csv', index=False)
pop = pd.read_csv('verify/population.csv')
g = o.groupby(['check', 'cls']).verdict.value_counts().unstack(fill_value=0)
for c in [T, F, U]:
    if c not in g: g[c] = 0
g = g.reset_index().merge(pop, left_on=['check', 'cls'], right_on=['check', 'class'], how='left')
g['n'] = g[T] + g[F] + g[U]
g['precision'] = (g[T] / (g[T] + g[F])).round(3)
g['precision_incl_uncertain_as_false'] = (g[T] / g['n']).round(3)
g = g.rename(columns={'cls': 'class_', T: 'true', F: 'false', U: 'uncertain', 0: 'population'})
g = g[['check', 'class_', 'n', 'true', 'false', 'uncertain', 'precision', 'precision_incl_uncertain_as_false', 'population']].rename(columns={'class_': 'class'})
g.to_csv('verify/precision.csv', index=False)
print(g.to_string())
print(o.groupby(['root_cause', 'verdict']).size())
print('source comparisons:', (o.source_url != '').sum())

"""Build the corrections dataset for the WDI integrity audit (root causes RC1-RC8, verify/CONFIRMED.md).

Usage (repo root):  nice -n 19 python -I corrections/build_corrections.py
Inputs : data/wdi.parquet (read with pyarrow filters, only the series involved), data/countries.csv,
         data/series.csv, data/aggregate_membership.csv, out/flags.parquet, checks/*.csv,
         verify/elec_full.csv.gz (WDI vs IEA, all country-years, with IEA waste share), verify/sec_enrl_compare.csv and
         verify/sec_enrl_all.csv.gz (WDI vs UIS 20082), verify/verdicts.csv, verify/c1_live.csv,
         verify/aquastat_owid.csv (AQUASTAT via the OWID mirror); see verify/export_evidence.py. No network access.
Outputs: corrections/corrections.csv.gz, corrections/validation.json, corrections/SUMMARY.md

Only mechanical or source-derived fixes are `replace`; everything else is `withdraw` (impossible value, no
source value) or `flag` (wrong or suspect, but no derivable fix). The rules are documented in RULES below
and repeated in every row's `rule` column.
"""
import json, os, re, sys
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, os.path.join(ROOT, 'checks'))
sys.path.insert(0, os.path.join(ROOT, 'corrections'))
import run_checks as rc  # noqa: E402
import apply_corrections as ac  # noqa: E402

OUT = 'corrections'
SNAPSHOT = '2026-11-11'
C = pd.read_csv('data/countries.csv', keep_default_na=False)
C['is_aggregate'] = C.is_aggregate.astype(str).eq('True')
AGG = set(C.loc[C.is_aggregate, 'code'])
ECON = set(C.loc[~C.is_aggregate, 'code'])
S = pd.read_csv('data/series.csv', keep_default_na=False).set_index('code')
F = pd.read_parquet('out/flags.parquet')
CONV = re.compile(r'precision floor|metadata inconsistency|saturated|smallest published unit|by definition|FAO FRA|'
                  r'age-standardised|earlier data vintage|documented coverage convention|significant digits', re.I)
F['conv'] = F.posthoc_note.fillna('').str.contains(CONV)
FE = F[~F.conv & ~F.below_precision_floor]          # population used in verify/extent.py

WB_API = 'https://api.worldbank.org/v2/country/{}/indicator/{}?date={}&format=json'
UIS_API = 'https://api.uis.unesco.org/api/public/data/indicators?indicator={}&geoUnit={}&start={}&end={}'
IEA_API = 'https://api.iea.org/stats/indicator/ElecGenByFuel?countries={}'
OWID_PC = 'https://ourworldindata.org/grapher/water-withdrawals-per-capita.csv'
OWID_MUN = 'https://ourworldindata.org/grapher/municipal-water-withdrawal.csv'
OWID_AGR = 'https://ourworldindata.org/grapher/agricultural-water-withdrawals.csv'


def load(series, countries=None):
    flt = [('series_code', 'in', sorted(set(series)))]
    if countries is not None:
        flt.append(('country_code', 'in', sorted(set(countries))))
    d = pq.read_table('data/wdi.parquet', filters=flt).to_pandas()
    d['country_code'] = d.country_code.astype(str); d['series_code'] = d.series_code.astype(str)
    d['year'] = d.year.astype(int)
    return d


def pub_lookup(d):
    return d.set_index(['country_code', 'series_code', 'year']).value


ELEC_EV = 'verify/elec_full.csv.gz'
_IEA = pd.read_csv(ELEC_EV, usecols=['country', 'iea_code']).drop_duplicates().set_index('country').iea_code.to_dict()


def iea_code(iso3):
    """IEA data-browser country code (exported by verify/export_evidence.py)."""
    return _IEA.get(iso3, iso3)


def g(x, n=6):
    return f'{x:.{n}g}'


ROWS = []


def add(rcid, c, s, y, pub, cor, action, rule, ev):
    ROWS.append(dict(root_cause_id=rcid, country_code=c, series_code=s, year=int(y), published_value=float(pub),
                     corrected_value=(float(cor) if action == 'replace' else np.nan), action=action, rule=rule,
                     evidence=ev))


RULES = {}

# ------------------------------------------------------------------------------------------------ RC1 / RC2
ELC = ['EG.ELC.COAL.ZS', 'EG.ELC.NGAS.ZS', 'EG.ELC.PETR.ZS', 'EG.ELC.NUCL.ZS', 'EG.ELC.HYRO.ZS', 'EG.ELC.RNEW.ZS',
       'EG.ELC.RNWX.ZS', 'EG.ELC.FOSL.ZS', 'EG.ELC.RNWX.KH']
ed = load(ELC)
EP = pub_lookup(ed)
E = pd.read_csv(ELEC_EV)
E = E[E.wdi_RNWX.notna()].copy()
E['neg'] = E.wdi_RNWX < 0
E['off'] = (E.wdi_RNWX - E.iea_RNWX).abs() > 1



cand = E[E.neg | E.off].copy()
cand['waste'] = cand.iea_WASTE
# WDI's RNWX definition includes biomass; IEA's 'Waste' mixes renewable and non-renewable waste. A WDI value between
# the IEA share without waste and the IEA share with all waste (+1 pp) may be a definitional difference: flag only.
cand['ambiguous'] = ~cand.neg & (cand.wdi_RNWX >= cand.iea_RNWX - 1) & (cand.wdi_RNWX <= cand.iea_RNWX + cand.waste + 1)
sel = cand[~cand.ambiguous]
RULES['RC1'] = ('RNWX.ZS := IEA (wind + solar PV + solar thermal + geothermal + tide + biofuels) / total generation x 100 '
                'where WDI is negative, more than 1 pp below that, or more than 1 pp above it plus the whole IEA waste share; '
                'RNWX.KH := the same IEA generation in kWh. WDI values within [IEA - 1 pp, IEA + waste + 1 pp] may include '
                'renewable waste (definition) and are flagged, not replaced. Negative values without an IEA value '
                '(all aggregates) are withdrawn. Cells whose listed source shares still sum to > 100 (B2) are flagged.')
r_zs = 'IEA-derived non-hydro renewable share (replaces RNEW - HYRO)'
r_kh = 'IEA-derived non-hydro renewable generation, GWh x 1e6'
for r in cand[cand.ambiguous].itertuples():
    add('RC1', r.country, 'EG.ELC.RNWX.ZS', r.year, r.wdi_RNWX, np.nan, 'flag',
        'differs from IEA by > 1 pp but within the IEA waste share: possibly renewable waste (definition), not replaced',
        f'WDI RNWX {g(r.wdi_RNWX, 4)}%; IEA non-hydro renewables excl. waste {g(r.iea_RNWX, 4)}%, waste {g(r.waste, 3)}%; '
        f'{IEA_API.format(iea_code(r.country))}')
done_rnwx = set()
for r in sel.itertuples():
    code = iea_code(r.country)
    ev = (f'WDI RNWX {g(r.wdi_RNWX, 4)}% = RNEW {g(r.wdi_RNEW, 4)} - HYRO {g(r.wdi_HYRO, 4)}; IEA {r.year}: total '
          f'{g(r.iea_tot_gwh)} GWh, hydro {g(r.iea_HYRO, 4)}%, non-hydro renewables {g(r.iea_RNWX, 4)}%'
          + (f' (waste, excluded: {g(r.waste, 3)}%)' if r.waste > 0 else '') + f'; {IEA_API.format(code)}')
    add('RC1', r.country, 'EG.ELC.RNWX.ZS', r.year, r.wdi_RNWX, r.iea_RNWX, 'replace', r_zs, ev)
    done_rnwx.add((r.country, r.year))
    k = (r.country, 'EG.ELC.RNWX.KH', r.year)
    if k in EP.index:
        kh = r.iea_RNWX / 100 * r.iea_tot_gwh * 1e6
        if not np.isclose(EP[k], kh, rtol=1e-9, atol=0.5):
            add('RC1', r.country, 'EG.ELC.RNWX.KH', r.year, EP[k], kh, 'replace', r_kh,
                f'WDI {g(EP[k])} kWh; IEA non-hydro renewables {g(kh)} kWh of {g(r.iea_tot_gwh)} GWh; {IEA_API.format(code)}')
neg = ed[ed.series_code.isin(['EG.ELC.RNWX.ZS', 'EG.ELC.RNWX.KH']) & (ed.value < 0)]
replaced_cy = set(done_rnwx)
for r in neg.itertuples():
    if (r.country_code, r.year) in replaced_cy:
        continue
    kind = 'aggregate' if r.country_code in AGG else 'economy without IEA data'
    add('RC1', r.country_code, r.series_code, r.year, r.value, np.nan, 'withdraw',
        f'negative production ({kind}): impossible, no source value',
        f'{r.series_code} = {g(r.value)} < 0; RNWX is derived as RNEW - HYRO; ' + WB_API.format(r.country_code, r.series_code, r.year))
    if r.series_code == 'EG.ELC.RNWX.ZS':
        done_rnwx.add((r.country_code, r.year))

RULES['RC2'] = ('NGAS.ZS withdrawn where WDI reports > 1 pp of gas-fired generation and IEA reports none; '
                'FOSL.ZS for the same country-year flagged (it includes the phantom gas).')
gas = pd.read_csv(ELEC_EV)
gas = gas[gas.wdi_NGAS.notna() & ((gas.wdi_NGAS - gas.iea_NGAS).abs() > 1) & (gas.iea_NGAS == 0)]
for r in gas.itertuples():
    code = iea_code(r.country)
    add('RC2', r.country, 'EG.ELC.NGAS.ZS', r.year, EP[(r.country, 'EG.ELC.NGAS.ZS', r.year)], np.nan, 'withdraw',
        'gas share not in IEA (IEA gas = 0): withdraw',
        f'WDI gas {g(r.wdi_NGAS, 4)}%, oil {g(r.wdi_PETR, 4)}%; IEA {r.year}: total {g(r.iea_tot_gwh)} GWh, gas 0, oil '
        f'{g(r.iea_PETR, 4)}%; {IEA_API.format(code)}')
    k = (r.country, 'EG.ELC.FOSL.ZS', r.year)
    if k in EP.index:
        add('RC2', r.country, 'EG.ELC.FOSL.ZS', r.year, EP[k], np.nan, 'flag',
            'fossil share includes gas that IEA does not report',
            f'WDI FOSL {g(EP[k], 4)}% vs IEA coal+gas+oil {g(r.iea_FOSL, 4)}%; {IEA_API.format(code)}')

# B2 "listed source shares <= 100": re-run on the provisionally corrected electricity data; every cell still above
# 100 is flagged. Economies: the listed share furthest from IEA (the cell that breaks the sum); aggregates and
# economies without IEA data: the RNWX cell.
fam_e = pd.read_csv('checks/sum100_families.csv', keep_default_na=False, dtype={'total': str})
fam_e = fam_e[fam_e.family == 'elec_sources']
ed_dec = rc.effective_decimals(ed.copy())
ed_cor, _ = ac.apply(ed_dec, ac.validate_corrections(pd.DataFrame(ROWS)))
b2 = rc.check_sum(ed_cor, fam_e, 'B2')
b2 = b2[~(pd.to_numeric(b2.rel_dev, errors='coerce').abs() < rc.PRECISION_FLOOR)]
Ei_ = pd.read_csv(ELEC_EV).set_index(['country', 'year'])
LIST = ['COAL', 'NGAS', 'PETR', 'NUCL', 'HYRO', 'RNWX']
amb_cy = set(zip(cand.loc[cand.ambiguous, 'country'], cand.loc[cand.ambiguous, 'year']))
amb_cells = {(c, 'EG.ELC.RNWX.ZS', y) for c, y in amb_cy}
for r in b2.itertuples():
    rule = 'listed electricity source shares sum to > 100 (B2)'
    s_ = 'EG.ELC.RNWX.ZS'
    ev = f'{r.evidence}; {r.values}'
    if (r.country, r.year) in Ei_.index:
        e = Ei_.loc[(r.country, r.year)]
        cur = {k: ed_cor.loc[(ed_cor.country_code == r.country) & (ed_cor.year == r.year) &
                             (ed_cor.series_code == f'EG.ELC.{k}.ZS'), 'value'] for k in LIST}
        dev = {k: float(v.iloc[0]) - e[f'iea_{k}'] for k, v in cur.items() if len(v)}
        k = max(dev, key=lambda z: abs(dev[z]))
        s_ = f'EG.ELC.{k}.ZS'
        rule += (' after RC1/RC2 corrections' if (r.country, r.year) in replaced_cy else
                 '; RNWX within IEA waste band (not replaced)' if (r.country, r.year) in amb_cy else
                 '; RNWX within 1 pp of IEA') + '; flagged share is the one furthest from IEA'
        ev = (f'{r.evidence}; deviation from IEA (pp): ' + ', '.join(f'{z} {dev[z]:+.3f}' for z in dev) +
              f'; {IEA_API.format(iea_code(r.country))}')
    else:
        rule += '; aggregate (weighted average of member shares, inherits RC1)' if r.country in AGG else '; no IEA data'
    if (r.country, s_, r.year) in amb_cells:
        continue                      # already flagged (waste band); the B2 evidence is the same cell
    add('RC1', r.country, s_, r.year, EP[(r.country, s_, r.year)], np.nan, 'flag', rule, ev)

# ------------------------------------------------------------------------------------------------ RC3
RULES['RC3'] = ('Where exactly one side of SE.SEC.ENRL = GC + VO matches UIS indicator 20082: if GC + VO = UIS, '
                'total := GC + VO; if total = UIS, VO := round(total x UIS GTVP.2T3.V / 100) and GC := total - VO. '
                'WDI totals that differ from UIS with no component evidence are flagged.')
SEC = ['SE.SEC.ENRL', 'SE.SEC.ENRL.GC', 'SE.SEC.ENRL.VO']
sd = load(SEC); SP_ = pub_lookup(sd)
o = pd.read_csv('verify/sec_enrl_compare.csv')
for r in o.itertuples():
    u = UIS_API.format('20082', r.country, r.year, r.year)
    gc, vo, tot = (SP_[(r.country, 'SE.SEC.ENRL.GC', r.year)], SP_[(r.country, 'SE.SEC.ENRL.VO', r.year)],
                   SP_[(r.country, 'SE.SEC.ENRL', r.year)])
    if r.gcvo_eq_uis and not r.tot_eq_uis:
        add('RC3', r.country, 'SE.SEC.ENRL', r.year, tot, gc + vo, 'replace', 'stale total: total := GC + VO (= UIS 20082)',
            f'WDI total {g(tot, 9)}; GC {g(gc, 9)} + VO {g(vo, 9)} = {g(gc + vo, 9)}; UIS 20082 = {g(r.uis_tot, 9)}; {u}')
    elif r.tot_eq_uis and not r.gcvo_eq_uis and pd.notna(r.uis_vozs):
        nvo = float(round(tot * r.uis_vozs / 100))
        ngc = tot - nvo
        uv = UIS_API.format('GTVP.2T3.V', r.country, r.year, r.year)
        ev = (f'WDI total {g(tot, 9)} = UIS 20082; WDI GC {g(gc, 9)} + VO {g(vo, 9)} = {g(gc + vo, 9)}; '
              f'UIS vocational share {g(r.uis_vozs, 6)}%; {u} ; {uv}')
        if not np.isclose(vo, nvo, rtol=0, atol=0.5):
            add('RC3', r.country, 'SE.SEC.ENRL.VO', r.year, vo, nvo, 'replace',
                'stale components: VO := round(total x UIS vocational share / 100)', ev)
        if not np.isclose(gc, ngc, rtol=0, atol=0.5):
            add('RC3', r.country, 'SE.SEC.ENRL.GC', r.year, gc, ngc, 'replace', 'stale components: GC := total - VO', ev)
    else:
        add('RC3', r.country, 'SE.SEC.ENRL', r.year, tot, np.nan, 'flag', 'GC + VO != total; UIS evidence inconclusive',
            f'UIS 20082 = {r.uis_tot}; {u}')
keys3 = set(zip(o.country, o.year))
sa = pd.read_csv('verify/sec_enrl_all.csv.gz')
sa = sa[((sa.wdi - sa.uis).abs() > 0.5) & ~pd.Series(list(zip(sa.country, sa.year)), index=sa.index).isin(keys3)]
for r in sa.itertuples():
    add('RC3', r.country, 'SE.SEC.ENRL', r.year, SP_[(r.country, 'SE.SEC.ENRL', r.year)], np.nan, 'flag',
        'total differs from current UIS 20082; no component evidence',
        f'WDI {g(r.wdi, 9)} vs UIS 20082 {g(r.uis, 9)}; {UIS_API.format("20082", r.country, r.year, r.year)}')

# ------------------------------------------------------------------------------------------------ RC4
RULES['RC4'] = ('Economies only: FLAG NY.GNP.PCAP.KD/.KN where it deviates from NY.GNP.MKTP.KD/.KN / SP.POP.TOTL '
                'by > 0.5% while GDP per capita satisfies the same identity (control) and no documented coverage convention '
                'applies; the identity-implied value is given in evidence. Not replaced: an independent plausibility test '
                '(GNI/GDP per capita vs current-price GNI/GDP) does not establish which series is wrong. '
                'Aggregate flags (UNCERTAIN in verification) are flagged.')
GN = ['NY.GNP.PCAP.KD', 'NY.GNP.MKTP.KD', 'NY.GNP.PCAP.KN', 'NY.GNP.MKTP.KN', 'SP.POP.TOTL', 'NY.GDP.PCAP.KD',
      'NY.GDP.MKTP.KD', 'NY.GDP.PCAP.KN', 'NY.GDP.MKTP.KN', 'NY.GNP.MKTP.CD', 'NY.GDP.MKTP.CD']
gd = load(GN)
W4 = gd.pivot_table(index=['country_code', 'year'], columns='series_code', values='value', aggfunc='first')
conv4 = set(zip(F.loc[(F.check == 'B3') & F.conv, 'country'], F.loc[(F.check == 'B3') & F.conv, 'year'],
                F.loc[(F.check == 'B3') & F.conv, 'series'].str.split(';').str[0]))
rc4_stats = {}
rc4_implied = []   # (country, series, year, published, identity-implied) for the plausibility test
for k in ['KD', 'KN']:
    pc, mk, gpc, gmk = f'NY.GNP.PCAP.{k}', f'NY.GNP.MKTP.{k}', f'NY.GDP.PCAP.{k}', f'NY.GDP.MKTP.{k}'
    w = W4[W4.index.get_level_values(0).isin(ECON)]
    w = w[w[pc].notna() & w[mk].notna() & w['SP.POP.TOTL'].notna()]
    exp = w[mk] / w['SP.POP.TOTL']
    dev = w[pc] / exp - 1
    ctrl = w[gpc] * w['SP.POP.TOTL'] / w[gmk] - 1
    bad = dev.abs() > 0.005
    rc4_stats[k] = dict(country_years=int(len(w)), above_0_5pct=int(bad.sum()))
    for (c, y) in w.index[bad.values]:
        d, cv = dev[(c, y)], ctrl[(c, y)]
        ev = (f'{pc} {g(w.at[(c, y), pc], 8)} vs {mk} / SP.POP.TOTL = {g(exp[(c, y)], 8)} ({100 * d:+.2f}%); '
              f'GDP control {gpc} x pop / {gmk} - 1 = {100 * cv:+.3f}%; ' + WB_API.format(c, pc, y))
        if (c, y, pc) in conv4:
            add('RC4', c, pc, y, w.at[(c, y), pc], np.nan, 'flag', 'documented coverage convention (country-series note): not replaced', ev)
        elif not (abs(cv) <= 0.005):
            add('RC4', c, pc, y, w.at[(c, y), pc], np.nan, 'flag', 'GDP per-capita control also fails (population basis differs): not replaced', ev)
        else:
            rc4_implied.append((c, pc, y, w.at[(c, y), pc], exp[(c, y)]))
            add('RC4', c, pc, y, w.at[(c, y), pc], np.nan, 'flag',
                f'identity violated: per capita != {mk} / SP.POP.TOTL; identity-implied value {g(exp[(c, y)], 8)} given in evidence, '
                'not applied because which series is wrong is undetermined (independent check inconclusive)', ev)
a4 = FE[(FE.check == 'B3') & FE.series.str.contains('NY.GNP.PCAP.K') & FE.is_aggregate]
for r in a4.itertuples():
    pc = r.series.split(';')[0]
    add('RC4', r.country, pc, r.year, W4.at[(r.country, r.year), pc], np.nan, 'flag',
        'aggregate per-capita GNI inconsistent with GNI / population (UNCERTAIN in verification)', f'{r.values}; expected {r.expected}')

# ------------------------------------------------------------------------------------------------ RC5
RULES['RC5'] = ('C1 flags (aggregate below the sum of its reporting members; above precision floor, not a documented convention, '
                'IP.JRN.ARTC.SC excluded as uncertain). Where every member reports and the series is aggregated by "Sum" '
                '(non-negative series only, as in C1), aggregate := member sum. Otherwise flagged as a lower-bound violation '
                '(including "Gap-filled total" series, whose imputation rule is not public).')
mem = pd.read_csv('data/aggregate_membership.csv', keep_default_na=False)
membership = {r.aggregate: set(r.members.split(';')) for r in mem.itertuples() if r.members and r.aggregate in AGG}
c5 = FE[(FE.check == 'C1') & (FE.series != 'IP.JRN.ARTC.SC')].copy()
RC5_SERIES = sorted(c5.series.unique())
cd = load(RC5_SERIES)
memf = pd.DataFrame([(a, m) for a, ms in membership.items() for m in ms], columns=['agg', 'country_code'])
ms = cd.merge(memf, on='country_code').groupby(['agg', 'series_code', 'year']).agg(msum=('value', 'sum'), n=('value', 'size'))
CP = pub_lookup(cd)
for r in c5.itertuples():
    s, n = ms.loc[(r.country, r.series, r.year)]
    nm = len(membership[r.country])
    pub = CP[(r.country, r.series, r.year)]
    meth = S.at[r.series, 'aggregation_method']
    ev = (f'{r.country} {r.series} {r.year} = {g(pub, 10)}; {int(n)}/{nm} members report, member sum {g(s, 10)} '
          f'({100 * (pub / s - 1):+.2f}%); aggregation method "{meth}"; ' + WB_API.format(r.country, r.series, r.year))
    if n == nm and meth == 'Sum' and s > pub:
        add('RC5', r.country, r.series, r.year, pub, s, 'replace', 'all members report: aggregate := member sum', ev)
    elif n == nm:
        add('RC5', r.country, r.series, r.year, pub, np.nan, 'flag', f'all members report but method is "{meth}": aggregate below member sum', ev)
    else:
        add('RC5', r.country, r.series, r.year, pub, np.nan, 'flag', 'lower-bound violation: aggregate below the sum of reporting members', ev)

# ------------------------------------------------------------------------------------------------ RC6 / RC7
RULES['RC6'] = 'Flag: WDI value differs from the current source (UIS/ILOSTAT); refresh from source. Sampled confirmations only.'
RULES['RC7'] = 'Flag: the impossible value is already in the source agency\'s data (UPSTREAM); report to the source.'
V = pd.read_csv('verify/verdicts.csv')
for r in V[V.root_cause.isin(['RC6', 'RC7']) & (V.verdict == 'TRUE ERROR')].itertuples():
    for part in r.values.split('; '):
        s, val = part.split('=')
        add(r.root_cause, r.country, s, r.year, float(val), np.nan, 'flag',
            ('stale vs current source' if r.root_cause == 'RC6' else f'impossible in source ({r.attribution})'),
            f'{r.source_value}; {r.source_url}')
AQ = pd.read_csv('verify/aquastat_owid.csv').set_index(['country', 'year'])
opc, omun, oagr = (AQ[c].dropna() for c in ('withdrawal_per_capita_m3', 'municipal_m3', 'agricultural_m3'))
wd = load(['ER.H2O.FWTL.K3', 'ER.H2O.FWAG.ZS', 'ER.H2O.FWDM.ZS', 'ER.H2O.FWIN.ZS', 'SP.POP.TOTL'],
          ['BOL', 'BRN', 'MDV', 'MLT', 'NAM'])
WP = pub_lookup(wd)
have = {(x['country_code'], x['series_code'], x['year']) for x in ROWS}


def aq_total(c, y):
    if (c, y) in opc.index and (c, 'SP.POP.TOTL', y) in WP.index:
        return opc[(c, y)] * WP[(c, 'SP.POP.TOTL', y)] / 1e9
    return np.nan


h2o = F[(F.check == 'A1') & F.series.str.startswith('ER.H2O') & F.country.isin(['BRN', 'MDV', 'MLT', 'NAM'])]
for r in h2o.itertuples():
    k = (r.country, r.series, r.year)
    if k in have:
        continue
    tot = aq_total(r.country, r.year)
    part = (omun if r.series == 'ER.H2O.FWDM.ZS' else oagr).get((r.country, r.year), np.nan) / 1e9
    url = OWID_MUN if r.series == 'ER.H2O.FWDM.ZS' else OWID_AGR
    if np.isfinite(tot) and np.isfinite(part) and part > tot:
        ev = (f'WDI {r.series} = {g(WP[k], 5)}%; AQUASTAT (OWID mirror) {"municipal" if "FWDM" in r.series else "agricultural"} '
              f'{g(part, 4)} km3 > total {g(tot, 4)} km3 (per-capita {g(opc[(r.country, r.year)], 5)} m3 x WDI population); '
              f'{url} ; {OWID_PC}')
        note = 'impossible in source (AQUASTAT, via OWID mirror)' + ('' if r.country == 'BRN' else '; not in the hand-verified sample')
    else:
        ev = f'WDI {r.series} = {g(WP[k], 5)}%; AQUASTAT mirror inconclusive for this year (total {g(tot, 4)}, component {g(part, 4)} km3)'
        note = 'share > 100%, same pattern as Brunei; source not confirmed'
    add('RC7', r.country, r.series, r.year, WP[k], np.nan, 'flag', note, ev)

# ------------------------------------------------------------------------------------------------ RC8
RULES['RC8'] = ('Flag: Bolivia ER.H2O.FWTL.K3 2020-2022 (~0.36 km3) is ~6x below AQUASTAT (~2.2 km3); the 2020-2021 sector '
                'shares computed on it are flagged too. The AQUASTAT-implied value is cited in evidence; no replacement '
                '(AQUASTAT accessed via the OWID mirror only).')
for y in (2020, 2021, 2022):
    tot = aq_total('BOL', y)
    add('RC8', 'BOL', 'ER.H2O.FWTL.K3', y, WP[('BOL', 'ER.H2O.FWTL.K3', y)], np.nan, 'flag',
        'total withdrawal ~6x below AQUASTAT; restore from AQUASTAT',
        f'WDI {g(WP[("BOL", "ER.H2O.FWTL.K3", y)], 4)} km3 (2019: {g(WP[("BOL", "ER.H2O.FWTL.K3", 2019)], 4)}); AQUASTAT per capita '
        f'{g(opc[("BOL", y)], 5)} m3 x WDI population = {g(tot, 4)} km3; agricultural {g(oagr[("BOL", y)] / 1e9, 4)} km3; '
        f'{OWID_PC} ; ' + WB_API.format('BOL', 'ER.H2O.FWTL.K3', y))
    if y < 2022:
        for s in ['ER.H2O.FWAG.ZS', 'ER.H2O.FWDM.ZS', 'ER.H2O.FWIN.ZS']:
            add('RC8', 'BOL', s, y, WP[('BOL', s, y)], np.nan, 'flag', 'share computed on the wrong total',
                f'WDI {s} = {g(WP[("BOL", s, y)], 5)}% (2019: {g(WP[("BOL", s, 2019)], 4)}%); denominator FWTL '
                f'{g(WP[("BOL", "ER.H2O.FWTL.K3", y)], 4)} km3 vs AQUASTAT {g(tot, 4)} km3; ' + WB_API.format('BOL', s, y))

# ------------------------------------------------------------------------------------------------ write
corr = pd.DataFrame(ROWS)
corr = ac.validate_corrections(corr)
rep = corr[corr.action == 'replace']
assert (rep.published_value != rep.corrected_value).all()
corr = corr.sort_values(['root_cause_id', 'action', 'series_code', 'country_code', 'year']).reset_index(drop=True)
ac.write_corrections(corr, os.path.join(OUT, 'corrections.csv.gz'))
corr = ac.read_corrections(os.path.join(OUT, 'corrections.csv.gz'))   # validate on the round-tripped file
counts = corr.groupby(['root_cause_id', 'action']).size().unstack(fill_value=0)
print(counts)

# ================================================================================================ validation
V_ = {'snapshot_release': SNAPSHOT, 'counts': {k: {a: int(v) for a, v in row.items()} for k, row in counts.iterrows()},
      'rules': RULES}

# --- data subset: every series a correction touches + the series the re-run checks need
share = pd.read_csv('checks/share_series.csv')
fam = pd.read_csv('checks/sum100_families.csv', keep_default_na=False, dtype={'total': str})
addi = pd.read_csv('checks/posthoc_additive.csv', keep_default_na=False, dtype={'total': str})
pcp = pd.read_csv('checks/percapita_pairs.csv', keep_default_na=False)
fam = fam[fam.family.isin(['elec_sources', 'elec_fossil'])]
addi = addi[addi.family == 'sec_pupils']
pcp = pcp[pcp.per_capita.isin(['NY.GNP.PCAP.KD', 'NY.GNP.PCAP.KN', 'NY.GDP.PCAP.KD', 'NY.GDP.PCAP.KN'])]
need = set(corr.series_code) | set(ELC) | set(SEC) | set(GN) | set(RC5_SERIES)
L = load(need)
L = rc.effective_decimals(L)
a1_codes = set(share.code) & need


def run(d):
    res = {'A1': rc.check_a1(d, a1_codes), 'B1 sec_pupils': rc.check_sum(d, addi, 'B1'),
           'B2 elec': rc.check_sum(d, fam, 'B2'), 'B3 GNI/GDP const': rc.check_b3(d, pcp),
           'C1 RC5 series': rc.check_c1(d, set(RC5_SERIES), membership)}
    out = {}
    for k, f in res.items():
        f = f.copy()
        if k.split()[0] in ('A1', 'B1', 'B2', 'C1'):
            f = f[~(pd.to_numeric(f.rel_dev, errors='coerce').abs() < rc.PRECISION_FLOOR)]
        f['isagg'] = f.country.isin(AGG)
        sub = {}
        if k == 'A1':
            for s in ['EG.ELC.RNWX.ZS', 'ER.H2O.FWAG.ZS', 'ER.H2O.FWDM.ZS']:
                x = f[f.series == s]; sub[s] = {'economies': int((~x.isagg).sum()), 'aggregates': int(x.isagg.sum())}
        elif k == 'B2 elec':
            for fam_ in ['elec_sources', 'elec_fossil']:
                x = f[f.evidence.str.contains(f'family {fam_}:')]
                sub[fam_] = {'economies': int((~x.isagg).sum()), 'aggregates': int(x.isagg.sum())}
        elif k == 'B3 GNI/GDP const':
            for s in pcp.per_capita:
                x = f[f.series.str.startswith(s + ';')]; sub[s] = {'economies': int((~x.isagg).sum()), 'aggregates': int(x.isagg.sum())}
        out[k] = {'economies': int((~f.isagg).sum()), 'aggregates': int(f.isagg.sum()), **({'by': sub} if sub else {})}
    return out


print('checks before'); before = run(L)
L2, st = ac.apply(L, corr)
L3, st2 = ac.apply(L2, corr)
idem = bool(L3.reset_index(drop=True).equals(L2.reset_index(drop=True)))
st_counts = st.groupby(['action', 'status']).size()
V_['apply'] = {'first_run': {f'{a}/{s}': int(n) for (a, s), n in st_counts.items()},
               'second_run': {f'{a}/{s}': int(n) for (a, s), n in st2.groupby(['action', 'status']).size().items()},
               'idempotent_on_audited_data': idem}
print(V_['apply'])
print('checks after'); after = run(L2)
V_['checks_before_after'] = {k: {'before': before[k], 'after': after[k]} for k in before}
V_['checks_note'] = ('Checks re-run with checks/run_checks.py functions on the series involved, before and after '
                     'apply_corrections; counts above the post-hoc precision floor (A1/B1/B2/C1), no convention annotation. '
                     'Withdrawn cells drop out of identities that need them.')

# --- comparisons with source data
srcv = {}
x = corr[(corr.root_cause_id == 'RC1') & (corr.action == 'replace') & (corr.series_code == 'EG.ELC.RNWX.ZS')]
Ei = pd.read_csv(ELEC_EV).set_index(['country', 'year'])
m = Ei.loc[list(zip(x.country_code, x.year))]
srcv['RC1'] = {
    'replaced_share_cells': int(len(x)),
    'max_abs_diff_corrected_vs_IEA_pp': float((x.corrected_value.to_numpy() - m.iea_RNWX.to_numpy()).__abs__().max()),
    'note': 'corrected = IEA by construction; the independent signals are B2 before/after and the HYRO agreement below',
    'published_mean_abs_diff_vs_IEA_pp': float((x.published_value.to_numpy() - m.iea_RNWX.to_numpy()).__abs__().mean()),
    'replaced_cells_where_WDI_hydro_within_1pp_of_IEA': int(((m.wdi_HYRO - m.iea_HYRO).abs() <= 1).sum()),
    'replaced_cells_where_WDI_total_basis_differs (hydro > 1pp off)': int(((m.wdi_HYRO - m.iea_HYRO).abs() > 1).sum()),
    'not_replaced_economy_cells_within_1pp_of_IEA': int((~(Ei.wdi_RNWX < 0) & ((Ei.wdi_RNWX - Ei.iea_RNWX).abs() <= 1)).sum()),
}
x = corr[(corr.root_cause_id == 'RC2') & (corr.series_code == 'EG.ELC.FOSL.ZS')]
m = Ei.loc[list(zip(x.country_code, x.year))]
srcv['RC2'] = {'withdrawn_gas_cells': int(((corr.root_cause_id == 'RC2') & (corr.action == 'withdraw')).sum()),
               'flagged_FOSL_cells': int(len(x)),
               'FOSL_minus_IEA_fossil_pp_median': float((m.wdi_FOSL - m.iea_FOSL).median()),
               'FOSL_minus_(COAL+PETR)_equals_phantom_gas_cells': int(((m.wdi_FOSL - m.wdi_COAL.fillna(0) - m.wdi_PETR - m.wdi_NGAS).abs() < 0.01).sum())}
o2 = o.set_index(['country', 'year'])
x = corr[(corr.root_cause_id == 'RC3') & (corr.action == 'replace')]
xt = x[x.series_code == 'SE.SEC.ENRL']
mt = o2.loc[list(zip(xt.country_code, xt.year))]
L2w = L2[L2.series_code.isin(SEC)].pivot_table(index=['country_code', 'year'], columns='series_code', values='value')
kk = sorted(set(zip(x.country_code, x.year)))
lw = L2w.loc[kk]
srcv['RC3'] = {'replaced_totals': int(len(xt)), 'max_abs_diff_total_vs_UIS': float((xt.corrected_value.to_numpy() - mt.uis_tot.to_numpy()).__abs__().max()),
               'replaced_component_cells': int((x.series_code != 'SE.SEC.ENRL').sum()),
               'country_years_corrected': len(kk),
               'after: max |GC + VO - total| over corrected country-years': float((lw['SE.SEC.ENRL.GC'] + lw['SE.SEC.ENRL.VO'] - lw['SE.SEC.ENRL']).abs().max()),
               'after: max |total - UIS 20082|': float((lw['SE.SEC.ENRL'] - o2.loc[kk].uis_tot).abs().max())}
rr = []
for (c4, s4, y4, pub4, imp4) in rc4_implied:
    k = 'KD' if s4.endswith('KD') else 'KN'
    w = W4.loc[(c4, y4)]
    gdp_pc = w[f'NY.GDP.PCAP.{k}']; cur = w['NY.GNP.MKTP.CD'] / w['NY.GDP.MKTP.CD']
    rr.append((pub4 / gdp_pc - cur, imp4 / gdp_pc - cur))
rr = np.array(rr, float); ok = np.isfinite(rr).all(axis=1)
srcv['RC4'] = {'replaced': 0, 'flagged_identity_violation_with_implied_value': len(rc4_implied),
               'flagged_GDP_control_failed': int(corr.rule.str.contains('GDP per-capita control').sum()),
               'flagged_coverage_convention': int(corr.rule.str.contains('coverage convention').sum()),
               'plausibility_GNIpc/GDPpc_vs_current_price_GNI/GDP': {
                   'n': int(ok.sum()),
                   'median_abs_gap_published': float(np.median(np.abs(rr[ok, 0]))),
                   'median_abs_gap_corrected': float(np.median(np.abs(rr[ok, 1]))),
                   'share_cells_closer_after_correction': float(np.mean(np.abs(rr[ok, 1]) < np.abs(rr[ok, 0])))},
               'note': ('constant-price GNI/GDP per-capita ratio compared with the current-price GNI/GDP ratio '
                        '(net primary income share), an independent plausibility check; it is not a source value')}
cl = pd.read_csv('verify/c1_live.csv')
x = corr[(corr.root_cause_id == 'RC5') & (corr.action == 'replace')].set_index(['country_code', 'series_code', 'year'])
j = cl.set_index(['agg', 'series', 'year'])
j.index.names = x.index.names
j = j.join(x[['corrected_value']], how='inner')
srcv['RC5'] = {'replaced': int(len(x)),
               'sampled_live_rechecks_with_replacement': int(len(j)),
               'max_rel_diff_corrected_vs_live_member_sum': float(((j.corrected_value - j.live_member_sum) / j.live_member_sum).abs().max()) if len(j) else None,
               'note': 'live member sums fetched from api.worldbank.org on 2026-12-07 (verify/c1_live.csv)'}
srcv['RC8'] = {f'BOL {y}': {'WDI_km3': float(WP[('BOL', 'ER.H2O.FWTL.K3', y)]), 'AQUASTAT_implied_km3': float(aq_total('BOL', y))} for y in (2020, 2021, 2022)}
V_['source_comparisons'] = srcv
json.dump(V_, open(os.path.join(OUT, 'validation.json'), 'w'), indent=1, default=float)

# ================================================================================================ SUMMARY.md
TITLES = {'RC1': 'Non-hydro renewable electricity derived by subtracting mismatched inputs (WDI)',
          'RC2': 'Gas shares that IEA does not report (WDI vs source)',
          'RC3': 'Secondary enrolment total and components from two UIS vintages (WDI)',
          'RC4': 'Constant-price GNI per capita inconsistent with GNI / population (WDI)',
          'RC5': 'Additive aggregates below the sum of their reporting members (WDI aggregation)',
          'RC6': 'WDI values that no longer match the current source (WDI, stale ingestion)',
          'RC7': 'Impossible values already in the source (UPSTREAM)',
          'RC8': "Bolivia's total water withdrawal 2020-2022 (WDI vs source)"}
lines = ['# Corrections dataset: summary', '',
         f'Generated by `corrections/build_corrections.py` from the WDI release of {SNAPSHOT} (bulk CSV downloaded 2026-12-07).',
         '`corrections.csv.gz` columns: root_cause_id, country_code, series_code, year, published_value, corrected_value, '
         'action, rule, evidence. Apply with `corrections/apply_corrections.py` (touches only cells whose current value equals '
         'published_value; idempotent). Full numbers: `validation.json`.', '',
         '| RC | replace | withdraw | flag | total |', '|---|---:|---:|---:|---:|']
for k in sorted(counts.index):
    rw = counts.loc[k]
    lines.append(f"| {k} | {rw.get('replace', 0):,} | {rw.get('withdraw', 0):,} | {rw.get('flag', 0):,} | {rw.sum():,} |")
tot = counts.sum()
lines.append(f"| **all** | **{tot.get('replace', 0):,}** | **{tot.get('withdraw', 0):,}** | **{tot.get('flag', 0):,}** | **{tot.sum():,}** |")
lines += ['', f"Apply test on the audited data: {V_['apply']['first_run']}; second run: {V_['apply']['second_run']}; "
              f"idempotent: {V_['apply']['idempotent_on_audited_data']}.", '']
CB = V_['checks_before_after']


def ba(key, sub=None):
    b, a = CB[key]['before'], CB[key]['after']
    if sub:
        b, a = b['by'][sub], a['by'][sub]
    return f"{b['economies']:,} economy + {b['aggregates']:,} aggregate flags before -> {a['economies']:,} + {a['aggregates']:,} after"


VAL = {
 'RC1': [f"A1 negative RNWX: {ba('A1', 'EG.ELC.RNWX.ZS')}.",
         f"B2 listed electricity shares > 100: {ba('B2 elec', 'elec_sources')}.",
         f"Corrected shares equal IEA by construction (max diff {srcv['RC1']['max_abs_diff_corrected_vs_IEA_pp']:.2g} pp); "
         f"published values were {srcv['RC1']['published_mean_abs_diff_vs_IEA_pp']:.2f} pp off on average. "
         f"In {srcv['RC1']['replaced_cells_where_WDI_hydro_within_1pp_of_IEA']:,} of {srcv['RC1']['replaced_share_cells']:,} replaced cells WDI's own hydro share agrees with IEA "
         f"within 1 pp, so the replacement is on the same generation basis; in {srcv['RC1']['replaced_cells_where_WDI_total_basis_differs (hydro > 1pp off)']:,} it is not."],
 'RC2': [f"B2 fossil = coal + gas + oil: {ba('B2 elec', 'elec_fossil')} (withdrawn gas cells leave the identity unevaluable).",
         f"Flagged FOSL cells exceed IEA coal + gas + oil by a median {srcv['RC2']['FOSL_minus_IEA_fossil_pp_median']:.2f} pp."],
 'RC3': [f"B1 SE.SEC.ENRL = GC + VO: {ba('B1 sec_pupils')}.",
         f"Corrected totals match UIS 20082 (max diff {srcv['RC3']['max_abs_diff_total_vs_UIS']:g}); after correction max |GC + VO - total| = "
         f"{srcv['RC3']['after: max |GC + VO - total| over corrected country-years']:g} and max |total - UIS| = {srcv['RC3']['after: max |total - UIS 20082|']:g} "
         f"over the {srcv['RC3']['country_years_corrected']} corrected country-years."],
 'RC4': [f"B3 NY.GNP.PCAP.KD: {ba('B3 GNI/GDP const', 'NY.GNP.PCAP.KD')}; NY.GNP.PCAP.KN: {ba('B3 GNI/GDP const', 'NY.GNP.PCAP.KN')}.",
         f"Control: NY.GDP.PCAP.KD {ba('B3 GNI/GDP const', 'NY.GDP.PCAP.KD')}; NY.GDP.PCAP.KN {ba('B3 GNI/GDP const', 'NY.GDP.PCAP.KN')} (untouched).",
         f"Plausibility: the gap between constant-price GNIpc/GDPpc and the current-price GNI/GDP ratio has median "
         f"{srcv['RC4']['plausibility_GNIpc/GDPpc_vs_current_price_GNI/GDP']['median_abs_gap_published']:.4f} for published values and "
         f"{srcv['RC4']['plausibility_GNIpc/GDPpc_vs_current_price_GNI/GDP']['median_abs_gap_corrected']:.4f} after correction; "
         f"{100 * srcv['RC4']['plausibility_GNIpc/GDPpc_vs_current_price_GNI/GDP']['share_cells_closer_after_correction']:.0f}% of replaced cells move closer. "
         "This is inconclusive: it does not show which chain is right, so the replacement rests on the stated assumption.",
         "Not validated against an external source: national GNI per capita in constant prices is not published independently of WDI here."],
 'RC5': [f"C1 on the {len(RC5_SERIES)} affected series: {ba('C1 RC5 series')}; the remaining flags are the {int(counts.loc['RC5'].get('flag', 0)):,} flagged "
         f"RC5 cells plus {CB['C1 RC5 series']['after']['aggregates'] - int(counts.loc['RC5'].get('flag', 0)):,} C1 flags outside RC5 "
         "(documented conventions or below the 0.1% vintage threshold, IP.JRN.ARTC.SC).",
         f"{srcv['RC5']['sampled_live_rechecks_with_replacement']} replaced cells were in the live re-check sample; max relative difference between the "
         f"replacement and the live member sum: {srcv['RC5']['max_rel_diff_corrected_vs_live_member_sum']:.1g} (float round-off). "
         "No external source value exists for the aggregates; the replacement is the plain sum of the published member values."],
 'RC6': ['Flags only (sampled confirmations; extent not quantified data-wide).'],
 'RC7': ['Flags only; no WDI-side correction. Brunei verified against the AQUASTAT mirror; Maldives, Malta and Namibia shares are '
         'checked against the same mirror in the evidence column but were not in the hand-verified sample.'],
 'RC8': ['; '.join(f"{k}: WDI {v['WDI_km3']:.3f} km3 vs AQUASTAT-implied {v['AQUASTAT_implied_km3']:.2f} km3" for k, v in srcv['RC8'].items()) + '.'],
}
for k in sorted(TITLES):
    rw = counts.loc[k] if k in counts.index else pd.Series(dtype=int)
    lines += [f'## {k}. {TITLES[k]}', '', f'**Rule.** {RULES[k]}', '',
              '**Counts.** ' + ', '.join(f'{a}: {int(rw.get(a, 0)):,}' for a in ['replace', 'withdraw', 'flag']), '']
    sub = corr[corr.root_cause_id == k].groupby(['action', 'rule']).size()
    lines += ['| action | rule | cells |', '|---|---|---:|'] + [f'| {a} | {r} | {n:,} |' for (a, r), n in sub.items()] + ['']
    lines += ['**Validation.**', ''] + [f'- {v}' for v in VAL[k]] + ['']
open(os.path.join(OUT, 'SUMMARY.md'), 'w').write('\n'.join(lines))
print(json.dumps(V_['checks_before_after'], indent=1))
print(json.dumps(srcv, indent=1, default=float))

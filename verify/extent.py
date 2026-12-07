import sys, re, pandas as pd, numpy as np
sys.path.insert(0, 'verify'); import vlib
f = pd.read_parquet('out/flags.parquet')
CONV = re.compile(r'precision floor|metadata inconsistency|saturated|smallest published unit|by definition|FAO FRA|age-standardised|earlier data vintage|documented coverage convention|significant digits', re.I)
f['conv'] = f.posthoc_note.fillna('').str.contains(CONV)
e = f[~f.conv & ~f.below_precision_floor]
def ext(name, m, d=e):
    x = d[m]; print(f'{name}: flags={len(x)} economies={x[~x.is_aggregate].country.nunique()} aggregates={x[x.is_aggregate].country.nunique()} series={x.series.nunique()} cells(country-year)={x[["country","year"]].drop_duplicates().shape[0]}')
ext('RC1 RNWX (A1)', (e.check == 'A1') & (e.series == 'EG.ELC.RNWX.ZS'))
ext('RC1 RNWX (B2 le, non-FOSL)', (e.check == 'B2') & e.series.str.contains('RNWX'))
ext('RC3 sec enrl country', (e.check == 'B1') & e.series.str.startswith('SE.SEC.ENRL.GC') & ~e.is_aggregate)
ext('RC3 sec enrl aggregates (FP)', (e.check == 'B1') & e.series.str.startswith('SE.SEC.ENRL.GC') & e.is_aggregate)
ext('RC4 GNI pcap const country', (e.check == 'B3') & e.series.str.contains('NY.GNP.PCAP.K') & ~e.is_aggregate)
ext('RC4 all B3 incl conv', (f.check == 'B3') & f.series.str.contains('NY.GNP.PCAP.K'), f)
ext('RC5 C1', (e.check == 'C1') & (e.series != 'IP.JRN.ARTC.SC'))
print(e[(e.check == 'C1')].groupby('series').size().sort_values(ascending=False).head(8).to_dict())
ext('RC10 water', e.series.str.startswith('ER.H2O'))
print(e[e.series.str.startswith('ER.H2O')].groupby(['country', 'series']).size().to_dict())
ext('B5 country-level', (e.check == 'B5') & ~e.is_aggregate)
ext('B4 all (FP)', e.check == 'B4')
# data-wide RC4
w = vlib.wide(['NY.GNP.PCAP.KD', 'NY.GNP.MKTP.KD', 'NY.GNP.PCAP.KN', 'NY.GNP.MKTP.KN', 'SP.POP.TOTL'])
ctry = set(pd.read_csv('data/countries.csv').query('~is_aggregate').code)
w = w[w.index.get_level_values(0).isin(ctry)]
for k in ['KD', 'KN']:
    r = w[f'NY.GNP.PCAP.{k}'] * w['SP.POP.TOTL'] / w[f'NY.GNP.MKTP.{k}'] - 1
    r = r.dropna(); bad = r.abs() > 0.005
    print(f'RC4 data-wide {k}: {bad.sum()} of {len(r)} country-years off >0.5%, economies {r[bad].index.get_level_values(0).nunique()}, max {r.abs().max():.3f}')
o = pd.read_parquet('verify/elec_full.parquet')
d = (o.wdi_RNWX - o.iea_RNWX).abs() > 1
print('RC1 data-wide: RNWX >1pp from IEA', d.sum(), 'countries', o[d].country.nunique(), 'negative WDI', (o.wdi_RNWX < 0).sum(), o[o.wdi_RNWX < 0].country.nunique())
g = (o.wdi_NGAS - o.iea_NGAS).abs() > 1
print('RC2 NGAS', g.sum(), o[g].country.nunique(), sorted(o[g].country.unique()))
s = pd.read_parquet('verify/sec_enrl_all.parquet'); dd = (s.wdi - s.uis).abs() > 0.5
print('RC3 data-wide WDI SE.SEC.ENRL != UIS', dd.sum(), 'of', len(s), 'countries', s[dd].country.nunique())

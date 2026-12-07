import sys, pandas as pd, numpy as np, re
sys.path.insert(0, 'verify'); import vlib
f = pd.read_parquet('out/flags.parquet')
f = f[(f.check == 'B1') & f.series.str.startswith('SE.SEC.ENRL.GC') & ~f.is_aggregate & ~f.below_precision_floor]
w = vlib.wide(['SE.SEC.ENRL', 'SE.SEC.ENRL.GC', 'SE.SEC.ENRL.VO', 'SE.SEC.ENRL.VO.ZS'], f.country.unique())
rows = []
for c in sorted(f.country.unique()):
    u = vlib.uis(['20082', 'GTVP.2T3.V'], c, 1970, 2025)
    for y in f[f.country == c].year:
        x = w.loc[(c, y)]
        ut = u.get(('20082', y), (np.nan,))[0]; uv = u.get(('GTVP.2T3.V', y), (np.nan,))[0]
        rows.append(dict(country=c, year=y, wdi_tot=x['SE.SEC.ENRL'], wdi_gc=x['SE.SEC.ENRL.GC'], wdi_vo=x['SE.SEC.ENRL.VO'],
                         wdi_vozs=x.get('SE.SEC.ENRL.VO.ZS'), uis_tot=ut, uis_vozs=uv))
o = pd.DataFrame(rows)
o['tot_eq_uis'] = (o.wdi_tot - o.uis_tot).abs() <= 0.5
o['gcvo_eq_uis'] = (o.wdi_gc + o.wdi_vo - o.uis_tot).abs() <= 1
o['vozs_eq_uis'] = (o.wdi_vozs - o.uis_vozs).abs() < 1e-3
o.to_csv('verify/sec_enrl_compare.csv', index=False)
print(len(o), o.country.nunique())
print(o.groupby(['tot_eq_uis', 'gcvo_eq_uis']).size())
print('uis missing', o.uis_tot.isna().sum())
print(o.sort_values('year').groupby(['tot_eq_uis','gcvo_eq_uis']).head(4).to_string())

import sys, pandas as pd, numpy as np
sys.path.insert(0, 'verify'); import vlib
ctry = pd.read_csv('data/countries.csv'); ctry = ctry[~ctry.is_aggregate].code
w = vlib.local(['SE.SEC.ENRL'], ctry)
rows = []
for c in sorted(w.country_code.unique()):
    try:
        u = vlib.uis(['20082'], c, 1970, 2025)
    except Exception as e:
        print('fail', c, e); continue
    for r in w[w.country_code == c].itertuples():
        ut = u.get(('20082', r.year), (np.nan,))[0]
        rows.append((c, r.year, r.value, ut))
o = pd.DataFrame(rows, columns=['country', 'year', 'wdi', 'uis'])
o.to_parquet('verify/sec_enrl_all.parquet')
o['diff'] = (o.wdi - o.uis).abs() > 0.5
print(len(o), 'uis missing', o.uis.isna().sum(), 'differ', o['diff'].sum(), 'countries', o[o['diff']].country.nunique())
print(o[o['diff']].groupby('year').size().to_dict())

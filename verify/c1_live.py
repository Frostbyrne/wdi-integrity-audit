import sys, re, pandas as pd, numpy as np
sys.path.insert(0, 'verify'); import vlib
S = pd.read_parquet('verify/sample.parquet'); S = S[S.check == 'C1']
mem = pd.read_csv('data/aggregate_membership.csv').set_index('aggregate').members.str.split(';')
rows = []
for r in S.itertuples():
    ms = mem[r.country]
    codes = ';'.join([r.country] + ms)
    j = vlib.get(f'https://api.worldbank.org/v2/country/{codes}/indicator/{r.series}', {'date': r.year, 'format': 'json', 'per_page': 1000})
    vals = {x['countryiso3code']: x['value'] for x in j[1]} if len(j) > 1 and j[1] else {}
    agg = vals.get(r.country); mv = [vals.get(m) for m in ms]
    rep = [v for v in mv if v is not None]
    s = sum(rep)
    rows.append(dict(flag_id=r.flag_id, agg=r.country, series=r.series, year=r.year, live_agg=agg, live_member_sum=s,
                     n_rep=len(rep), n_mem=len(ms), live_rel=(agg / s - 1) if agg is not None and s else np.nan))
o = pd.DataFrame(rows); o.to_csv('verify/c1_live.csv', index=False)
pd.set_option('display.width', 200); print(o.to_string())

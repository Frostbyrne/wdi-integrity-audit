import sys, pandas as pd, numpy as np
sys.path.insert(0, 'verify'); import vlib
S = pd.read_parquet('verify/sample.parquet')
E = S[S.series.str.contains('EG.ELC') & ~S.is_aggregate]
cols = ['EG.ELC.COAL.ZS', 'EG.ELC.NGAS.ZS', 'EG.ELC.PETR.ZS', 'EG.ELC.NUCL.ZS', 'EG.ELC.HYRO.ZS', 'EG.ELC.RNEW.ZS', 'EG.ELC.RNWX.ZS']
w = vlib.wide(cols, E.country.unique())
REN = ['Wind', 'Solar PV', 'Solar thermal', 'Geothermal', 'Tide', 'Biofuels']
rows = []
for r in E.itertuples():
    d = vlib.iea_elec(r.country)
    wv = w.loc[(r.country, r.year)]
    rec = dict(flag_id=r.flag_id, check=r.check, country=r.country, year=r.year)
    rec.update({c.split('.')[2]: round(wv.get(c, np.nan), 2) for c in cols})
    if d is not None and r.year in d.index:
        x = d.loc[r.year].fillna(0)
        tot = x.sum()
        g = lambda k: x.get(k, 0)
        rec.update(iea_tot=tot, iea_COAL=round(100 * g('Coal') / tot, 2), iea_NGAS=round(100 * g('Natural gas') / tot, 2),
                   iea_PETR=round(100 * g('Oil') / tot, 2), iea_HYRO=round(100 * g('Hydropower') / tot, 2),
                   iea_RNWX=round(100 * sum(g(k) for k in REN) / tot, 2), iea_cols=';'.join(f'{k}={v:g}' for k, v in x.items() if v))
    rows.append(rec)
out = pd.DataFrame(rows)
out.to_csv('verify/elec_compare.csv', index=False)
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30); pd.set_option('display.max_colwidth', 80)
print(out.drop(columns=['iea_cols']).to_string())

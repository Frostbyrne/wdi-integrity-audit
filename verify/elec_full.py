import sys, pandas as pd, numpy as np
sys.path.insert(0, 'verify'); import vlib
cols = ['EG.ELC.COAL.ZS', 'EG.ELC.NGAS.ZS', 'EG.ELC.PETR.ZS', 'EG.ELC.NUCL.ZS', 'EG.ELC.HYRO.ZS', 'EG.ELC.RNEW.ZS', 'EG.ELC.RNWX.ZS', 'EG.ELC.FOSL.ZS']
ctry = pd.read_csv('data/countries.csv')
ctry = ctry[~ctry.is_aggregate]
w = vlib.wide(cols, ctry.code)
REN = ['Wind', 'Solar PV', 'Solar thermal', 'Geothermal', 'Tide', 'Biofuels']
rows = []
for c in sorted(set(w.index.get_level_values(0))):
    try:
        d = vlib.iea_elec(c)
    except Exception as e:
        print('fail', c, e); continue
    if d is None or d.empty:
        continue
    d = d.fillna(0); tot = d.sum(axis=1)
    g = lambda k: d[k] if k in d else 0
    iea = pd.DataFrame({'COAL': 100 * g('Coal') / tot, 'NGAS': 100 * g('Natural gas') / tot, 'PETR': 100 * g('Oil') / tot,
                        'NUCL': 100 * g('Nuclear') / tot, 'HYRO': 100 * g('Hydropower') / tot,
                        'RNWX': 100 * sum(g(k) for k in REN) / tot, 'tot': tot})
    iea['FOSL'] = iea.COAL + iea.NGAS + iea.PETR
    wc = w.loc[c]
    for y in wc.index.intersection(iea.index):
        rec = {'country': c, 'year': y, 'iea_tot_gwh': iea.tot[y]}
        for s in cols:
            k = s.split('.')[2]
            rec['wdi_' + k] = wc.at[y, s] if s in wc else np.nan
            if k in iea:
                rec['iea_' + k] = iea.at[y, k]
        rows.append(rec)
out = pd.DataFrame(rows)
out.to_parquet('verify/elec_full.parquet')
for k in ['COAL', 'NGAS', 'PETR', 'NUCL', 'HYRO', 'RNWX', 'FOSL']:
    dd = (out['wdi_' + k] - out['iea_' + k]).abs()
    print(k, 'n', dd.notna().sum(), '>1pp', (dd > 1).sum(), 'countries', out.loc[dd > 1, 'country'].nunique())

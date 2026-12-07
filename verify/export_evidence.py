"""Export the evidence that corrections/build_corrections.py needs into small, committed CSV files, so that the
corrections can be rebuilt from a clone without the (git-ignored) API cache in verify/cache or the parquet files.

Usage (repo root, after elec_full.py and sec_enrl_all.py):  python -I verify/export_evidence.py
Writes:
  verify/elec_full.csv.gz     WDI vs IEA electricity shares, all country-years (from elec_full.parquet), plus
                              iea_code (IEA data-browser country code) and iea_WASTE (waste generation, % of total)
  verify/sec_enrl_all.csv.gz  WDI SE.SEC.ENRL vs UIS indicator 20082, all country-years
  verify/aquastat_owid.csv    AQUASTAT via the OWID mirror for BOL, BRN, MDV, MLT, NAM: total withdrawal per capita
                              (m3), municipal and agricultural withdrawal (m3)
Floats are written with repr precision (exact round trip).
"""
import sys
import pandas as pd

sys.path.insert(0, 'verify')
import vlib  # noqa: E402

e = pd.read_parquet('verify/elec_full.parquet')
codes, waste = {}, {}
for c in sorted(e.country.unique()):
    codes[c] = vlib.iea_code(c)
    d = vlib.iea_elec(c)
    if d is None or d.empty:
        continue
    d = d.fillna(0)
    w = 100 * (d['Waste'] if 'Waste' in d else 0 * d.sum(axis=1)) / d.sum(axis=1)
    for y, v in w.items():
        waste[(c, int(y))] = float(v)
e['iea_code'] = e.country.map(codes)
e['iea_WASTE'] = [waste.get((c, int(y)), 0.0) for c, y in zip(e.country, e.year)]
e.to_csv('verify/elec_full.csv.gz', index=False)
pd.read_parquet('verify/sec_enrl_all.parquet').to_csv('verify/sec_enrl_all.csv.gz', index=False)

C = ['BOL', 'BRN', 'MDV', 'MLT', 'NAM']
fr = []
for f, col, name in [('owidfull_pc.csv', 'Total water withdrawal per capita', 'withdrawal_per_capita_m3'),
                     ('owidfull_municipal-water-withdrawal.csv', 'Municipal water withdrawal', 'municipal_m3'),
                     ('owidfull_agricultural-water-withdrawals.csv', 'Agricultural water withdrawal', 'agricultural_m3')]:
    d = pd.read_csv(f'verify/cache/{f}')
    fr.append(d[d.Code.isin(C)].rename(columns={'Code': 'country', 'Year': 'year', col: name})
              .set_index(['country', 'year'])[name])
pd.concat(fr, axis=1).sort_index().reset_index().to_csv('verify/aquastat_owid.csv', index=False)
print('exported', len(e), 'electricity rows,', len(waste), 'IEA waste shares')

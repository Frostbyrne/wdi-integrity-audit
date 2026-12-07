"""Fetch aggregate membership from the World Bank API v2 and write data/countries.csv.
Usage: python -I scripts/fetch_membership.py data/
"""
import sys, time, json
import requests, pandas as pd

out = sys.argv[1].rstrip('/')
UA = {'User-Agent': 'Mozilla/5.0 (compatible; data-audit/1.0)'}
API = 'https://api.worldbank.org/v2'

def get(path):
    for attempt in range(4):
        try:
            r = requests.get(f'{API}/{path}', params={'format': 'json', 'per_page': 500}, headers=UA, timeout=60)
            r.raise_for_status()
            d = r.json()
            time.sleep(0.5)
            return d[1] if len(d) > 1 and d[1] else []
        except Exception as e:
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(path)

import os
if os.path.exists(f'{out}/countries_base.csv'):
    base = pd.read_csv(f'{out}/countries_base.csv', keep_default_na=False)
else:  # re-run after countries_base.csv was removed
    base = pd.read_csv(f'{out}/countries.csv', keep_default_na=False).drop(columns=['member_of', 'api_aggregate'])
base['is_aggregate'] = base['is_aggregate'].astype(str).eq('True')
members = {}  # agg code -> set of economies
for kind in ['region', 'incomelevel', 'lendingtype']:
    for g in get(kind):
        code = g.get('code') or g.get('id')
        econ = [c['id'] for c in get(f'{kind}/{code}/country')]
        members.setdefault(code, set()).update(econ)
        print(kind, code, len(econ), flush=True)
economies = set(base.loc[~base.is_aggregate, 'code'])
members['WLD'] = set(economies)
# WDI aggregates without an API membership endpoint, derived as unions of lending groups.
# TEA/TEC/TLA/TMN/TSA/TSS (regional IDA & IBRD totals) are NOT derived: membership rule not published -> excluded from C.
members['IBT'] = members['IBD'] | members['IDB'] | members['IDX']
members['IDA'] = members['IDB'] | members['IDX']
api_all = get('country')
api_aggs = {c['id'] for c in api_all if c['region']['value'] == 'Aggregates'}
member_of = {c: [] for c in base.code}
for g, ms in members.items():
    for m in ms & economies:
        member_of[m].append(g)
base['member_of'] = base.code.map(lambda c: ';'.join(sorted(member_of.get(c, []))))
base['api_aggregate'] = base.code.isin(api_aggs)
base.to_csv(f'{out}/countries.csv', index=False)
rows = [(g, len(ms & economies), len(ms - economies), ';'.join(sorted(ms & economies))) for g, ms in sorted(members.items())]
pd.DataFrame(rows, columns=['aggregate', 'n_members', 'n_unknown', 'members']).to_csv(f'{out}/aggregate_membership.csv', index=False)
print('aggregates with membership', len(members), 'wdi aggregates', base.is_aggregate.sum(),
      'missing', sorted(set(base.loc[base.is_aggregate, 'code']) - set(members)))

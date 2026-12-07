"""Live re-check through the World Bank API v2 of the top examples plus a random sample of 20 flags per check.

Usage (repo root): python -I checks/live_recheck.py [n_random=20] [seed=20261207]
Input : out/flags.parquet, out/top_examples.csv
Output: out/live_recheck.csv (one row per flag x series), out/live_recheck_summary.csv

For every series of a sampled flag, the value for the flagged country and year is fetched
(D2: the whole frozen run) and compared with the snapshot value: 'same' if equal within
1e-9 relative (API values are the same doubles as the bulk CSV), 'changed', or 'missing'.
A flag is 'reproduced live' when every value is 'same'.
"""
import sys, time, re
import numpy as np
import pandas as pd
import requests

N = int(sys.argv[1]) if len(sys.argv) > 1 else 20
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 20261207
UA = {'User-Agent': 'Mozilla/5.0 (compatible; data-audit/1.0)'}
API = 'https://api.worldbank.org/v2/country/{c}/indicator/{s}'

session = requests.Session()
session.headers.update(UA)
cache = {}


def fetch(country, series, date):
    key = (country, series, date)
    if key in cache:
        return cache[key]
    url = API.format(c=country, s=series)
    for attempt in range(4):
        try:
            r = session.get(url, params={'date': date, 'format': 'json', 'per_page': 200, 'source': 2}, timeout=60)
            r.raise_for_status()
            d = r.json()
            time.sleep(0.35)
            if len(d) < 2 or d[1] is None:
                out = {}
            else:
                out = {int(x['date']): x['value'] for x in d[1]}
            cache[key] = out
            return out
        except Exception as e:  # network hiccup / rate limit
            time.sleep(3 * (attempt + 1))
    cache[key] = None
    return None


def snapshot_values(flag):
    """Parse 'CODE=val; CODE=val' (B checks), 'CODE[AGG]=val' (C), 'CODE: y=v' (D1), 'CODE=v for y0-y1' (D2)."""
    v = flag['values']
    ch = flag['check']
    if ch == 'D2':
        m = re.match(r'(\S+)=(\S+) for (\d+)-(\d+)', v)
        return [(m.group(1), y, float(m.group(2))) for y in range(int(m.group(3)), int(m.group(4)) + 1)]
    if ch == 'D1':
        code, rest = v.split(': ', 1)
        return [(code, int(y), float(x)) for y, x in (p.split('=') for p in rest.split('; '))]
    if ch in ('C1', 'C2'):
        m = re.match(r'(\S+)\[(\w+)\]=(\S+);', v)
        return [(m.group(1), int(flag['year']), float(m.group(3)))]
    out = []
    for p in v.split('; '):
        code, x = p.split('=')
        out.append((code, int(flag['year']), float(x)))
    return out


def main():
    flags = pd.read_parquet('out/flags.parquet')
    top = pd.read_csv('out/top_examples.csv', index_col=0)
    rng = np.random.default_rng(SEED)
    rows = []
    for ch in sorted(flags.check.unique()):
        f = flags[flags.check == ch]
        t_idx = [i for i in top.index if i in f.index and f.at[i, 'check'] == ch]
        pool = f.drop(index=t_idx)
        r_idx = list(rng.choice(pool.index.to_numpy(), size=min(N, len(pool)), replace=False)) if len(pool) else []
        for kind, idxs in (('top', t_idx), ('random', r_idx)):
            for i in idxs:
                fl = f.loc[i]
                vals = snapshot_values(fl)
                years = sorted({y for _, y, _ in vals})
                date = f'{years[0]}:{years[-1]}' if len(years) > 1 else str(years[0])
                for code, y, snap in vals:
                    live = fetch(fl['country'], code, date)
                    lv = None if live is None else live.get(y)
                    if live is None:
                        st = 'api_error'
                    elif lv is None:
                        st = 'missing'
                    elif abs(lv - snap) <= 1e-9 * max(abs(snap), 1e-12) or (snap == 0 and lv == 0):
                        st = 'same'
                    else:
                        st = 'changed'
                    rows.append(dict(flag_id=i, sample=kind, check=ch, **{'class': fl['class']}, country=fl['country'],
                                     series=code, year=y, snapshot=snap, live=lv, status=st))
        print(ch, len(t_idx), len(r_idx), flush=True)
    out = pd.DataFrame(rows)
    out.to_csv('out/live_recheck.csv', index=False)
    per_flag = out.groupby(['check', 'sample', 'flag_id']).status.agg(
        lambda s: 'reproduced' if (s == 'same').all() else ('changed' if (s == 'changed').any() else
                                                            ('missing' if (s == 'missing').any() else 'api_error')))
    summ = per_flag.groupby(['check', 'sample']).value_counts().unstack(fill_value=0).reset_index()
    summ.to_csv('out/live_recheck_summary.csv', index=False)
    print(summ.to_string())


if __name__ == '__main__':
    main()

"""Helpers: local WDI parquet access + cached, polite HTTP."""
import json, os, time, hashlib, pathlib
import pandas as pd, pyarrow.parquet as pq, requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = ROOT / 'verify' / 'cache'
UA = {'User-Agent': 'wdi-integrity-audit/0.1 (research script)'}
_S = requests.Session(); _S.headers.update(UA)


def local(series, countries=None, years=None):
    flt = [('series_code', 'in', list(series) if not isinstance(series, str) else [series])]
    if countries is not None:
        flt.append(('country_code', 'in', [countries] if isinstance(countries, str) else list(countries)))
    df = pq.read_table(ROOT / 'data/wdi.parquet', filters=flt).to_pandas()
    if years is not None:
        df = df[df.year.isin(years)]
    return df


def wide(series, countries=None):
    d = local(series, countries)
    return d.pivot_table(index=['country_code', 'year'], columns='series_code', values='value')


def get(url, params=None, kind='json', ttl_ok=True, sleep=0.3):
    key = hashlib.sha1((url + json.dumps(params, sort_keys=True)).encode()).hexdigest()
    fp = CACHE / (key + ('.json' if kind == 'json' else '.txt'))
    if fp.exists():
        t = fp.read_text()
        return json.loads(t) if kind == 'json' else t
    for i in range(3):
        try:
            r = _S.get(url, params=params, timeout=60)
            if r.status_code == 200:
                break
        except requests.RequestException:
            r = None
        time.sleep(2 * (i + 1))
    time.sleep(sleep)
    if r is None or r.status_code != 200:
        raise RuntimeError(f'HTTP {getattr(r, "status_code", None)} {url} {params}')
    fp.write_text(r.text)
    return r.json() if kind == 'json' else r.text


def wb(iso3, code, date=None, source=None):
    """Live WDI API values -> {year: value}."""
    p = {'format': 'json', 'per_page': 20000}
    if date: p['date'] = str(date)
    if source: p['source'] = source
    j = get(f'https://api.worldbank.org/v2/country/{iso3}/indicator/{code}', p)
    if not isinstance(j, list) or len(j) < 2 or j[1] is None:
        return {}
    return {int(x['date']): x['value'] for x in j[1]}


def api_url(iso3, code, y):
    return f'https://api.worldbank.org/v2/country/{iso3}/indicator/{code}?date={y}&format=json'


def web_url(iso2, code):
    return f'https://data.worldbank.org/indicator/{code}?locations={iso2}'


_IEA = None
def iea_code(iso3):
    global _IEA
    if _IEA is None:
        _IEA = {c['iso3']: c['stats'] for c in get('https://api.iea.org/stats/countries') if c.get('iso3')}
    return _IEA.get(iso3)


def iea_elec(iso3):
    """IEA Energy Statistics Data Browser, electricity generation by source (GWh): DataFrame year x flow."""
    c = iea_code(iso3)
    if not c:
        return None
    j = get('https://api.iea.org/stats/indicator/ElecGenByFuel', {'countries': c})
    df = pd.DataFrame(j)
    if df.empty:
        return df
    df['year'] = df.year.astype(int)
    return df.pivot_table(index='year', columns='seriesLabel', values='value', aggfunc='sum')


def uis(indicators, geo, start=1970, end=2025):
    """UNESCO UIS public data API -> {(indicator, year): value}."""
    p = {'indicator': indicators if isinstance(indicators, list) else [indicators], 'geoUnit': geo,
         'start': start, 'end': end, 'indicatorMetadata': 'false', 'footnotes': 'true'}
    j = get('https://api.uis.unesco.org/api/public/data/indicators', p)
    return {(r['indicatorId'], int(r['year'])): (r['value'], r.get('magnitude'), r.get('qualifier')) for r in j.get('records', [])}


def ilo(ind, area, y0, y1):
    t = get('https://rplumber.ilo.org/data/indicator/', {'id': ind, 'ref_area': area, 'timefrom': y0, 'timeto': y1, 'format': '.csv'}, kind='txt')
    import io
    return pd.read_csv(io.StringIO(t.lstrip('﻿')))

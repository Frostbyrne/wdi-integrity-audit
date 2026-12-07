"""Convert the WDI bulk CSV zip into long parquet + metadata CSVs.

Usage: python -I scripts/convert.py data/raw/WDI_CSV.zip data/
Reads CSVs directly out of the zip (no extraction to disk).
"""
import sys, zipfile, io, re
import numpy as np
import pandas as pd
import pyarrow as pa, pyarrow.parquet as pq

zpath, outdir = sys.argv[1], sys.argv[2].rstrip('/')
z = zipfile.ZipFile(zpath)

def rd(name, **kw):
    with z.open(name) as f:
        return pd.read_csv(f, encoding='utf-8-sig', **kw)

# ---- data: wide -> long; values kept as published strings to record precision
writer = None
nrows = 0
with z.open('WDICSV.csv') as f:
    for chunk in pd.read_csv(f, encoding='utf-8-sig', dtype=str, chunksize=40000, keep_default_na=False):
        years = [c for c in chunk.columns if c.isdigit()]
        long = chunk.melt(id_vars=['Country Code', 'Indicator Code'], value_vars=years,
                          var_name='year', value_name='raw')
        long = long[long['raw'] != '']
        raw = long['raw']
        # number of decimals in the published string (scientific notation -> derive)
        dec = raw.str.extract(r'\.(\d+)', expand=False).str.len().fillna(0).astype('int16')
        exp = raw.str.extract(r'[eE]([+-]?\d+)', expand=False)
        if exp.notna().any():
            mant = raw.str.extract(r'\.(\d+)[eE]', expand=False).str.len().fillna(0)
            m = exp.notna()
            dec[m] = (mant[m] - exp[m].astype(int)).clip(lower=0).astype('int16')
        df = pd.DataFrame({
            'country_code': long['Country Code'].astype(str).values,
            'series_code': long['Indicator Code'].astype(str).values,
            'year': long['year'].astype('int16').values,
            'value': pd.to_numeric(raw, errors='raise').astype('float64').values,
            'decimals': dec.values.astype('int8'),
        })
        t = pa.Table.from_pandas(df, preserve_index=False)
        if writer is None:
            writer = pq.ParquetWriter(f'{outdir}/wdi.parquet', t.schema, compression='zstd')
        writer.write_table(t)
        nrows += len(df)
writer.close()
print('long rows', nrows)

# ---- series metadata
s = rd('WDISeries.csv', dtype=str, keep_default_na=False)
name = s['Indicator Name']
unit_paren = name.str.extract(r'\(([^()]*)\)\s*$', expand=False).fillna('')
series = pd.DataFrame({
    'code': s['Series Code'], 'name': name,
    'unit': s['Unit of measure'].where(s['Unit of measure'] != '', unit_paren),
    'unit_from_name': unit_paren,
    'source': s['Source'], 'topic': s['Topic'],
    'aggregation_method': s['Aggregation method'],
    'periodicity': s['Periodicity'],
})
series.to_csv(f'{outdir}/series.csv', index=False)
print('series', len(series))

# ---- country metadata (base); membership added by fetch_membership.py
c = rd('WDICountry.csv', dtype=str, keep_default_na=False)
countries = pd.DataFrame({
    'code': c['Country Code'], 'name': c['Table Name'], 'iso2': c['2-alpha code'],
    'region': c['Region'], 'income_group': c['Income Group'],
    'lending_category': c['Lending Category'] if 'Lending Category' in c else c.get('Lending category', ''),
    'other_groups': c['Other groups'],
    'is_aggregate': c['Region'].eq(''),
    'special_notes': c['Special Notes'],
})
countries.to_csv(f'{outdir}/countries_base.csv', index=False)
print('countries', len(countries), 'aggregates', countries.is_aggregate.sum())

# ---- footnotes (used only for posthoc annotation of flags: estimates, gap-filling)
fn = rd('WDIfootnote.csv', dtype=str, keep_default_na=False)
fn = pd.DataFrame({'country_code': fn['CountryCode'], 'series_code': fn['SeriesCode'],
                   'year': pd.to_numeric(fn['Year'].str[2:], errors='coerce').astype('Int16'),
                   'footnote': fn['DESCRIPTION']})
fn.to_parquet(f'{outdir}/footnotes.parquet', compression='zstd', index=False)
cs = rd('WDIcountry-series.csv', dtype=str, keep_default_na=False)
cs.columns = ['country_code', 'series_code', 'note']
cs.to_parquet(f'{outdir}/country_series_notes.parquet', compression='zstd', index=False)
st = rd('WDIseries-time.csv', dtype=str, keep_default_na=False)
st.to_csv(f'{outdir}/series_time_notes.csv', index=False)
print('footnotes', len(fn), 'country-series notes', len(cs))

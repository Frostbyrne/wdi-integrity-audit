"""Apply the WDI audit corrections to a WDI long table.

Usage (repo root):
    python -I corrections/apply_corrections.py IN OUT [--corrections corrections/corrections.csv.gz]
                                               [--keep-rows] [--annotate]

IN / OUT: .parquet or .csv[.gz] with at least country_code, series_code, year, value (other columns kept),
e.g. data/wdi.parquet as built by scripts/convert.py.

Actions in corrections.csv.gz:
  replace  -> value := corrected_value
  withdraw -> the row is removed (with --keep-rows: value := NaN)
  flag     -> value unchanged (with --annotate the cell gets an `audit` label such as "RC5:flag")

Safety rules:
  * A replace/withdraw is applied only when the cell exists and its current value equals published_value
    (relative tolerance 1e-12, i.e. float round-off only). Otherwise it is skipped as `mismatch`
    (the data have changed since the audited release, 2026-11-11) or `absent`.
  * Idempotent: a cell that already holds corrected_value (replace) or is already missing/NaN (withdraw)
    counts as `already_applied`; running the script twice gives the same output as running it once.
"""
import argparse
import sys

import numpy as np
import pandas as pd

KEYS = ['country_code', 'series_code', 'year']
COLUMNS = ['root_cause_id', 'country_code', 'series_code', 'year', 'published_value', 'corrected_value',
           'action', 'rule', 'evidence']
ACTIONS = {'replace', 'withdraw', 'flag'}
RTOL = 1e-12
# exact float parsing: the default in pandas >= 3, opt-in before
_FP = {} if int(pd.__version__.split('.')[0]) >= 3 else {'float_precision': 'round_trip'}


def read_corrections(path):
    c = pd.read_csv(path, dtype={'root_cause_id': str, 'country_code': str, 'series_code': str,
                                 'action': str, 'rule': str, 'evidence': str},
                    keep_default_na=False, **_FP, na_values={'published_value': [''],
                                                                                  'corrected_value': ['']})
    return validate_corrections(c)


def write_corrections(c, path):
    validate_corrections(c)
    # float_format=None writes repr(float): exact round trip of IEEE doubles
    c[COLUMNS].to_csv(path, index=False)


def validate_corrections(c):
    missing = set(COLUMNS) - set(c.columns)
    if missing:
        raise ValueError(f'corrections lack columns {sorted(missing)}')
    c = c[COLUMNS].copy()
    c['year'] = c.year.astype(int)
    c['published_value'] = pd.to_numeric(c.published_value, errors='raise').astype(float)
    c['corrected_value'] = pd.to_numeric(c.corrected_value, errors='raise').astype(float)
    bad = set(c.action) - ACTIONS
    if bad:
        raise ValueError(f'unknown actions {bad}')
    act = c[c.action != 'flag']
    if act.duplicated(KEYS).any():
        raise ValueError('more than one replace/withdraw for a cell:\n' + act[act.duplicated(KEYS, keep=False)].to_string())
    r = c[c.action == 'replace']
    if r.corrected_value.isna().any():
        raise ValueError('replace without corrected_value')
    if c.loc[c.action != 'flag', 'published_value'].isna().any():
        raise ValueError('replace/withdraw without published_value')
    if c.loc[c.action != 'replace', 'corrected_value'].notna().any():
        raise ValueError('corrected_value is only allowed for replace')
    return c


def _same(a, b):
    a = np.asarray(a, float); b = np.asarray(b, float)
    return (a == b) | np.isclose(a, b, rtol=RTOL, atol=0.0)


def apply(df, corr, keep_rows=False, annotate=False):
    """Return (corrected frame, per-correction status frame). Does not modify the inputs."""
    corr = validate_corrections(corr)
    out = df.reset_index(drop=True).copy()
    out['year'] = out.year.astype(int)
    pos = pd.Series(np.arange(len(out)), index=pd.MultiIndex.from_frame(out[KEYS]))
    if not pos.index.is_unique:
        raise ValueError('input has duplicate (country_code, series_code, year) rows')
    act = corr[corr.action != 'flag'].copy()
    idx = pd.MultiIndex.from_frame(act[KEYS])
    loc = pos.reindex(idx).to_numpy()            # NaN where the cell is absent
    present = ~np.isnan(loc)
    cur = np.full(len(act), np.nan)
    cur[present] = out.value.to_numpy()[loc[present].astype(int)]
    is_rep = (act.action == 'replace').to_numpy()
    eq_pub = present & _same(cur, act.published_value)
    eq_cor = present & is_rep & _same(cur, act.corrected_value)
    status = np.where(~present, np.where(is_rep, 'absent', 'already_applied'),
              np.where(eq_pub, 'applied',
              np.where(eq_cor, 'already_applied',
              np.where(~is_rep & np.isnan(cur), 'already_applied', 'mismatch'))))
    act['status'] = status
    # NB a replace whose published and corrected values coincide would be 'applied'; build guarantees they differ
    rep = (status == 'applied') & is_rep
    wd = (status == 'applied') & ~is_rep
    vals = out.value.to_numpy().copy()
    vals[loc[rep].astype(int)] = act.corrected_value.to_numpy()[rep]
    if keep_rows:
        vals[loc[wd].astype(int)] = np.nan
    out['value'] = vals
    if annotate:
        lab = corr.assign(label=corr.root_cause_id + ':' + corr.action).groupby(KEYS).label.agg(';'.join)
        out['audit'] = pd.MultiIndex.from_frame(out[KEYS]).map(lab.to_dict()).fillna('') if len(out) else ''
        out['audit'] = out.audit.fillna('')
    if not keep_rows and wd.any():
        out = out.drop(index=loc[wd].astype(int)).reset_index(drop=True)
    flags = corr[corr.action == 'flag'].copy()
    flags['status'] = 'flag'
    return out, pd.concat([act, flags], ignore_index=True)


def summary(status):
    return status.groupby(['root_cause_id', 'action', 'status']).size().rename('n').reset_index()


def _read(path):
    return pd.read_parquet(path) if str(path).endswith('.parquet') else pd.read_csv(path, **_FP)


def _write(df, path):
    if str(path).endswith('.parquet'):
        df.to_parquet(path, index=False)
    else:
        df.to_csv(path, index=False)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('inp'); ap.add_argument('out')
    ap.add_argument('--corrections', default='corrections/corrections.csv.gz')
    ap.add_argument('--keep-rows', action='store_true', help='withdrawn cells become NaN instead of being removed')
    ap.add_argument('--annotate', action='store_true', help='add an `audit` column with RC:action labels')
    a = ap.parse_args(argv)
    out, st = apply(_read(a.inp), read_corrections(a.corrections), keep_rows=a.keep_rows, annotate=a.annotate)
    _write(out, a.out)
    print(summary(st).to_string(index=False))
    n_mis = int((st.status == 'mismatch').sum())
    if n_mis:
        print(f'{n_mis} corrections skipped: current value differs from published_value (data changed since audit)',
              file=sys.stderr)


if __name__ == '__main__':
    main()

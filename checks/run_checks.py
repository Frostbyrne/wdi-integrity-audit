"""WDI integrity audit: checks A1-A2, B1-B5, C1-C2, D1-D2 as pre-registered in CHECKS.md.

Usage (repo root):  python -I checks/run_checks.py
Inputs : data/wdi.parquet, data/series.csv, data/countries.csv, data/aggregate_membership.csv,
         data/footnotes.parquet, data/country_series_notes.parquet, checks/*.csv lists
Outputs: out/flags.parquet, out/flags_summary.csv, out/top_examples.md, out/coverage.csv

Every check function takes the long data frame (country_code, series_code, year, value, decimals)
plus its explicit list, and returns a flags frame with FLAG_COLS. They are pure and unit-tested in
checks/tests/test_checks.py on synthetic data.

Tolerances (precision-aware):
  hu(d) = 0.5 * 10**-d is the half unit of the last published digit (d = decimals in the CSV string).
  FLOAT_REL = 1e-9 relative float tolerance.
  B1/B2 sum identities: |sum(components) - total| > sum(hu of all terms) + FLOAT_REL*|total|.
  B3/B4: relative deviation > 0.5% (+ relative half-unit of the published value).
  B5: outside [min(M,F), max(M,F)] by more than 1 display unit = max(0.1, 10**-min(decimals)).
  Class within B: ERROR if relative deviation >= 2%, else LIKELY ERROR (CHECKS.md header of section B).
  C1: aggregate < member sum - (sum of hu + 1e-6 * member sum); only agg-years whose reporting members
      are all >= 0 (otherwise "at least the member sum" does not follow).
  C2: aggregate outside [member min, member max] by more than hu(agg) + max hu(members) + FLOAT_REL;
      only when reporting members cover >= 90% of the members' population (SP.POP.TOTL, same year).
"""
import os, sys, re, json, math
import numpy as np
import pandas as pd

FLOAT_REL = 1e-9
FLAG_COLS = ['check', 'class', 'country', 'series', 'year', 'values', 'expected', 'deviation', 'rel_dev',
             'tolerance', 'evidence', 'source_org', 'posthoc_note', 'list_posthoc']


def hu(dec):
    return 0.5 * np.power(10.0, -np.asarray(dec, dtype=float))


def _empty():
    return pd.DataFrame(columns=FLAG_COLS)


def _fmt(v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return 'NA'
    v = float(v)
    if v != 0 and (abs(v) >= 1e15 or abs(v) < 1e-6):
        return f'{v:.10g}'
    return f'{v:.10g}' if abs(v) >= 1e6 else repr(round(v, 10))


def wide(long, codes, field='value'):
    """(country, year) x series table for the given codes."""
    sub = long[long.series_code.isin(codes)]
    w = sub.pivot_table(index=['country_code', 'year'], columns='series_code', values=field, aggfunc='first')
    for c in codes:
        if c not in w.columns:
            w[c] = np.nan
    return w[list(dict.fromkeys(codes))]


def _mk(rows):
    if not rows:
        return _empty()
    df = pd.DataFrame(rows)
    for c in FLAG_COLS:
        if c not in df.columns:
            df[c] = ''
    return df[FLAG_COLS]


def _b_class(rel):
    return np.where(np.abs(rel) >= 0.02, 'ERROR', 'LIKELY ERROR')


# ---------------------------------------------------------------- A1
def check_a1(long, share_codes):
    sub = long[long.series_code.isin(share_codes)]
    t = hu(sub.decimals) + FLOAT_REL * 100
    bad = sub[(sub.value > 100 + t) | (sub.value < -t)]
    rows = []
    for r in bad.itertuples():
        exp = '[0, 100]'
        dev = r.value - 100 if r.value > 100 else r.value
        rows.append(dict(check='A1', **{'class': 'ERROR'}, country=r.country_code, series=r.series_code,
                         year=int(r.year), values=f'{r.series_code}={_fmt(r.value)}', expected=exp,
                         deviation=dev, rel_dev=dev / 100, tolerance=float(hu(r.decimals) + FLOAT_REL * 100),
                         evidence=f'share of a whole = {_fmt(r.value)} (published with {r.decimals} decimals)'))
    return _mk(rows)


# ---------------------------------------------------------------- A2
A2_BOUNDS = {'count': (0, np.inf, True), 'area': (0, np.inf, True),
             'life_expectancy': (0, 100, False), 'per_1000': (0, 1000, True)}


def check_a2(long, domain):
    rows = []
    for kind, codes in domain.groupby('kind').code:
        lo, hi, lo_incl = A2_BOUNDS[kind]
        sub = long[long.series_code.isin(set(codes))]
        t = hu(sub.decimals)
        low = (sub.value < lo - t) if lo_incl else (sub.value <= lo)
        bad = sub[low | (sub.value > hi + t)]
        for r in bad.itertuples():
            rng = f"{'[' if lo_incl else '('}{lo}, {hi}]"
            dev = r.value - hi if r.value > hi else r.value - lo
            rows.append(dict(check='A2', **{'class': 'ERROR'}, country=r.country_code, series=r.series_code,
                             year=int(r.year), values=f'{r.series_code}={_fmt(r.value)}', expected=rng,
                             deviation=dev, rel_dev=np.nan, tolerance=float(hu(r.decimals)),
                             evidence=f'{kind} outside {rng}'))
    return _mk(rows)


# ---------------------------------------------------------------- B1 / B2 (sum identities)
def check_sum(long, families, check):
    """families: rows with family, total ('100' or code), components (';'), relation eq|le,
    optional min_year/max_year/posthoc. All terms must be present."""
    rows = []
    for f in families.itertuples():
        comps = f.components.split(';')
        codes = comps + ([] if f.total == '100' else [f.total])
        v = wide(long, codes)
        d = wide(long, codes, 'decimals')
        v = v.dropna()
        if v.empty:
            continue
        d = d.loc[v.index]
        yrs = v.index.get_level_values('year')
        keep = (yrs >= getattr(f, 'min_year', 0)) & (yrs <= getattr(f, 'max_year', 9999))
        v, d = v[keep], d[keep]
        s = v[comps].sum(axis=1)
        tot = pd.Series(100.0, index=v.index) if f.total == '100' else v[f.total]
        tol = hu(d).sum(axis=1) + FLOAT_REL * tot.abs()
        dev = s - tot
        rel = dev / tot.abs().where(tot.abs() > 0, np.nan)
        rel = rel.fillna(np.inf * np.sign(dev))
        bad = (dev.abs() > tol) if f.relation == 'eq' else (dev > tol)
        for idx in v.index[bad.values]:
            ctry, yr = idx
            vals = '; '.join(f'{c}={_fmt(v.at[idx, c])}' for c in codes)
            rows.append(dict(check=check, **{'class': str(_b_class(rel[idx]))}, country=ctry,
                             series=';'.join(codes), year=int(yr), values=vals,
                             expected=f"sum({'+'.join(comps)}) {'=' if f.relation == 'eq' else '<='} "
                                      f"{f.total if f.total == '100' else f.total + '=' + _fmt(tot[idx])}",
                             deviation=float(dev[idx]), rel_dev=float(rel[idx]), tolerance=float(tol[idx]),
                             evidence=f'family {f.family}: components sum to {_fmt(s[idx])}',
                             list_posthoc=getattr(f, 'posthoc', '') or ''))
    return _mk(rows)


def sexpairs_as_families(pairs):
    p = pairs[pairs.check == 'B1']
    return pd.DataFrame({'family': 'sex_' + p.total, 'total': p.total, 'components': p.male + ';' + p.female,
                         'relation': 'eq', 'posthoc': ''})


# ---------------------------------------------------------------- B3 per capita
def check_b3(long, pairs, rel_tol=0.005):
    rows = []
    for p in pairs.itertuples():
        codes = [p.per_capita, p.numerator, p.denominator]
        v = wide(long, codes).dropna()
        if v.empty:
            continue
        d = wide(long, codes, 'decimals').loc[v.index]
        den = v[p.denominator].where(v[p.denominator] != 0)
        exp = v[p.numerator] * p.multiplier / den
        pc = v[p.per_capita]
        rel = pc / exp - 1
        # relative rounding of the published per-capita value + numerator + denominator
        rr = hu(d[p.per_capita]) / pc.abs().clip(lower=1e-300) + hu(d[p.numerator]) / v[p.numerator].abs().clip(lower=1e-300) \
            + hu(d[p.denominator]) / den.abs()
        tol = rel_tol + rr
        bad = (rel.abs() > tol) & exp.notna()
        for idx in v.index[bad.values]:
            rows.append(dict(check='B3', **{'class': str(_b_class(rel[idx]))}, country=idx[0],
                             series=';'.join(codes), year=int(idx[1]),
                             values='; '.join(f'{c}={_fmt(v.at[idx, c])}' for c in codes),
                             expected=_fmt(exp[idx]), deviation=float(pc[idx] - exp[idx]), rel_dev=float(rel[idx]),
                             tolerance=float(tol[idx]),
                             evidence=f'{p.per_capita} vs {p.numerator}/{p.denominator}: '
                                      f'implied denominator {_fmt(v.at[idx, p.numerator] * p.multiplier / pc[idx]) if pc[idx] else "NA"}',
                             list_posthoc=p.posthoc if isinstance(p.posthoc, str) else ''))
    return _mk(rows)


# ---------------------------------------------------------------- B4 count = share x total
def check_b4(long, pairs, rel_tol=0.005):
    rows = []
    for p in pairs.itertuples():
        codes = [p.count, p.share, p.total]
        v = wide(long, codes).dropna()
        if v.empty:
            continue
        d = wide(long, codes, 'decimals').loc[v.index]
        exp = v[p.share] * v[p.total] * p.multiplier
        cnt = v[p.count]
        rel = (cnt / exp.where(exp != 0) - 1)
        rr = hu(d[p.count]) / cnt.abs().clip(lower=1e-300) + hu(d[p.share]) / v[p.share].abs().clip(lower=1e-300) \
            + hu(d[p.total]) / v[p.total].abs().clip(lower=1e-300)
        tol = rel_tol + rr
        bad = (rel.abs() > tol) & rel.notna()
        # both zero is consistent
        for idx in v.index[bad.values]:
            rows.append(dict(check='B4', **{'class': str(_b_class(rel[idx]))}, country=idx[0],
                             series=';'.join(codes), year=int(idx[1]),
                             values='; '.join(f'{c}={_fmt(v.at[idx, c])}' for c in codes),
                             expected=_fmt(exp[idx]), deviation=float(cnt[idx] - exp[idx]), rel_dev=float(rel[idx]),
                             tolerance=float(tol[idx]),
                             evidence=f'{p.count} vs {p.share} x {p.total} x {p.multiplier}; implied share '
                                      f'{_fmt(cnt[idx] / (v.at[idx, p.total] * p.multiplier))}',
                             list_posthoc=p.posthoc if isinstance(p.posthoc, str) else ''))
    return _mk(rows)


# ---------------------------------------------------------------- B5 sex bounds
def check_b5(long, pairs):
    rows = []
    p5 = pairs[pairs.check == 'B5']
    for p in p5.itertuples():
        codes = [p.total, p.male, p.female]
        v = wide(long, codes).dropna()
        if v.empty:
            continue
        d = wide(long, codes, 'decimals').loc[v.index]
        lo = v[[p.male, p.female]].min(axis=1)
        hi = v[[p.male, p.female]].max(axis=1)
        T = v[p.total]
        unit = np.maximum(0.1, np.power(10.0, -d.min(axis=1).astype(float)))
        dev = np.where(T < lo, T - lo, np.where(T > hi, T - hi, 0.0))
        dev = pd.Series(dev, index=v.index)
        bad = dev.abs() > unit
        for idx in v.index[bad.values]:
            rel = dev[idx] / abs(T[idx]) if T[idx] else np.inf
            rows.append(dict(check='B5', **{'class': str(_b_class(rel))}, country=idx[0], series=';'.join(codes),
                             year=int(idx[1]), values='; '.join(f'{c}={_fmt(v.at[idx, c])}' for c in codes),
                             expected=f'[{_fmt(lo[idx])}, {_fmt(hi[idx])}]', deviation=float(dev[idx]),
                             rel_dev=float(rel), tolerance=float(unit[idx]),
                             evidence=f'total outside male-female range by {_fmt(dev[idx])} (display unit {_fmt(unit[idx])})',
                             list_posthoc=p.note if isinstance(p.note, str) and p.note else ''))
    return _mk(rows)


# ---------------------------------------------------------------- C (aggregates)
def _member_frame(membership):
    rows = [(a, m) for a, ms in membership.items() for m in ms]
    return pd.DataFrame(rows, columns=['agg', 'country_code'])


def check_c1(long, c1_codes, membership, chunk=40):
    mem = _member_frame(membership)
    aggs = set(membership)
    out = []
    codes = sorted(c1_codes)
    for i in range(0, len(codes), chunk):
        sub = long[long.series_code.isin(codes[i:i + chunk])]
        econ = sub.merge(mem, on='country_code')
        econ = econ.assign(h=hu(econ.decimals), neg=econ.value < 0)
        g = econ.groupby(['agg', 'series_code', 'year'], observed=True).agg(
            msum=('value', 'sum'), n=('value', 'size'), hsum=('h', 'sum'), anyneg=('neg', 'any'))
        av = sub[sub.country_code.isin(aggs)].rename(columns={'country_code': 'agg'}).set_index(['agg', 'series_code', 'year'])
        j = g.join(av[['value', 'decimals']], how='inner')
        j = j[~j.anyneg]
        tol = j.hsum + hu(j.decimals) + 1e-6 * j.msum.abs()
        bad = j[j.value < j.msum - tol]
        for (a, s, y), r in bad.iterrows():
            short = r.msum - r.value
            out.append(dict(check='C1', **{'class': 'ERROR'}, country=a, series=s, year=int(y),
                            values=f'{s}[{a}]={_fmt(r.value)}; member_sum={_fmt(r.msum)}',
                            expected=f'>= {_fmt(r.msum)}', deviation=float(-short),
                            rel_dev=float(-short / r.msum) if r.msum else np.nan,
                            tolerance=float(tol[(a, s, y)]),
                            evidence=f'{int(r.n)}/{len(membership[a])} members report; aggregate below their sum by '
                                     f'{_fmt(short)} ({_fmt(100 * short / r.msum) if r.msum else "NA"}%)'))
    return _mk(out)


def check_c2(long, c2_codes, membership, pop, chunk=40, coverage=0.9):
    """pop: frame country_code, year, pop (SP.POP.TOTL)."""
    mem = _member_frame(membership)
    aggs = set(membership)
    # population of all members per agg-year (denominator of coverage)
    mp = mem.merge(pop, on='country_code')
    tot_pop = mp.groupby(['agg', 'year']).pop.sum().rename('pop_all')
    out = []
    codes = sorted(c2_codes)
    for i in range(0, len(codes), chunk):
        sub = long[long.series_code.isin(codes[i:i + chunk])]
        econ = sub.merge(mem, on='country_code').merge(pop, on=['country_code', 'year'], how='left')
        econ['h'] = hu(econ.decimals)
        g = econ.groupby(['agg', 'series_code', 'year'], observed=True).agg(
            vmin=('value', 'min'), vmax=('value', 'max'), n=('value', 'size'), hmax=('h', 'max'),
            pop_rep=('pop', 'sum'), msum=('value', 'sum'))
        g = g.join(tot_pop, on=['agg', 'year'])
        g['cov'] = g.pop_rep / g.pop_all
        av = sub[sub.country_code.isin(aggs)].rename(columns={'country_code': 'agg'}).set_index(['agg', 'series_code', 'year'])
        j = g.join(av[['value', 'decimals']], how='inner')
        j = j[j['cov'] >= coverage]
        tol = j.hmax + hu(j.decimals) + FLOAT_REL * j.value.abs()
        bad = j[(j.value < j.vmin - tol) | (j.value > j.vmax + tol)]
        for (a, s, y), r in bad.iterrows():
            dev = r.value - r.vmin if r.value < r.vmin else r.value - r.vmax
            out.append(dict(check='C2', **{'class': 'ANOMALY'}, country=a, series=s, year=int(y),
                            values=f'{s}[{a}]={_fmt(r.value)}; member_min={_fmt(r.vmin)}; member_max={_fmt(r.vmax)}',
                            expected=f'[{_fmt(r.vmin)}, {_fmt(r.vmax)}]', deviation=float(dev),
                            rel_dev=float(dev / abs(r.value)) if r.value else np.nan,
                            tolerance=float(tol[(a, s, y)]),
                            evidence=f'{int(r.n)}/{len(membership[a])} members report, population coverage '
                                     f'{100 * r["cov"]:.1f}%; member sum {_fmt(r.msum)}'))
    return _mk(out)


# ---------------------------------------------------------------- D1 10^n jumps that revert
def check_d1(long, max_len=3, slack=0.1, revert=0.15):
    """Segment of 1..max_len consecutive years whose level is 10^n times (n != 0 integer) the level
    of the adjacent years before and after, with the series returning to (within 10^revert) the pre-jump level."""
    df = long[long.value != 0].sort_values(['series_code', 'country_code', 'year'])
    key = df.series_code + '|' + df.country_code
    lv = np.log10(df.value.abs().to_numpy())
    sign = np.sign(df.value.to_numpy())
    yr = df.year.to_numpy().astype(int)
    k = key.to_numpy()
    n = len(df)
    rows = []
    # step log-ratios between consecutive rows of the same series-country with consecutive years
    same = np.zeros(n, bool)
    same[1:] = (k[1:] == k[:-1]) & (yr[1:] == yr[:-1] + 1) & (sign[1:] == sign[:-1])
    step = np.full(n, np.nan)
    step[1:] = lv[1:] - lv[:-1]
    step[~same] = np.nan
    big = np.where(np.abs(step) >= 1 - slack)[0]
    vals = df.value.to_numpy()
    sc = df.series_code.to_numpy(); cc = df.country_code.to_numpy()
    for t in big:
        nn = round(step[t])
        if nn == 0 or abs(step[t] - nn) > slack:
            continue
        for L in range(1, max_len + 1):
            e = t + L  # first index after the segment
            if e >= n or not same[e] or not all(same[t + 1:e + 1]):
                break
            if abs(step[e] + nn) <= slack and abs(lv[e] - lv[t - 1]) <= revert:
                inner = step[t + 1:e]
                if len(inner) and np.nanmax(np.abs(inner)) > 0.3:
                    break
                seg = vals[t:e]
                before, after = vals[t - 1], vals[e]
                resc = seg * 10.0 ** (-nn)
                interp = np.interp(np.arange(1, L + 1), [0, L + 1], [before, after])
                fit = float(np.max(np.abs(resc / interp - 1)))
                rows.append(dict(check='D1', **{'class': 'ANOMALY'}, country=cc[t], series=sc[t], year=int(yr[t]),
                                 values=f'{sc[t]}: {int(yr[t - 1])}={_fmt(before)}; ' +
                                        '; '.join(f'{int(yr[t + i])}={_fmt(vals[t + i])}' for i in range(L)) +
                                        f'; {int(yr[e])}={_fmt(after)}',
                                 expected=f'~{_fmt(interp[0])} (neighbour interpolation)', deviation=float(nn),
                                 rel_dev=fit, tolerance=slack,
                                 evidence=f'{L}-year segment x10^{nn} then reverts; rescaled segment within '
                                          f'{100 * fit:.1f}% of neighbour interpolation'))
                break
    return _mk(rows)


def series_volatility(long):
    """Share of consecutive-year steps (economies+aggregates) that are >= 10x (|log10 ratio| >= 0.9)."""
    df = long[long.value != 0].sort_values(['series_code', 'country_code', 'year'])
    lv = np.log10(df.value.abs())
    ok = (df.series_code.eq(df.series_code.shift())) & (df.country_code.eq(df.country_code.shift())) & \
         (df.year.eq(df.year.shift() + 1))
    st = (lv - lv.shift()).where(ok)
    return (st.abs() >= 0.9).groupby(df.series_code).sum() / st.notna().groupby(df.series_code).sum()


# ---------------------------------------------------------------- D2 frozen values
def d2_eligible(long, periodicity, min_countries=20, min_obs=10):
    """Series that update annually: Annual periodicity and, among country-series with >= min_obs
    consecutive-year steps, the median share of unchanged steps is 0."""
    df = long.sort_values(['series_code', 'country_code', 'year'])
    ok = (df.series_code.eq(df.series_code.shift())) & (df.country_code.eq(df.country_code.shift())) & \
         (df.year.eq(df.year.shift() + 1))
    rep = (df.value.eq(df.value.shift())) & ok
    g = pd.DataFrame({'s': df.series_code, 'c': df.country_code, 'ok': ok, 'rep': rep}).groupby(['s', 'c']).agg(
        steps=('ok', 'sum'), reps=('rep', 'sum'))
    g = g[g.steps >= min_obs]
    g['frac'] = g.reps / g.steps
    s = g.groupby(level='s').agg(n=('frac', 'size'), med=('frac', 'median'))
    el = s[(s.n >= min_countries) & (s.med == 0)].index
    ann = {c for c, p in periodicity.items() if str(p).strip().lower() in ('annual', '')}
    return sorted(set(el) & ann)


def check_d2(long, eligible, min_run=5):
    df = long[long.series_code.isin(eligible)].sort_values(['series_code', 'country_code', 'year'])
    brk = ~((df.series_code.eq(df.series_code.shift())) & (df.country_code.eq(df.country_code.shift())) &
            (df.year.eq(df.year.shift() + 1)) & (df.value.eq(df.value.shift())))
    run = brk.cumsum()
    g = df.assign(run=run.values).groupby('run').agg(series=('series_code', 'first'), country=('country_code', 'first'),
                                                     y0=('year', 'min'), y1=('year', 'max'), n=('year', 'size'),
                                                     value=('value', 'first'), dec=('decimals', 'first'))
    g = g[g.n >= min_run]
    rows = []
    for r in g.itertuples():
        rows.append(dict(check='D2', **{'class': 'ANOMALY'}, country=r.country, series=r.series, year=int(r.y0),
                         values=f'{r.series}={_fmt(r.value)} for {r.y0}-{r.y1}', expected='annual updates',
                         deviation=float(r.n), rel_dev=np.nan, tolerance=0.0,
                         evidence=f'identical published value ({r.dec} decimals) for {r.n} consecutive years {r.y0}-{r.y1}'))
    return _mk(rows)


# ---------------------------------------------------------------- precision helpers
def effective_decimals(long, share=0.99, min_n=5):
    """Values published as multiples of 10^k (e.g. GNI per capita Atlas rounded to $10; FAO areas in
    1,000 ha = 10 km2) carry less precision than their CSV string shows. For each country-series with
    >= min_n non-zero values, if >= 99% of them are integer multiples of 10^k (k = 1..3, largest such k),
    set decimals = -k for that country-series."""
    nz = long[long.value != 0]
    key = nz.series_code + '|' + nz.country_code
    cnt = key.map(key.value_counts())
    lkey = long.series_code + '|' + long.country_code
    for k in (3, 2, 1):
        m = (np.abs(np.round(nz.value) - nz.value) < 1e-9) & (np.round(nz.value) % (10 ** k) == 0)
        frac = m.groupby(key).mean()
        n = cnt.groupby(key).first()
        sel = set(frac[(frac >= share) & (n >= min_n)].index)
        idx = lkey.isin(sel) & (long.decimals > -k)
        long.loc[idx, 'decimals'] = -k
    return long


PRECISION_FLOOR = 1e-4  # post-hoc, see README: relative deviations below this are upstream rounding of floats


# ---------------------------------------------------------------- source orgs / annotation
def short_source(src):
    parts = re.split(r';\s*\n|\n', str(src))
    keep = []
    for p in parts:
        p = re.sub(r',?\s*uri:\s*\S+', '', p).strip().rstrip('.')
        if p:
            keep.append(p[:140])
    return '; '.join(dict.fromkeys(keep))[:300]


COVERAGE_KW = re.compile(r'cover|exclud|includ|areas under|control|mainland|former', re.I)
NOTE_KW = re.compile(r'estimat|imput|gap|interpolat|extrapolat|project|provisional|break|nowcast|'
                     r'model|carried|preliminary|forecast', re.I)


def annotate(flags, footnotes, cs_notes, countries, series_meta):
    """Post-hoc notes: documented WDI conventions that could explain a flag. Never drops a flag."""
    if flags.empty:
        return flags
    is_agg = set(countries.loc[countries.is_aggregate, 'code'])
    fn = footnotes.set_index(['country_code', 'series_code', 'year']).footnote
    fn_idx = set(fn.index)
    csn = cs_notes.set_index(['country_code', 'series_code']).note
    csn_idx = set(csn.index)
    aggm = dict(zip(series_meta.code, series_meta.aggregation_method))
    series_name = dict(zip(series_meta.code, series_meta.get('name', series_meta.code)))
    notes = []
    for r in flags.itertuples():
        n = []
        codes = r.series.split(';')
        if r.country in is_agg:
            m = {aggm.get(c, '') for c in codes} - {''}
            n.append(f"aggregate ({'/'.join(sorted(m))[:60] or 'method n/a'}): WDI aggregates are computed over "
                     f"reporting members with imputation/coverage rules, identities need not hold exactly")
        for c in codes:
            k = (r.country, c, int(r.year))
            if k in fn_idx:
                t = fn[k]
                t = t if isinstance(t, str) else '; '.join(t)
                if NOTE_KW.search(t):
                    n.append(f'footnote {c} {r.year}: {t[:160]}')
            if (r.country, c) in csn_idx:
                t = csn[(r.country, c)]
                t = t if isinstance(t, str) else '; '.join(t)
                if r.check in ('B3', 'B4') and COVERAGE_KW.search(t):
                    n.append(f'documented coverage convention ({c}: "{t[:120]}") -> numerator and denominator '
                             f'cover different territories/populations')
                else:
                    n.append(f'country-series note {c}: {t[:160]}')
        if r.check == 'B3' and 'SP.POP.TOTL' in codes:
            n.append('WDI per-capita values use midyear population; national-accounts per-capita may use a '
                     'different (national) population denominator or an earlier population vintage')
        if r.check == 'B4' and any(c.startswith(('SP.URB', 'SP.RUR')) for c in codes):
            n.append('urban share is UN WUP; total population is WB/WPP: different population vintages')
        if r.check in ('B1', 'B4') and any(c.startswith('SP.POP') for c in codes) and r.country not in is_agg:
            n.append('population by sex/age from UN WPP while total may come from national census/registers (WB)')
        if r.check == 'C1' and re.search(r'\]=0(\.0)?;', r.values):
            n.append('aggregate published as exactly 0 although members report: looks like a placeholder for '
                     '"not computed" (insufficient coverage) rather than a computed sum; still a wrong value in the record')
        if r.check == 'C1' and isinstance(r.rel_dev, float) and abs(r.rel_dev) < 1e-3:
            n.append('shortfall < 0.1%: consistent with aggregate computed from an earlier data vintage of members')
        if r.check == 'D2':
            m = re.search(r'=(\S+) for', r.values)
            dm = re.search(r'\((-?\d+) decimals\)', r.evidence)
            if m and m.group(1) in ('0', '0.0', '100', '100.0'):
                n.append('value saturated at a natural bound (0 or 100)')
            elif m and dm and float(m.group(1)) != 0 and abs(abs(float(m.group(1))) - 10.0 ** -int(dm.group(1))) < 1e-12 * 10.0 ** -int(dm.group(1)) + 1e-15:
                n.append('value equals the smallest published unit: changes are invisible at this precision')
            elif m and dm and float(m.group(1)) != 0 and abs(float(m.group(1))) < 100 * 10.0 ** -int(dm.group(1)):
                n.append('value has <= 2 significant digits at the published precision: small changes are invisible')
            if r.country == 'USA' and codes[0].startswith('PA.NUS.'):
                n.append('PPP conversion factors are 1 for the United States by definition (US$ base)')
            if codes[0].startswith('AG.LND.FRST'):
                n.append('FAO FRA forest area: intermediate years are interpolated between assessments; '
                         'a constant value means the country reported no change')
        if r.check == 'C1' and re.search(r'per capita|PCAP', series_name.get(codes[0], '') + codes[0]):
            n.append('per-capita series whose metadata aggregation method says Sum: the aggregate is evidently an '
                     'average, so this is a metadata inconsistency rather than a value error')
        if r.check == 'C2':
            ms = re.search(r'member sum (\S+)', r.evidence)
            vm = re.search(r'\]=(\S+);', r.values)
            if ms and vm and ms.group(1) not in ('NA', '0') and abs(float(vm.group(1)) / float(ms.group(1)) - 1) < 0.25:
                n.append('aggregate is close to the member SUM although metadata says average: metadata '
                         'inconsistency (level series), not a value error')
        notes.append(' | '.join(dict.fromkeys(n)))
    flags = flags.copy()
    flags['posthoc_note'] = [(a + ' | ' if a else '') + b if b else a for a, b in zip(flags.posthoc_note.fillna(''), notes)]
    return flags


# ---------------------------------------------------------------- top examples
CHECK_TITLES = {
    'A1': 'A1 share of a whole outside [0, 100]', 'A2': 'A2 count/area/life expectancy/per-1,000 out of domain',
    'B1': 'B1 sex (and post-hoc age/component) additivity of counts', 'B2': 'B2 shares of a whole sum to 100',
    'B3': 'B3 per-capita identities', 'B4': 'B4 count = share x total', 'B5': 'B5 total between male and female',
    'C1': 'C1 additive aggregate below member sum', 'C2': 'C2 average aggregate outside member range',
    'D1': 'D1 10^n jumps that revert', 'D2': 'D2 frozen values'}

# notes that explain a flag away (documented convention / metadata / precision) -> not "clearest"
EXPLAINED = re.compile(r'precision floor|metadata inconsistency|saturated|smallest published unit|by definition|'
                       r'FAO FRA|age-standardised|earlier data vintage|documented coverage convention|significant digits|placeholder', re.I)


def clarity_rank(f):
    """Order flags of one check from clearest to least clear (see README)."""
    f = f.copy()
    f['_explained'] = f.posthoc_note.fillna('').str.contains(EXPLAINED)
    f['_agg'] = f.is_aggregate.astype(int)
    ch = f.check.iloc[0]
    if ch in ('A1', 'A2'):
        f['_score'] = -f.deviation.abs()
    elif ch in ('B1', 'B2', 'B3', 'B4', 'B5', 'C1', 'C2'):
        f['_score'] = -f.rel_dev.abs().replace(np.inf, 1e6).fillna(0)
    elif ch == 'D1':
        vol = pd.to_numeric(f.evidence.str.extract(r'steps ([\d.]+)%')[0], errors='coerce').fillna(100)
        f['_score'] = vol * 10 + f.rel_dev.fillna(1) * 100   # low volatility + exact rescaling first
    else:
        f['_score'] = -f.deviation.fillna(0)
    return f.sort_values(['_explained', '_agg', '_score'])


def pick_examples(f, k):
    out, seen_s, seen_c = [], set(), set()
    r = clarity_rank(f)
    for i, row in r.iterrows():
        s0 = row.series.split(';')[0]
        if s0 in seen_s or (row.country in seen_c and r.series.nunique() > k):
            continue
        out.append(i)
        seen_s.add(s0); seen_c.add(row.country)
        if len(out) == k:
            break
    if len(out) < k:  # fall back to allowing repeats
        for i in r.index:
            if i not in out:
                out.append(i)
            if len(out) == k:
                break
    return f.loc[out]


def urls(country, series, year, iso2):
    s0 = series.split(';')
    web = ' '.join(f'https://data.worldbank.org/indicator/{c}?locations={iso2.get(country, country)}' for c in s0)
    api = ' '.join(f'https://api.worldbank.org/v2/country/{country}/indicator/{c}?date={year}&format=json' for c in s0)
    return web, api


def write_top_examples(flags, countries, path='out/top_examples.md', k=5):
    iso2 = dict(zip(countries.code, countries.iso2))
    lines = ['# Top examples per check', '',
             'Five clearest flags per check: flags explained by a documented convention, metadata inconsistency or the '
             'precision floor are ranked last, then economies before aggregates, then by size of the violation; '
             'at most one example per series. Generated by `checks/run_checks.py`.', '']
    picks = []
    for ch in sorted(flags.check.unique()):
        f = flags[flags.check == ch]
        ex = pick_examples(f, k)
        picks.append(ex)
        lines += [f'## {CHECK_TITLES.get(ch, ch)}', '',
                  f'{len(f)} flags ({int((~f.below_precision_floor).sum())} above the post-hoc precision floor).', '']
        for r in ex.to_dict('records'):
            web, api = urls(r['country'], r['series'], r['year'], iso2)
            lines += [f"- **{r['country']} {r['year']} `{r['series']}`** [{r['class']}]",
                      f"  - values: {r['values']}", f"  - expected: {r['expected']}; evidence: {r['evidence']}",
                      f"  - source: {r['source_org'][:250]}",
                      f"  - post-hoc note: {r['posthoc_note'] or 'none'}",
                      f"  - web: {web}", f"  - API: {api}"]
        lines.append('')
    open(path, 'w').write('\n'.join(lines))
    return pd.concat(picks)


# ---------------------------------------------------------------- main
def main(root='.'):
    os.chdir(root)
    long = pd.read_parquet('data/wdi.parquet')
    long['country_code'] = long.country_code.astype('category')
    long['series_code'] = long.series_code.astype(str)
    S = pd.read_csv('data/series.csv', keep_default_na=False)
    C = pd.read_csv('data/countries.csv', keep_default_na=False)
    C['is_aggregate'] = C.is_aggregate.astype(str).eq('True')
    M = pd.read_csv('data/aggregate_membership.csv', keep_default_na=False)
    membership = {r.aggregate: set(r.members.split(';')) for r in M.itertuples() if r.members}
    wdi_aggs = set(C.loc[C.is_aggregate, 'code'])
    membership = {a: m for a, m in membership.items() if a in wdi_aggs}
    long['country_code'] = long.country_code.astype(str)
    long = effective_decimals(long)

    share = pd.read_csv('checks/share_series.csv')
    dom = pd.read_csv('checks/domain_series.csv')
    sexp = pd.read_csv('checks/sex_pairs.csv', keep_default_na=False)
    fam = pd.read_csv('checks/sum100_families.csv', keep_default_na=False, dtype={'total': str})
    addi = pd.read_csv('checks/posthoc_additive.csv', keep_default_na=False, dtype={'total': str})
    pcp = pd.read_csv('checks/percapita_pairs.csv', keep_default_na=False)
    csp = pd.read_csv('checks/count_share_pairs.csv', keep_default_na=False)
    aggs = pd.read_csv('checks/aggregate_series.csv', keep_default_na=False)

    res = {}
    print('A1'); res['A1'] = check_a1(long, set(share.code))
    print('A2'); res['A2'] = check_a2(long, dom)
    print('B1'); res['B1'] = pd.concat([check_sum(long, sexpairs_as_families(sexp), 'B1'),
                                        check_sum(long, addi, 'B1')])
    print('B2'); res['B2'] = check_sum(long, fam, 'B2')
    print('B3'); res['B3'] = check_b3(long, pcp)
    print('B4'); res['B4'] = check_b4(long, csp)
    print('B5'); res['B5'] = check_b5(long, sexp)
    pop = long[long.series_code == 'SP.POP.TOTL'][['country_code', 'year', 'value']].rename(columns={'value': 'pop'})
    # C1 premise (aggregate >= member sum) needs a non-negative series: imputed missing members of a
    # series that can be negative (net flows, residuals) may pull the aggregate below the reporting sum.
    econ_vals = long[~long.country_code.isin(wdi_aggs)]
    can_neg = set(econ_vals.loc[econ_vals.value < 0, 'series_code'])
    c1_codes = set(aggs.loc[aggs.c_check == 'C1', 'code']) - can_neg
    pd.Series(sorted(c1_codes), name='code').to_csv('checks/c1_nonnegative_series.csv', index=False)
    print('C1', len(c1_codes)); res['C1'] = check_c1(long, c1_codes, membership)
    print('C2'); res['C2'] = check_c2(long, set(aggs.loc[aggs.c_check == 'C2', 'code']), membership, pop)
    print('D1'); res['D1'] = check_d1(long)
    vol = series_volatility(long)
    if not res['D1'].empty:
        v = res['D1'].series.map(vol).fillna(0)
        res['D1']['evidence'] = res['D1'].evidence + '; series-wide share of >=10x steps ' + (100 * v).round(2).astype(str) + '%'
        res['D1']['_vol'] = v
    print('D2')
    elig = d2_eligible(long, dict(zip(S.code, S.periodicity)))
    pd.Series(elig, name='code').to_csv('checks/d2_eligible_series.csv', index=False)
    res['D2'] = check_d2(long, elig)

    flags = pd.concat([r.drop(columns=['_vol'], errors='ignore') for r in res.values()], ignore_index=True)
    src = {c: short_source(s) for c, s in zip(S.code, S.source)}
    flags['source_org'] = flags.series.map(lambda s: ' || '.join(dict.fromkeys(src.get(c, '') for c in s.split(';'))))
    fn = pd.read_parquet('data/footnotes.parquet')
    csn = pd.read_parquet('data/country_series_notes.parquet')
    flags['posthoc_note'] = ''
    flags = annotate(flags, fn, csn, C, S)
    lp = flags.list_posthoc.fillna('')
    flags['posthoc_note'] = np.where(lp != '', lp + np.where(flags.posthoc_note != '', ' | ', '') + flags.posthoc_note,
                                     flags.posthoc_note)
    flags['is_aggregate'] = flags.country.isin(set(C.loc[C.is_aggregate, 'code']))
    floor = flags.check.isin(['A1', 'B1', 'B2', 'C1']) & (pd.to_numeric(flags.rel_dev, errors='coerce').abs() < PRECISION_FLOOR)
    flags['below_precision_floor'] = floor
    flags.loc[floor, 'posthoc_note'] = ('post-hoc precision floor: |relative deviation| < 0.01%, consistent with upstream '
                                        'rounding of values published as full-precision floats | ' + flags.loc[floor, 'posthoc_note']).str.rstrip(' |')
    flags['year'] = flags.year.astype(int)
    for c in ['deviation', 'rel_dev', 'tolerance']:
        flags[c] = pd.to_numeric(flags[c], errors='coerce')
    flags['expected'] = flags.expected.astype(str)
    os.makedirs('out', exist_ok=True)
    flags.to_parquet('out/flags.parquet', index=False)

    # coverage: how many items each check tested (published precision per check)
    flags['_econ_above'] = (~flags.is_aggregate) & (~flags.below_precision_floor)
    summ = flags.groupby(['check', 'class']).agg(
        flags=('country', 'size'), above_precision_floor=('below_precision_floor', lambda x: int((~x).sum())),
        economies_above_floor=('_econ_above', 'sum'), series=('series', 'nunique'), countries=('country', 'nunique'),
        aggregates=('is_aggregate', 'sum'),
        with_posthoc_note=('posthoc_note', lambda x: int((x != '').sum())),
        list_posthoc=('list_posthoc', lambda x: int((x.fillna('') != '').sum()))).reset_index()
    summ.to_csv('out/flags_summary.csv', index=False)
    flags = flags.drop(columns=['_econ_above'])
    top = write_top_examples(flags, C)
    top[FLAG_COLS + ['is_aggregate']].to_csv('out/top_examples.csv')
    print(summ.to_string())
    return flags


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '.')

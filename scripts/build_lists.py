"""Build the explicit series lists required by CHECKS.md from series METADATA ONLY
(names, units, codes). No data values are consulted, so the lists cannot be tuned to results.

Usage: python -I scripts/build_lists.py   (run from repo root)
Writes checks/share_series.csv, checks/domain_series.csv, checks/sex_pairs.csv,
checks/sum100_families.csv, checks/percapita_pairs.csv, checks/count_share_pairs.csv,
checks/aggregate_series.csv. Aggregate membership lives in data/aggregate_membership.csv.

Any list entry not covered by the wording of CHECKS.md carries a non-empty `posthoc` column.
"""
import re
import pandas as pd

S = pd.read_csv('data/series.csv', keep_default_na=False)
CODES = set(S.code)
NAME = dict(zip(S.code, S.name))


def unit_of(name):
    """All parentheticals of a series name (WDI puts the unit there; some names have 2)."""
    return re.findall(r'\(([^()]*)\)', name)


# --------------------------------------------------------------------------- A1
# RULE (conservative): a series is a share of a whole if one of its name parentheticals
# matches SHARE_RE, and none matches EXCLUDE_RE, and the code is not in EXCLUDE_CODES.
SHARE_RE = re.compile(
    r'^(modeled estimate, )?%( \(share\))? of ('
    r'total|population|female|male|females|males|children|child|urban|rural|women|men|people|'
    r'adults|female adults|male adults|households|births|one-year-old|under-5|new cases|'
    r'firms|labor force|female labor force|male labor force|total labor force|youth|female youth|male youth|'
    r'working-age|female working-age|male working-age|employment|female employment|male employment|'
    r'enrollment|female enrollment|male enrollment|teachers|female teachers|male teachers|'
    r'primary school age|female primary school age|male primary school age|lower secondary school age|'
    r'female lower secondary school age|male lower secondary school age|official school-age|'
    r'economically active children|female economically active|male economically active|'
    r'married women|ever-partnered|pregnant women|land area|territorial waters|'
    r'current health expenditure|senior management time|24 hour day|output|'
    r'female children|male children|female population|male population|relevant population)'
    r'|^% (female|ages 15-24)$'
)
EXCLUDE_RE = re.compile(
    r'GDP|GNI|annual|growth|change|exports|imports|revenue|expense|expenditure(?! in)|'
    r'reserves|relevant age group|gross|cohort|internal resources|welfare of beneficiary|'
    r'sales|per capita|energy use$|total taxes|merchandise|service|debt service', re.I)
# 'current health expenditure' is re-allowed below (share of CHE components)
A1_ALLOW_CODES = {c for c in CODES if re.search(r'\(% of current health expenditure\)', NAME[c])}
EXCLUDE_CODES = {
    'FI.RES.TOTL.DT.ZS',  # Total reserves (% of total external debt): reserves are not part of debt, can exceed 100
    'SH.DTH.OCVD.ZS',     # other COVID-19 pandemic-related outcomes: net excess-mortality component, can be negative
}
# CORRECTION after the first run (documented in checks/LISTS.md): the pattern "% of working-age population"
# also matched age dependency ratios, which are ratios (excluded by the wording of CHECKS.md A1), not shares.
EXCLUDE_CODES |= {c for c in CODES if 'dependency ratio' in NAME[c].lower()}

rows = []
for c, n in NAME.items():
    units = unit_of(n)
    hit = next((u for u in units if SHARE_RE.search(u.strip())), None)
    if hit is None:
        continue
    if c in EXCLUDE_CODES:
        continue
    bad = [u for u in units if EXCLUDE_RE.search(u)]
    if bad and c not in A1_ALLOW_CODES:
        continue
    rows.append(dict(code=c, name=n, matched_unit=hit, rule='name unit matches share-of-whole pattern'))
share = pd.DataFrame(rows).sort_values('code')
share.to_csv('checks/share_series.csv', index=False)
print('A1 share series', len(share))

# --------------------------------------------------------------------------- A2
COUNT_RE = re.compile(
    r'^(Population(, total|, female|, male| ages [0-9]+[- ][0-9a-z ]+, (female|male|total))|'
    r'Rural population|Urban population|Labor force, total|Primary education, (pupils|teachers)|'
    r'Secondary education, (pupils|teachers|general pupils|vocational pupils)(, female)?|'
    r'Children out of school, primary(, female|, male)?|Refugee population|International migrant stock, total|'
    r'Internally displaced persons|Battle-related deaths)', re.I)
rows = []
for c, n in NAME.items():
    units = ' '.join(unit_of(n))
    kind = None
    if re.search(r'\bnet\b|change|growth|%|per ', n, re.I):
        pass
    elif COUNT_RE.search(n) or re.search(r'\(number( of [a-z ]+)?\)$', n):
        kind = 'count'
    elif re.search(r'\((sq\. km|hectares)\)$', n):
        kind = 'area'
    if re.search(r'^Life expectancy', n):
        kind = 'life_expectancy'
    elif re.search(r'\(per 1,000\b', n):
        kind = 'per_1000'
    if c.startswith('FB.CBK.'):
        kind = None  # accounts per 1,000 adults: people can hold several accounts, can exceed 1,000
    if kind:
        rows.append(dict(code=c, name=n, kind=kind))
dom = pd.DataFrame(rows).sort_values(['kind', 'code'])
dom.to_csv('checks/domain_series.csv', index=False)
print('A2 domain series', dom.kind.value_counts().to_dict())

# --------------------------------------------------------------------------- B1 / B5
pairs = []
for c in sorted(CODES):
    if '.FE' not in c:
        continue
    m = c.replace('.FE', '.MA', 1)
    if m not in CODES:
        continue
    cands = [c.replace('.FE', '', 1), c.replace('.FE', '.TO', 1)]
    tot = next((x for x in cands if x in CODES), None)
    if tot is None:
        continue
    n = NAME[tot]
    is_count = not re.search(r'%|\(|rate|ratio', n, re.I) or c in ('SP.POP.TOTL.FE.IN',)
    pairs.append((tot, m, c, is_count))
# explicit fixes: population totals whose codes do not follow the pattern
pairs += [('SP.POP.TOTL', 'SP.POP.TOTL.MA.IN', 'SP.POP.TOTL.FE.IN', True)]
for age in ['0014', '1564', '65UP']:
    pairs += [(f'SP.POP.{age}.TO', f'SP.POP.{age}.MA.IN', f'SP.POP.{age}.FE.IN', True)]
sp = pd.DataFrame(pairs, columns=['total', 'male', 'female', 'is_count']).drop_duplicates(['total'])
sp = sp[sp[['total', 'male', 'female']].isin(CODES).all(axis=1)]
sp['check'] = sp.is_count.map({True: 'B1', False: 'B5'})
# B5 exclusions: composite index (learning poverty is a non-linear combination) -> excluded a priori
sp = sp[sp.total != 'SE.LPV.PRIM']
sp['note'] = ''
sp.loc[sp.total.str.contains(r'AIRP|POIS|SUIC') | sp.total.isin(['SH.STA.AIRP.P5']),
       'note'] = 'age-standardised: total not guaranteed between sexes unless one sex dominates at all ages'
sp['total_name'] = sp.total.map(NAME)
sp = sp[['check', 'total', 'male', 'female', 'total_name', 'note']].sort_values(['check', 'total'])
sp.to_csv('checks/sex_pairs.csv', index=False)
print('B1', (sp.check == 'B1').sum(), 'B5', (sp.check == 'B5').sum())

# --------------------------------------------------------------------------- B2 (+ post-hoc additive)
fam = []
def add(fid, total, comps, relation='eq', posthoc='', max_year=9999, min_year=0):
    if total != '100' and total not in CODES:
        return
    if not all(x in CODES for x in comps):
        return
    fam.append(dict(family=fid, total=total, components=';'.join(comps), relation=relation, posthoc=posthoc,
                    min_year=min_year, max_year=max_year))

for sx in ['TO', 'FE', 'MA']:
    add(f'pop_age3_{sx}', '100', [f'SP.POP.0014.{sx}.ZS', f'SP.POP.1564.{sx}.ZS', f'SP.POP.65UP.{sx}.ZS'])
for sx in ['FE', 'MA']:
    groups = ['0004', '0509', '1014', '1519', '2024', '2529', '3034', '3539', '4044', '4549', '5054',
              '5559', '6064', '6569', '7074', '7579', '80UP']
    add(f'pop_age5y_{sx}', '100', [f'SP.POP.{g}.{sx}.5Y' for g in groups])
add('pop_sex', '100', ['SP.POP.TOTL.FE.ZS', 'SP.POP.TOTL.MA.ZS'])
add('urban_rural', '100', ['SP.URB.TOTL.IN.ZS', 'SP.RUR.TOTL.ZS'])
for sx in ['', '.FE', '.MA']:
    add(f'empl_sector{sx or "_TO"}', '100', [f'SL.AGR.EMPL{sx}.ZS', f'SL.IND.EMPL{sx}.ZS', f'SL.SRV.EMPL{sx}.ZS'])
    add(f'empl_status{sx or "_TO"}', '100', [f'SL.EMP.WORK{sx}.ZS', f'SL.EMP.SELF{sx}.ZS'])
    add(f'child_empl_studywork{sx or "_TO"}', '100', [f'SL.TLF.0714.SW{sx}.ZS', f'SL.TLF.0714.WK{sx}.ZS'])
    add(f'child_empl_status{sx or "_TO"}', '100', [f'SL.FAM.0714{sx}.ZS', f'SL.SLF.0714{sx}.ZS', f'SL.WAG.0714{sx}.ZS'],
        relation='le', posthoc='post-hoc: status shares bounded by 100 (other statuses exist)')
    add(f'child_empl_sector{sx or "_TO"}', '100', [f'SL.AGR.0714{sx}.ZS', f'SL.MNF.0714{sx}.ZS', f'SL.SRV.0714{sx}.ZS'],
        relation='le', posthoc='post-hoc: sector shares bounded by 100 (other sectors exist)')
add('income_quintiles', '100', ['SI.DST.FRST.20', 'SI.DST.02ND.20', 'SI.DST.03RD.20', 'SI.DST.04TH.20', 'SI.DST.05TH.20'])
add('cause_of_death', '100', ['SH.DTH.COMM.ZS', 'SH.DTH.INJR.ZS', 'SH.DTH.NCOM.ZS'], max_year=2019)
add('cause_of_death_covid', '100', ['SH.DTH.COMM.ZS', 'SH.DTH.INJR.ZS', 'SH.DTH.NCOM.ZS', 'SH.DTH.OCVD.ZS'], min_year=2020)
add('health_exp_financing', '100', ['SH.XPD.GHED.CH.ZS', 'SH.XPD.PVTD.CH.ZS', 'SH.XPD.EHEX.CH.ZS'])
add('elec_sources', '100', ['EG.ELC.COAL.ZS', 'EG.ELC.NGAS.ZS', 'EG.ELC.PETR.ZS', 'EG.ELC.NUCL.ZS',
                            'EG.ELC.HYRO.ZS', 'EG.ELC.RNWX.ZS'], relation='le',
    posthoc='post-hoc: listed sources bounded by 100 (other sources exist)')
add('elec_fossil', 'EG.ELC.FOSL.ZS', ['EG.ELC.COAL.ZS', 'EG.ELC.NGAS.ZS', 'EG.ELC.PETR.ZS'],
    posthoc='post-hoc: fossil = coal + gas + oil (definition in series name)')
add('oop_in_private', 'SH.XPD.PVTD.CH.ZS', ['SH.XPD.OOPC.CH.ZS'], relation='le',
    posthoc='post-hoc: out-of-pocket is a component of domestic private health expenditure')
b2 = pd.DataFrame(fam)
b2['check'] = 'B2'
b2.to_csv('checks/sum100_families.csv', index=False)
print('B2 families', len(b2))

# post-hoc additive count identities (reported under B1 with posthoc label)
fam = []
add('pop_age_additivity', 'SP.POP.TOTL', ['SP.POP.0014.TO', 'SP.POP.1564.TO', 'SP.POP.65UP.TO'],
    posthoc='post-hoc: age groups sum to total population')
for sx in ['FE', 'MA']:
    add(f'pop_age_additivity_{sx}', f'SP.POP.TOTL.{sx}.IN',
        [f'SP.POP.0014.{sx}.IN', f'SP.POP.1564.{sx}.IN', f'SP.POP.65UP.{sx}.IN'],
        posthoc='post-hoc: age groups sum to total population by sex')
add('sec_pupils', 'SE.SEC.ENRL', ['SE.SEC.ENRL.GC', 'SE.SEC.ENRL.VO'],
    posthoc='post-hoc: secondary pupils = general + vocational')
add('urban_rural_count', 'SP.POP.TOTL', ['SP.URB.TOTL', 'SP.RUR.TOTL'],
    posthoc='post-hoc: urban + rural population = total population')
b1x = pd.DataFrame(fam)
b1x['check'] = 'B1'
b1x.to_csv('checks/posthoc_additive.csv', index=False)
print('B1 post-hoc additive', len(b1x))

# --------------------------------------------------------------------------- B3
pc = []
def addpc(percap, num, den='SP.POP.TOTL', mult=1.0, posthoc=''):
    if all(x in CODES for x in (percap, num, den)):
        pc.append(dict(per_capita=percap, numerator=num, denominator=den, multiplier=mult, posthoc=posthoc))
for suf in ['CD', 'KD', 'CN', 'KN', 'PP.CD', 'PP.KD']:
    addpc(f'NY.GDP.PCAP.{suf}', f'NY.GDP.MKTP.{suf}')
addpc('NY.GNP.PCAP.CD', 'NY.GNP.ATLS.CD')  # GNI per capita Atlas = Atlas GNI / population
for suf in ['KD', 'CN', 'KN', 'PP.CD', 'PP.KD']:
    addpc(f'NY.GNP.PCAP.{suf}', f'NY.GNP.MKTP.{suf}')
addpc('EN.POP.DNST', 'SP.POP.TOTL', 'AG.LND.TOTL.K2', posthoc='post-hoc: density = population / land area')
addpc('AG.LND.ARBL.HA.PC', 'AG.LND.ARBL.HA', posthoc='post-hoc: arable hectares per person')
pd.DataFrame(pc).assign(check='B3').to_csv('checks/percapita_pairs.csv', index=False)
print('B3 pairs', len(pc))

# --------------------------------------------------------------------------- B4
cs = []
def addcs(count, share, total, mult=0.01, posthoc=''):
    if all(x in CODES for x in (count, share, total)):
        cs.append(dict(count=count, share=share, total=total, multiplier=mult, posthoc=posthoc))
addcs('SP.URB.TOTL', 'SP.URB.TOTL.IN.ZS', 'SP.POP.TOTL')
addcs('SP.RUR.TOTL', 'SP.RUR.TOTL.ZS', 'SP.POP.TOTL')
addcs('SP.POP.TOTL.FE.IN', 'SP.POP.TOTL.FE.ZS', 'SP.POP.TOTL')
addcs('SP.POP.TOTL.MA.IN', 'SP.POP.TOTL.MA.ZS', 'SP.POP.TOTL')
for age in ['0014', '1564', '65UP']:
    addcs(f'SP.POP.{age}.TO', f'SP.POP.{age}.TO.ZS', 'SP.POP.TOTL')
    addcs(f'SP.POP.{age}.FE.IN', f'SP.POP.{age}.FE.ZS', 'SP.POP.TOTL.FE.IN')
    addcs(f'SP.POP.{age}.MA.IN', f'SP.POP.{age}.MA.ZS', 'SP.POP.TOTL.MA.IN')
addcs('SE.SEC.TCHR.FE', 'SE.SEC.TCHR.FE.ZS', 'SE.SEC.TCHR')
addcs('AG.LND.AGRI.K2', 'AG.LND.AGRI.ZS', 'AG.LND.TOTL.K2')
addcs('AG.LND.FRST.K2', 'AG.LND.FRST.ZS', 'AG.LND.TOTL.K2')
addcs('AG.LND.ARBL.HA', 'AG.LND.ARBL.ZS', 'AG.LND.TOTL.K2', mult=1.0)  # ha = % * km2 * 100 / 100
pd.DataFrame(cs).assign(check='B4').to_csv('checks/count_share_pairs.csv', index=False)
print('B4 pairs', len(cs))

# --------------------------------------------------------------------------- C
agg = S[['code', 'name', 'aggregation_method']].copy()
am = agg.aggregation_method.str.strip()
agg['c_check'] = ''
agg.loc[am.isin(['Sum', 'Gap-filled total']), 'c_check'] = 'C1'
avg = am.str.match(r'^(Weighted average|Population-weighted average|Simple average|Unweighted average|Median|'
                   r'Weighted average using [^.]* as weights)$')
agg.loc[avg, 'c_check'] = 'C2'
agg = agg[agg.c_check != '']
agg.to_csv('checks/aggregate_series.csv', index=False)
print('C series', agg.c_check.value_counts().to_dict())

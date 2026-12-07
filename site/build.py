#!/usr/bin/env python3
"""Build the single-page report docs/index.html (+ docs/root_causes.json, docs/.nojekyll).

Usage (repo root): python -I site/build.py
Inputs: site/template.html, data/series.csv, data/countries.csv, data/wdi.parquet (example cells only),
        verify/precision.csv, corrections/corrections.csv.gz, docs/link_check.txt (from site/link_check.py).
Every example cites the snapshot value of one cell; site/link_check.py fetches each example's API URL live
and checks that it returns that value.
"""
import csv, gzip, json, os, re
import pyarrow.parquet as pq

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = 'https://github.com/Frostbyrne/wdi-integrity-audit'
PAGES = 'https://frostbyrne.github.io/wdi-integrity-audit/'
SERIES = {r['code'] for r in csv.DictReader(open(os.path.join(R, 'data/series.csv'), encoding='utf-8'))}
ISO2 = {r['code']: r['iso2'] for r in csv.DictReader(open(os.path.join(R, 'data/countries.csv'), encoding='utf-8'))}


def api(iso3, code, y):
    return f'https://api.worldbank.org/v2/country/{iso3}/indicator/{code}?date={y}&format=json'


def web(iso3, code):
    return f'https://data.worldbank.org/indicator/{code}?locations={ISO2[iso3]}'


# counts per root cause and action, from the corrections dataset
CNT = {}
with gzip.open(os.path.join(R, 'corrections/corrections.csv.gz'), 'rt', encoding='utf-8') as fh:
    for r in csv.DictReader(fh):
        CNT.setdefault(r['root_cause_id'], {}).setdefault(r['action'], 0)
        CNT[r['root_cause_id']][r['action']] += 1


def fixtxt(rc, text):
    c = CNT.get(rc, {})
    parts = [f"{c[a]:,} {a}" for a in ('replace', 'withdraw', 'flag') if c.get(a)]
    return f"{text} Corrections dataset: {', '.join(parts)}."


# (id, severity, attribution, title, what, example text, example cell (iso3, code, year, cited value as printed), extent, fix)
CARDS = [
 dict(id='RC1', sev='HIGH', attr='WDI',
  title='Non-hydro renewable electricity derived by subtracting mismatched inputs',
  what='<code>EG.ELC.RNWX.ZS</code> equals <code>EG.ELC.RNEW.ZS</code> − <code>EG.ELC.HYRO.ZS</code> exactly (max difference 2e-14 over 7,323 country-years), and <code>EG.ELC.RNWX.KH</code> is derived the same way. Hydro matches IEA but the renewables total does not (937 of 4,491 country-years more than 1 pp off IEA), so the subtraction yields negative production and source shares that add up to more than 100%. The metadata define the series as geothermal + solar + tide + wind + biomass + biofuels; that sum cannot be negative.',
  example='Luxembourg 1990: <b>−53.74%</b> of electricity from non-hydro renewables (RNEW 6.03 − HYRO 59.77). IEA: 1,377 GWh total, 823 GWh hydro (Vianden pumped storage), no wind, solar, geothermal or tide.',
  cell=('LUX', 'EG.ELC.RNWX.ZS', 1990, -53.74),
  extent='628 negative values (453 in 77 economies, the rest aggregates); 794 country-years whose listed shares exceed 100%; 999 country-years in 97 economies more than 1 pp from IEA.',
  fix='Recompute from IEA (wind + solar + geothermal + tide + biofuels) / total; withdraw negative aggregates.'),
 dict(id='RC2', sev='HIGH', attr='WDI vs source',
  title='Gas-fired electricity that IEA does not report',
  what='<code>EG.ELC.NGAS.ZS</code> is positive where IEA reports no gas-fired generation at all, while oil and the total match IEA exactly. The phantom gas also inflates the fossil share <code>EG.ELC.FOSL.ZS</code>. Likely a stale or erroneous gas column from an earlier IEA vintage.',
  example='Chad 2015: gas <b>77.81%</b> of electricity next to oil = 100%. IEA: 290 GWh, all from oil.',
  cell=('TCD', 'EG.ELC.NGAS.ZS', 2015, 77.81),
  extent='67 country-years in 8 economies (AGO, ECU, GHA, NER, SEN, TCD, TGO, TJK).',
  fix='Withdraw the gas share (IEA: 0); flag the dependent fossil share.'),
 dict(id='RC3', sev='MEDIUM', attr='WDI',
  title='Secondary enrolment total and its components from two different UIS vintages',
  what='<code>SE.SEC.ENRL</code> comes from the current UIS API; <code>SE.SEC.ENRL.GC</code> (general) and <code>.VO</code> (vocational) from the retired UIS bulk service. In every one of the 170 economy-level cases where total ≠ general + vocational, exactly one side matches UIS: 98 stale totals (general + vocational = UIS exactly) and 72 stale component pairs.',
  example='El Salvador 2013: WDI total <b>623,872</b> pupils; UIS 636,553 = 522,021 general + 114,532 vocational.',
  cell=('SLV', 'SE.SEC.ENRL', 2013, 623872),
  extent='170 economy cells in 51 economies; data-wide 275 of 7,567 WDI totals (44 economies) differ from current UIS.',
  fix='Total := general + vocational where that equals UIS; otherwise components from the UIS vocational share.'),
 dict(id='RC4', sev='HIGH', attr='WDI',
  title='Constant-price GNI per capita ≠ constant-price GNI ÷ population',
  what='<code>NY.GNP.PCAP.KD</code> and <code>.KN</code> each match their own growth series, and so does GNI. But per-capita × population ÷ GNI drifts smoothly away from 1: it equals 1.0000 in the base year and reaches ±10–50% decades earlier. GDP per capita satisfies the identity exactly for the same economies. The metadata say GNI per capita is GNI "divided by midyear population".',
  example='Germany 1984: GNI per capita (constant 2015 US$) <b>22,300</b>; GNI 1.9167 trillion ÷ 77.86 million people = 24,618 (−9.4%).',
  cell=('DEU', 'NY.GNP.PCAP.KD', 1984, 22299.63),
  extent='1,116 KD and 1,139 KN country-years off by more than 0.5% in 45 economies; maximum 128% (Iran).',
  fix='Flagged with the identity-implied value. Not replaced, because which series is wrong is undetermined: only 55% of implied values move closer to an independent current-price benchmark.'),
 dict(id='RC5', sev='HIGH', attr='WDI',
  title='Regional and income-group totals below the sum of their own members',
  what='"Sum" and "Gap-filled total" aggregates are published below the plain sum of the members that report in the same release, often with every member reporting. All 40 sampled cases were reproduced live with live member values (39 true errors, 1 uncertain). The gaps are not explained by any single member and vary smoothly over time, consistent with aggregates computed from an older vintage of member data. World Bank guidance says sums use available data and gap-filled totals impute upward; neither allows a total below the reported members.',
  example='Western and Central Africa forest area 2020: <b>1,792,580.7 km²</b>, while its 22 of 22 members sum to 1,927,758 km² (−7.0%).',
  cell=('AFW', 'AG.LND.FRST.K2', 2020, 1792580.7),
  extent='7,336 aggregate values; 42 aggregates; 75 series (forest and agricultural land, fixed telephone and mobile subscriptions, UN agency flows, OECD DAC aid, neonatal and infant deaths).',
  fix='Aggregate := member sum where all members report; otherwise flagged as a lower-bound violation.'),
 dict(id='RC6', sev='MEDIUM', attr='WDI',
  title='Values that no longer match the current source',
  what='Sex-disaggregated education and labour values in WDI differ from current UIS or ILOSTAT values, which are internally consistent. In Mauritius 1984 the male and female labour-force "rates" add up to the total rate exactly: they are contributions to the total, so the denominator is wrong; ILOSTAT no longer has a 1984 observation.',
  example='Mauritius 1984: male labour-force participation <b>40.839%</b> + female 14.202% = total 55.041%.',
  cell=('MUS', 'SL.TLF.CACT.MA.NE.ZS', 1984, 40.839),
  extent='5 sampled confirmations (Mongolia, Gambia, Aruba, Dominican Republic, Mauritius); 152 economy-level B5 flags in 81 economies; not quantified data-wide.',
  fix='Refresh from the source.'),
 dict(id='RC7', sev='MEDIUM', attr='UPSTREAM',
  title='Impossible values already in the source',
  what='WDI faithfully copies values that are impossible in the source itself: ILOSTAT unemployment rates whose total lies outside both sexes (Paraguay 1993, Singapore 2005, Puerto Rico 2002); UIS out-of-school rates mixing a national total with UIS sex estimates (Montenegro 2006); WHO GHED out-of-pocket spending above domestic private spending, of which it is a part (Azerbaijan 2002); AQUASTAT municipal water withdrawal above total withdrawal (Brunei 2004–2022, giving a 150–168% domestic share).',
  example='Paraguay 1993 unemployment (national estimate): total <b>5.062%</b>, male 2.995%, female 2.75%, as in ILOSTAT.',
  cell=('PRY', 'SL.UEM.TOTL.NE.ZS', 1993, 5.062),
  extent='ILOSTAT 3, UIS 1, WHO GHED 1, AQUASTAT 19 cells (Brunei) + 10 with the same pattern (Maldives, Malta, Namibia).',
  fix='None in WDI; report to the source agencies.'),
 dict(id='RC8', sev='HIGH', attr='WDI vs source',
  title='Bolivia\'s water withdrawal understated six-fold in 2020–2022',
  what='<code>ER.H2O.FWTL.K3</code> drops from 2.20 km³ (2019) to 0.37 km³ (2020) and 0.36 km³ (2021, 2022). AQUASTAT gives about 2.2 km³ (per-capita withdrawal 187 m³ in 2020) and 1.92 km³ for agriculture alone. As a result the agricultural share is 521.9% (2020) and 533.2% (2021). The 2022 shares are back near 87% although the 2022 total is still 0.36 km³, so WDI is internally inconsistent too.',
  example='Bolivia 2020: total freshwater withdrawal <b>0.368 km³</b> (2019: 2.20 km³).',
  cell=('BOL', 'ER.H2O.FWTL.K3', 2020, 0.367866),
  extent='Bolivia, 3 years: 3 totals and 6 sector shares.',
  fix='Restore the total from AQUASTAT (≈2.2 km³).'),
]


def snapshot_values():
    keys = [c['cell'] for c in CARDS]
    t = pq.read_table(os.path.join(R, 'data/wdi.parquet'),
                      filters=[('series_code', 'in', sorted({k[1] for k in keys})),
                               ('country_code', 'in', sorted({k[0] for k in keys}))]).to_pylist()
    v = {(r['country_code'], r['series_code'], int(r['year'])): r['value'] for r in t}
    return {k[:3]: v.get(k[:3]) for k in keys}


def finalize():
    snap = snapshot_values()
    out = []
    for c in CARDS:
        iso3, code, y, cited = c['cell']
        assert code in SERIES, f'{code} not in data/series.csv'
        sv = snap[(iso3, code, y)]
        nd = len(repr(float(cited)).split('.')[1].rstrip('0')) if '.' in repr(float(cited)) else 0
        assert sv is not None and round(sv, nd) == cited, f'{c["id"]}: cited {cited} vs snapshot {sv}'
        d = dict(c)
        d.update(api=api(iso3, code, y), web=web(iso3, code), snapshot_value=sv, fix=fixtxt(c['id'], c['fix']))
        out.append(d)
    return out


def main():
    cards = finalize()
    prec = []
    low = []
    WHY = {'B1': 'B1 flags are dominated by aggregates whose components cover different reporting members; the 170 economy-level flags are all true (RC3).',
           'B4': 'B4 (count = share × total) found no true errors: aggregate coverage differences and land area missing for early years.',
           'B5': 'B5 (total between male and female) is ~0.3: aggregates are coverage artefacts; economy-level flags are mostly true (RC6, RC7).',
           'B2': 'B2 LIKELY ERROR (0.25): small sums over 100 are mostly rounding or aggregate coverage; B2 ERROR (0.95) is reliable.',
           'C2': 'C2 and D1 are ANOMALY checks with mostly uncertain verdicts (n = 10 each); D2 frozen values were all source practice or uncertain.'}
    for r in csv.DictReader(open(os.path.join(R, 'verify/precision.csv'))):
        prec.append(dict(check=r['check'], cls=r['class'], pop=f"{int(r['population']):,}", n=r['n'], t=r['true'], f=r['false'],
                         u=r['uncertain'], prec=f"{float(r['precision']):.2f}", strict=f"{float(r['precision_incl_uncertain_as_false']):.2f}"))
    low = ''.join(f'<li>{v}</li>\n' for v in WHY.values())
    ncells = sum(sum(v.values()) for v in CNT.values())
    nrep = sum(v.get('replace', 0) for v in CNT.values())
    nwd = sum(v.get('withdraw', 0) for v in CNT.values())
    nfl = sum(v.get('flag', 0) for v in CNT.values())
    tiles = [('9,053,064', 'published values checked (1,498 series; 217 economies + 48 aggregates)'),
             ('8', 'confirmed root causes: 7 on the WDI side, 1 upstream'),
             ('7,336', 'aggregate values below the sum of their own members'),
             (f'{ncells:,}', f'cells in the corrections dataset ({nrep:,} replace, {nwd:,} withdraw, {nfl:,} flag)')]
    tiles_html = '\n'.join(f'<div class="tile"><div class="n">{n}</div><div class="l">{l}</div></div>' for n, l in tiles)
    limits = [
        'AQUASTAT values (RC7 water, RC8) were read through the Our World in Data mirror of AQUASTAT, not the FAO portal, because the portal could not be queried automatically. They should be confirmed in AQUASTAT before any correction.',
        'The cause of RC5 is inferred: the pattern (smooth gaps, all members reporting, no single member responsible) fits aggregates computed from an older data vintage or imported from the source with a different membership, but the World Bank aggregation code is not public.',
        'RC6 is confirmed on sampled cells only; its extent is not quantified data-wide.',
        'RC4 is flag-only: the identity fails, but our independent plausibility test cannot tell whether GNI or GNI per capita is the wrong series.',
        'RC1 replacements use IEA generation without waste. Where WDI\'s value lies within the IEA waste share (possibly renewable municipal waste), cells are flagged rather than replaced. IEA figures are from the current IEA data browser, which may be a later vintage than WDI\'s.',
        'Aggregates for which the World Bank publishes no membership (IDA/IBRD regional totals) and the Taiwan, China component of EAS, HIC and WLD cannot be checked.',
        '"Not previously reported" means our searches of the web, the Data Help Desk, WDI release notes and GitHub found nothing (2026-12-07).',
        'The checks cover internal consistency and selected source comparisons. A value that is consistent but wrong is not detected.',
    ]
    chk = open(os.path.join(R, 'docs/link_check.txt')).read() if os.path.exists(os.path.join(R, 'docs/link_check.txt')) else ''
    m = re.search(r'checked (\d{4}-\d{2}-\d{2})', chk)
    h = open(os.path.join(R, 'site/template.html'), encoding='utf-8').read()
    pub = [{k: v for k, v in c.items() if k != 'cell'} for c in cards]
    h = (h.replace('/*__CARDS__*/[]', json.dumps(pub, ensure_ascii=False)).replace('/*__PREC__*/[]', json.dumps(prec))
          .replace('/*__TILES__*/', tiles_html).replace('/*__LOWPREC__*/', low)
          .replace('/*__LIMITS__*/', ''.join(f'<li>{x}</li>\n' for x in limits))
          .replace('/*__NCELLS__*/', f'{ncells:,}').replace('/*__CHECKDATE__*/', m.group(1) if m else '(not yet checked)')
          .replace('/*__REPO__*/', REPO))
    assert '/*__' not in h
    os.makedirs(os.path.join(R, 'docs'), exist_ok=True)
    open(os.path.join(R, 'docs/index.html'), 'w', encoding='utf-8').write(h)
    open(os.path.join(R, 'docs/.nojekyll'), 'w').write('')
    rc_json = [{k: c[k] for k in ('id', 'sev', 'attr', 'title', 'extent', 'fix', 'api', 'web', 'snapshot_value')} |
               {'example_cell': dict(zip(('country', 'series', 'year', 'cited'), c['cell']))} for c in cards]
    json.dump({'release': '2026-11-11', 'repo': REPO, 'pages': PAGES, 'root_causes': rc_json},
              open(os.path.join(R, 'docs/root_causes.json'), 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    print('built', len(cards), 'cards;', ncells, 'correction cells')


if __name__ == '__main__':
    main()

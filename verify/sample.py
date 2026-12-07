import pandas as pd, re, numpy as np
f = pd.read_parquet('out/flags.parquet')
CONV = re.compile(r'precision floor|metadata inconsistency|saturated|smallest published unit|by definition|FAO FRA|'
                  r'age-standardised|earlier data vintage|documented coverage convention|significant digits', re.I)
f['conv'] = f.posthoc_note.fillna('').str.contains(CONV)
f['flag_id'] = np.arange(len(f))
el = f[(~f.conv) & (~f.below_precision_floor)]
rng = 20261207
out = []
for ch in ['A1', 'B1', 'B2', 'B3', 'B4', 'B5', 'C1']:
    e = el[(el.check == ch) & el['class'].isin(['ERROR', 'LIKELY ERROR'])]
    classes = e['class'].unique()
    per = 40 // len(classes)
    for c in classes:
        s = e[e['class'] == c]
        out.append(s.sample(min(per, len(s)), random_state=rng))
for ch in ['C2', 'D1', 'D2']:
    s = el[el.check == ch]
    out.append(s.sample(min(10, len(s)), random_state=rng))
S = pd.concat(out)
S.drop(columns=['conv']).to_parquet('verify/sample.parquet')
el.groupby(['check', 'class']).size().rename('population').to_csv('verify/population.csv')
print(S.groupby(['check', 'class']).size())

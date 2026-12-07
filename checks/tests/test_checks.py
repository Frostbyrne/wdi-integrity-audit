"""Unit tests on synthetic data.  Run: .venv/bin/python -I -m unittest discover -s checks/tests -t ."""
import os, sys, unittest
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import run_checks as rc  # noqa: E402


def L(rows):
    """rows: (country, series, year, value[, decimals])"""
    out = []
    for r in rows:
        c, s, y, v = r[:4]
        d = r[4] if len(r) > 4 else 14
        out.append(dict(country_code=c, series_code=s, year=y, value=float(v), decimals=d))
    return pd.DataFrame(out)


class TestA(unittest.TestCase):
    def test_a1(self):
        d = L([('AAA', 'S', 2000, 100.0), ('AAA', 'S', 2001, 100.4, 1), ('AAA', 'S', 2002, -0.01, 2),
               ('AAA', 'S', 2003, 100.0000000000001), ('AAA', 'T', 2000, 250)])
        f = rc.check_a1(d, {'S'})
        self.assertEqual(sorted(f.year), [2001, 2002])
        self.assertTrue((f['class'] == 'ERROR').all())

    def test_a2(self):
        dom = pd.DataFrame({'code': ['P', 'LE', 'R'], 'kind': ['count', 'life_expectancy', 'per_1000']})
        d = L([('A', 'P', 2000, -1, 0), ('A', 'P', 2001, 0, 0), ('A', 'LE', 2000, 0), ('A', 'LE', 2001, 100),
               ('A', 'LE', 2002, 100.5, 1), ('A', 'R', 2000, 1000), ('A', 'R', 2001, 1001)])
        f = rc.check_a2(d, dom)
        self.assertEqual(sorted(zip(f.series, f.year)), [('LE', 2000), ('LE', 2002), ('P', 2000), ('R', 2001)])


class TestB(unittest.TestCase):
    def test_sum_eq_and_classes(self):
        fam = pd.DataFrame({'family': ['f'], 'total': ['T'], 'components': ['M;F'], 'relation': ['eq'], 'posthoc': ['']})
        d = L([('A', 'T', 2000, 1000, 0), ('A', 'M', 2000, 500, 0), ('A', 'F', 2000, 510, 0),   # off by 10 -> 1%: LIKELY
               ('A', 'T', 2001, 100, 0), ('A', 'M', 2001, 50, 0), ('A', 'F', 2001, 60, 0),   # 10%: ERROR
               ('A', 'T', 2002, 101, 0), ('A', 'M', 2002, 50, 0), ('A', 'F', 2002, 51, 0)])  # exact
        f = rc.check_sum(d, fam, 'B1').set_index('year')
        self.assertEqual(f.loc[2000, 'class'], 'LIKELY ERROR')
        self.assertEqual(f.loc[2001, 'class'], 'ERROR')
        self.assertNotIn(2002, f.index)

    def test_sum_rounding_tolerance(self):
        fam = pd.DataFrame({'family': ['f'], 'total': ['100'], 'components': ['a;b;c'], 'relation': ['eq'], 'posthoc': ['']})
        # 33.3+33.3+33.3 = 99.9 with 1-decimal publication: tolerance 3*0.05 = 0.15 -> OK
        d = L([('A', 'a', 2000, 33.3, 1), ('A', 'b', 2000, 33.3, 1), ('A', 'c', 2000, 33.3, 1),
               ('A', 'a', 2001, 33.3, 14), ('A', 'b', 2001, 33.3, 14), ('A', 'c', 2001, 33.3, 14)])
        f = rc.check_sum(d, fam, 'B2')
        self.assertEqual(list(f.year), [2001])

    def test_sum_le_and_year_window(self):
        fam = pd.DataFrame({'family': ['f'], 'total': ['100'], 'components': ['a;b'], 'relation': ['le'],
                            'posthoc': ['p'], 'min_year': [2001], 'max_year': [2002]})
        d = L([('A', 'a', y, 60) for y in (2000, 2001, 2002)] + [('A', 'b', y, 30 + 20 * (y > 2001)) for y in (2000, 2001, 2002)])
        f = rc.check_sum(d, fam, 'B2')
        self.assertEqual(list(f.year), [2002])

    def test_b3(self):
        pairs = pd.DataFrame({'per_capita': ['PC'], 'numerator': ['N'], 'denominator': ['P'], 'multiplier': [1.0], 'posthoc': ['']})
        d = L([('A', 'N', 2000, 1000), ('A', 'P', 2000, 10), ('A', 'PC', 2000, 100.4),   # 0.4% ok
               ('A', 'N', 2001, 1000), ('A', 'P', 2001, 10), ('A', 'PC', 2001, 101),     # 1% likely
               ('A', 'N', 2002, 1000), ('A', 'P', 2002, 10), ('A', 'PC', 2002, 1000)])   # 10x error
        f = rc.check_b3(d, pairs).set_index('year')
        self.assertEqual(sorted(f.index), [2001, 2002])
        self.assertEqual(f.loc[2001, 'class'], 'LIKELY ERROR')
        self.assertEqual(f.loc[2002, 'class'], 'ERROR')

    def test_b4(self):
        pairs = pd.DataFrame({'count': ['U'], 'share': ['US'], 'total': ['P'], 'multiplier': [0.01], 'posthoc': ['']})
        d = L([('A', 'U', 2000, 500, 0), ('A', 'US', 2000, 50), ('A', 'P', 2000, 1000, 0),
               ('A', 'U', 2001, 600, 0), ('A', 'US', 2001, 50), ('A', 'P', 2001, 1000, 0)])
        f = rc.check_b4(d, pairs)
        self.assertEqual(list(f.year), [2001])
        self.assertEqual(f['class'].iloc[0], 'ERROR')

    def test_b5(self):
        pairs = pd.DataFrame({'check': ['B5'], 'total': ['T'], 'male': ['M'], 'female': ['F'], 'note': ['']})
        d = L([('A', 'T', 2000, 72.0), ('A', 'M', 2000, 70.0), ('A', 'F', 2000, 74.0),
               ('A', 'T', 2001, 69.95), ('A', 'M', 2001, 70.0), ('A', 'F', 2001, 74.0),    # within 0.1
               ('A', 'T', 2002, 69.0), ('A', 'M', 2002, 70.0), ('A', 'F', 2002, 74.0),     # 1.0 out -> 1.4%
               ('A', 'T', 2003, 69, 0), ('A', 'M', 2003, 70, 0), ('A', 'F', 2003, 74, 0)])  # integer display: tol 1
        f = rc.check_b5(d, pairs)
        self.assertEqual(list(f.year), [2002])
        self.assertEqual(f['class'].iloc[0], 'LIKELY ERROR')


class TestC(unittest.TestCase):
    def setUp(self):
        self.mem = {'AGG': {'A', 'B', 'C'}}

    def test_c1(self):
        d = L([('A', 'S', 2000, 10), ('B', 'S', 2000, 20), ('AGG', 'S', 2000, 30),   # equal: ok
               ('A', 'S', 2001, 10), ('B', 'S', 2001, 20), ('AGG', 'S', 2001, 35),   # imputation: ok
               ('A', 'S', 2002, 10), ('B', 'S', 2002, 20), ('AGG', 'S', 2002, 29),   # below: ERROR
               ('A', 'S', 2003, -10), ('B', 'S', 2003, 20), ('AGG', 'S', 2003, 5)])  # negative member: skipped
        f = rc.check_c1(d, {'S'}, self.mem)
        self.assertEqual(list(f.year), [2002])
        self.assertEqual(f['class'].iloc[0], 'ERROR')

    def test_c2(self):
        pop = pd.DataFrame({'country_code': ['A', 'B', 'C'] * 2, 'year': [2000] * 3 + [2001] * 3,
                            'pop': [45, 50, 5, 45, 50, 5]})
        d = L([('A', 'R', 2000, 10), ('B', 'R', 2000, 20), ('AGG', 'R', 2000, 15),   # 95% coverage, inside
               ('A', 'R', 2001, 10), ('B', 'R', 2001, 20), ('AGG', 'R', 2001, 19.99),
               ('A', 'Q', 2000, 10), ('B', 'Q', 2000, 20), ('AGG', 'Q', 2000, 30.5),  # outside -> ANOMALY
               ('A', 'X', 2000, 10), ('AGG', 'X', 2000, 99)])                        # coverage 45%: skipped
        f = rc.check_c2(d, {'R', 'Q', 'X'}, self.mem, pop)
        self.assertEqual(list(zip(f.series, f.year)), [('Q', 2000)])
        self.assertEqual(f['class'].iloc[0], 'ANOMALY')


class TestD(unittest.TestCase):
    def test_d1(self):
        vals = [100, 102, 1040, 1060, 108, 110]          # 2-year x10 segment that reverts
        d = L([('A', 'S', 2000 + i, v) for i, v in enumerate(vals)] +
              [('A', 'G', 2000 + i, v) for i, v in enumerate([100, 1000, 10000, 100000])])  # no revert
        f = rc.check_d1(d)
        self.assertEqual(list(zip(f.series, f.year)), [('S', 2002)])
        self.assertIn('2-year', f.evidence.iloc[0])

    def test_d1_gap_not_consecutive(self):
        d = L([('A', 'S', 2000, 100), ('A', 'S', 2001, 1000), ('A', 'S', 2005, 100)])
        self.assertTrue(rc.check_d1(d).empty)

    def test_d2(self):
        rows = []
        for c in range(25):
            rows += [(f'C{c}', 'S', 2000 + y, 1 + y + c / 7) for y in range(12)]
        rows += [('FRZ', 'S', 2000 + y, 5.5 if 3 <= y <= 9 else y) for y in range(12)]
        d = L(rows)
        el = rc.d2_eligible(d, {'S': 'Annual'})
        self.assertEqual(el, ['S'])
        f = rc.check_d2(d, el)
        self.assertEqual(list(f.country), ['FRZ'])
        self.assertEqual(f.deviation.iloc[0], 7)


class TestPrecision(unittest.TestCase):
    def test_effective_decimals(self):
        d = L([('A', 'G', 2000 + i, v, 1) for i, v in enumerate([190.0, 200.0, 210.0, 230.0, 250.0])] +
              [('B', 'G', 2000 + i, v, 3) for i, v in enumerate([189.381, 200.1, 210.2, 230.3, 250.4])])
        out = rc.effective_decimals(d)
        self.assertTrue((out[out.country_code == 'A'].decimals == -1).all())
        self.assertTrue((out[out.country_code == 'B'].decimals == 3).all())


class TestAnnotate(unittest.TestCase):
    def test_annotate_keeps_flags(self):
        flags = rc._mk([dict(check='B3', **{'class': 'ERROR'}, country='A', series='PC;N;SP.POP.TOTL', year=2000,
                             values='', expected='', deviation=1.0, rel_dev=0.1, tolerance=0.005, evidence='',
                             posthoc_note='', list_posthoc='')])
        fn = pd.DataFrame({'country_code': ['A'], 'series_code': ['PC'], 'year': [2000], 'footnote': ['World Bank estimate.']})
        csn = pd.DataFrame({'country_code': [], 'series_code': [], 'note': []})
        C = pd.DataFrame({'code': ['A'], 'is_aggregate': [False]})
        S = pd.DataFrame({'code': ['PC'], 'aggregation_method': ['']})
        out = rc.annotate(flags, fn, csn, C, S)
        self.assertEqual(len(out), 1)
        self.assertIn('estimate', out.posthoc_note.iloc[0])
        self.assertIn('midyear', out.posthoc_note.iloc[0])


if __name__ == '__main__':
    unittest.main()

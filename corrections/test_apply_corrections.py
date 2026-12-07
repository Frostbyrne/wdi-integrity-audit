"""Unit tests for apply_corrections.py.  Run (repo root):
    .venv/bin/python -I corrections/test_apply_corrections.py
The last test class checks the shipped corrections.csv.gz for structural invariants (skipped if absent)."""
import os, sys, tempfile, unittest
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import apply_corrections as ac  # noqa: E402


def data():
    return pd.DataFrame({
        'country_code': ['AAA', 'AAA', 'BBB', 'BBB', 'CCC'],
        'series_code': ['S1', 'S2', 'S1', 'S3', 'S1'],
        'year': [2000, 2000, 2001, 2001, 2002],
        'value': [-5.0, 10.0, 0.1 + 0.2, 7.0, 3.0],
        'decimals': [1, 0, 15, 0, 0]})


def corr(rows):
    c = pd.DataFrame(rows, columns=ac.COLUMNS)
    return c


BASE = [
    ('RC1', 'AAA', 'S1', 2000, -5.0, 2.5, 'replace', 'r', 'e'),
    ('RC1', 'AAA', 'S2', 2000, 10.0, np.nan, 'withdraw', 'w', 'e'),
    ('RC2', 'BBB', 'S3', 2001, 7.0, np.nan, 'flag', 'f', 'e'),
    ('RC3', 'BBB', 'S1', 2001, 0.3, 0.4, 'replace', 'float round-off in published value', 'e'),
]


class TestApply(unittest.TestCase):
    def test_actions(self):
        out, st = ac.apply(data(), corr(BASE))
        v = out.set_index(['country_code', 'series_code', 'year']).value
        self.assertEqual(v[('AAA', 'S1', 2000)], 2.5)
        self.assertNotIn(('AAA', 'S2', 2000), v.index)            # withdrawn -> removed
        self.assertEqual(v[('BBB', 'S3', 2001)], 7.0)              # flag -> unchanged
        self.assertEqual(v[('BBB', 'S1', 2001)], 0.4)              # 0.1+0.2 == 0.3 within 1e-12 relative
        self.assertEqual(v[('CCC', 'S1', 2002)], 3.0)              # untouched cell
        self.assertEqual(len(out), 4)
        self.assertIn('decimals', out.columns)
        s = st.set_index(['country_code', 'series_code']).status
        self.assertEqual(s[('AAA', 'S1')], 'applied'); self.assertEqual(s[('AAA', 'S2')], 'applied')
        self.assertEqual(s[('BBB', 'S3')], 'flag')

    def test_inputs_not_modified(self):
        d, c = data(), corr(BASE)
        d0, c0 = d.copy(), c.copy()
        ac.apply(d, c)
        pd.testing.assert_frame_equal(d, d0); pd.testing.assert_frame_equal(c, c0)

    def test_mismatch_skipped(self):
        c = corr([('RC1', 'AAA', 'S1', 2000, -4.0, 2.5, 'replace', 'r', 'e'),
                  ('RC1', 'AAA', 'S2', 2000, 11.0, np.nan, 'withdraw', 'w', 'e')])
        out, st = ac.apply(data(), c)
        pd.testing.assert_frame_equal(out, data())
        self.assertTrue((st.status == 'mismatch').all())

    def test_tolerance_is_round_off_only(self):
        c = corr([('RC1', 'AAA', 'S1', 2000, -5.0 * (1 + 1e-9), 2.5, 'replace', 'r', 'e')])
        _, st = ac.apply(data(), c)
        self.assertEqual(st.status.iloc[0], 'mismatch')

    def test_absent(self):
        c = corr([('RC1', 'ZZZ', 'S1', 2000, 1.0, 2.0, 'replace', 'r', 'e'),
                  ('RC1', 'ZZZ', 'S2', 2000, 1.0, np.nan, 'withdraw', 'w', 'e')])
        out, st = ac.apply(data(), c)
        self.assertEqual(list(st.status), ['absent', 'already_applied'])
        pd.testing.assert_frame_equal(out, data())

    def test_idempotent(self):
        c = corr(BASE)
        o1, s1 = ac.apply(data(), c)
        o2, s2 = ac.apply(o1, c)
        pd.testing.assert_frame_equal(o1, o2)
        self.assertTrue(set(s2.status) <= {'already_applied', 'flag'})

    def test_idempotent_keep_rows_and_annotate(self):
        c = corr(BASE)
        o1, _ = ac.apply(data(), c, keep_rows=True, annotate=True)
        o2, s2 = ac.apply(o1, c, keep_rows=True, annotate=True)
        pd.testing.assert_frame_equal(o1, o2)
        v = o1.set_index(['country_code', 'series_code', 'year'])
        self.assertTrue(np.isnan(v.value[('AAA', 'S2', 2000)]))
        self.assertEqual(v.audit[('BBB', 'S3', 2001)], 'RC2:flag')
        self.assertEqual(v.audit[('AAA', 'S1', 2000)], 'RC1:replace')
        self.assertEqual(v.audit[('CCC', 'S1', 2002)], '')
        self.assertEqual(len(o1), 5)

    def test_validation_errors(self):
        dup = BASE + [('RC9', 'AAA', 'S1', 2000, -5.0, 1.0, 'replace', 'r', 'e')]
        with self.assertRaises(ValueError):
            ac.apply(data(), corr(dup))
        with self.assertRaises(ValueError):
            ac.validate_corrections(corr([('RC1', 'AAA', 'S1', 2000, -5.0, np.nan, 'replace', 'r', 'e')]))
        with self.assertRaises(ValueError):
            ac.validate_corrections(corr([('RC1', 'AAA', 'S1', 2000, -5.0, 1.0, 'withdraw', 'r', 'e')]))
        with self.assertRaises(ValueError):
            ac.validate_corrections(corr([('RC1', 'AAA', 'S1', 2000, -5.0, np.nan, 'delete', 'r', 'e')]))
        with self.assertRaises(ValueError):
            ac.apply(pd.concat([data(), data().iloc[:1]]), corr(BASE))
        # a flag may share a cell with a replace (several root causes can touch one cell)
        ac.validate_corrections(corr(BASE + [('RC5', 'AAA', 'S1', 2000, -5.0, np.nan, 'flag', 'f', 'e')]))

    def test_csv_round_trip_exact(self):
        vals = [1 / 3, 2.204264123456789e9, -71.05685612345678, 1e-300, 0.1 + 0.2]
        c = corr([('RC1', 'A', 'S', 2000 + i, v, v * 1.0000001, 'replace', 'r, with comma', 'e "quoted"')
                  for i, v in enumerate(vals)])
        with tempfile.TemporaryDirectory(dir=HERE) as td:
            p = os.path.join(td, 'c.csv.gz')
            ac.write_corrections(c, p)
            r = ac.read_corrections(p)
        self.assertEqual(list(r.published_value), vals)
        self.assertEqual(list(r.corrected_value), [v * 1.0000001 for v in vals])
        self.assertEqual(r.rule.iloc[0], 'r, with comma')

    def test_cli(self):
        with tempfile.TemporaryDirectory(dir=HERE) as td:
            i, o, cp = (os.path.join(td, n) for n in ('in.parquet', 'out.parquet', 'c.csv.gz'))
            data().to_parquet(i, index=False)
            ac.write_corrections(corr(BASE), cp)
            ac.main([i, o, '--corrections', cp])
            out = pd.read_parquet(o)
            ac.main([o, o, '--corrections', cp])
            pd.testing.assert_frame_equal(out, pd.read_parquet(o))
        self.assertEqual(len(out), 4)


SHIPPED = os.path.join(HERE, 'corrections.csv.gz')


@unittest.skipUnless(os.path.exists(SHIPPED), 'corrections.csv.gz not built')
class TestShipped(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = ac.read_corrections(SHIPPED)

    def test_structure(self):
        c = self.c
        self.assertEqual(list(c.columns), ac.COLUMNS)
        self.assertTrue(set(c.action) <= ac.ACTIONS)
        self.assertTrue(c.root_cause_id.str.fullmatch(r'RC[1-8]').all())
        r = c[c.action == 'replace']
        self.assertTrue((r.published_value != r.corrected_value).all())
        self.assertTrue(np.isfinite(r.corrected_value).all())
        self.assertFalse(c[c.action != 'flag'].duplicated(ac.KEYS).any())
        self.assertTrue((c.evidence.str.len() > 0).all() and (c.rule.str.len() > 0).all())

    def test_rule_scope(self):
        c = self.c
        # RC6-RC8 are flag-only; RC2 never replaces; RC1 replacements are IEA shares/kWh, never negative
        self.assertTrue((c[c.root_cause_id.isin(['RC6', 'RC7', 'RC8'])].action == 'flag').all())
        self.assertFalse((c[c.root_cause_id == 'RC2'].action == 'replace').any())
        r1 = c[(c.root_cause_id == 'RC1') & (c.action == 'replace')]
        self.assertTrue((r1.corrected_value >= 0).all())
        self.assertTrue((r1[r1.series_code == 'EG.ELC.RNWX.ZS'].corrected_value <= 100).all())
        # RC5 replacements raise the aggregate (member sum > published)
        r5 = c[(c.root_cause_id == 'RC5') & (c.action == 'replace')]
        self.assertTrue((r5.corrected_value > r5.published_value).all())
        # RC4 replacements only for per-capita constant GNI, deviation > 0.5%
        r4 = c[(c.root_cause_id == 'RC4') & (c.action == 'replace')]
        self.assertTrue(r4.series_code.isin(['NY.GNP.PCAP.KD', 'NY.GNP.PCAP.KN']).all())
        self.assertTrue(((r4.published_value / r4.corrected_value - 1).abs() > 0.005).all())


if __name__ == '__main__':
    unittest.main()

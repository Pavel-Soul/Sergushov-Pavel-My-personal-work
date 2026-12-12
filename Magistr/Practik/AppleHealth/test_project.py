"""Проверки сохранённого эксперимента. Интернет и веса не нужны."""
import unittest
import pandas as pd
from orchard import APPLE, RESULTS


class ProjectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = pd.read_csv(RESULTS / 'predictions.csv')

    def test_inventory(self):
        self.assertEqual(self.raw.source.value_counts().to_dict(), {'GitHub':2226, 'Field':1821})
        self.assertFalse(self.raw.isna().any().any())

    def test_conflicts(self):
        repeats = self.raw[self.raw.duplicated('sha256', keep=False)]
        self.assertEqual(set(repeats.filename), {'Train_379.jpg', 'Train_1173.jpg'})
        self.assertEqual(repeats.target.nunique(), 2)

    def test_probabilities(self):
        probs = self.raw[['p_' + name for name in APPLE]]
        self.assertTrue(probs.sum(axis=1).le(1.00001).all())
        self.assertTrue(self.raw.score.between(0, 1).all())
        self.assertTrue((self.raw.score >= probs.max(axis=1) - 1e-6).all())

    def test_field_metrics(self):
        df = self.raw.drop_duplicates('sha256', keep=False)
        field = df[(df.source == 'Field') & (df.target != 'mixed')]
        summary = pd.read_csv(RESULTS / 'metrics.csv', index_col=0)
        self.assertEqual(len(field), 1729)
        self.assertAlmostEqual(summary.loc['Поле · 3 класса', 'Accuracy'],
                               (field.target == field.pred).mean())


if __name__ == '__main__':
    unittest.main()

"""Logistic regression in numpy."""

import unittest

import numpy as np

from nba_edge.model.moneyline import LogisticModel


class LogisticModelTests(unittest.TestCase):
    def test_separates_synthetic_data(self):
        rng = np.random.default_rng(7)
        X = np.vstack([rng.normal(2.0, 0.5, (100, 2)), rng.normal(-2.0, 0.5, (100, 2))])
        y = np.array([1] * 100 + [0] * 100)
        model = LogisticModel(l2=0.1).fit(X, y)
        p = model.predict_proba(X)
        self.assertTrue(((p > 0) & (p < 1)).all())
        self.assertGreater(p[:100].mean(), 0.85)
        self.assertLess(p[100:].mean(), 0.15)
        self.assertGreater(model.coef_[0], 0)

    def test_predict_before_fit_fails(self):
        with self.assertRaises(RuntimeError):
            LogisticModel().predict_proba(np.zeros((1, 2)))

    def test_single_class_does_not_crash(self):
        X = np.array([[0.0], [1.0], [2.0]])
        y = np.zeros(3)
        model = LogisticModel().fit(X, y)
        self.assertTrue((model.predict_proba(X) < 0.5).all())

    def test_standardization_handles_constant_feature(self):
        X = np.array([[0.0, 5.0], [1.0, 5.0], [2.0, 5.0], [3.0, 5.0]])
        y = np.array([0, 0, 1, 1])
        model = LogisticModel().fit(X, y)
        self.assertTrue(np.isfinite(model.predict_proba(X)).all())


if __name__ == "__main__":
    unittest.main()

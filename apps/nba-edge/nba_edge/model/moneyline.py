"""Binary logistic regression in numpy (IRLS with L2 regularization)."""

from __future__ import annotations

import numpy as np


class LogisticModel:
    """L2-regularized logistic regression trained by Newton's method.

    Features are standardized on the training set and the scaler is stored
    with the weights, so prediction is self-contained.
    """

    def __init__(self, l2: float = 1.0, max_iter: int = 60, tol: float = 1e-8) -> None:
        self.l2 = l2
        self.max_iter = max_iter
        self.tol = tol
        self.coef_: np.ndarray | None = None
        self.intercept_: float = 0.0
        self.mean_: np.ndarray | None = None
        self.std_: np.ndarray | None = None

    def fit(self, X: np.ndarray, y: np.ndarray) -> "LogisticModel":
        """Fit the model to ``X`` (n_samples, n_features) and binary ``y``."""
        X = np.asarray(X, dtype=float)
        y = np.asarray(y, dtype=float)
        if X.ndim != 2 or X.shape[0] != y.shape[0]:
            raise ValueError("X and y have incompatible shapes")
        if X.shape[0] < 2:
            raise ValueError("Need at least two samples to fit")

        self.mean_ = X.mean(axis=0)
        std = X.std(axis=0)
        std[std < 1e-12] = 1.0
        self.std_ = std
        Z = (X - self.mean_) / self.std_

        n, d = Z.shape
        design = np.hstack([np.ones((n, 1)), Z])
        weights = np.zeros(d + 1)
        reg = np.full(d + 1, self.l2)
        reg[0] = 0.0  # never penalize the intercept

        for _ in range(self.max_iter):
            eta = design @ weights
            p = 1.0 / (1.0 + np.exp(-np.clip(eta, -30, 30)))
            gradient = design.T @ (y - p) - reg * weights
            w = np.clip(p * (1.0 - p), 1e-9, None)
            hessian = design.T @ (design * w[:, None]) + np.diag(reg) + 1e-9 * np.eye(d + 1)
            try:
                step = np.linalg.solve(hessian, gradient)
            except np.linalg.LinAlgError:
                step = np.linalg.lstsq(hessian, gradient, rcond=None)[0]
            weights += step
            if float(np.max(np.abs(step))) < self.tol:
                break

        self.intercept_ = float(weights[0])
        self.coef_ = weights[1:]
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Probability of the positive class for each row of ``X``."""
        eta = self.decision_function(X)
        return 1.0 / (1.0 + np.exp(-np.clip(eta, -30, 30)))

    def decision_function(self, X: np.ndarray) -> np.ndarray:
        """Raw log-odds (eta) for each row of ``X``."""
        if self.coef_ is None or self.mean_ is None or self.std_ is None:
            raise RuntimeError("Model is not fitted")
        X = np.atleast_2d(np.asarray(X, dtype=float))
        Z = (X - self.mean_) / self.std_
        return self.intercept_ + Z @ self.coef_

"""GARCH(1,1) with Student-t innovations, estimated by maximum likelihood.

Model for one asset's daily return r_t (in percent):

    r_t = mu + e_t,     e_t = sigma_t * z_t,     z_t ~ standardized Student-t(nu)  (mean 0, variance 1)
    sigma_t^2 = omega + alpha * e_{t-1}^2 + beta * sigma_{t-1}^2

Parameters (mu, omega, alpha, beta, nu) maximize the Student-t log-likelihood subject to
omega > 0, alpha >= 0, beta >= 0, alpha + beta < 1 (covariance stationarity) and nu > 2
(finite variance). The variance recursion is a first-order linear filter, so it runs through
scipy.signal.lfilter instead of a Python loop.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import minimize
from scipy.signal import lfilter
from scipy.special import gammaln
from scipy.stats import t as student_t

SCALE = 100.0          # fit in percent for numerical stability


@dataclass(frozen=True)
class GarchT:
    mu: float          # daily mean, decimal
    omega: float       # in percent^2
    alpha: float
    beta: float
    nu: float
    loglik: float

    @property
    def persistence(self) -> float:
        return self.alpha + self.beta

    @property
    def long_run_vol(self) -> float:
        """Unconditional daily volatility, decimal."""
        return float(np.sqrt(self.omega / (1 - self.persistence)) / SCALE)


def variance_path(e: np.ndarray, omega: float, alpha: float, beta: float, s2_0: float) -> np.ndarray:
    """sigma_t^2 for t = 0..T, where sigma_T^2 is the one-step-ahead forecast."""
    # s2_0 given; s2_t = omega + alpha * e_{t-1}^2 + beta * s2_{t-1}, i.e. s2_t = x_t + beta * s2_{t-1}
    x = np.r_[s2_0, omega + alpha * e ** 2]
    return lfilter([1.0], [1.0, -beta], x)


def _negloglik(theta: np.ndarray, y: np.ndarray, s2_0: float) -> float:
    mu, omega, alpha, beta, nu = theta
    e = y - mu
    s2 = variance_path(e, omega, alpha, beta, s2_0)[:-1]
    if np.any(s2 <= 0) or not np.all(np.isfinite(s2)):
        return 1e12
    c = gammaln((nu + 1) / 2) - gammaln(nu / 2) - 0.5 * np.log(np.pi * (nu - 2))
    ll = c - 0.5 * np.log(s2) - (nu + 1) / 2 * np.log1p(e ** 2 / (s2 * (nu - 2)))
    return -float(ll.sum())


def fit_garch_t(r: np.ndarray, start: GarchT | None = None) -> GarchT:
    """Fit GARCH(1,1)-t to daily decimal returns. `start` warm-starts from a previous fit."""
    y = np.asarray(r, float) * SCALE
    var = y.var()
    if start is None:
        x0 = np.array([y.mean(), 0.05 * var, 0.08, 0.90, 8.0])
    else:
        x0 = np.array([start.mu * SCALE, start.omega, start.alpha, start.beta, start.nu])
    bounds = [(-1.0, 1.0), (1e-8 * var, 10 * var), (0.0, 0.5), (0.0, 0.9999), (2.05, 200.0)]
    cons = [{'type': 'ineq', 'fun': lambda th: 0.9999 - th[2] - th[3]}]
    sol = minimize(_negloglik, x0, args=(y, var), method='SLSQP', bounds=bounds, constraints=cons,
                   options={'maxiter': 500, 'ftol': 1e-9})
    if not sol.success and start is not None:                 # retry from a neutral start
        return fit_garch_t(r)
    mu, omega, alpha, beta, nu = sol.x
    return GarchT(mu / SCALE, float(omega), float(alpha), float(beta), float(nu), -float(sol.fun))


def filter_garch(r: np.ndarray, g: GarchT) -> tuple[np.ndarray, float]:
    """Standardized residuals z_t for the sample and the next day's volatility (decimal)."""
    y = np.asarray(r, float) * SCALE
    e = y - g.mu * SCALE
    s2 = variance_path(e, g.omega, g.alpha, g.beta, y.var())
    z = e / np.sqrt(s2[:-1])
    return z, float(np.sqrt(s2[-1]) / SCALE)


def standardized_t_ppf(q, nu: float):
    """Quantile of the unit-variance Student-t."""
    return student_t.ppf(q, nu) * np.sqrt((nu - 2) / nu)


def standardized_t_cdf(x, nu: float):
    return student_t.cdf(np.asarray(x) / np.sqrt((nu - 2) / nu), nu)

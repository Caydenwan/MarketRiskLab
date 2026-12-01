"""One-day-ahead VaR and ES models for a portfolio of assets.

Sign convention: L = -r_p is the portfolio loss (positive = money lost). VaR_a is the a-quantile
of L and ES_a = E[L | L >= VaR_a]. Both are reported as positive decimals of portfolio value.

Models
  hs      Historical simulation: the last `window` days of asset returns, re-weighted today.
  fhs     Filtered historical simulation: each asset's GARCH(1,1)-t standardized residuals,
          rescaled by tomorrow's GARCH volatility. Residuals of the same day are drawn together,
          so cross-asset dependence is kept without modelling it.
  ewma    RiskMetrics: exponentially weighted covariance (lambda 0.94), normal distribution.
  mc      Monte Carlo: GARCH(1,1)-t marginals joined by a Student-t copula (correlation from
          Kendall's tau, copula degrees of freedom by maximum likelihood).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.special import gammaln
from scipy.stats import kendalltau, norm
from scipy.stats import t as student_t

from .garch import GarchT, filter_garch, fit_garch_t, standardized_t_ppf

MODELS = ('hs', 'fhs', 'ewma', 'mc')
MODEL_NAMES = {'hs': 'Historical simulation', 'fhs': 'Filtered HS (GARCH-t)', 'ewma': 'EWMA normal (RiskMetrics)',
               'mc': 'Monte Carlo t-copula'}


# ---------------------------------------------------------------- risk measures

def scenario_var_es(pnl: np.ndarray, a: float) -> tuple[float, float]:
    """VaR and ES at level a from equally likely scenario returns.

    Uses the k worst scenarios with k = ceil(n * (1 - a)): VaR is the k-th worst loss and ES
    the mean of the k worst losses (the usual historical-simulation convention).
    """
    loss = -np.asarray(pnl, float)
    k = max(int(np.ceil(len(loss) * (1 - a) - 1e-9)), 1)
    worst = np.partition(loss, len(loss) - k)[len(loss) - k:]
    return float(worst.min()), float(worst.mean())


def normal_var_es(mu: float, sigma: float, a: float) -> tuple[float, float]:
    z = norm.ppf(a)
    return float(-mu + sigma * z), float(-mu + sigma * norm.pdf(z) / (1 - a))


def euler_es_contributions(scen: np.ndarray, w: np.ndarray, a: float) -> np.ndarray:
    """Component ES: w_i * E[-r_i | portfolio loss in its worst (1 - a) tail]. Sums to ES."""
    pnl = scen @ w
    loss = -pnl
    k = max(int(np.ceil(len(loss) * (1 - a) - 1e-9)), 1)
    tail = np.argsort(loss)[-k:]
    return -w * scen[tail].mean(axis=0)


# ---------------------------------------------------------------- t-copula

def kendall_correlation(z: np.ndarray) -> np.ndarray:
    """Copula correlation R_ij = sin(pi / 2 * tau_ij), repaired to be positive definite."""
    n = z.shape[1]
    r = np.eye(n)
    for i in range(n):
        for j in range(i + 1, n):
            r[i, j] = r[j, i] = np.sin(np.pi / 2 * kendalltau(z[:, i], z[:, j])[0])
    vals, vecs = np.linalg.eigh(r)
    r = vecs @ np.diag(np.maximum(vals, 1e-6)) @ vecs.T
    d = np.sqrt(np.diag(r))
    return r / np.outer(d, d)


def t_copula_loglik(u: np.ndarray, r: np.ndarray, nu: float) -> float:
    x = student_t.ppf(u, nu)
    n = r.shape[0]
    sign, logdet = np.linalg.slogdet(r)
    q = np.einsum('ij,jk,ik->i', x, np.linalg.inv(r), x)
    joint = gammaln((nu + n) / 2) - gammaln(nu / 2) - n / 2 * np.log(nu * np.pi) - 0.5 * logdet \
        - (nu + n) / 2 * np.log1p(q / nu)
    marg = student_t.logpdf(x, nu).sum(axis=1)
    return float((joint - marg).sum())


def fit_t_copula(z: np.ndarray, grid=(3, 4, 5, 6, 8, 10, 15, 20, 30, 50)) -> tuple[np.ndarray, float]:
    """Correlation from Kendall's tau; degrees of freedom by profile likelihood on rank pseudo-observations."""
    n = len(z)
    u = (np.argsort(np.argsort(z, axis=0), axis=0) + 1) / (n + 1)
    r = kendall_correlation(z)
    ll = [t_copula_loglik(u, r, nu) for nu in grid]
    return r, float(grid[int(np.argmax(ll))])


def simulate_t_copula(r: np.ndarray, nu_c: float, nus: np.ndarray, draws: int, rng) -> np.ndarray:
    """Unit-variance Student-t marginals (dof nus) joined by a t copula (r, nu_c)."""
    g = rng.standard_normal((draws, len(r))) @ np.linalg.cholesky(r).T
    w = rng.chisquare(nu_c, size=(draws, 1)) / nu_c
    u = student_t.cdf(g / np.sqrt(w), nu_c)
    u = np.clip(u, 1e-12, 1 - 1e-12)
    return np.column_stack([standardized_t_ppf(u[:, i], nus[i]) for i in range(len(nus))])


# ---------------------------------------------------------------- rolling engine

@dataclass
class Settings:
    window: int = 500                 # days of history for HS, FHS residuals and the copula
    garch_window: int = 1500          # at most this many days for GARCH estimation
    refit_every: int = 20             # re-estimate GARCH and copula every 20 trading days
    ewma_lambda: float = 0.94
    mc_draws: int = 10000
    levels: tuple = (0.99, 0.975)
    seed: int = 7


@dataclass
class State:
    garch: list = field(default_factory=list)
    copula: tuple | None = None
    since_fit: int = 10 ** 9
    ewma_cov: np.ndarray | None = None


def scenarios_for_day(hist: np.ndarray, st: State, cfg: Settings, rng) -> dict[str, np.ndarray]:
    """Asset-return scenarios for tomorrow from each scenario model (hs, fhs, mc)."""
    n_assets = hist.shape[1]
    gwin = hist[-cfg.garch_window:]
    if st.since_fit >= cfg.refit_every:
        prev = st.garch or [None] * n_assets
        st.garch = [fit_garch_t(gwin[:, i], prev[i]) for i in range(n_assets)]
        st.since_fit = 0
    z_all, sig = [], np.empty(n_assets)
    for i, g in enumerate(st.garch):
        z, sig[i] = filter_garch(gwin[:, i], g)
        z_all.append(z[-cfg.window:])
    z = np.column_stack(z_all)
    mu = np.array([g.mu for g in st.garch])
    if st.since_fit == 0 or st.copula is None:
        st.copula = fit_t_copula(z)
    st.since_fit += 1
    nus = np.array([g.nu for g in st.garch])
    sim = simulate_t_copula(st.copula[0], st.copula[1], nus, cfg.mc_draws, rng)
    return {'hs': hist[-cfg.window:], 'fhs': mu + z * sig, 'mc': mu + sim * sig}


def run(returns: np.ndarray, portfolios: dict[str, np.ndarray], cfg: Settings = Settings(),
        start: int | None = None, keep_last_scenarios: bool = True):
    """Walk forward through the sample. For each day t >= start, models see returns[:t] only.

    Returns {portfolio: {model: array (days, 4) of [VaR99, VaR97.5, ES99, ES97.5]}}, realized
    portfolio returns per portfolio, GARCH fits per refit, and the last day's scenarios.
    """
    x = np.asarray(returns, float)
    t0 = cfg.window if start is None else start
    days = len(x) - t0
    rng = np.random.default_rng(cfg.seed)
    st = State()
    st.ewma_cov = np.cov(x[:t0].T)
    out = {p: {m: np.empty((days, 4)) for m in MODELS} for p in portfolios}
    realized = {p: x[t0:] @ w for p, w in portfolios.items()}
    fits = []
    scen = None
    for k, t in enumerate(range(t0, len(x))):
        hist = x[:t]
        # EWMA covariance known at the end of day t-1
        r_prev = x[t - 1]
        st.ewma_cov = cfg.ewma_lambda * st.ewma_cov + (1 - cfg.ewma_lambda) * np.outer(r_prev, r_prev)
        refit = st.since_fit >= cfg.refit_every
        scen = scenarios_for_day(hist, st, cfg, rng)
        if refit:
            fits.append((t, list(st.garch), st.copula[1]))
        for p, w in portfolios.items():
            for m in ('hs', 'fhs', 'mc'):
                pnl = scen[m] @ w
                v99, e99 = scenario_var_es(pnl, 0.99)
                v975, e975 = scenario_var_es(pnl, 0.975)
                out[p][m][k] = (v99, v975, e99, e975)
            sigma = float(np.sqrt(w @ st.ewma_cov @ w))
            v99, e99 = normal_var_es(0.0, sigma, 0.99)
            v975, e975 = normal_var_es(0.0, sigma, 0.975)
            out[p]['ewma'][k] = (v99, v975, e99, e975)
    return out, realized, fits, (scen if keep_last_scenarios else None), st

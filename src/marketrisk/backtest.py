"""VaR and ES backtests.

Exceptions: I_t = 1 if the realized loss L_t exceeds the VaR forecast made the day before.

Kupiec (1995) proportion of failures
    LR_pof = -2 log[(1-p)^(T-x) p^x] + 2 log[(1-x/T)^(T-x) (x/T)^x] ~ chi2(1),  p = 1 - a.
Christoffersen (1998) independence
    Compares P(I_t = 1 | I_{t-1} = 0) with P(I_t = 1 | I_{t-1} = 1). LR_ind ~ chi2(1);
    conditional coverage LR_cc = LR_pof + LR_ind ~ chi2(2).
Basel traffic light (99% VaR, 250 days)
    green 0 to 4 exceptions, yellow 5 to 9, red 10 or more. Reported for every rolling year.
Acerbi and Szekely (2014) test 2 for ES
    Z2 = sum_t L_t I_t / (T (1 - a) ES_t) - 1, with I_t the VaR_a exceptions. E[Z2] = 0 if ES is
    right; Z2 > 0 means losses beyond VaR were larger or more frequent than forecast. The authors
    show the 5% and 0.01% critical values are close to 0.70 and 1.8 for a wide range of
    distributions (they report -0.70 and -1.8 with returns, not losses, as the variable).
"""
from __future__ import annotations

import numpy as np
from scipy.stats import binom, chi2

Z2_YELLOW, Z2_RED = 0.70, 1.80


def _xlogy(x, y):
    return 0.0 if x == 0 else x * np.log(y)


def kupiec(exceptions: np.ndarray, a: float) -> dict:
    i = np.asarray(exceptions, bool)
    T, x, p = len(i), int(i.sum()), 1 - a
    phat = x / T
    ll0 = _xlogy(T - x, 1 - p) + _xlogy(x, p)
    ll1 = _xlogy(T - x, 1 - phat) + _xlogy(x, phat)
    lr = -2 * (ll0 - ll1)
    return {'days': T, 'exceptions': x, 'expected': T * p, 'rate': phat, 'lr': lr, 'p_value': float(chi2.sf(lr, 1))}


def christoffersen(exceptions: np.ndarray, a: float) -> dict:
    i = np.asarray(exceptions, int)
    prev, cur = i[:-1], i[1:]
    n00 = int(((prev == 0) & (cur == 0)).sum()); n01 = int(((prev == 0) & (cur == 1)).sum())
    n10 = int(((prev == 1) & (cur == 0)).sum()); n11 = int(((prev == 1) & (cur == 1)).sum())
    pi01 = n01 / max(n00 + n01, 1)
    pi11 = n11 / max(n10 + n11, 1)
    pi = (n01 + n11) / max(n00 + n01 + n10 + n11, 1)
    ll0 = _xlogy(n00 + n10, 1 - pi) + _xlogy(n01 + n11, pi)
    ll1 = _xlogy(n00, 1 - pi01) + _xlogy(n01, pi01) + _xlogy(n10, 1 - pi11) + _xlogy(n11, pi11)
    lr_ind = -2 * (ll0 - ll1)
    lr_cc = kupiec(exceptions, a)['lr'] + lr_ind
    return {'n01': n01, 'n11': n11, 'p_exception_after_exception': pi11, 'p_exception_after_quiet': pi01,
            'lr_ind': lr_ind, 'p_value_ind': float(chi2.sf(lr_ind, 1)), 'lr_cc': lr_cc, 'p_value_cc': float(chi2.sf(lr_cc, 2))}


def traffic_light_zone(n_exceptions: int) -> str:
    return 'green' if n_exceptions <= 4 else 'yellow' if n_exceptions <= 9 else 'red'


def basel_traffic_light(exceptions: np.ndarray, window: int = 250) -> dict:
    """Zone for every rolling 250-day window; share of windows in each zone and the worst count."""
    i = np.asarray(exceptions, int)
    if len(i) < window:
        return {'windows': 0}
    counts = np.convolve(i, np.ones(window, int), 'valid')
    zones = np.array([traffic_light_zone(c) for c in counts])
    # cumulative binomial probability of the observed count, as in the Basel table
    return {'windows': int(len(counts)), 'green': float((zones == 'green').mean()), 'yellow': float((zones == 'yellow').mean()),
            'red': float((zones == 'red').mean()), 'max_exceptions': int(counts.max()), 'last_count': int(counts[-1]),
            'last_zone': str(zones[-1]), 'counts': counts}


def basel_cumulative_probability(n_exceptions: int, days: int = 250, a: float = 0.99) -> float:
    return float(binom.cdf(n_exceptions, days, 1 - a))


def acerbi_szekely_z2(loss: np.ndarray, var: np.ndarray, es: np.ndarray, a: float) -> dict:
    loss, var, es = map(lambda v: np.asarray(v, float), (loss, var, es))
    hit = loss > var
    z2 = float((loss * hit / es).sum() / (len(loss) * (1 - a)) - 1)
    zone = 'red' if z2 > Z2_RED else 'yellow' if z2 > Z2_YELLOW else 'green'
    return {'z2': z2, 'zone': zone, 'mean_tail_loss_over_es': float((loss[hit] / es[hit]).mean()) if hit.any() else None}


def evaluate(loss: np.ndarray, forecasts: np.ndarray) -> dict:
    """forecasts columns: VaR99, VaR97.5, ES99, ES97.5 (one row per day)."""
    loss = np.asarray(loss, float)
    v99, v975, e99, e975 = forecasts.T
    hit99, hit975 = loss > v99, loss > v975
    return {
        'var99': {**kupiec(hit99, .99), **christoffersen(hit99, .99)},
        'var975': {**kupiec(hit975, .975), **christoffersen(hit975, .975)},
        'traffic_light': {k: v for k, v in basel_traffic_light(hit99).items() if k != 'counts'},
        'es975': acerbi_szekely_z2(loss, v975, e975, .975),
        'avg_var99': float(v99.mean()), 'avg_es975': float(e975.mean()),
    }

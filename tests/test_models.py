import numpy as np
import pytest
from scipy.stats import norm

from marketrisk.backtest import (acerbi_szekely_z2, basel_traffic_light, christoffersen, kupiec, traffic_light_zone)
from marketrisk.garch import filter_garch, fit_garch_t, standardized_t_ppf
from marketrisk.models import (Settings, euler_es_contributions, fit_t_copula, normal_var_es, run, scenario_var_es,
                               simulate_t_copula)


def simulate_garch(n, mu=0.0005, omega=0.02, alpha=0.08, beta=0.90, nu=6.0, seed=0):
    rng = np.random.default_rng(seed)
    z = rng.standard_t(nu, n) * np.sqrt((nu - 2) / nu)
    s2 = omega / (1 - alpha - beta)
    e = np.empty(n)
    for t in range(n):
        e[t] = np.sqrt(s2) * z[t]
        s2 = omega + alpha * e[t] ** 2 + beta * s2
    return mu + e / 100


# ---------------------------------------------------------------- GARCH

def test_garch_recovers_parameters():
    r = simulate_garch(6000)
    g = fit_garch_t(r)
    assert g.alpha == pytest.approx(0.08, abs=0.025)
    assert g.beta == pytest.approx(0.90, abs=0.03)
    assert g.nu == pytest.approx(6.0, abs=2.0)
    assert g.mu == pytest.approx(0.0005, abs=0.0003)


def test_garch_matches_arch_package():
    arch_model = pytest.importorskip('arch').arch_model
    r = simulate_garch(3000, seed=3)
    g = fit_garch_t(r)
    res = arch_model(r * 100, mean='Constant', vol='GARCH', p=1, q=1, dist='t').fit(disp='off')
    p = res.params
    assert g.alpha == pytest.approx(p['alpha[1]'], abs=0.01)
    assert g.beta == pytest.approx(p['beta[1]'], abs=0.01)
    assert g.nu == pytest.approx(p['nu'], rel=0.1)
    assert g.loglik == pytest.approx(res.loglikelihood, abs=1.0)


def test_filter_gives_unit_variance_residuals_and_positive_forecast():
    r = simulate_garch(4000, seed=5)
    g = fit_garch_t(r)
    z, sig = filter_garch(r, g)
    assert z.std() == pytest.approx(1.0, abs=0.06)
    assert 0 < sig < 0.1


# ---------------------------------------------------------------- risk measures

def test_scenario_var_es_uses_k_worst():
    pnl = -np.arange(1, 101) / 100          # losses 0.01 .. 1.00
    v, e = scenario_var_es(pnl, 0.95)        # 5 worst: 0.96 .. 1.00
    assert v == pytest.approx(0.96) and e == pytest.approx(0.98)


def test_normal_var_es_closed_form():
    v, e = normal_var_es(0.0, 0.01, 0.975)
    assert v == pytest.approx(0.01 * 1.959964, rel=1e-5)
    x = np.linspace(norm.ppf(0.975), 12, 200001)
    assert e == pytest.approx(0.01 * np.trapezoid(x * norm.pdf(x), x) / 0.025, rel=1e-4)


def test_euler_contributions_sum_to_es():
    rng = np.random.default_rng(1)
    scen = rng.multivariate_normal([0, 0, 0], [[1, .5, .2], [.5, 1, .3], [.2, .3, 1]], 20000) / 100
    w = np.array([.5, .3, .2])
    contrib = euler_es_contributions(scen, w, 0.975)
    assert contrib.sum() == pytest.approx(scenario_var_es(scen @ w, 0.975)[1], rel=1e-10)


# ---------------------------------------------------------------- copula

def test_t_copula_fit_recovers_dependence():
    rng = np.random.default_rng(2)
    r = np.array([[1, .6, .3], [.6, 1, .4], [.3, .4, 1]])
    z = simulate_t_copula(r, 4.0, np.array([5., 8., 30.]), 4000, rng)
    r_hat, nu_hat = fit_t_copula(z)
    assert np.allclose(r_hat, r, atol=0.05)
    assert nu_hat in (3, 4, 5, 6)


# ---------------------------------------------------------------- backtests

def test_kupiec_known_value():
    hits = np.zeros(250, bool); hits[:10] = True       # 10 exceptions in 250 days at 99%
    k = kupiec(hits, 0.99)
    assert k['lr'] == pytest.approx(12.955, abs=0.01)
    assert k['p_value'] < 0.001


def test_christoffersen_flags_clustering():
    rng = np.random.default_rng(4)
    iid = rng.random(5000) < 0.01
    clustered = np.zeros(5000, bool)
    for s in rng.choice(4990, 12, replace=False):
        clustered[s:s + 4] = True
    assert christoffersen(iid, .99)['p_value_ind'] > 0.05
    assert christoffersen(clustered, .99)['p_value_ind'] < 0.001


def test_traffic_light_zones():
    assert [traffic_light_zone(n) for n in (0, 4, 5, 9, 10)] == ['green', 'green', 'yellow', 'yellow', 'red']
    hits = np.zeros(500, bool); hits[260:270] = True
    tl = basel_traffic_light(hits)
    assert tl['max_exceptions'] == 10 and tl['red'] > 0


def test_es_backtest_centered_when_model_is_right_and_flags_thin_tails():
    rng = np.random.default_rng(6)
    loss = rng.standard_t(4, 20000) / np.sqrt(2) * 0.01          # unit-variance t(4), 1% vol
    v_t, e_t = -standardized_t_ppf(0.025, 4) * 0.01, None
    x = np.sort(loss)[::-1][:int(0.025 * len(loss))]
    e_t = x.mean()
    right = acerbi_szekely_z2(loss, np.full_like(loss, v_t), np.full_like(loss, e_t), .975)
    v_n, e_n = normal_var_es(0, 0.01, 0.975)
    wrong = acerbi_szekely_z2(loss, np.full_like(loss, v_n), np.full_like(loss, e_n), .975)
    assert abs(right['z2']) < 0.15
    assert wrong['z2'] > right['z2']


# ---------------------------------------------------------------- engine

def test_engine_has_no_look_ahead_and_returns_finite_forecasts():
    rng = np.random.default_rng(8)
    x = np.column_stack([simulate_garch(700, seed=s) for s in range(3)]) + rng.normal(0, .002, (700, 1))
    ports = {'eq': np.array([.5, .3, .2])}
    cfg = Settings(window=250, garch_window=500, refit_every=50, mc_draws=2000)
    out, realized, fits, scen, _ = run(x, ports, cfg, start=600)
    y = x.copy(); y[650:] *= 5                                    # change the future only
    out2, _, _, _, _ = run(y, ports, cfg, start=600)
    for m in out['eq']:
        assert np.all(np.isfinite(out['eq'][m])) and np.all(out['eq'][m] > 0)
        assert np.allclose(out['eq'][m][:50], out2['eq'][m][:50])
        v99, v975, e99, e975 = out['eq'][m].T
        assert np.all(e975 >= v975 - 1e-12) and np.all(v99 >= v975 - 1e-12)
    assert len(realized['eq']) == 100

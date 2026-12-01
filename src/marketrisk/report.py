"""Run the walk-forward backtest on the private daily data and publish derived results.

    python -m marketrisk.data      # download (private)
    python -m marketrisk.report    # results/ and reports/figures/

Published: per-portfolio daily P&L and model forecasts, backtest statistics, GARCH and copula
parameters, component ES and stress tests. Not published: the ETF price or return series.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

from .backtest import basel_traffic_light, evaluate
from .data import PORTFOLIO_NAMES, PORTFOLIOS, ROOT, TICKERS, UNIVERSE, load_returns, weights
from .models import MODEL_NAMES, MODELS, Settings, euler_es_contributions, run, scenario_var_es
from .stress import SCENARIOS, asset_contributions, stress_table

OUT = Path(os.environ.get('MARKETRISK_OUT', ROOT / 'results'))
FIG = OUT / 'figures'
PERIODS = {
    'Full sample': (None, None),
    '2007-2009 crisis': ('2007-01-01', '2009-12-31'),
    '2010-2019': ('2010-01-01', '2019-12-31'),
    '2020 COVID': ('2020-01-01', '2020-12-31'),
    '2022-2023 rates': ('2022-01-01', '2023-12-31'),
}
COLORS = {'hs': '#f47230', 'fhs': '#257de0', 'ewma': '#8e8e93', 'mc': '#00b894'}


def r6(x):
    return None if x is None else round(float(x), 6)


def backtest_rows(dates, realized, forecasts) -> list[dict]:
    rows = []
    for p in PORTFOLIOS:
        loss = -realized[p]
        for m in MODELS:
            f = forecasts[p][m]
            for period, (s, e) in PERIODS.items():
                mask = np.ones(len(dates), bool)
                if s:
                    mask &= (dates >= pd.Timestamp(s)) & (dates <= pd.Timestamp(e))
                if mask.sum() < 50:
                    continue
                ev = evaluate(loss[mask], f[mask])
                v, v2, tl, es = ev['var99'], ev['var975'], ev['traffic_light'], ev['es975']
                rows.append({'portfolio': p, 'model': m, 'period': period, 'days': v['days'],
                             'exceptions_99': v['exceptions'], 'expected_99': round(v['expected'], 1),
                             'rate_99': r6(v['rate']), 'kupiec_p_99': r6(v['p_value']), 'christoffersen_ind_p_99': r6(v['p_value_ind']),
                             'cond_coverage_p_99': r6(v['p_value_cc']), 'exceptions_975': v2['exceptions'],
                             'expected_975': round(v2['expected'], 1), 'kupiec_p_975': r6(v2['p_value']),
                             'z2_es975': r6(es['z2']), 'z2_zone': es['zone'],
                             'tl_green': r6(tl.get('green')), 'tl_yellow': r6(tl.get('yellow')), 'tl_red': r6(tl.get('red')),
                             'tl_max_exceptions': tl.get('max_exceptions'), 'avg_var99': r6(ev['avg_var99']),
                             'avg_es975': r6(ev['avg_es975'])})
    return rows


def figures(dates, realized, forecasts, contrib, nav_loss_dates=None) -> None:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size': 9, 'axes.spines.top': False, 'axes.spines.right': False,
                         'axes.edgecolor': '#c7c7cc', 'axes.grid': True, 'grid.color': '#eeeeef'})
    FIG.mkdir(parents=True, exist_ok=True)
    p = 'balanced'
    loss = -realized[p]

    fig, axes = plt.subplots(2, 1, figsize=(10, 6.4), gridspec_kw={'height_ratios': [1.2, 1]})
    for ax, (s, e) in zip(axes, [(dates[0], dates[-1]), (pd.Timestamp('2020-01-15'), pd.Timestamp('2020-06-30'))]):
        mask = (dates >= s) & (dates <= e)
        ax.bar(dates[mask], loss[mask] * 100, width=1.0 if ax is axes[1] else 2.0, color='#c7c7cc', label='Daily loss')
        for m in ('hs', 'fhs', 'ewma'):
            ax.plot(dates[mask], forecasts[p][m][mask, 0] * 100, lw=1.1, color=COLORS[m], label=f'99% VaR, {MODEL_NAMES[m]}')
        hit = mask & (loss > forecasts[p]['fhs'][:, 0])
        ax.scatter(dates[hit], loss[hit] * 100, s=10, color='#b23c41', zorder=3, label='Exception (FHS)')
        ax.set_ylabel('% of portfolio')
    axes[0].set_title('Balanced portfolio: daily loss vs one-day 99% VaR', loc='left', fontsize=11)
    axes[1].set_title('Zoom: COVID crash 2020', loc='left', fontsize=10)
    axes[0].legend(ncol=3, fontsize=8, frameon=False, loc='upper right')
    fig.tight_layout(); fig.savefig(FIG / 'var_vs_loss.png', dpi=150); plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 3.6))
    ax.axhspan(0, 4.5, color='#e8f5ee'); ax.axhspan(4.5, 9.5, color='#fbf2e2'); ax.axhspan(9.5, 40, color='#fbeaea')
    top = 0
    for m in MODELS:
        c = basel_traffic_light(loss > forecasts[p][m][:, 0])['counts']
        top = max(top, c.max())
        ax.plot(dates[249:], c, lw=1.2, color=COLORS[m], label=MODEL_NAMES[m])
    ax.set_ylim(0, max(12, top + 2)); ax.set_ylabel('Exceptions, last 250 days')
    ax.set_title('Basel traffic light: rolling 99% VaR exceptions (balanced portfolio)', loc='left', fontsize=11)
    ax.legend(ncol=4, fontsize=8, frameon=False, loc='upper right')
    fig.tight_layout(); fig.savefig(FIG / 'traffic_light.png', dpi=150); plt.close(fig)

    fig, ax = plt.subplots(figsize=(6.5, 3.6))
    order = np.argsort(contrib)
    ax.barh(np.array(TICKERS)[order], contrib[order] / contrib.sum() * 100, color='#257de0')
    ax.set_xlabel('Share of 97.5% ES (%)')
    ax.set_title('Balanced portfolio: where tail risk comes from (FHS, latest day)', loc='left', fontsize=10)
    fig.tight_layout(); fig.savefig(FIG / 'component_es.png', dpi=150); plt.close(fig)


def fmt_p(p):
    return '<0.001' if p < 0.001 else f'{p:.3f}'


def results_markdown(rows: list[dict], summary: dict) -> str:
    """Tables for the README, regenerated on every run so text and numbers never drift apart."""
    df = pd.DataFrame(rows)
    m = summary['meta']
    out = [f"*Forecasts {m['first_forecast']} to {m['last']} ({m['forecast_days']:,} trading days). "
           f"Updated automatically by GitHub Actions.*", '']
    for p in PORTFOLIOS:
        d = df[(df.portfolio == p) & (df.period == 'Full sample')].set_index('model')
        exp = d['expected_99'].iloc[0]
        out += [f"**{PORTFOLIO_NAMES[p]}** (expected 99% exceptions: {exp:.0f})", '',
                '| Model | 99% VaR exceptions | Kupiec p | Christoffersen p | 97.5% ES Z2 | Rolling years in Basel red zone |',
                '|---|---:|---:|---:|---:|---:|']
        for k in MODELS:
            r = d.loc[k]
            out.append(f"| {MODEL_NAMES[k]} | {r.exceptions_99} | {fmt_p(r.kupiec_p_99)} | {fmt_p(r.christoffersen_ind_p_99)} | "
                       f"{r.z2_es975:.2f} ({r.z2_zone}) | {r.tl_red:.0%} |")
        out.append('')
    d = df[(df.portfolio == 'balanced') & (df.period != 'Full sample')]
    periods = [p for p in PERIODS if p != 'Full sample']
    out += ['**Balanced portfolio by period** (99% VaR exceptions, expected in brackets)', '',
            '| Model | ' + ' | '.join(periods) + ' |', '|---|' + '---:|' * len(periods)]
    for k in MODELS:
        cells = []
        for per in periods:
            r = d[(d.model == k) & (d.period == per)].iloc[0]
            cells.append(f"{r.exceptions_99} ({r.expected_99:.0f})")
        out.append(f"| {MODEL_NAMES[k]} | " + ' | '.join(cells) + ' |')
    out += ['', '**Historical stress replay on today\'s weights** (cumulative return over the window)', '',
            '| Scenario | ' + ' | '.join(PORTFOLIO_NAMES[p] for p in PORTFOLIOS) + ' |', '|---|' + '---:|' * len(PORTFOLIOS)]
    for i, row in enumerate(summary['stress']['balanced']):
        out.append(f"| {row['scenario']} | " + ' | '.join(f"{summary['stress'][p][i]['total']:.1%}" for p in PORTFOLIOS) + ' |')
    return '\n'.join(out)


def web_data(dates, realized, forecasts, rows, summary) -> dict:
    """Compact JSON for the website: portfolio P&L and model forecasts in basis points."""
    bp = lambda a: [int(round(v * 1e4)) for v in a]           # 1 bp precision keeps the file small
    series = {p: {'pnl': bp(realized[p]), **{f'{m}_var99': bp(forecasts[p][m][:, 0]) for m in MODELS},
                  **{f'{m}_var975': bp(forecasts[p][m][:, 1]) for m in MODELS},
                  **{f'{m}_es975': bp(forecasts[p][m][:, 3]) for m in MODELS}} for p in PORTFOLIOS}
    clean = [{k: (None if isinstance(v, float) and not np.isfinite(v) else v) for k, v in r.items()} for r in rows]
    return {'meta': summary['meta'], 'models': MODEL_NAMES, 'order': list(MODELS), 'periods': list(PERIODS),
            'dates': [d.strftime('%Y-%m-%d') for d in dates], 'series': series, 'backtests': clean,
            'latest': summary['latest_forecasts'], 'component_es975_balanced': summary['component_es975_balanced'],
            'garch': summary['garch_latest'], 'stress': summary['stress'], 'copula_nu': summary['copula_nu_history']}


def update_readme(text: str) -> None:
    readme = ROOT / 'README.md'
    s = readme.read_text()
    a, b = '<!-- results:start -->', '<!-- results:end -->'
    if a in s and b in s:
        readme.write_text(s[:s.index(a) + len(a)] + '\n' + text + '\n' + s[s.index(b):])


def main(cfg: Settings = Settings()) -> None:
    r = load_returns()
    ports = {p: weights(p) for p in PORTFOLIOS}
    forecasts, realized, fits, scen, state = run(r.to_numpy(), ports, cfg)
    dates = r.index[cfg.window:]
    OUT.mkdir(parents=True, exist_ok=True)

    for p in PORTFOLIOS:
        df = pd.DataFrame({'pnl': realized[p]}, index=dates)
        for m in MODELS:
            for j, col in enumerate(('var99', 'var975', 'es99', 'es975')):
                df[f'{m}_{col}'] = forecasts[p][m][:, j]
        df.to_csv(OUT / f'forecasts_{p}.csv', float_format='%.6f', index_label='date')

    rows = backtest_rows(dates, realized, forecasts)
    pd.DataFrame(rows).to_csv(OUT / 'backtests.csv', index=False)

    w = ports['balanced']
    contrib = euler_es_contributions(scen['fhs'], w, 0.975)
    latest = {p: {m: dict(zip(('var99', 'var975', 'es99', 'es975'), map(r6, forecasts[p][m][-1]))) for m in MODELS}
              for p in PORTFOLIOS}
    last_fit = fits[-1]
    garch = {t: {'mu': r6(g.mu), 'omega': r6(g.omega), 'alpha': r6(g.alpha), 'beta': r6(g.beta), 'nu': r6(g.nu),
                 'persistence': r6(g.persistence), 'long_run_vol_annual': r6(g.long_run_vol * np.sqrt(252))}
             for t, g in zip(TICKERS, last_fit[1])}
    summary = {
        'meta': {'first_return': r.index[0].strftime('%Y-%m-%d'), 'first_forecast': dates[0].strftime('%Y-%m-%d'),
                 'last': dates[-1].strftime('%Y-%m-%d'), 'forecast_days': int(len(dates)), 'tickers': UNIVERSE,
                 'portfolios': {p: {'name': PORTFOLIO_NAMES[p], 'weights': PORTFOLIOS[p]} for p in PORTFOLIOS},
                 'settings': {k: getattr(cfg, k) for k in ('window', 'garch_window', 'refit_every', 'ewma_lambda', 'mc_draws')}},
        'latest_forecasts': latest,
        'component_es975_balanced': {t: r6(c) for t, c in zip(TICKERS, contrib)},
        'garch_latest': garch,
        'copula_nu_history': [{'date': r.index[t].strftime('%Y-%m-%d'), 'nu': nu} for t, _, nu in fits],
        'stress': {p: stress_table(r, ports[p]) for p in PORTFOLIOS},
        'stress_attribution_balanced': {name: {t: r6(v) for t, v in asset_contributions(r, w, s, e).items()}
                                        for name, (s, e) in SCENARIOS.items()},
    }
    (OUT / 'summary.json').write_text(json.dumps(summary, indent=1))
    figures(dates, realized, forecasts, contrib)
    web = Path(os.environ.get('MARKETRISK_WEB', ROOT / 'web' / 'data'))
    web.mkdir(parents=True, exist_ok=True)
    (web / 'site.json').write_text(json.dumps(web_data(dates, realized, forecasts, rows, summary), separators=(',', ':')))
    md = results_markdown(rows, summary)
    (OUT / 'RESULTS.md').write_text(md + '\n')
    if OUT == ROOT / 'results':
        update_readme(md)

    full = pd.DataFrame(rows)
    full = full[full.period == 'Full sample']
    print(full[['portfolio', 'model', 'days', 'exceptions_99', 'expected_99', 'kupiec_p_99', 'christoffersen_ind_p_99',
                'exceptions_975', 'z2_es975', 'tl_red']].to_string(index=False))


if __name__ == '__main__':
    main()

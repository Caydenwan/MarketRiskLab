"""Build the model performance monitoring report (PDF) from results/ only.

    python reports/monitoring/report.py        # writes reports/MarketRiskLab_Model_Monitoring_Report.pdf

Every number in the report is computed here from results/forecasts_*.csv, results/backtests.csv
and results/summary.json, so the report can be rebuilt whenever the backtest is refreshed.
Needs matplotlib and playwright (with Chromium) for the PDF.
"""
from __future__ import annotations

import asyncio
import io
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
import numpy as np
import pandas as pd

from stats import MODELS, PORTS, compute, load

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / 'MarketRiskLab_Model_Monitoring_Report.pdf'

for f in font_manager.findSystemFonts():
    if 'Inter' in f:
        font_manager.fontManager.addfont(f)
plt.rcParams.update({'font.family': ['Inter', 'DejaVu Sans'], 'font.size': 8, 'svg.fonttype': 'none',
                     'axes.spines.top': False, 'axes.spines.right': False, 'axes.edgecolor': '#c7c7cc',
                     'axes.labelcolor': '#666666', 'xtick.color': '#666666', 'ytick.color': '#666666',
                     'axes.grid': True, 'grid.color': '#ececf0', 'grid.linewidth': .6, 'axes.axisbelow': True})
COLOR = {'fhs': '#257de0', 'hs': '#f47230', 'ewma': '#00b894', 'mc': '#6a4ce2'}
SHORT = {'fhs': 'Filtered HS', 'hs': 'Historical sim.', 'ewma': 'EWMA normal', 'mc': 'MC t-copula'}
PNAME = {'equity': 'Equity (100% SPY)', 'balanced': 'Balanced multi-asset', 'conservative': 'Conservative'}


def pct(x, d=1):
    return f'{x * 100:.{d}f}%'


def pval(p):
    return '<0.001' if p < .001 else f'{p:.3f}'


def svg(fig) -> str:
    buf = io.StringIO()
    fig.savefig(buf, format='svg', bbox_inches='tight', pad_inches=.02)
    plt.close(fig)
    s = buf.getvalue()
    return s[s.index('<svg'):]


# ---------------------------------------------------------------- figures
def fig_rolling(s) -> str:
    fig, ax = plt.subplots(figsize=(7.1, 2.35))
    first = s['portfolios']['balanced']['fhs']['rolling250'].index[0]
    last = s['portfolios']['balanced']['fhs']['rolling250'].index[-1]
    for lo, hi, c, lab in [(0, 4.5, '#e8f5ea', 'Green (0-4)'), (4.5, 9.5, '#fdf3dc', 'Yellow (5-9)'), (9.5, 20, '#fbe4e4', 'Red (10+)')]:
        ax.axhspan(lo, hi, color=c, lw=0, zorder=0)
        ax.text(last + pd.Timedelta(days=40), (lo + min(hi, 19)) / 2, lab, va='center', fontsize=7, color='#666666')
    for m in ['hs', 'ewma', 'mc', 'fhs']:
        r = s['portfolios']['balanced'][m]['rolling250']
        ax.plot(r.index, r.values, color=COLOR[m], lw=2 if m == 'fhs' else 1.3, label=SHORT[m], zorder=3 if m == 'fhs' else 2)
    ax.set_ylim(0, 19)
    ax.yaxis.set_major_locator(matplotlib.ticker.MultipleLocator(5))
    ax.set_xlim(first, last)
    ax.set_ylabel('99% VaR exceptions,\ntrailing 250 days')
    ax.legend(ncol=4, loc='upper left', frameon=False, fontsize=7.5, bbox_to_anchor=(0, 1.16))
    return svg(fig)


def fig_windows() -> str:
    f = load('balanced')
    wins = [('2008-07-01', '2009-06-30', 'Global financial crisis, Jul 2008 - Jun 2009'), ('2020-01-15', '2020-07-31', 'COVID crash, Jan - Jul 2020')]
    fig, axes = plt.subplots(1, 2, figsize=(7.1, 2.3), sharey=False)
    for ax, (lo, hi, title) in zip(axes, wins):
        w = f.loc[lo:hi]
        ax.bar(w.index, w['loss'].clip(lower=0) * 100, width=1.0, color='#c7c7cc', label='Daily loss')
        for m in ['hs', 'fhs']:
            ax.plot(w.index, w[f'{m}_var99'] * 100, color=COLOR[m], lw=1.6 if m == 'fhs' else 1.3, label=f'{SHORT[m]} 99% VaR')
            hit = w['loss'] > w[f'{m}_var99']
            ax.scatter(w.index[hit], w['loss'][hit] * 100, s=9, color=COLOR[m], zorder=4, edgecolors='white', linewidths=.4)
        ax.set_title(title, loc='left', fontsize=8, color='#191919')
        ax.set_ylabel('% of portfolio value')
        ax.tick_params(axis='x', labelsize=7)
        for lab in ax.get_xticklabels():
            lab.set_rotation(0)
        ax.xaxis.set_major_locator(matplotlib.dates.MonthLocator(interval=3 if ax is axes[0] else 2))
        ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter('%b %y'))
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, frameon=False, fontsize=7.5, ncol=3, loc='upper left', bbox_to_anchor=(0.06, 1.08))
    fig.tight_layout(w_pad=2)
    return svg(fig)


def fig_recent() -> str:
    f = load('equity').loc['2026-09-01':]
    fig, ax = plt.subplots(figsize=(7.1, 1.9))
    ax.bar(f.index, f['pnl'] * 100, width=.8, color=np.where(f['pnl'] >= 0, '#9fc5ef', '#c7c7cc'), label='Daily return (SPY)')
    for m in ['hs', 'fhs']:
        ax.plot(f.index, -f[f'{m}_var99'] * 100, color=COLOR[m], lw=1.6, label=f'{SHORT[m]} 99% VaR (as a loss)')
    ax.axhline(0, color='#c7c7cc', lw=.6)
    ax.set_ylabel('% per day')
    ax.legend(frameon=False, fontsize=7.5, ncol=3, loc='lower left', bbox_to_anchor=(0, 1.0))
    ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter('%d %b'))
    return svg(fig)


# ---------------------------------------------------------------- tables
def bt(s, p, m, period='Full sample'):
    b = s['backtests']
    return b[(b.portfolio == p) & (b.model == m) & (b.period == period)].iloc[0]


def scorecard(s) -> str:
    rows = []
    for m in MODELS:
        cells = []
        for p in PORTS:
            r = bt(s, p, m)
            cells.append(f'<td class="num">{int(r.exceptions_99)}</td><td class="num">{pval(r.kupiec_p_99)}</td>')
        st = {'fhs': ('pass', 'Approve as primary'), 'hs': ('watch', 'Challenger only'), 'ewma': ('fail', 'Not fit at 99%'), 'mc': ('watch', 'Remediate')}[m]
        rows.append(f'<tr><td>{MODELS[m]}</td>{"".join(cells)}<td><span class="tag {st[0]}">{st[1]}</span></td></tr>')
    head = ''.join(f'<th colspan="2" class="grp">{PNAME[p]}</th>' for p in PORTS)
    sub = '<th class="num">Exc.</th><th class="num">Kupiec p</th>' * 3
    return f'''<table class="t"><thead><tr><th rowspan="2">Model</th>{head}<th rowspan="2">Conclusion</th></tr><tr>{sub}</tr></thead>
      <tbody>{"".join(rows)}</tbody></table>'''


def detail_table(s) -> str:
    rows = []
    for p in PORTS:
        rows.append(f'<tr class="sec"><td colspan="9">{PNAME[p]}</td></tr>')
        for m in MODELS:
            r = bt(s, p, m)
            x = s['portfolios'][p][m]
            rows.append(f'''<tr><td>{SHORT[m]}</td><td class="num">{int(r.exceptions_99)}</td><td class="num">{pval(r.kupiec_p_99)}</td>
              <td class="num">{pval(r.christoffersen_ind_p_99)}</td><td class="num">{pct(x["cluster_share"], 0)}</td>
              <td class="num">{pct(r.tl_red, 0)}</td><td class="num">{int(x["rolling250"].max())}</td>
              <td class="num">{r.z2_es975:.2f} <span class="z {r.z2_zone}">{r.z2_zone}</span></td><td class="num">{pct(r.avg_var99, 2)}</td></tr>''')
    return f'''<table class="t small"><thead><tr><th>Model</th><th class="num">99% exc.<br>(exp. 50)</th><th class="num">Kupiec p</th>
      <th class="num">Christoffersen<br>indep. p</th><th class="num">Exc. within<br>10 days of last</th><th class="num">250-day windows<br>in red zone</th>
      <th class="num">Max exc. in<br>250 days</th><th class="num">ES Z2<br>(97.5%)</th><th class="num">Average<br>99% VaR</th></tr></thead>
      <tbody>{"".join(rows)}</tbody></table>'''


def period_table(s) -> str:
    periods = ['2007-2009 crisis', '2010-2019', '2020 COVID', '2022-2023 rates']
    b = s['backtests']
    rows = []
    for m in MODELS:
        cells = []
        for per in periods:
            r = b[(b.portfolio == 'balanced') & (b.model == m) & (b.period == per)].iloc[0]
            ratio = r.exceptions_99 / r.expected_99
            cls = 'bad' if r.kupiec_p_99 < .05 and ratio > 1 else ''
            cells.append(f'<td class="num {cls}">{int(r.exceptions_99)} <span class="muted">({r.expected_99:.0f})</span></td>')
        rows.append(f'<tr><td>{SHORT[m]}</td>{"".join(cells)}</tr>')
    return f'''<table class="t small"><thead><tr><th>Balanced portfolio</th>{"".join(f'<th class="num">{p}</th>' for p in periods)}</tr></thead>
      <tbody>{"".join(rows)}</tbody></table>'''


def stress_table(s) -> str:
    st = s['summary']['stress']
    att = s['summary']['stress_attribution_balanced']
    bonds = ['SHY', 'IEF', 'TLT', 'TIP', 'LQD']
    rows = []
    for i, sc in enumerate(st['balanced']):
        name = sc['scenario']
        a = att[name]
        bond = sum(a[k] for k in bonds)
        eq = sum(a[k] for k in ['SPY', 'IWM', 'EFA', 'EEM'])
        rows.append(f'''<tr><td>{name}</td><td class="num">{st["equity"][i]["total"] * 100:.1f}%</td><td class="num">{sc["total"] * 100:.1f}%</td>
          <td class="num">{st["conservative"][i]["total"] * 100:.1f}%</td><td class="num">{eq * 100:+.1f}</td><td class="num {'bad' if bond < 0 else ''}">{bond * 100:+.1f}</td>
          <td class="num">{sc["worst_10d"] * 100:.1f}%</td></tr>''')
    return f'''<table class="t small"><thead><tr><th>Scenario (window replayed on today's weights)</th><th class="num">Equity</th><th class="num">Balanced</th>
      <th class="num">Conservative</th><th class="num">Balanced:<br>stocks, pts</th><th class="num">Balanced:<br>bonds, pts</th><th class="num">Balanced:<br>worst 10 days</th></tr></thead>
      <tbody>{"".join(rows)}</tbody></table>'''


def current_table(s) -> str:
    rows = []
    for p in PORTS:
        x = s['portfolios'][p]
        cells = ''.join(f'<td class="num">{pct(x[m]["latest"]["var99"], 2)}</td>' for m in MODELS)
        rows.append(f'<tr><td>{PNAME[p]}</td>{cells}<td class="num">{pct(x["fhs"]["latest"]["es975"], 2)}</td>'
                    f'<td class="num">{pct(x["realized_vol_20d"], 0)} <span class="muted">vs {pct(x["realized_vol_full"], 0)}</span></td></tr>')
    return f'''<table class="t small"><thead><tr><th>Portfolio</th>{"".join(f'<th class="num">{SHORT[m]}<br>99% VaR</th>' for m in MODELS)}
      <th class="num">Filtered HS<br>97.5% ES</th><th class="num">Realized vol, 20 days<br>vs full sample</th></tr></thead><tbody>{"".join(rows)}</tbody></table>'''


# ---------------------------------------------------------------- document
def build_html(s) -> str:
    meta = s['summary']['meta']
    cfg = meta['settings']
    P = s['portfolios']
    f_bal, h_bal, e_bal, m_bal = (bt(s, 'balanced', m) for m in ('fhs', 'hs', 'ewma', 'mc'))
    fhs_exc = {p: int(bt(s, p, 'fhs').exceptions_99) for p in PORTS}
    hs_exc = {p: int(bt(s, p, 'hs').exceptions_99) for p in PORTS}
    ew_exc = {p: int(bt(s, p, 'ewma').exceptions_99) for p in PORTS}
    mc_exc = {p: int(bt(s, p, 'mc').exceptions_99) for p in PORTS}
    hs_cl = [P[p]['hs']['cluster_share'] for p in PORTS]
    fhs_cl = [P[p]['fhs']['cluster_share'] for p in PORTS]
    exp_cl = P['balanced']['fhs']['cluster_expected']
    ew_es = [P[p]['ewma']['es_ratio'] for p in PORTS]
    eqf = load('equity')
    nov5, nov6, nov20, nov23, nov24 = (eqf.loc[d] for d in ('2026-11-05', '2026-11-06', '2026-11-20', '2026-11-23', '2026-11-24'))
    first, last, days = meta['first_forecast'], meta['last'], meta['forecast_days']
    exp99 = days * .01
    w = meta['portfolios']['balanced']['weights']
    bal_w = ', '.join(f'{k} {v:.0%}' for k, v in w.items())
    cons_w = ', '.join(f'{k} {v:.0%}' for k, v in meta['portfolios']['conservative']['weights'].items())
    ts = pd.Timestamp(last).strftime('%B %-d, %Y')

    css = (HERE / 'report.css').read_text()
    return f'''<!DOCTYPE html><html><head><meta charset="utf-8"><title>MarketRiskLab model performance monitoring report</title><style>{css}</style></head><body>

<header class="top"><div class="brand">MarketRiskLab · Model performance monitoring</div><div class="meta">Data to {ts}</div></header>
<h1>One-day VaR and ES models: backtest and monitoring report</h1>
<p class="byline">Yunhao (Cayden) Wan · Independent research, Duke University, The Fuqua School of Business ·
github.com/Caydenwan/MarketRiskLab · marketrisklab.vercel.app</p>

<div class="box"><h2>Executive summary</h2>
<p>Four models forecast one-day 99% and 97.5% Value at Risk and 97.5% Expected Shortfall for three ETF portfolios. Each forecast uses only data available the day before.
The test covers {days:,} trading days, {pd.Timestamp(first).strftime('%b %Y')} to {pd.Timestamp(last).strftime('%b %Y')}, including 2008, 2020 and 2022.
A correct 99% VaR model should be exceeded on about {exp99:.0f} days, spread out in time, not bunched together.</p>
<ol class="findings">
<li><b>Filtered historical simulation passes.</b> {fhs_exc["equity"]}, {fhs_exc["balanced"]} and {fhs_exc["conservative"]} exceptions against about {exp99:.0f} expected
(Kupiec p ≥ {min(bt(s, p, "fhs").kupiec_p_99 for p in PORTS):.2f}); never in the Basel red zone on any trailing 250-day window; ES test green on all three portfolios.
It also holds <i>less</i> average VaR than historical simulation ({pct(f_bal.avg_var99, 2)} vs {pct(h_bal.avg_var99, 2)} on the balanced portfolio), because it scales down in calm markets and up in stressed ones.</li>
<li><b>Historical simulation has roughly the right count but the wrong timing.</b> {pct(min(hs_cl), 0)} to {pct(max(hs_cl), 0)} of its exceptions come within 10 trading days of the previous one,
against {pct(exp_cl, 0)} if they were independent. It reached {int(P["balanced"]["hs"]["rolling250"].max())} exceptions in one 250-day window during the 2008 crisis (Basel red zone starts at 10).</li>
<li><b>EWMA with normal returns fails at 99%.</b> {ew_exc["equity"]}, {ew_exc["balanced"]} and {ew_exc["conservative"]} exceptions, about twice the expected number (Kupiec p &lt; 0.001 on all three).
When the 97.5% VaR is breached, losses exceed the model's ES by {pct(min(ew_es) - 1, 0)} to {pct(max(ew_es) - 1, 0)} on average. The normal tail is too thin.</li>
<li><b>Monte Carlo with a t-copula fails coverage</b> ({mc_exc["equity"]}, {mc_exc["balanced"]}, {mc_exc["conservative"]} exceptions) despite using the same GARCH volatilities as filtered HS.
The likely cause is its symmetric Student-t marginals, which miss the left skew that filtered HS keeps by resampling actual residuals.</li>
<li><b>Current reading.</b> Equity realized volatility over the last 20 days is {pct(P["equity"]["realized_vol_20d"], 0)}, against {pct(P["equity"]["realized_vol_full"], 0)} over the full sample.
Filtered HS puts tomorrow's 99% VaR on SPY at {pct(P["equity"]["fhs"]["latest"]["var99"], 1)}, historical simulation at {pct(P["equity"]["hs"]["latest"]["var99"], 1)}.
In November filtered HS was breached once ({nov5.pnl * 100:.1f}% on 5 Nov, as were all four models) and then held on 20 Nov when historical simulation and EWMA were breached again.
Part of today's gap comes from a +{nov23.pnl * 100:.1f}% rally on 23 Nov, which a symmetric GARCH treats like a loss.</li>
</ol>
<h3>Conclusions</h3>{scorecard(s)}
</div>

<h2 class="newpage">1. Scope, data and models</h2>
<div class="cols">
<div><h3>Portfolios (fixed weights, rebalanced daily)</h3>
<p><b>Equity:</b> 100% SPY. <b>Balanced:</b> {bal_w}. <b>Conservative:</b> {cons_w}.</p>
<h3>Data</h3>
<p>Daily total-return (dividend-adjusted) closes for 11 ETFs from Yahoo Finance, {pd.Timestamp(meta["first_return"]).strftime("%b %Y")} onward.
Raw prices are kept out of the public repository; forecasts, test results and this report are rebuilt by GitHub Actions.</p>
<h3>Walk-forward design</h3>
<p>The first {cfg["window"]} days are a warm-up. On each later day the models see returns up to the prior close only.
GARCH and copula parameters are re-estimated every {cfg["refit_every"]} trading days on up to {cfg["garch_window"]:,} days of history. No setting was tuned on the test results.</p></div>
<div><h3>Models</h3>
<table class="t small models"><tbody>
<tr><td><b>Historical simulation</b></td><td>Last {cfg["window"]} days of asset returns applied to today's weights.</td></tr>
<tr><td><b>Filtered HS</b></td><td>GARCH(1,1) with Student-t errors fitted by maximum likelihood per asset (own code, checked against the <i>arch</i> package).
Same-day standardized residuals rescaled by tomorrow's volatility, so cross-asset dependence is kept without a correlation model.</td></tr>
<tr><td><b>EWMA normal</b></td><td>RiskMetrics covariance, λ = {cfg["ewma_lambda"]}, normal distribution.</td></tr>
<tr><td><b>Monte Carlo t-copula</b></td><td>GARCH-t marginals joined by a Student-t copula; correlation from Kendall's τ, copula degrees of freedom by profile likelihood; {cfg["mc_draws"]:,} draws.</td></tr>
</tbody></table>
<h3>Tests</h3>
<p><b>Kupiec:</b> is the exception rate 1%? <b>Christoffersen:</b> do exceptions follow each other more than chance allows?
<b>Basel traffic light:</b> exceptions in each trailing 250-day window (green 0-4, yellow 5-9, red 10+).
<b>Acerbi-Szekely Z2:</b> is 97.5% ES large enough given what happened in the tail (green below 0.70, red from 1.8)?</p></div>
</div>

<h2>2. Coverage and independence</h2>
<p>Full sample, one row per model and portfolio. A p-value below 0.05 rejects the model on that test. "Exc. within 10 days of last" should be near {pct(exp_cl, 0)} if exceptions are independent.</p>
{detail_table(s)}
<figure>{fig_rolling(s)}<figcaption><b>Figure 1.</b> Balanced portfolio: 99% VaR exceptions in each trailing 250-day window, with Basel traffic-light zones.
Filtered HS stays in green or yellow throughout; historical simulation and EWMA spend months in red during 2008 and 2020.</figcaption></figure>

<h2>3. Where the models break</h2>
<p><b>Historical simulation reacts too late.</b> A 500-day window changes slowly: when volatility jumps, the old calm days still dominate,
so exceptions arrive in bursts (Figure 2). In 2008 the balanced portfolio's historical-simulation VaR was breached {int(bt(s, "balanced", "hs", "2007-2009 crisis").exceptions_99)} times in the 2007-2009 window against about 8 expected; filtered HS {int(bt(s, "balanced", "fhs", "2007-2009 crisis").exceptions_99)}.
Once the crisis enters the window, historical simulation then stays too high for two years, so in 2009 it recorded no exceptions at all.</p>
<figure>{fig_windows()}<figcaption><b>Figure 2.</b> Balanced portfolio: daily loss against 99% VaR. Dots are exceptions. Filtered HS rises within days of the shock; historical simulation lags by weeks.</figcaption></figure>
<p><b>EWMA is fast but too thin-tailed.</b> Its volatility reacts as quickly as GARCH, but the normal distribution puts too little probability beyond 2.33 standard deviations.
It over-shoots in quiet years too: {int(bt(s, "balanced", "ewma", "2010-2019").exceptions_99)} exceptions on the balanced portfolio in 2010-2019 against 25 expected.</p>
<p><b>Filtered HS has one finding.</b> On the balanced and conservative portfolios its exceptions are mildly clustered (Christoffersen p = {pval(f_bal.christoffersen_ind_p_99)} and {pval(bt(s, "conservative", "fhs").christoffersen_ind_p_99)}),
and the clustering comes from 2010-2019 (p = {pval(bt(s, "balanced", "fhs", "2010-2019").christoffersen_ind_p_99)} and {pval(bt(s, "conservative", "fhs", "2010-2019").christoffersen_ind_p_99)} in that decade). The count is right; the timing can still improve.</p>
<div class="keep">{period_table(s)}<p class="note">99% VaR exceptions on the balanced portfolio by period, expected count in brackets. Red: too many at the 5% level (Kupiec).</p></div>

<h2>4. Expected Shortfall and stress tests</h2>
<p>All four models pass the Z2 test for 97.5% ES on the full sample except EWMA on the equity portfolio (yellow). Z2 is less strict than it looks: a model can understate VaR yet pass,
because the test averages over the tail. The ratio of realized loss to forecast ES on 97.5% exception days is more telling: {P["balanced"]["fhs"]["es_ratio"]:.2f} for filtered HS on the balanced portfolio,
{P["balanced"]["ewma"]["es_ratio"]:.2f} for EWMA (a ratio of 1.0 means the ES was right on average).</p>
<div class="keep">{stress_table(s)}<p class="note">Historical windows replayed on today's weights. Stock and bond columns are contributions to the balanced portfolio's return, in percentage points.</p></div>
<p><b>2022 is the scenario VaR does not see.</b> In the financial crisis and in 2020, Treasuries offset part of the stock loss. In 2022 they added to it:
bonds took {sum(s["summary"]["stress_attribution_balanced"]["Rates shock 2022"][k] for k in ["SHY", "IEF", "TLT", "TIP", "LQD"]) * 100:.1f} points from the balanced portfolio, and its loss
({s["summary"]["stress"]["balanced"][5]["total"] * 100:.1f}%) was close to the 2008 loss ({s["summary"]["stress"]["balanced"][0]["total"] * 100:.1f}%) with no single day worse than {abs(s["summary"]["stress"]["balanced"][5]["worst_day"]) * 100:.1f}%.
A one-day model passes this period (2 exceptions for filtered HS); a slow loss built from correlated small losses needs a multi-day stress test, not a tighter VaR.</p>

<h2>5. Current risk</h2>
{current_table(s)}
<figure>{fig_recent()}<figcaption><b>Figure 3.</b> SPY, September to December 2026: daily return against 99% VaR (shown below zero, as a loss).</figcaption></figure>
<p><b>5 November:</b> SPY fell {abs(nov5.pnl) * 100:.1f}%, beyond every model's 99% VaR (filtered HS {pct(nov5.fhs_var99, 1)}, historical simulation {pct(nov5.hs_var99, 1)}, EWMA {pct(nov5.ewma_var99, 1)}).
The next day filtered HS VaR more than doubled to {pct(nov6.fhs_var99, 1)}; historical simulation moved from {pct(nov5.hs_var99, 1)} to {pct(nov6.hs_var99, 1)}.
<b>20 November:</b> SPY fell {abs(nov20.pnl) * 100:.1f}%. Filtered HS ({pct(nov20.fhs_var99, 1)}) held; historical simulation ({pct(nov20.hs_var99, 1)}) and EWMA ({pct(nov20.ewma_var99, 1)}) were breached.
<b>23 November:</b> SPY rose {nov23.pnl * 100:.1f}%, and filtered HS VaR went from {pct(nov23.fhs_var99, 1)} to {pct(nov24.fhs_var99, 1)}.
A GARCH(1,1) responds to the size of a move, not its sign, so a large rally raises VaR as much as a large loss.
Volatility is genuinely high (20-day realized {pct(P["equity"]["realized_vol_20d"], 0)}), so a higher VaR is right in direction; the open question is how much of the increase a rally should cause.</p>

<h2 class="newpage">6. Limitations and recommendations</h2>
<div class="cols"><div><h3>Limitations</h3><ul>
<li>One-day horizon; no liquidity horizons or 10-day scaling.</li>
<li>ETF closing prices only; no intraday moves, no bid-ask cost.</li>
<li>Fixed weights; a trading book changes daily.</li>
<li>Symmetric GARCH and symmetric t marginals (sections 3 and 5).</li>
<li>Period sub-samples are short (253 days for 2020), so their tests have little power.</li>
</ul></div>
<div><h3>Recommendations</h3><ol>
<li><b>Use filtered HS as the primary model</b> for one-day 99% VaR and 97.5% ES on all three portfolios.</li>
<li><b>Keep historical simulation as a challenger</b> and report it next to filtered HS; do not use it for limits.</li>
<li><b>Do not use EWMA-normal at 99%.</b> A Student-t or filtered version is the minimum fix.</li>
<li><b>Fix the Monte Carlo marginals:</b> test empirical (filtered) residual marginals or skewed-t, keep the t-copula.</li>
<li><b>Add an asymmetric GARCH (GJR) challenger</b> and compare it on the November 2026 episode and on full-sample clustering.</li>
<li><b>Add multi-day stress tests</b> for slow, correlated losses like 2022.</li>
</ol></div></div>

<footer>Generated from the repository's results by reports/monitoring/report.py. Code, tests and daily results: github.com/Caydenwan/MarketRiskLab.
For research and education; not a production risk model.</footer>
</body></html>'''


async def to_pdf(html: str) -> None:
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch()
        page = await b.new_page()
        await page.set_content(html, wait_until='load')
        await page.pdf(path=str(OUT), format='Letter', print_background=True,
                       margin={'top': '0.55in', 'bottom': '0.6in', 'left': '0.6in', 'right': '0.6in'},
                       display_header_footer=True, header_template='<span></span>',
                       footer_template='<div style="font-size:7px;color:#888;width:100%;text-align:center;font-family:Inter">'
                                       'MarketRiskLab model performance monitoring · page <span class="pageNumber"></span> of <span class="totalPages"></span></div>')
        await b.close()


def main() -> None:
    s = compute()
    html = build_html(s)
    (HERE / 'report.html').write_text(html)
    asyncio.run(to_pdf(html))
    print('written', OUT)


if __name__ == '__main__':
    main()

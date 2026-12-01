"""Historical stress tests: replay real crisis windows on today's portfolio weights."""
from __future__ import annotations

import numpy as np
import pandas as pd

SCENARIOS = {
    'GFC (Lehman to market low)': ('2008-09-12', '2009-03-09'),
    'US downgrade 2011': ('2011-07-22', '2011-08-08'),
    'Taper tantrum 2013': ('2013-05-22', '2013-06-24'),
    'Volatility spike Feb 2018': ('2018-01-26', '2018-02-08'),
    'COVID crash 2020': ('2020-02-19', '2020-03-23'),
    'Rates shock 2022': ('2022-01-03', '2022-10-14'),
}


def replay(returns: pd.DataFrame, w: np.ndarray, start: str, end: str) -> dict:
    """Cumulative return, worst day and worst 10-day loss of a constant-weight portfolio."""
    r = returns.loc[start:end] @ w
    nav = (1 + r).cumprod()
    ten = (1 + r).rolling(10).apply(np.prod, raw=True) - 1
    return {'start': start, 'end': end, 'days': int(len(r)), 'total': float(nav.iloc[-1] - 1),
            'max_drawdown': float((nav / np.maximum.accumulate(np.r_[1.0, nav.to_numpy()])[1:] - 1).min()),
            'worst_day': float(r.min()), 'worst_day_date': r.idxmin().strftime('%Y-%m-%d'),
            'worst_10d': float(ten.min()) if len(r) >= 10 else None}


def asset_contributions(returns: pd.DataFrame, w: np.ndarray, start: str, end: str) -> pd.Series:
    """Each asset's weight times its cumulative return over the window (simple attribution)."""
    cum = (1 + returns.loc[start:end]).prod() - 1
    return cum * w


def stress_table(returns: pd.DataFrame, w: np.ndarray) -> list[dict]:
    rows = []
    for name, (s, e) in SCENARIOS.items():
        if returns.index[0] <= pd.Timestamp(s) and returns.index[-1] >= pd.Timestamp(e):
            rows.append({'scenario': name, **replay(returns, w, s, e)})
    return rows

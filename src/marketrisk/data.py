"""Universe, portfolios and the daily data download.

Daily adjusted prices come from Yahoo Finance through yfinance and are saved only to
private_data/ (git-ignored). Published outputs contain portfolio-level P&L, forecasts and
test statistics, never the raw price series.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / 'private_data'
RETURNS_FILE = PRIVATE / 'daily_returns.csv'

# Eleven ETFs with daily history back to 2004 (GLD launched 2004-11-18), so the backtest
# starts before the 2008 crisis after a 500-day warm-up.
UNIVERSE = {
    'SPY': ('US large-cap stocks', 'equity'),
    'IWM': ('US small-cap stocks', 'equity'),
    'EFA': ('Developed ex-US stocks', 'equity'),
    'EEM': ('Emerging-market stocks', 'equity'),
    'SHY': ('1-3 year Treasuries', 'rates'),
    'IEF': ('7-10 year Treasuries', 'rates'),
    'TLT': ('20+ year Treasuries', 'rates'),
    'TIP': ('Inflation-protected Treasuries', 'rates'),
    'LQD': ('Investment-grade corporate bonds', 'credit'),
    'GLD': ('Gold', 'real'),
    'VNQ': ('US REITs', 'real'),
}
TICKERS = list(UNIVERSE)

PORTFOLIOS = {
    'equity': {'SPY': 1.0},
    'balanced': {'SPY': .30, 'IWM': .05, 'EFA': .12, 'EEM': .05, 'SHY': .03, 'IEF': .15, 'TLT': .05,
                 'TIP': .05, 'LQD': .10, 'GLD': .05, 'VNQ': .05},
    'conservative': {'SPY': .15, 'EFA': .05, 'SHY': .20, 'IEF': .25, 'TIP': .10, 'LQD': .15, 'GLD': .05, 'VNQ': .05},
}
PORTFOLIO_NAMES = {'equity': 'Equity (100% SPY)', 'balanced': 'Balanced multi-asset', 'conservative': 'Conservative'}


def weights(name: str) -> np.ndarray:
    w = np.array([PORTFOLIOS[name].get(t, 0.0) for t in TICKERS])
    if abs(w.sum() - 1) > 1e-9:
        raise ValueError(f'{name} weights sum to {w.sum()}')
    return w


def download(start: str = '2004-11-18') -> pd.DataFrame:
    import time
    import yfinance as yf
    cols = {}
    for t in TICKERS:                      # one at a time: yfinance's threaded cache can lock
        for attempt in range(4):
            s = yf.download(t, start=start, auto_adjust=True, progress=False, threads=False)['Close']
            s = s.squeeze('columns') if isinstance(s, pd.DataFrame) else s
            if s is not None and s.notna().sum() > 1000:
                cols[t] = s
                break
            time.sleep(5 * (attempt + 1))
        else:
            raise RuntimeError(f'Download failed for {t}')
    px = pd.DataFrame(cols)[TICKERS]
    px = px.dropna(how='any')
    px = drop_unfinished_session(px)
    r = px.pct_change().dropna(how='any')
    if r.abs().max().max() > 0.5:
        raise ValueError('Daily return above 50%: check the data')
    return r


def drop_unfinished_session(px: pd.DataFrame, now: pd.Timestamp | None = None) -> pd.DataFrame:
    """Drop today's bar if the US session has not closed yet (it would be an intraday price)."""
    now = now or pd.Timestamp.now(tz='America/New_York')
    if len(px) and px.index[-1].date() == now.date() and (now.hour, now.minute) < (16, 30):
        return px.iloc[:-1]
    return px


def load_returns() -> pd.DataFrame:
    return pd.read_csv(RETURNS_FILE, index_col=0, parse_dates=True)[TICKERS]


def main() -> None:
    PRIVATE.mkdir(exist_ok=True)
    r = download()
    r.to_csv(RETURNS_FILE, float_format='%.8f')
    print(f'{len(r)} days {r.index[0]:%Y-%m-%d} to {r.index[-1]:%Y-%m-%d}, {r.shape[1]} ETFs')


if __name__ == '__main__':
    main()

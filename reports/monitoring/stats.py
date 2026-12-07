"""Statistics for the model performance monitoring report, from results/ only."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / 'results'
MODELS = {'fhs': 'Filtered HS (GARCH-t)', 'hs': 'Historical simulation', 'ewma': 'EWMA normal', 'mc': 'Monte Carlo t-copula'}
PORTS = ['equity', 'balanced', 'conservative']


def load(p: str) -> pd.DataFrame:
    f = pd.read_csv(RES / f'forecasts_{p}.csv', parse_dates=['date'], index_col='date')
    f['loss'] = -f['pnl']
    return f


def clustering(hit: pd.Series, window: int = 10) -> tuple[float, float]:
    """Share of exceptions that come within `window` days of the previous one, and the share expected if independent."""
    idx = np.flatnonzero(hit.to_numpy())
    gaps = np.diff(idx)
    share = float((gaps <= window).mean()) if len(gaps) else 0.
    return share, 1 - .99 ** window


def compute() -> dict:
    out = {'portfolios': {}}
    for p in PORTS:
        f = load(p)
        d = {}
        for m in MODELS:
            hit99 = f['loss'] > f[f'{m}_var99']
            hit975 = f['loss'] > f[f'{m}_var975']
            share, exp = clustering(hit99)
            tail = f.loc[hit975]
            d[m] = {
                'exceptions_by_year': hit99.groupby(f.index.year).sum().astype(int).to_dict(),
                'rolling250': hit99.rolling(250).sum().dropna(),
                'cluster_share': share, 'cluster_expected': exp,
                'es_ratio': float((tail['loss'] / tail[f'{m}_es975']).mean()),
                'worst_excess': float((f['loss'] / f[f'{m}_var99']).max()),
                'worst_excess_date': (f['loss'] / f[f'{m}_var99']).idxmax().date().isoformat(),
                'latest': {k: float(f[f'{m}_{k}'].iloc[-1]) for k in ('var99', 'var975', 'es99', 'es975')},
            }
        d['realized_vol_20d'] = float(f['pnl'].iloc[-20:].std() * 252 ** .5)
        d['realized_vol_full'] = float(f['pnl'].std() * 252 ** .5)
        out['portfolios'][p] = d
    out['backtests'] = pd.read_csv(RES / 'backtests.csv')
    out['summary'] = json.loads((RES / 'summary.json').read_text())
    return out


if __name__ == '__main__':
    s = compute()
    for p in PORTS:
        for m in MODELS:
            x = s['portfolios'][p][m]
            print(p, m, 'cluster', round(x['cluster_share'], 3), 'vs', round(x['cluster_expected'], 3),
                  'es_ratio', round(x['es_ratio'], 3), 'worst', round(x['worst_excess'], 2), x['worst_excess_date'],
                  'maxroll', int(x['rolling250'].max()), 'latest var99', round(x['latest']['var99'], 4))
        print(p, 'rv20', round(s['portfolios'][p]['realized_vol_20d'], 3), 'rv full', round(s['portfolios'][p]['realized_vol_full'], 3))
    print({m: s['portfolios']['balanced'][m]['exceptions_by_year'] for m in MODELS})

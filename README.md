# MarketRiskLab

**Multi-asset market risk engine: one-day 99% VaR and 97.5% ES from four models, backtested walk-forward on daily ETF data from 2006 to today with the tests regulators and model validators use.**

Independent research project, Duke University, Fuqua School of Business. Author: Yunhao (Cayden) Wan.

> Results tables are filled in automatically by GitHub Actions from real data (see [results/](results/)).

## Question

Which VaR / ES model would have kept a bank-style risk limit honest through 2008, 2020 and 2022, and which ones fail, how, and when?

## Data

| | |
|---|---|
| Assets | 11 ETFs with daily history from Nov 2004: SPY, IWM, EFA, EEM (stocks); SHY, IEF, TLT, TIP (Treasuries); LQD (credit); GLD, VNQ (real assets) |
| Portfolios | Equity (100% SPY), Balanced multi-asset, Conservative ([data.py](src/marketrisk/data.py)) |
| Sample | Daily total returns; 500-day warm-up, so forecasts start in late 2006 and cover the 2008 crisis |
| Licensing | Prices are downloaded in GitHub Actions and never committed. Only portfolio-level P&L, forecasts and test statistics are published. |

## Models ([models.py](src/marketrisk/models.py))

| Model | How tomorrow's distribution is built |
|---|---|
| Historical simulation (HS) | Last 500 days of asset returns, re-weighted with today's portfolio |
| Filtered HS (FHS) | GARCH(1,1)-t per asset ([garch.py](src/marketrisk/garch.py), own MLE, checked against the `arch` package); last 500 days of standardized residuals rescaled by tomorrow's volatility, drawn by day so cross-asset dependence is kept |
| EWMA normal | RiskMetrics covariance, lambda = 0.94, normal distribution |
| Monte Carlo t-copula | GARCH-t marginals joined by a Student-t copula; correlation from Kendall's tau, copula degrees of freedom by maximum likelihood; 10,000 draws a day |

GARCH and copula parameters are re-estimated every 20 trading days on data available at the time; volatility is updated daily.

## Backtests ([backtest.py](src/marketrisk/backtest.py))

- Kupiec proportion-of-failures test (are there too many or too few exceptions?)
- Christoffersen independence and conditional coverage (do exceptions cluster?)
- Basel traffic light on every rolling 250-day window (green 0 to 4, yellow 5 to 9, red 10+)
- Acerbi-Szekely Z2 test for 97.5% ES (are losses beyond VaR bigger than forecast?)
- Component ES (Euler allocation) and historical stress replays: GFC, 2011 downgrade, 2013 taper tantrum, Feb 2018, COVID 2020, 2022 rates shock

## Run

```bash
pip install -e '.[data,test]'
pytest -q
python -m marketrisk.data     # private download
python -m marketrisk.report   # results/ and figures
```

## Limitations

One-day horizon only; 10-day figures would need overlapping-window tests. Constant-weight portfolios rebalanced daily. ETF returns include fund fees and tracking error. Z2 uses the published approximate critical values (0.70 and 1.8) rather than model-specific simulated ones.

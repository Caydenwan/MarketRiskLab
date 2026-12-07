# MarketRiskLab

**Multi-asset market risk engine: one-day 99% VaR and 97.5% ES from four models, backtested walk-forward on daily ETF data from 2006 to today with the tests regulators and model validators use.**

**[Live results site](https://marketrisklab.vercel.app/)** · **[Model monitoring report (PDF, 5 pages)](reports/MarketRiskLab_Model_Monitoring_Report.pdf)** · Independent research project, Duke University, Fuqua School of Business. Author: Yunhao (Cayden) Wan.

## Model monitoring report

[MarketRiskLab_Model_Monitoring_Report.pdf](reports/MarketRiskLab_Model_Monitoring_Report.pdf) is written the way a bank's ongoing-monitoring report is: an executive summary with a conclusion per model, coverage and independence tests, where each model breaks (2008, 2020), Expected Shortfall and stress tests, current risk, limitations and recommendations. Every number is computed from `results/` by [reports/monitoring/report.py](reports/monitoring/report.py), so it can be rebuilt after each refresh (`pip install matplotlib playwright && playwright install chromium`, then `python reports/monitoring/report.py`).

## Question

Which VaR / ES model would have kept a bank-style risk limit honest through 2008, 2020 and 2022, and which ones fail, how, and when?

## Data

| | |
|---|---|
| Assets | 11 ETFs with daily history from Nov 2004: SPY, IWM, EFA, EEM (stocks); SHY, IEF, TLT, TIP (Treasuries); LQD (credit); GLD, VNQ (real assets) |
| Portfolios | Equity (100% SPY), Balanced multi-asset, Conservative ([data.py](src/marketrisk/data.py)) |
| Sample | Daily total returns; 500-day warm-up, so forecasts start in late 2006 and cover the 2008 crisis |
| Licensing | Prices are downloaded in GitHub Actions and never committed. Only portfolio-level P&L, forecasts and test statistics are published. |

## Findings

1. **Filtered historical simulation is the most reliable model.** About 50 exceptions were expected over 5,041 days; FHS had 48 to 53 on all three portfolios, passed the Kupiec test every time, never had a rolling year in the Basel red zone, and its ES test statistic stays near zero. It is not perfect: on the balanced and conservative portfolios its exceptions still cluster slightly (Christoffersen p of about 0.01 to 0.02), so a single GARCH(1,1) per asset does not capture every volatility regime. Testing asymmetric GARCH (GJR) and more frequent refits is the next step.
2. **Plain historical simulation fails by clustering, not by count.** On the balanced portfolio its exception rate is close to 1%, but the exceptions bunch together (Christoffersen p < 0.001): 22 exceptions in 2007-2009 against about 8 expected, and 8 in 2020 against about 2. A 500-day window reacts to a crisis only after it has happened.
3. **The normal distribution is the main error, not the covariance.** EWMA reacts as quickly as GARCH but has twice the expected exceptions, most of them in calm years (55 against 25 in 2010-2019), and its ES is too small: Z2 reaches the yellow zone for the equity portfolio.
4. **A symmetric Student-t copula still misses the left tail.** The Monte Carlo model has fat tails but they are symmetric; equity losses are larger than equity gains of the same probability (negative skew). FHS keeps the empirical skew and wins. A skewed-t marginal is the natural next test.
5. **Live example, November 2026.** SPY moved -4.4%, -3.6% and +4.7% in single days. FHS 99% VaR for the balanced portfolio rose from 1.5% to 4.5% within three weeks; historical simulation stayed at 2.1%.

## Results

<!-- results:start -->
*Forecasts 2006-11-14 to 2026-12-02 (5,043 trading days). Updated automatically by GitHub Actions.*

**Equity (100% SPY)** (expected 99% exceptions: 50)

| Model | 99% VaR exceptions | Kupiec p | Christoffersen p | 97.5% ES Z2 | Rolling years in Basel red zone |
|---|---:|---:|---:|---:|---:|
| Historical simulation | 74 | 0.002 | <0.001 | 0.46 (green) | 12% |
| Filtered HS (GARCH-t) | 51 | 0.936 | 0.111 | 0.11 (green) | 0% |
| EWMA normal (RiskMetrics) | 122 | <0.001 | 0.039 | 0.90 (yellow) | 9% |
| Monte Carlo t-copula | 90 | <0.001 | 0.104 | 0.60 (green) | 1% |

**Balanced multi-asset** (expected 99% exceptions: 50)

| Model | 99% VaR exceptions | Kupiec p | Christoffersen p | 97.5% ES Z2 | Rolling years in Basel red zone |
|---|---:|---:|---:|---:|---:|
| Historical simulation | 64 | 0.065 | <0.001 | 0.38 (green) | 5% |
| Filtered HS (GARCH-t) | 48 | 0.729 | 0.011 | 0.09 (green) | 0% |
| EWMA normal (RiskMetrics) | 108 | <0.001 | 0.010 | 0.69 (green) | 5% |
| Monte Carlo t-copula | 79 | <0.001 | 0.044 | 0.53 (green) | 0% |

**Conservative** (expected 99% exceptions: 50)

| Model | 99% VaR exceptions | Kupiec p | Christoffersen p | 97.5% ES Z2 | Rolling years in Basel red zone |
|---|---:|---:|---:|---:|---:|
| Historical simulation | 57 | 0.362 | <0.001 | 0.29 (green) | 5% |
| Filtered HS (GARCH-t) | 53 | 0.718 | 0.020 | 0.11 (green) | 0% |
| EWMA normal (RiskMetrics) | 97 | <0.001 | <0.001 | 0.49 (green) | 4% |
| Monte Carlo t-copula | 84 | <0.001 | 0.016 | 0.42 (green) | 4% |

**Balanced portfolio by period** (99% VaR exceptions, expected in brackets)

| Model | 2007-2009 crisis | 2010-2019 | 2020 COVID | 2022-2023 rates |
|---|---:|---:|---:|---:|
| Historical simulation | 22 (8) | 22 (25) | 8 (2) | 4 (5) |
| Filtered HS (GARCH-t) | 9 (8) | 22 (25) | 5 (2) | 2 (5) |
| EWMA normal (RiskMetrics) | 12 (8) | 55 (25) | 12 (2) | 7 (5) |
| Monte Carlo t-copula | 12 (8) | 37 (25) | 7 (2) | 8 (5) |

**Historical stress replay on today's weights** (cumulative return over the window)

| Scenario | Equity (100% SPY) | Balanced multi-asset | Conservative |
|---|---:|---:|---:|
| GFC (Lehman to market low) | -45.0% | -26.7% | -11.9% |
| US downgrade 2011 | -16.5% | -8.7% | -2.6% |
| Taper tantrum 2013 | -5.6% | -7.2% | -5.5% |
| Volatility spike Feb 2018 | -9.1% | -6.0% | -3.3% |
| COVID crash 2020 | -33.4% | -20.4% | -9.8% |
| Rates shock 2022 | -23.8% | -22.2% | -17.0% |
<!-- results:end -->

![Daily loss vs 99% VaR](results/figures/var_vs_loss.png)
![Rolling Basel exceptions](results/figures/traffic_light.png)
![Component ES](results/figures/component_es.png)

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

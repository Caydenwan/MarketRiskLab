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

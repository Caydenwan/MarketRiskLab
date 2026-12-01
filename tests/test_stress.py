import numpy as np
import pandas as pd
import pytest

from marketrisk.data import PORTFOLIOS, TICKERS, weights
from marketrisk.stress import replay


def test_portfolio_weights_sum_to_one():
    for p in PORTFOLIOS:
        assert weights(p).sum() == pytest.approx(1)
        assert set(PORTFOLIOS[p]) <= set(TICKERS)


def test_replay_compounds_and_finds_worst_day():
    idx = pd.bdate_range('2020-02-19', periods=12)
    r = pd.DataFrame({'A': [-.10] + [.01] * 11, 'B': [0.0] * 12}, index=idx)
    out = replay(r, np.array([.5, .5]), str(idx[0].date()), str(idx[-1].date()))
    assert out['worst_day'] == pytest.approx(-.05)
    assert out['total'] == pytest.approx(.95 * 1.005 ** 11 - 1)
    assert out['max_drawdown'] == pytest.approx(-.05)

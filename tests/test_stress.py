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


def test_unfinished_session_is_dropped_only_before_close():
    from marketrisk.data import drop_unfinished_session
    px = pd.DataFrame({'A': [1.0, 1.1]}, index=pd.to_datetime(['2026-11-30', '2026-12-01']))
    open_ = pd.Timestamp('2026-12-01 15:00', tz='America/New_York')
    closed = pd.Timestamp('2026-12-01 17:00', tz='America/New_York')
    assert len(drop_unfinished_session(px, open_)) == 1
    assert len(drop_unfinished_session(px, closed)) == 2

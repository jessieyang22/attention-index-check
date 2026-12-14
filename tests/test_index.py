import pandas as pd
import pytest
from attn.index import (index_series, daily_returns, wipeout_rate,
                        fake_views_to_move, spike_half_lives)


def test_trailing_mean_damps_one_day_spike():
    v = pd.Series([100.0] * 10 + [300.0] + [100.0] * 10)
    r1 = daily_returns(index_series(v, 1))
    r7 = daily_returns(index_series(v, 7))
    assert r1.max() == pytest.approx(2.0)          # 100 -> 300
    assert r7.max() == pytest.approx(200 / 7 / 100)  # mean rises by 200/7


def test_wipeout_rate_two_sided():
    r = pd.Series([0.05, -0.12, 0.11, 0.0])
    assert wipeout_rate(r, 10) == 0.5
    assert wipeout_rate(r, 2) == 0.0


def test_fake_views_formula_matches_simulation():
    lvl = 1000.0
    x = fake_views_to_move(lvl, 0.10, 7)
    v = pd.Series([lvl] * 7 + [lvl + x])
    idx = index_series(v, 7)
    assert idx.iloc[-1] / idx.iloc[-2] - 1 == pytest.approx(0.10)


def test_spike_half_life():
    v = pd.Series([100.0] * 30 + [1000.0, 600.0, 400.0, 200.0] + [100.0] * 5)
    # peak 1000, baseline 100, half = 550 -> first day at or below is day +2 (400)
    assert spike_half_lives(v) == [2]


def test_returns_skip_zero_levels():
    v = pd.Series([0.0, 0.0, 10.0, 20.0])
    assert list(daily_returns(v)) == [1.0]


def test_capped_index_limits_one_day_burst():
    from attn.index import capped_mean_index
    v = pd.Series([100.0] * 40 + [100000.0] + [100.0] * 5)
    r = daily_returns(capped_mean_index(v, 7, cap=5.0))
    assert r.max() == pytest.approx(400 / 7 / 100)  # capped at 500, +400 over 7 days


def test_coincident_bursts():
    from attn.index import coincident_bursts
    u = pd.Series([100.0] * 30 + [5000.0, 100.0])
    a = pd.Series([10.0] * 30 + [9000.0, 10.0])
    a2 = pd.Series([10.0] * 32)
    assert list(coincident_bursts(u, a)) == [30]
    assert list(coincident_bursts(u, a2)) == []

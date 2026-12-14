"""Reference attention index and the settlement-risk checks run on it.

The index here is an open stand-in built from one public source (English
Wikipedia pageviews). It is not Forum's index. The point is to measure how a
daily-settled attention contract behaves under a few simple design choices:
raw daily value vs a trailing average, human-only vs all traffic, and how
much fake traffic it takes to move the print.
"""
from pathlib import Path

import numpy as np
import pandas as pd


def load(path="data/pageviews.csv"):
    df = pd.read_csv(path, dtype={"date": str})
    df["date"] = pd.to_datetime(df["date"], format="%Y%m%d")
    wide = df.pivot_table(index=["article", "date"], columns="agent", values="views",
                          aggfunc="sum").reset_index()
    for c in ("user", "automated"):
        if c not in wide:
            wide[c] = 0
    wide[["user", "automated"]] = wide[["user", "automated"]].fillna(0)
    return wide.sort_values(["article", "date"])


def load_resolved(path="data/pageviews.csv", canon="data/canonical_pageviews.csv"):
    """Same as load(), but each topic's views are the sum of its original
    title and the title Wikipedia now redirects it to. Pageviews are counted
    per title, so after a page move the old title only gets redirect hits."""
    raw = pd.read_csv(path, dtype={"date": str})
    c = pd.read_csv(canon, dtype={"date": str})
    raw = pd.concat([raw, c[["article", "agent", "date", "views"]]])
    tmp = Path(path).with_name("_resolved_tmp.csv")
    raw.to_csv(tmp, index=False)
    try:
        return load(tmp)
    finally:
        tmp.unlink()


def rename_effect(old: pd.Series, new: pd.Series, window: int = 7):
    """Compare an index built on the stale title with one built on old+new.
    Returns the date the new title first takes most of the traffic, and the
    worst 7-day-index move each version shows in the 10 days after it."""
    df = pd.concat([old, new], axis=1, keys=["old", "new"]).fillna(0)
    share = df.old / (df.old + df.new)
    flips = share[(share < 0.5) & (share.shift(1) >= 0.5)]
    if flips.empty:
        return None
    d = flips.index[-1]
    win = slice(d - pd.Timedelta(days=1), d + pd.Timedelta(days=10))
    r_old = daily_returns(index_series(df.old, window)).loc[win]
    r_sum = daily_returns(index_series(df.old + df.new, window)).loc[win]
    lvl_old = index_series(df.old, window)
    lvl_sum = index_series(df.old + df.new, window)
    before = d - pd.Timedelta(days=1)
    after = d + pd.Timedelta(days=10)
    return {"move_date": str(d.date()),
            "stale_title_index_change_10d": float(lvl_old.loc[after] / lvl_old.loc[before] - 1),
            "resolved_index_change_10d": float(lvl_sum.loc[after] / lvl_sum.loc[before] - 1),
            "stale_worst_day": float(r_old.min()), "resolved_worst_day": float(r_sum.min())}


def index_series(views: pd.Series, window: int = 1) -> pd.Series:
    """Daily index level. window=1 is the raw daily count, window=7 a trailing mean."""
    return views.rolling(window, min_periods=window).mean()


def capped_mean_index(views: pd.Series, window: int = 7, cap: float = 5.0,
                      base_days: int = 28) -> pd.Series:
    """Trailing mean after capping each day at `cap` times the trailing
    `base_days` median. A one-day burst then moves the index by at most
    (cap - 1) / window of a normal day's level."""
    base = views.shift(1).rolling(base_days, min_periods=base_days).median()
    views = views.astype(float)
    capped = views.where(base.isna() | (views <= cap * base), cap * base)
    return capped.rolling(window, min_periods=window).mean()


def coincident_bursts(user: pd.Series, automated: pd.Series, mult: float = 20.0,
                      base_days: int = 28) -> pd.Series:
    """Days where human-labeled AND bot-labeled views both jump more than `mult`
    times their trailing medians on the same day. A real news event rarely
    brings a 20x bot surge with it, so these are days where part of a traffic
    burst was likely labeled 'user' by the upstream filter."""
    bu = user.shift(1).rolling(base_days, min_periods=base_days).median()
    ba = automated.shift(1).rolling(base_days, min_periods=base_days).median()
    hit = (user > mult * bu) & (automated > mult * ba.clip(lower=1))
    return hit[hit].index


def daily_returns(level: pd.Series) -> pd.Series:
    """Simple daily change of the index level (what a daily-settled contract pays)."""
    level = level.where(level > 0)
    return level.pct_change(fill_method=None).dropna()


def wipeout_rate(returns: pd.Series, leverage: float) -> float:
    """Share of days where one day's adverse move would erase the margin of a
    position at this leverage, counting both long and short (|r| >= 1/L).
    Long positions are wiped by r <= -1/L, shorts by r >= 1/L; we report the
    two-sided rate because the exchange carries both sides."""
    if len(returns) == 0:
        return float("nan")
    return float((returns.abs() >= 1.0 / leverage).mean())


def fake_views_to_move(level_prev: float, move: float, window: int) -> float:
    """Extra views on one day needed to push a trailing-mean index up by `move`
    (e.g. 0.10 for +10%) versus yesterday's level, assuming organic views hold
    flat. Adding X views to one day raises a `window`-day mean by X/window."""
    return move * level_prev * window


def spike_half_lives(views: pd.Series, jump: float = 1.0, base_days: int = 28):
    """For each day where views rise more than `jump` (1.0 = +100%) above the
    trailing `base_days` median, count days until views fall back to halfway
    between the peak and that baseline. Returns a list of integers (days).
    Consecutive spike days are merged into one event at the peak."""
    v = views.reset_index(drop=True).astype(float)
    base = v.shift(1).rolling(base_days, min_periods=base_days).median()
    out, i, n = [], 0, len(v)
    while i < n:
        b = base.iloc[i]
        if pd.notna(b) and b > 0 and v.iloc[i] > (1 + jump) * b:
            # walk to the local peak
            j = i
            while j + 1 < n and v.iloc[j + 1] >= v.iloc[j]:
                j += 1
            peak = v.iloc[j]
            half = b + (peak - b) / 2
            k = j
            while k + 1 < n and v.iloc[k] > half:
                k += 1
            if v.iloc[k] <= half:
                out.append(k - j)
            i = k + 1
        else:
            i += 1
    return out


def topic_table(wide: pd.DataFrame, recent_days: int = 90) -> pd.DataFrame:
    rows = []
    for art, g in wide.groupby("article"):
        g = g.set_index("date").sort_index()
        user, allv = g["user"], g["user"] + g["automated"]
        if (user > 0).sum() < 180:
            continue
        r1 = daily_returns(index_series(user, 1))
        r7 = daily_returns(index_series(user, 7))
        r1_all = daily_returns(index_series(allv, 1))
        rcap = daily_returns(capped_mean_index(user, 7))
        bursts = coincident_bursts(user, g["automated"])
        lvl7 = index_series(user, 7)
        recent7 = lvl7.dropna().iloc[-recent_days:]
        recent1 = user.iloc[-recent_days:]
        common = r1.index.intersection(r1_all.index)
        bot_gap = (r1_all.loc[common] - r1.loc[common]).abs()
        hl = spike_half_lives(user)
        rows.append({
            "article": art,
            "days": int((user > 0).sum()),
            "median_daily_views_recent": float(recent1.median()),
            "p99_abs_move_raw": float(r1.abs().quantile(0.99)),
            "p99_abs_move_7d": float(r7.abs().quantile(0.99)),
            "max_up_move_raw": float(r1.max()),
            "max_up_move_7d": float(r7.max()),
            "wipe_10x_raw": wipeout_rate(r1, 10),
            "wipe_10x_7d": wipeout_rate(r7, 10),
            "max_up_move_7d_capped": float(rcap.max()),
            "wipe_10x_7d_capped": wipeout_rate(rcap, 10),
            "coincident_burst_days": len(bursts),
            "coincident_burst_dates": ";".join(str(d.date()) for d in bursts),
            "wipe_5x_raw": wipeout_rate(r1, 5),
            "wipe_5x_7d": wipeout_rate(r7, 5),
            "wipe_2x_raw": wipeout_rate(r1, 2),
            "wipe_2x_7d": wipeout_rate(r7, 2),
            "automated_share": float(g["automated"].sum() / allv.sum()) if allv.sum() else np.nan,
            "days_bot_gap_over_10pct": int((bot_gap > 0.10).sum()),
            "fake_views_10pct_raw": fake_views_to_move(float(recent1.median()), 0.10, 1),
            "fake_views_10pct_7d": fake_views_to_move(float(recent7.median()), 0.10, 7),
            "n_spikes": len(hl),
            "median_spike_half_life_days": float(np.median(hl)) if hl else np.nan,
        })
    return pd.DataFrame(rows).sort_values("median_daily_views_recent")


def pair_table(wide: pd.DataFrame, pairs):
    """Relative-value markets ('is A bigger than B'): daily move of the ratio A/B."""
    rows = []
    for a, b in pairs:
        ga = wide[wide.article == a].set_index("date")["user"]
        gb = wide[wide.article == b].set_index("date")["user"]
        both = pd.concat([ga, gb], axis=1, keys=["a", "b"]).dropna()
        both = both[(both.a > 0) & (both.b > 0)]
        if len(both) < 60:
            continue
        for w in (1, 7):
            ratio = both.a.rolling(w).mean() / both.b.rolling(w).mean()
            r = daily_returns(ratio.dropna())
            rows.append({"pair": f"{a} / {b}", "window": w, "days": len(r),
                         "p99_abs_move": float(r.abs().quantile(0.99)),
                         "wipe_10x": wipeout_rate(r, 10),
                         "latest_ratio": float(ratio.dropna().iloc[-1])})
    return pd.DataFrame(rows)

"""Run every check on data/pageviews.csv and write results/."""
import json
import pandas as pd
import csv
from attn.index import load, load_resolved, topic_table, pair_table, rename_effect

PAIRS = [("Claude_(language_model)", "Cursor_(code_editor)"),
         ("Elon_Musk", "Sam_Altman"),
         ("ChatGPT", "Gemini_(language_model)"),
         ("Kalshi", "Polymarket"),
         ("Taylor_Swift", "Sabrina_Carpenter")]


def load_canon(article):
    c = pd.read_csv("data/canonical_pageviews.csv", dtype={"date": str})
    c = c[(c.article == article) & (c.agent == "user")]
    return pd.Series(c.views.values, index=pd.to_datetime(c.date, format="%Y%m%d"))


def main():
    keep = {r["article"] for r in csv.DictReader(open("topics.csv"))}
    stale = load()
    wide = load_resolved()
    wide = wide[wide.article.isin(keep)]
    # page moves: stale title vs resolved series
    moves = []
    for a, canon in csv.reader(open("data/redirects.csv")):
        if a == "article" or a == canon or a not in keep:
            continue
        old = stale[stale.article == a].set_index("date")["user"]
        new = load_canon(a)
        eff = rename_effect(old, new)
        if eff:
            moves.append({"article": a, "now_at": canon, **eff})
    pd.DataFrame(moves).to_csv("results/page_moves.csv", index=False)
    t = topic_table(wide)
    t.to_csv("results/topic_table.csv", index=False)
    p = pair_table(wide, PAIRS)
    p.to_csv("results/pair_table.csv", index=False)
    med = t.median(numeric_only=True)
    small = t[t.median_daily_views_recent < t.median_daily_views_recent.median()]
    big = t[t.median_daily_views_recent >= t.median_daily_views_recent.median()]
    summary = {
        "topics": int(len(t)),
        "date_range": [str(wide.date.min().date()), str(wide.date.max().date())],
        "median_topic": {k: float(med[k]) for k in med.index},
        "share_topics_wipe10x_raw_over_5pct": float((t.wipe_10x_raw > 0.05).mean()),
        "share_topics_wipe10x_7d_over_5pct": float((t.wipe_10x_7d > 0.05).mean()),
        "small_half_median_fake_views_10pct_7d": float(small.fake_views_10pct_7d.median()),
        "big_half_median_fake_views_10pct_7d": float(big.fake_views_10pct_7d.median()),
        "small_half_median_wipe10x_7d": float(small.wipe_10x_7d.median()),
        "big_half_median_wipe10x_7d": float(big.wipe_10x_7d.median()),
        "topics_with_coincident_bursts": int((t.coincident_burst_days > 0).sum()),
        "max_up_move_7d_median_topic": float(t.max_up_move_7d.median()),
        "max_up_move_7d_capped_median_topic": float(t.max_up_move_7d_capped.median()),
        "pooled_automated_share": float(wide.automated.sum() / (wide.user.sum() + wide.automated.sum())),
    }
    json.dump(summary, open("results/summary.json", "w"), indent=2)
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
    print(t.round(3).to_string(index=False)); print(p.round(3).to_string(index=False))
    print(pd.DataFrame(moves).round(3).to_string(index=False))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

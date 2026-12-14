# attention-index-check

Settlement-risk checks for a daily-settled attention index, run on 50 topics and 2.5 years of free public data.

## Why

[Forum](https://forum.market) (YC W26, New York) is building an exchange where you go long or short on attention. Its [YC page](https://www.ycombinator.com/companies/forum) and [launch post](https://www.ycombinator.com/launches/PTS-forum-exchange-to-trade-on-attention) say the index "measures engagement (combining search and social metrics)," with example markets like "Is Claude Code more popular than Cursor?" and "Is Elon Musk more influential than Sam Altman?" Trading runs on play money today, with real-money US trading planned.

Once real money is on the line, the index has to hold up as a settlement price. Three questions matter. How far does it move in a day, which sets margin and leverage? How cheap is it to push? What happens when the underlying source changes under you?

Forum's exact inputs and formula are not public. So this repo builds an open stand-in index from one public source (English Wikipedia pageviews) and measures those three things. The numbers describe that stand-in, not Forum's index. The checks are written so any daily series can be dropped in.

## What I built

- `attn/fetch.py` pulls daily pageviews for each topic from the Wikimedia REST API, split into human (`user`) and bot (`automated`) traffic.
- `attn/resolve.py` asks Wikipedia which topic titles are now redirects, then fetches the page they point to.
- `attn/index.py` has the index and the checks:
  - `index_series` gives the raw daily level or a 7-day trailing mean.
  - `wipeout_rate` gives the share of days where one day's move would erase the margin of a position at a given leverage (|move| >= 1/leverage).
  - `fake_views_to_move` gives the extra one-day views needed to lift a trailing-mean index by X%.
  - `capped_mean_index` is a 7-day mean after capping each day at 5x the trailing 28-day median.
  - `spike_half_lives` counts the days for a spike to fall halfway back to baseline.
  - `rename_effect` compares an index built on a stale page title with one built on old plus new title.
  - `pair_table` covers ratio markets ("A vs B").
- `run.py` writes `results/topic_table.csv`, `results/pair_table.csv`, `results/page_moves.csv`, and `results/summary.json`.
- `tests/` holds 7 unit tests on hand-built series.

Topics (`topics.csv`) are 50 English Wikipedia articles across AI products, people, music, sports, TV and film, consumer brands, and markets, from July 1, 2024 to December 13, 2026 (896 days).

## Results

### 1. Page moves silently break a per-title series

Wikipedia counts views per title. When a page is renamed, the old title only gets redirect traffic.

| Topic | Moved to | Move date | Stale-title 7-day index, 10 days later | Resolved (old + new) index |
|---|---|---|---|---|
| Claude (language model) | Claude (AI) | June 21, 2026 | -86.7% | -17.0% |
| Cursor (code editor) | Cursor (company) | May 28, 2026 | -86.2% | -31.4% |

Both sides of the "Claude vs Cursor" example market moved titles within a month of each other. Neither move was a real change in attention. A short on the stale-title index would have made about 87% from a rename alone. The same risk applies to any per-handle or per-ID input, like a renamed subreddit, a changed X handle, or a re-uploaded video. The fix in `load_resolved` is to resolve redirects and sum every title a topic has lived under. "Claude Code" has no article of its own. It is a redirect into the Claude article, so it was dropped from the topic list.

### 2. Raw daily values are too jumpy to margin. A 7-day mean is about 5x calmer.

Median across 50 topics:

| | Raw daily views | 7-day trailing mean |
|---|---|---|
| 99th percentile one-day move | 126% | 33% |
| Days a 10x position is wiped (|move| >= 10%) | 45.8% | 9.0% |
| Days a 5x position is wiped (>= 20%) | 19.4% | 2.9% |
| Days a 2x position is wiped (>= 50%) | 4.2% | 0.6% |

Even on the 7-day mean, 37 of 50 topics (74%) breach a 10% move on more than 5% of days. The busiest are news-driven people (Zohran Mamdani 23%, Lamine Yamal 21%, Jake Paul 18%). The calmest are evergreen brands and games (Roblox 0.9%, Pop Mart 1.1%, Minecraft 1.6%). So leverage limits probably need to be set per topic, not per exchange. Median spike half-life is 2 days, so a 7-day mean still carries most of a spike's first-day jump.

### 3. A one-day cap kills the extreme tail without slowing normal moves

Capping each day at 5x its trailing 28-day median before averaging takes the median topic's largest one-day index jump from +174% to +57%. The 10x wipe rate barely changes (9.0% to 9.2%), so normal days are untouched.

The clearest case is Roblox on August 10, 2026. That day Wikipedia logged 1.9 million views labeled human (about 260 times the usual 7,200) next to 7.6 million labeled bot. On the uncapped 7-day mean, Roblox's index jumped 3,765% in one day. With the cap, it moved 58%. The bot filter alone did not catch it.

`coincident_bursts` flags days where human and bot traffic both jump 20x or more on the same day. It hit 8 topics, but most hits are real news (DeepSeek in late January 2025, Zohran Mamdani on primary night). It is a review queue, not a fake-traffic detector.

### 4. Bot share varies a lot by topic

Across all topics, 6.4% of views are labeled automated. For some topics the share is much higher. Roblox is at 46%, Bitcoin 42%, Anthropic 34%, and Gemini (language model) 31%. On Bitcoin, an all-traffic index and a human-only index differ by more than 10 percentage points on 226 of 895 days. Which agent you count changes the settlement price on those days.

### 5. Small topics are cheap to push

Extra one-day views needed to lift the 7-day index by 10%, using the median day of the last 90:

| | Fake views needed |
|---|---|
| Pop Mart (225 a day) | 160 |
| Sora (468 a day) | 328 |
| Median topic | 3,876 |
| ChatGPT (51,820 a day) | 34,410 |

The smaller half of topics needs a median of 1,669 views. The bigger half needs 6,310. A listing threshold on baseline volume, or position limits scaled to it, would cover this.

### Pair markets

On the 7-day mean, a 10x position on the ratio is wiped on 9% to 21% of days (`results/pair_table.csv`). Elon Musk vs Sam Altman is the jumpiest at 20.7%. Claude vs Cursor (resolved titles) is 9.2%.

## How to run

```
python3 -m attn.fetch          # about 5 minutes, 100 API calls, writes data/pageviews.csv
python3 -m attn.resolve        # redirects and canonical pages
python3 run.py                 # writes results/
python3 -m pytest -q tests
```

Python 3, pandas, NumPy. No keys. The fetched data is committed in `data/`, so `run.py` works offline.

## Limits

- This is one source. Forum says it blends search, social, and streaming. A blend should be smoother than any single input, so the move sizes here are probably an upper bound for a blended index. The page-move and burst problems can still hit each input.
- Wikipedia's `user` label is Wikimedia's own bot filter, and it misses some automated traffic (see Roblox).
- Wipe rates use the 7-day index's simple daily change and ignore funding, fees, and intraday marks.
- Topic titles were picked by hand. Some may not be the main article for that topic, which is the same problem as section 1.

## Data and license

Pageview counts come from the [Wikimedia Pageviews API](https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/reference/page-views.html) and are released under [CC0 1.0](https://dumps.wikimedia.org/other/pageviews/readme.html). Code is MIT (see `LICENSE`).

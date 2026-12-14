"""Pull daily English Wikipedia pageviews (user and automated agents) from the
public Wikimedia REST API. Pageview data is released by Wikimedia under CC0."""
import csv, json, subprocess, sys, time, urllib.parse
from pathlib import Path

API = ("https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/"
       "en.wikipedia/all-access/{agent}/{article}/daily/{start}/{end}")
UA = "attention-index-check/0.1 (open research script)"


def fetch(article, agent, start, end, tries=8):
    url = API.format(agent=agent, article=urllib.parse.quote(article, safe=""),
                     start=start, end=end)
    wait = 2.0
    for _ in range(tries):
        # curl is used instead of urllib so the system certificate store applies
        out = subprocess.run(["curl", "-s", "-A", UA, "-w", "\n%{http_code}", url],
                             capture_output=True, text=True, timeout=60).stdout
        body, _, code = out.rpartition("\n")
        if code == "200":
            return {it["timestamp"][:8]: it["views"] for it in json.loads(body)["items"]}
        if code == "404":
            return {}
        time.sleep(wait); wait *= 2
    raise RuntimeError(f"gave up on {article} {agent}")


def main(start="20240701", end="20261213", out="data/pageviews.csv"):
    topics = list(csv.DictReader(open("topics.csv")))
    rows = []
    for t in topics:
        for agent in ("user", "automated"):
            got = fetch(t["article"], agent, start, end)
            print(t["article"], agent, len(got), file=sys.stderr)
            rows += [(t["article"], agent, d, v) for d, v in sorted(got.items())]
            time.sleep(1.2)
    Path(out).parent.mkdir(exist_ok=True)
    with open(out, "w", newline="") as f:
        w = csv.writer(f); w.writerow(["article", "agent", "date", "views"]); w.writerows(rows)


if __name__ == "__main__":
    main(*sys.argv[1:])

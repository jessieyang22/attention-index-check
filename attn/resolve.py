"""Find which topic titles are now redirects and fetch the canonical article
too, so a topic's series can be the sum of every title it has lived under."""
import csv, json, subprocess, sys, time, urllib.parse
from attn.fetch import fetch, UA

API = "https://en.wikipedia.org/w/api.php?action=query&format=json&redirects=1&titles="


def resolve(titles):
    out = {}
    for i in range(0, len(titles), 40):
        chunk = titles[i:i + 40]
        url = API + urllib.parse.quote("|".join(t.replace("_", " ") for t in chunk))
        body = subprocess.run(["curl", "-s", "-A", UA, url], capture_output=True, text=True).stdout
        q = json.loads(body)["query"]
        norm = {n["to"]: n["from"] for n in q.get("normalized", [])}
        for r in q.get("redirects", []):
            src = norm.get(r["from"], r["from"]).replace(" ", "_")
            out[src] = r["to"].replace(" ", "_")
    return out


def main(start="20240701", end="20261213"):
    topics = [r["article"] for r in csv.DictReader(open("topics.csv"))]
    red = resolve(topics)
    with open("data/redirects.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["article", "canonical"])
        for a in topics:
            w.writerow([a, red.get(a, a)])
    rows = []
    for a, target in red.items():
        for agent in ("user", "automated"):
            got = fetch(target, agent, start, end)
            print(a, "->", target, agent, len(got), file=sys.stderr)
            rows += [(a, target, agent, d, v) for d, v in sorted(got.items())]
            time.sleep(1.2)
    with open("data/canonical_pageviews.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["article", "canonical", "agent", "date", "views"]); w.writerows(rows)


if __name__ == "__main__":
    main(*sys.argv[1:])

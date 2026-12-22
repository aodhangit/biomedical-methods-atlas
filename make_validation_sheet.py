#!/usr/bin/env python3
"""
Draws a fresh, blind validation set for rubric v4 and loads it into
hand_label_tool.html.

- 100 grants from the random samples (data/random_sample_fy2018..2026.csv), stratified
  by year: 11 per year, plus 1 extra from a randomly chosen year.
- Leaves out the 40 grants hand-labeled earlier (data/hand_labels_done.csv), since
  those were used to tune the rubric, and grants whose abstract is missing or under
  50 characters (nothing to label).
- Order is shuffled so years are mixed. The set file and the page carry only appl_id,
  title and abstract: no year, institute, keyword or model labels.

Writes data/validation_v4_set.csv once and never redraws it. Re-running only rebuilds
hand_label_tool.html from the existing set (e.g. after editing the page).

Run:  python3 make_validation_sheet.py
"""
import csv
import glob
import json
import os
import random
import re

HERE = os.path.dirname(os.path.abspath(__file__))
SET = os.path.join(HERE, "data", "validation_v4_set.csv")
TOOL = os.path.join(HERE, "hand_label_tool.html")
OLD_HAND = os.path.join(HERE, "data", "hand_labels_done.csv")
N = 100
SEED = 2028
MIN_ABSTRACT = 50


def draw():
    used = {r["appl_id"] for r in csv.DictReader(open(OLD_HAND, newline=""))}
    rng = random.Random(SEED)
    files = sorted(glob.glob(os.path.join(HERE, "data", "random_sample_fy*.csv")))
    years = [re.search(r"fy(\d{4})", f).group(1) for f in files]
    per = {y: N // len(years) for y in years}
    for y in rng.sample(years, N - sum(per.values())):
        per[y] += 1
    pick = []
    for f, y in zip(files, years):
        pool = [r for r in csv.DictReader(open(f, newline=""))
                if r["appl_id"] not in used and len((r["abstract"] or "").strip()) >= MIN_ABSTRACT]
        pool.sort(key=lambda r: r["appl_id"])  # fixed order before sampling, so the seed reproduces
        pick += rng.sample(pool, per[y])
        print("FY%s: %d of %d eligible" % (y, per[y], len(pool)))
    rng.shuffle(pick)
    with open(SET, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["appl_id", "title", "abstract"])
        for r in pick:
            w.writerow([r["appl_id"], r["title"], r["abstract"]])
    print("Wrote %d grants to %s" % (len(pick), os.path.relpath(SET, HERE)))


def build_tool():
    rows = list(csv.DictReader(open(SET, newline="")))
    data = [{"id": r["appl_id"], "title": r["title"], "abstract": r["abstract"]} for r in rows]
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = open(TOOL).read()
    start = '<script id="data" type="application/json">'
    a = html.index(start) + len(start)
    b = html.index("</script>", a)
    open(TOOL, "w").write(html[:a] + blob + html[b:])
    print("Loaded %d grants into %s" % (len(data), os.path.relpath(TOOL, HERE)))


if __name__ == "__main__":
    if os.path.exists(SET):
        print("%s already exists - keeping it, not redrawing." % os.path.relpath(SET, HERE))
    else:
        draw()
    build_tool()

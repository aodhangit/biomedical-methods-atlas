#!/usr/bin/env python3
"""
AI second opinion: draw 200 NIH extramural new awards (owner's request, 22 Dec 2026)
------------------------------------------------------------------------------------
Groups (model labels, rubric v4), FY2018-2020 = "early", FY2024-2026 = "recent":
    AI    60  model uses_ai_ml = yes: 30 early, 30 recent
    NO   100  model uses_ai_ml = no and no AI_TERMS in title or abstract: 50 early, 50 recent
    LAB   40  model other_methods has organoid / organ_chip / ipsc / engineered_tissue: 20 early, 20 recent
Excluded: every grant the owner has labeled by hand or been shown in a check set (validation set, method check,
AI check, the original 40, the old hand_labels file), abstracts under 50 characters, and non-extramural awards.
Drawn without replacement across groups, shuffled, seed 2032. It never redraws: if the key exists it stops.

Writes:
    data/ai2_key.csv              item, appl_id, group, period, fiscal_year   (never shown to the second opinion)
    data/ai2_pools.json           pool sizes per period, for weighting
    <scratch>/batch_NN.txt        20 items each: item number, title, abstract only (no IDs, labels or groups)
Run:  python3 make_ai_second_opinion_set.py <batch folder outside the repo>
"""
import csv
import json
import os
import random
import sys

import analyze
from make_ai_check_sheet import AI_TERMS, model_labels

csv.field_size_limit(10 ** 8)
HERE = os.path.dirname(os.path.abspath(__file__))
KEY = os.path.join(HERE, "data", "ai2_key.csv")
POOLS = os.path.join(HERE, "data", "ai2_pools.json")
SEED = 2032
LAB = {"organoid", "organ_chip", "ipsc", "engineered_tissue"}
PERIOD = {2018: "early", 2019: "early", 2020: "early", 2024: "recent", 2025: "recent", 2026: "recent"}
SIZES = {("AI", "early"): 30, ("AI", "recent"): 30, ("NO", "early"): 50, ("NO", "recent"): 50,
         ("LAB", "early"): 20, ("LAB", "recent"): 20}
HAND_FILES = ["validation_v4_set.csv", "method_check_set.csv", "ai_check_set.csv", "ai_check_set_extra_c.csv",
              "hand_labels_done.csv", "hand_labels.csv", "hand_labels_v4_two_people.csv",
              "hand_methods_owner.csv", "hand_ai_owner.csv"]


def excluded():
    ids = set()
    for f in HAND_FILES:
        p = os.path.join(HERE, "data", f)
        if os.path.exists(p):
            ids |= {r["appl_id"] for r in csv.DictReader(open(p, newline="")) if r.get("appl_id")}
    return ids


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    out_dir = sys.argv[1]
    if os.path.exists(KEY):
        sys.exit("data/ai2_key.csv exists; this script never redraws.")
    m, skip = model_labels(), excluded()
    pools = {k: [] for k in SIZES}
    counts = {p: {"eligible": 0, "AI": 0, "NO": 0, "LAB": 0, "no_with_terms": 0, "unclear_no_terms": 0}
              for p in ("early", "recent")}
    for y, per in PERIOD.items():
        for r in csv.DictReader(open(os.path.join(HERE, "data", "all", "all_awards_fy%d.csv" % y), newline="")):
            lab = m.get(r["appl_id"])
            if (not lab or r["appl_id"] in skip or len((r.get("abstract") or "").strip()) < 50
                    or not analyze.is_nih_extramural(r)):
                continue
            c = counts[per]
            c["eligible"] += 1
            ai, terms = lab["uses_ai_ml"], bool(AI_TERMS.search(r["title"] + " " + r["abstract"]))
            row = dict(appl_id=r["appl_id"], fy=y, title=r["title"], abstract=r["abstract"])
            if ai == "yes":
                c["AI"] += 1; pools[("AI", per)].append(row)
            elif ai == "no" and not terms:
                c["NO"] += 1; pools[("NO", per)].append(row)
            elif terms:
                c["no_with_terms"] += 1
            else:
                c["unclear_no_terms"] += 1
            if LAB & set((lab.get("other_methods") or "").split(";")):
                c["LAB"] += 1; pools[("LAB", per)].append(row)
    rng = random.Random(SEED)
    taken, pick = set(), []
    for k in [("AI", "early"), ("AI", "recent"), ("NO", "early"), ("NO", "recent"), ("LAB", "early"), ("LAB", "recent")]:
        cand = sorted((r for r in pools[k] if r["appl_id"] not in taken), key=lambda r: int(r["appl_id"]))
        for r in rng.sample(cand, SIZES[k]):
            taken.add(r["appl_id"]); pick.append((k, r))
    rng.shuffle(pick)
    with open(KEY, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["item", "appl_id", "group", "period", "fiscal_year"])
        for i, ((g, per), r) in enumerate(pick, 1):
            w.writerow([i, r["appl_id"], g, per, r["fy"]])
    json.dump({"note": "eligible NIH extramural new awards per period, owner-seen grants excluded; AI = model yes; "
                       "NO = model no without AI terms; LAB = model lab-based (overlaps AI and NO)",
               "counts": counts}, open(POOLS, "w"), indent=1)
    os.makedirs(out_dir, exist_ok=True)
    for b in range(0, len(pick), 20):
        with open(os.path.join(out_dir, "batch_%02d.txt" % (b // 20 + 1)), "w") as f:
            for i, (_, r) in enumerate(pick[b:b + 20], b + 1):
                f.write("=== ITEM %d ===\nTITLE: %s\nABSTRACT: %s\n\n" % (i, r["title"].strip(), " ".join(r["abstract"].split())))
    print("Drew %d grants; key in data/ai2_key.csv; %d batch files in %s" % (len(pick), (len(pick) + 19) // 20, out_dir))
    print(json.dumps(counts))


if __name__ == "__main__":
    main()

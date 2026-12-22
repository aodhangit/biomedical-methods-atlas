#!/usr/bin/env python3
"""
Draws the blind 60-grant check of the AI field (rubric v4 uses_ai_ml) and of "computer model beyond analysing
the study's own data", and loads it into ai_check_tool.html. Owner's design, 22 Dec 2026.

- Pool: NIH extramural new awards FY2018-2026 (analyze.is_nih_extramural), abstract of 50+ characters, labeled
  under rubric v4, and not in the 100-grant validation set or the 50-grant method check (so they are new to the owner).
- Three groups from the model's labels (label priority: all_awards > random_sample > new_awards files):
    A  30 grants the model marked uses_ai_ml = yes
    B  20 marked no or unclear whose title or abstract matches AI_TERMS
    C  10 marked no whose title and abstract do not match AI_TERMS
  Model-"unclear" grants without AI terms are not drawn (2,901, 2.3% of the pool); scoring says so.
- Simple random draw within each group (seed 2030), then one shuffle. The set file and the page carry only
  appl_id, title and abstract: no model labels, no group. Groups are rebuilt at scoring time from the label files
  and AI_TERMS, so no key file is written. Scoring weights each group back to its pool size.

Writes data/ai_check_set.csv once and never redraws it. Re-running only rebuilds the page.
The reviewer exports hand_ai_owner.csv (appl_id, reviewer, uses_ai, computer_model, my_confidence, notes).

Extra draw (owner's rule, 22 Dec 2026): if the owner marks ANY group C grant as AI, draw 40 more group C grants
before giving a final number:  python3 make_ai_check_sheet.py --extra-c
It writes data/ai_check_set_extra_c.csv once (seed 2031, never the 60 already drawn) and loads it into
ai_check_tool_extra.html, which saves separately and exports hand_ai_extra_owner.csv. Every grant in that batch is
from group C by design; the page itself shows no labels.

Run:  python3 make_ai_check_sheet.py
"""
import csv
import glob
import json
import os
import random
import re

import analyze

HERE = os.path.dirname(os.path.abspath(__file__))
SET = os.path.join(HERE, "data", "ai_check_set.csv")
TOOL = os.path.join(HERE, "ai_check_tool.html")
EXTRA_SET = os.path.join(HERE, "data", "ai_check_set_extra_c.csv")
EXTRA_TOOL = os.path.join(HERE, "ai_check_tool_extra.html")
EXTRA_N, EXTRA_SEED = 40, 2031
SEED = 2030
SIZES = {"A": 30, "B": 20, "C": 10}
AI_TERMS = re.compile(
    r"\b(artificial intelligence|machine[- ]learning|deep[- ]learning|neural networks?|large language models?|"
    r"LLMs?|natural language processing|NLP|computer vision|convolutional|transformers?|random forests?|"
    r"gradient[- ]boost\w*|XGBoost|support vector|reinforcement learning|generative (AI|models?)|AI)\b", re.I)
csv.field_size_limit(10 ** 8)


def model_labels():
    out = {}
    for pat in ("labels_new_awards_fy*", "labels_random_sample_fy*", "labels_all_awards_fy*"):  # later wins
        for f in glob.glob(os.path.join(HERE, "data", pat + "_claude-haiku-5-5_v4.csv")):
            for r in csv.DictReader(open(f, newline="")):
                out[r["appl_id"]] = r
    return out


def excluded():
    ids = set()
    for f in ("validation_v4_set.csv", "method_check_set.csv"):
        ids |= {r["appl_id"] for r in csv.DictReader(open(os.path.join(HERE, "data", f), newline=""))}
    return ids


def group_of(lab, title, abstract):
    ai = lab["uses_ai_ml"]
    terms = bool(AI_TERMS.search(title + " " + abstract))
    if ai == "yes":
        return "A"
    if terms:
        return "B"
    if ai == "no":
        return "C"
    return None


def pools():
    """{group: [source rows]} over the whole eligible pool (used for drawing and for the scoring weights)."""
    m, skip = model_labels(), excluded()
    out = {"A": [], "B": [], "C": [], None: []}
    for y in analyze.YEARS:
        for r in csv.DictReader(open(os.path.join(HERE, "data", "all", "all_awards_fy%d.csv" % y), newline="")):
            lab = m.get(r["appl_id"])
            if (not lab or r["appl_id"] in skip or len((r.get("abstract") or "").strip()) < 50
                    or not analyze.is_nih_extramural(r)):
                continue
            out[group_of(lab, r["title"], r["abstract"])].append(r)
    return out


def draw():
    p = pools()
    rng = random.Random(SEED)
    pick = []
    for g in ("A", "B", "C"):
        pick += rng.sample(sorted(p[g], key=lambda r: int(r["appl_id"])), SIZES[g])
    rng.shuffle(pick)
    with open(SET, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["appl_id", "title", "abstract"])
        for r in pick:
            w.writerow([r["appl_id"], r["title"], r["abstract"]])
    print("Wrote %d grants to %s (pool sizes: A %d, B %d, C %d; not drawn: %d unclear without AI terms)"
          % (len(pick), os.path.relpath(SET, HERE), len(p["A"]), len(p["B"]), len(p["C"]), len(p[None])))


def draw_extra_c():
    p = pools()
    have = {r["appl_id"] for r in csv.DictReader(open(SET, newline=""))}
    cand = sorted((r for r in p["C"] if r["appl_id"] not in have), key=lambda r: int(r["appl_id"]))
    pick = random.Random(EXTRA_SEED).sample(cand, EXTRA_N)
    with open(EXTRA_SET, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["appl_id", "title", "abstract"])
        for r in pick:
            w.writerow([r["appl_id"], r["title"], r["abstract"]])
    print("Wrote %d more group C grants to %s" % (len(pick), os.path.relpath(EXTRA_SET, HERE)))


def build_tool(set_path=SET, tool_path=TOOL):
    rows = list(csv.DictReader(open(set_path, newline="")))
    data = [{"id": r["appl_id"], "title": r["title"], "abstract": r["abstract"]} for r in rows]
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = open(TOOL).read()  # the extra page is a copy of the main page with its own storage key and file name
    if tool_path != TOOL:
        html = (html.replace("const KEY='nams_hand_ai_v4_check';", "const KEY='nams_hand_ai_v4_check_extra_c';")
                .replace("a.download='hand_ai_'+", "a.download='hand_ai_extra_'+"))
    start = '<script id="data" type="application/json">'
    a = html.index(start) + len(start)
    b = html.index("</script>", a)
    open(tool_path, "w").write(html[:a] + blob + html[b:])
    print("Loaded %d grants into %s" % (len(data), os.path.relpath(tool_path, HERE)))


if __name__ == "__main__":
    import sys
    if "--extra-c" in sys.argv:
        if os.path.exists(EXTRA_SET):
            print("%s already exists - keeping it, not redrawing." % os.path.relpath(EXTRA_SET, HERE))
        else:
            draw_extra_c()
        build_tool(EXTRA_SET, EXTRA_TOOL)
        sys.exit()
    if os.path.exists(SET):
        print("%s already exists - keeping it, not redrawing." % os.path.relpath(SET, HERE))
    else:
        draw()
    build_tool()

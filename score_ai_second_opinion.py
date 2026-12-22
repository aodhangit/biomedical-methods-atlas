#!/usr/bin/env python3
"""
Score the AI second opinion (200 NIH extramural grants, drawn by make_ai_second_opinion_set.py)
----------------------------------------------------------------------------------------------
The "AI second opinion" is a second AI reading (subagents given only title, abstract and written definitions).
It is NOT a hand check and is never described as one. No label file is changed.

Reads data/ai2_key.csv, data/ai2_answers/answers_*.jsonl, the model labels, and the all-awards source files.
Prints agreement by group and period with Wilson 95% intervals, and a corrected AI share per period and for
FY2018 and FY2026, with 95% intervals from 5,000 draws (seed 2033) of each cell's rate from its Jeffreys Beta(k+0.5, n-k+0.5)
distribution, so that cells at 0% or 100% (e.g. 0 of 50 missed) still carry their uncertainty.
Writes data/ai2_disagreements.csv and results/ai_second_opinion.json.
Run:  python3 score_ai_second_opinion.py
"""
import csv
import glob
import json
import math
import os
import random

import analyze
from make_ai_check_sheet import AI_TERMS, model_labels

csv.field_size_limit(10 ** 8)
HERE = os.path.dirname(os.path.abspath(__file__))
LAB = {"organoid", "organ_chip", "ipsc", "engineered_tissue"}
PER = {2018: "early", 2019: "early", 2020: "early", 2024: "recent", 2025: "recent", 2026: "recent"}


def wilson(k, n, z=1.96):
    if not n:
        return (float("nan"),) * 2
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, 100 * (c - h)), min(100.0, 100 * (c + h))


def pct(k, n):
    lo, hi = wilson(k, n)
    return "%d/%d = %.0f%% [%.0f, %.0f]" % (k, n, 100 * k / n if n else float("nan"), lo, hi)


def answers():
    out = {}
    for f in sorted(glob.glob(os.path.join(HERE, "data", "ai2_answers", "answers_*.jsonl"))):
        for line in open(f):
            if line.strip():
                a = json.loads(line)
                out[int(a["item"])] = a
    return out


def yearly_strata(m):
    """per FY: n (all extramural labeled), ai (model yes), no (model no, no AI terms), rest."""
    out = {}
    for y in (2018, 2019, 2020, 2024, 2025, 2026):
        c = {"n": 0, "ai": 0, "no": 0}
        for r in csv.DictReader(open(os.path.join(HERE, "data", "all", "all_awards_fy%d.csv" % y), newline="")):
            lab = m.get(r["appl_id"])
            if not lab or not analyze.is_nih_extramural(r):
                continue
            c["n"] += 1
            if lab["uses_ai_ml"] == "yes":
                c["ai"] += 1
            elif lab["uses_ai_ml"] == "no" and not AI_TERMS.search(r["title"] + " " + (r["abstract"] or "")):
                c["no"] += 1
        out[y] = c
    return out


def main():
    key = list(csv.DictReader(open(os.path.join(HERE, "data", "ai2_key.csv"))))
    ans, m = answers(), model_labels()
    titles = {}
    for y in PER:
        for r in csv.DictReader(open(os.path.join(HERE, "data", "all", "all_awards_fy%d.csv" % y), newline="")):
            titles[r["appl_id"]] = r["title"]
    rows = []
    for k in key:
        a = ans.get(int(k["item"]))
        if not a:
            continue
        lab = m[k["appl_id"]]
        rows.append(dict(k, so_ai=a["uses_ai"], so_lab=a["lab_based"], so_methods=";".join(a.get("lab_methods") or []),
                         so_reason=a["reason"], model_ai=lab["uses_ai_ml"],
                         model_lab="yes" if LAB & set((lab.get("other_methods") or "").split(";")) else "no",
                         model_methods=lab.get("other_methods") or "", model_reason=lab.get("reason") or "",
                         title=titles.get(k["appl_id"], "")))
    print("AI second opinion (a second AI reading, not a hand check): %d of %d grants answered.\n" % (len(rows), len(key)))
    res = {"answered": len(rows), "drawn": len(key), "cells": {}}
    print("Group / period          question                     second opinion says yes")
    for g, q, f in (("AI", "model said AI: is it AI?", lambda r: r["so_ai"] == "yes"),
                    ("NO", "model said no AI: is it AI?", lambda r: r["so_ai"] == "yes"),
                    ("LAB", "model said lab-based: is it?", lambda r: r["so_lab"] == "yes")):
        for p in ("early", "recent", "both"):
            rs = [r for r in rows if r["group"] == g and (p == "both" or r["period"] == p)]
            k = sum(f(r) for r in rs)
            unc = sum((r["so_lab"] if g == "LAB" else r["so_ai"]) == "unclear" for r in rs)
            res["cells"]["%s_%s" % (g, p)] = {"k": k, "n": len(rs), "unclear": unc, "ci": wilson(k, len(rs))}
            if rs:
                print("  %-4s %-7s %-30s %s%s" % (g, p, q, pct(k, len(rs)), "  (unclear %d)" % unc if unc else ""))
    # AI agreement inside the LAB group (model AI label vs second opinion), as a by-product
    lr = [r for r in rows if r["group"] == "LAB"]
    if lr:
        agree = sum((r["model_ai"] == "yes") == (r["so_ai"] == "yes") for r in lr)
        print("  LAB group, AI question: model and second opinion agree on yes/not in %s" % pct(agree, len(lr)))

    # corrected AI share
    strata = yearly_strata(m)
    by = {(g, p): [r for r in rows if r["group"] == g and r["period"] == p] for g in ("AI", "NO") for p in ("early", "recent")}
    if all(by.values()):
        rng = random.Random(2033)

        def est(prec, miss):
            out = {}
            for p, ys in (("early", (2018, 2019, 2020)), ("recent", (2024, 2025, 2026))):
                n = sum(strata[y]["n"] for y in ys)
                out[p] = (sum(strata[y]["ai"] for y in ys) * prec[p] + sum(strata[y]["no"] for y in ys) * miss[p]) / n
            for y in (2018, 2026):
                p = PER[y]
                out[y] = (strata[y]["ai"] * prec[p] + strata[y]["no"] * miss[p]) / strata[y]["n"]
            out["ratio_period"] = out["recent"] / out["early"]
            out["ratio_2018_2026"] = out[2026] / out[2018]
            out["prec_diff"] = prec["recent"] - prec["early"]
            return out

        share = lambda rs: sum(r["so_ai"] == "yes" for r in rs) / len(rs)
        jeff = lambda rs: rng.betavariate(sum(r["so_ai"] == "yes" for r in rs) + 0.5,
                                          sum(r["so_ai"] != "yes" for r in rs) + 0.5)
        prec = {p: share(by[("AI", p)]) for p in ("early", "recent")}
        miss = {p: share(by[("NO", p)]) for p in ("early", "recent")}
        point = est(prec, miss)
        boots = []
        for _ in range(5000):
            pr = {p: jeff(by[("AI", p)]) for p in ("early", "recent")}
            mi = {p: jeff(by[("NO", p)]) for p in ("early", "recent")}
            boots.append(est(pr, mi))
        ci = lambda k: tuple(sorted(b[k] for b in boots)[i] for i in (124, 4874))
        model = {p: sum(strata[y]["ai"] for y in ys) / sum(strata[y]["n"] for y in ys)
                 for p, ys in (("early", (2018, 2019, 2020)), ("recent", (2024, 2025, 2026)))}
        model.update({y: strata[y]["ai"] / strata[y]["n"] for y in (2018, 2026)})
        print("\nAI share of all NIH extramural new awards: model label vs corrected by the second opinion")
        print("  (corrected = model-AI grants x share confirmed + model-no grants without AI words x share found AI;")
        print("   the ~3% of grants the model called no/unclear WITH AI words, or unclear without, are counted as not AI)")
        for k in ("early", "recent", 2018, 2026):
            lo, hi = ci(k)
            print("  %-8s model %.1f%%   corrected %.1f%% [%.1f, %.1f]" % (k if isinstance(k, str) else "FY%d" % k,
                                                                     100 * model[k], 100 * point[k], 100 * lo, 100 * hi))
        for k, lab_ in (("ratio_period", "recent / early"), ("ratio_2018_2026", "FY2026 / FY2018")):
            lo, hi = ci(k)
            mk = model["recent"] / model["early"] if k == "ratio_period" else model[2026] / model[2018]
            print("  %-16s model %.2fx   corrected %.2fx [%.2f, %.2f]" % (lab_, mk, point[k], lo, hi))
        lo, hi = ci("prec_diff")
        print("  share of model-AI grants confirmed, recent minus early: %+.1f points [%+.1f, %+.1f]"
              % (100 * point["prec_diff"], 100 * lo, 100 * hi))
        res["corrected"] = {str(k): {"model": model.get(k), "corrected": point[k], "ci": ci(k)} for k in point}
        res["strata"] = {str(y): v for y, v in strata.items()}

    path = os.path.join(HERE, "data", "ai2_disagreements.csv")
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["appl_id", "fiscal_year", "group", "question", "model", "second_opinion", "title",
                    "second_opinion_reason", "model_reason"])
        n = 0
        for r in sorted(rows, key=lambda r: (r["group"], r["period"], r["appl_id"])):
            if (r["model_ai"] == "yes") != (r["so_ai"] == "yes"):
                w.writerow([r["appl_id"], r["fiscal_year"], r["group"], "uses AI", r["model_ai"], r["so_ai"], r["title"],
                            r["so_reason"], r["model_reason"]]); n += 1
            if (r["model_lab"] == "yes") != (r["so_lab"] == "yes"):
                w.writerow([r["appl_id"], r["fiscal_year"], r["group"], "lab-based",
                            "yes (%s)" % r["model_methods"] if r["model_lab"] == "yes" else "no",
                            r["so_lab"] + (" (%s)" % r["so_methods"] if r["so_methods"] else ""), r["title"],
                            r["so_reason"], r["model_reason"]]); n += 1
    print("\n%d disagreements written to data/ai2_disagreements.csv" % n)
    json.dump(res, open(os.path.join(HERE, "results", "ai_second_opinion.json"), "w"), indent=1)


if __name__ == "__main__":
    main()

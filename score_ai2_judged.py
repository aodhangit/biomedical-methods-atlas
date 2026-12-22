#!/usr/bin/env python3
"""
Score the model's labels on the AI second-opinion sample (200 grants), after the owner judged the 19 disagreements
---------------------------------------------------------------------------------------------------------------
NOT a full hand check of 200 grants. For each grant and question the reference answer is:
  - where the model and the second opinion (a second AI reading) agreed: that shared answer (no person checked it);
  - where they disagreed (19 grants, each on one question): the owner's judgment (data/hand_ai2_judged_owner.csv).
The owner judged lab-based methods with the owner's pluripotent definition (iPSC or embryonic-stem-cell-derived cells,
organoids, organ chips, engineered tissue); the model labels are rubric v4 (iPSC only). An owner "unclear" counts as
"not confirmed" (sensitivity line printed with it counted as yes).

Sample (make_ai_second_opinion_set.py, seed 2032), per period (early FY2018-20, recent FY2024-26):
  AI  30 of the model-AI pool, NO 50 of the model-no pool without AI words, LAB 20 of the model-lab pool.
Weights: pool sizes in data/ai2_pools.json. Intervals: Wilson 95% for single rates; for weighted results, 95% ranges
from 10,000 draws (seed 2034) of each stratum's rate from Beta(k+0.5, n-k+0.5) (Jeffreys).

Live animals: the second opinion did not ask about animals, so this sample cannot score them. Instead this script
scores live animals on the 100-grant v4 blind validation (data/hand_labels_v4_two_people.csv: blind consensus labels
of two people, one of them the author), NIH extramural grants only, split by period. That is a real hand check but a small one.

No label file is changed. Writes results/ai2_judged_scored.json. Run: python3 score_ai2_judged.py
"""
import csv, json, math, os, random, sys
from collections import defaultdict

import analyze as an
from make_ai_check_sheet import model_labels
from score_ai_second_opinion import answers

csv.field_size_limit(10 ** 8)
HERE = os.path.dirname(os.path.abspath(__file__))
D = lambda *p: os.path.join(HERE, "data", *p)
LAB = {"organoid", "organ_chip", "ipsc", "engineered_tissue"}
PER = {2018: "early", 2019: "early", 2020: "early", 2024: "recent", 2025: "recent", 2026: "recent"}
NDRAW = 10000


def wilson(k, n, z=1.96):
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(100 * max(0, c - h), 1), round(100 * min(1, c + h), 1)]


def cell(k, n):
    return {"k": k, "n": n, "pct": round(100 * k / n, 1), "ci": wilson(k, n)}


def fmt(c):
    return "%d/%d = %.1f%% [%.1f, %.1f]" % (c["k"], c["n"], c["pct"], c["ci"][0], c["ci"][1])


def rng_range(vals):
    v = sorted(vals)
    return [round(v[int(0.025 * len(v))], 2), round(v[int(0.975 * len(v)) - 1], 2)]


def main():
    # 1. the owner's file
    judged = list(csv.DictReader(open(D("hand_ai2_judged_owner.csv"), newline="")))
    dis = {r["appl_id"]: r for r in csv.DictReader(open(D("ai2_disagreements.csv"), newline=""))}
    J = {r["appl_id"]: r for r in judged}
    blanks = [r["appl_id"] for r in judged for f in ("uses_ai", "lab_based", "my_confidence") if not r[f].strip()]
    ok = set(J) == set(dis) and len(judged) == 19 and not blanks
    print("owner's file: %d rows, %d distinct, same 19 grants as the disagreements: %s, blank answers: %s"
          % (len(judged), len(J), set(J) == set(dis), blanks or "none"))
    if not ok:
        sys.exit("STOP: the judged file is incomplete")

    # 2. reference answers for the 200
    key = list(csv.DictReader(open(D("ai2_key.csv"), newline="")))
    A, M = answers(), model_labels()
    pools = json.load(open(D("ai2_pools.json")))["counts"]
    G = []
    unresolved, owner_vs_agreed = [], []
    for k in key:
        a, m, i = A[int(k["item"])], M[k["appl_id"]], k["appl_id"]
        mod = {"ai": m["uses_ai_ml"] == "yes", "lab": bool(LAB & set(m["other_methods"].split(";")))}
        so = {"ai": a["uses_ai"], "lab": a["lab_based"]}
        ref = {}
        for q, jf, dq in (("ai", "uses_ai", "uses AI"), ("lab", "lab_based", "lab-based")):
            agree = (so[q] == "yes") == mod[q] and so[q] != "unclear"
            if agree:
                ref[q] = mod[q]
                if i in J and J[i][jf] in ("yes", "no") and (J[i][jf] == "yes") != mod[q]:
                    owner_vs_agreed.append((i, q, J[i][jf], "model and second opinion: %s" % ("yes" if mod[q] else "no")))
            elif i in J and dis[i]["question"] == dq:
                ref[q] = J[i][jf]                      # "yes", "no" or "unclear"
            else:
                unresolved.append((i, k["group"], q, mod[q], so[q]))
                ref[q] = None
        G.append({"id": i, "group": k["group"], "per": k["period"], "mod": mod, "ref": ref})
    print("disagreements left unjudged: %d %s" % (len(unresolved), unresolved))
    print("grants where the owner's answer differs from an agreed (model = second opinion) answer, not used: %s"
          % (owner_vs_agreed or "none"))

    def right(g, q, unclear_yes=False):
        r = g["ref"][q]
        r = (r == "yes" or (unclear_yes and r == "unclear")) if isinstance(r, str) else r
        return r == g["mod"][q]

    out = {"note": "Reference = model/second-opinion agreement, or the owner's judgment on the 19 disagreements. "
                   "Not a full hand check of 200 grants.", "periods": {}}
    random.seed(2034)
    for per in ("early", "recent"):
        P = pools[per]; o = {}
        # AI
        ai = [g for g in G if g["per"] == per and g["group"] == "AI"]
        no = [g for g in G if g["per"] == per and g["group"] == "NO"]
        ppv = cell(sum(right(g, "ai") for g in ai), len(ai)); npv = cell(sum(right(g, "ai") for g in no), len(no))
        wa, ws, wm = [], [], []
        for _ in range(NDRAW):
            p = random.betavariate(ppv["k"] + .5, ppv["n"] - ppv["k"] + .5)
            q = random.betavariate(npv["k"] + .5, npv["n"] - npv["k"] + .5)
            wa.append(100 * (P["AI"] * p + P["NO"] * q) / (P["AI"] + P["NO"]))
            ws.append(100 * (P["AI"] * p + P["NO"] * (1 - q)) / (P["AI"] + P["NO"]))
        pa, pq = ppv["k"] / ppv["n"], npv["k"] / npv["n"]
        o["ai"] = {"model_yes_right": ppv, "model_no_right": npv,
                   "weighted_accuracy": [round(100 * (P["AI"] * pa + P["NO"] * pq) / (P["AI"] + P["NO"]), 2), rng_range(wa)],
                   "model_share": round(100 * P["AI"] / (P["AI"] + P["NO"]), 2),
                   "corrected_share": [round(100 * (P["AI"] * pa + P["NO"] * (1 - pq)) / (P["AI"] + P["NO"]), 2), rng_range(ws)],
                   "_draws": ws}
        # lab-based
        lab = [g for g in G if g["per"] == per and g["group"] == "LAB"]
        strata = [(gr, P[gr], [g for g in G if g["per"] == per and g["group"] == gr]) for gr in ("AI", "NO")]
        for uy in (False, True):
            lp = cell(sum(right(g, "lab", uy) for g in lab), len(lab))
            st = [(Pn, len(gs), [g for g in gs if not g["mod"]["lab"]]) for _, Pn, gs in strata]
            st = [(Pn, n, len(ln), sum(right(g, "lab", uy) for g in ln)) for Pn, n, ln in st]
            nk, nn = sum(s[3] for s in st), sum(s[2] for s in st)
            # model-lab-no: weight each stratum by its pool size times its share of lab-no grants in the sample
            def npv_w(rates): return sum(Pn * ln / n * r for (Pn, n, ln, _), r in zip(st, rates)) / sum(Pn * ln / n for Pn, n, ln, _ in st)
            q0 = npv_w([kk / ln for _, _, ln, kk in st])
            E, L = P["eligible"], P["LAB"]
            wa, ws = [], []
            for _ in range(NDRAW):
                p = random.betavariate(lp["k"] + .5, lp["n"] - lp["k"] + .5)
                q = npv_w([random.betavariate(kk + .5, ln - kk + .5) for _, _, ln, kk in st])
                wa.append(100 * (L * p + (E - L) * q) / E); ws.append(100 * (L * p + (E - L) * (1 - q)) / E)
            p0 = lp["k"] / lp["n"]
            o["lab_unclear_as_yes" if uy else "lab"] = {
                "model_yes_right": lp, "model_no_right": {"k": nk, "n": nn, "weighted_pct": round(100 * q0, 2)},
                "weighted_accuracy": [round(100 * (L * p0 + (E - L) * q0) / E, 2), rng_range(wa)],
                "model_share": round(100 * L / E, 2),
                "corrected_share": [round(100 * (L * p0 + (E - L) * (1 - q0)) / E, 2), rng_range(ws)], "_draws": ws}
        out["periods"][per] = o
    # change early -> recent, model vs corrected
    out["change_recent_minus_early"] = {}
    for q in ("ai", "lab", "lab_unclear_as_yes"):
        e, r = out["periods"]["early"][q], out["periods"]["recent"][q]
        d = [b - a for a, b in zip(e["_draws"], r["_draws"])]
        rat = [b / a for a, b in zip(e["_draws"], r["_draws"]) if a > 0]
        out["change_recent_minus_early"][q] = {
            "model_points": round(r["model_share"] - e["model_share"], 2),
            "corrected_points": [round(r["corrected_share"][0] - e["corrected_share"][0], 2), rng_range(d)],
            "model_ratio": round(r["model_share"] / e["model_share"], 2),
            "corrected_ratio": [round(r["corrected_share"][0] / e["corrected_share"][0], 2), rng_range(rat)]}
    for per in out["periods"].values():
        for v in per.values(): v.pop("_draws")

    # 3. live animals on the 100-grant blind validation set (extramural only)
    src = {}
    for y in an.YEARS:
        for r in csv.DictReader(open(D("awards", "new_awards_fy%d.csv" % y), newline="")):
            src[r["appl_id"]] = r
    hand = list(csv.DictReader(open(D("hand_labels_v4_two_people.csv"), newline="")))
    ren = an.HAND_RENAME
    animal = lambda lab: ren.get(lab, lab) in an.ANIMAL
    va = defaultdict(lambda: {"n": 0, "blind": 0, "after": 0, "hand_yes": 0, "model_yes": 0,
                              "model_yes_right": [0, 0], "model_no_right": [0, 0]})
    skipped = 0
    for h in hand:
        r = src.get(h["appl_id"])
        if not r or not an.is_nih_extramural(r):
            skipped += 1; continue
        per = PER.get(int(r["fiscal_year"]), "middle")
        m = animal(M[h["appl_id"]]["primary_label"]); hb = animal(h["my_label"])
        ha = animal(h["adjudicated_label"] or h["my_label"])
        for key_ in (per, "all"):
            c = va[key_]; c["n"] += 1; c["blind"] += hb == m; c["after"] += ha == m; c["hand_yes"] += hb; c["model_yes"] += m
            c["model_yes_right" if m else "model_no_right"][0] += hb == m
            c["model_yes_right" if m else "model_no_right"][1] += 1
    out["live_animals_v4_validation"] = {
        "note": "100-grant v4 blind validation (consensus of two people, one of them the author), NIH extramural only; "
                "'blind' = labels made without seeing the model; 'after' = after the owner's review of disagreements "
                "with the model visible (leans optimistic). About 11 grants per fiscal year, so unweighted within a period.",
        "excluded_not_extramural": skipped,
        **{k: {"blind_agreement": cell(v["blind"], v["n"]), "after_review_agreement": cell(v["after"], v["n"]),
               "hand_share": round(100 * v["hand_yes"] / v["n"], 1), "model_share": round(100 * v["model_yes"] / v["n"], 1),
               "model_yes_right": cell(*v["model_yes_right"]) if v["model_yes_right"][1] else None,
               "model_no_right": cell(*v["model_no_right"]) if v["model_no_right"][1] else None}
           for k, v in va.items()}}
    json.dump(out, open(os.path.join(HERE, "results", "ai2_judged_scored.json"), "w"), indent=1)

    # 4. print
    print("\nNOT a full hand check: the owner judged only the 19 disagreements; elsewhere the reference is the model and"
          " the second opinion agreeing.\n")
    for per in ("early", "recent"):
        o = out["periods"][per]; print("== %s (%s) ==" % (per, "FY2018-20" if per == "early" else "FY2024-26"))
        for q, name in (("ai", "AI use"), ("lab", "Lab-based"), ("lab_unclear_as_yes", "  (owner 'unclear' as yes)")):
            v = o[q]
            nr = v["model_no_right"]
            nrs = fmt(nr) if "pct" in nr else "%d/%d, weighted %.2f%%" % (nr["k"], nr["n"], nr["weighted_pct"])
            print("%-28s model yes right %s | model no right %s | weighted accuracy %.1f%% [%.1f, %.1f] | share model %.2f%% -> corrected %.2f%% [%.2f, %.2f]"
                  % (name, fmt(v["model_yes_right"]), nrs, v["weighted_accuracy"][0], *v["weighted_accuracy"][1],
                     v["model_share"], v["corrected_share"][0], *v["corrected_share"][1]))
    print()
    for q, v in out["change_recent_minus_early"].items():
        print("%-20s recent - early: model %+.2f points, corrected %+.2f [%+.2f, %+.2f]; ratio model %.2fx, corrected %.2fx [%.2f, %.2f]"
              % (q, v["model_points"], v["corrected_points"][0], *v["corrected_points"][1], v["model_ratio"],
                 v["corrected_ratio"][0], *v["corrected_ratio"][1]))
    print("\nLive animals (100-grant blind validation, extramural; %d not extramural left out):" % skipped)
    for k in ("early", "middle", "recent", "all"):
        v = out["live_animals_v4_validation"].get(k)
        if v:
            print("  %-7s blind agreement %s | after review %s | model yes right %s | model no right %s | share hand %.1f%% vs model %.1f%%"
                  % (k, fmt(v["blind_agreement"]), fmt(v["after_review_agreement"]),
                     fmt(v["model_yes_right"]) if v["model_yes_right"] else "-", fmt(v["model_no_right"]) if v["model_no_right"] else "-",
                     v["hand_share"], v["model_share"]))


if __name__ == "__main__":
    main()

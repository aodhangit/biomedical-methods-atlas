#!/usr/bin/env python3
"""
Compares hand labels with the automated labels.

v4 validation set (default): the newest data/hand_labels_v4_*.csv, exported by hand_label_tool.html
for the 100 grants in data/validation_v4_set.csv. Reports agreement and Cohen's kappa separately for
  main label, live-animal use, AI/ML use and disease area,
lists every disagreement, and saves them to data/hand_vs_model_v4_disagreements.csv.

  python3 compare_hand.py
  python3 compare_hand.py --hand data/hand_labels_v4_<reviewer>.csv

Original 40-grant check (v1 label names, main label only):
  python3 compare_hand.py --hand data/hand_labels_done.csv [--labels data/labels_classify_sample_<model>_<ver>.csv]

Standard library only, no network.
"""
import argparse
import csv
import glob
import math
import os
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
LABELS = ["NON_ANIMAL", "ANIMAL_ONLY", "MIXED", "NEITHER"]
# the first hand-labeling page used the v1 button names; same meaning from v2 on
RENAME = {"NAM_PRIMARY": "NON_ANIMAL", "ANIMAL_PRIMARY": "ANIMAL_ONLY"}
ANIMAL = {"ANIMAL_ONLY", "MIXED"}
MODEL = "claude-haiku-5-5"
RUBRIC = "v4"


def read(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def kappa(pairs):
    """Cohen's kappa for (a, b) pairs, with an approximate 95% interval.
    Returns (agreement, kappa, (lo, hi)); kappa is None when chance agreement is 1."""
    n = len(pairs)
    po = sum(1 for a, b in pairs if a == b) / float(n)
    ca, cb = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / float(n * n)
    if pe >= 1:
        return po, None, (None, None)
    k = (po - pe) / (1 - pe)
    se = math.sqrt(po * (1 - po) / (n * (1 - pe) ** 2))
    return po, k, (max(-1.0, k - 1.96 * se), min(1.0, k + 1.96 * se))


def wilson(k, n, z=1.96):
    p = k / float(n)
    d = 1 + z * z / n
    mid, half = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, mid - half), min(1.0, mid + half)


def strength(k):
    """Landis and Koch's conventional wording."""
    if k is None:
        return "undefined"
    return ("poor" if k < 0 else "slight" if k <= .2 else "fair" if k <= .4 else "moderate" if k <= .6
            else "substantial" if k <= .8 else "almost perfect")


def confusion(pairs, cats, rows_name="reviewer", cols_name="model"):
    w = max(13, max(len(c) for c in cats) + 2)
    print("  rows = %s, columns = %s" % (rows_name, cols_name))
    print("  " + " " * w + "".join(c[:11].rjust(12) for c in cats))
    for a in cats:
        print("  " + a.ljust(w) + "".join(str(sum(1 for x, y in pairs if x == a and y == b)).rjust(12) for b in cats))


def model_labels(ids):
    """Automated v4 labels for these grants: from the random-sample files (where the validation set was
    drawn), plus any second label from the keyword-matched files, which classified a few grants again."""
    sample, matched = {}, {}
    for kind, store in (("random_sample", sample), ("new_awards", matched)):
        for p in sorted(glob.glob(os.path.join(DATA, "labels_%s_fy*_%s_%s.csv" % (kind, MODEL, RUBRIC)))):
            for r in read(p):
                if r["appl_id"] in ids:
                    store[r["appl_id"]] = r
    return sample, matched


def v4_summary(hand_path):
    """Numbers the site reports: raw agreement (hand labels as first given) and, where the file has an
    adjudicated_label column, agreement after the project author re-reviewed each main-label disagreement
    (the blind labels are one consensus set from two people, one of them the project author; the
    re-review was done with the model's label in view)."""
    hand = [h for h in read(hand_path) if h.get("my_label")]
    model, _ = model_labels({h["appl_id"] for h in hand})
    rows = [(h, model[h["appl_id"]]) for h in hand if h["appl_id"] in model]
    animal = lambda l: "yes" if l in ANIMAL else "no"

    def block(pairs):
        po, k, ci = kappa(pairs)
        return {"agree": sum(1 for a, b in pairs if a == b), "n": len(pairs), "kappa": round(k, 2),
                "kappa_ci95": [round(ci[0], 2), round(ci[1], 2)]}
    raw = [(RENAME.get(h["my_label"], h["my_label"]), m["primary_label"]) for h, m in rows]
    out = {"n": len(rows), "hand_labels": "one consensus set from two people (one is the project author)",
           "raw": {"main_label": block(raw), "live_animals": block([(animal(a), animal(b)) for a, b in raw]),
                   "ai_ml": block([(h["uses_ai_ml"], m.get("uses_ai_ml", "")) for h, m in rows]),
                   "disease_area": block([(h["disease_area"], m.get("disease_area", "")) for h, m in rows])},
           "confusion": {x: {y: sum(1 for p, q in raw if p == x and q == y) for y in LABELS} for x in LABELS}}
    if rows and rows[0][0].get("adjudicated_label"):
        adj = [(h["adjudicated_label"], m["primary_label"]) for h, m in rows]
        out["after_review"] = {"main_label": block(adj), "live_animals": block([(animal(a), animal(b)) for a, b in adj]),
                               "reviewed": sum(1 for a, b in raw if a != b),
                               "changed_to_model": sum(1 for (a, b), (c, _) in zip(raw, adj) if a != b and c == b),
                               "changed_other": sum(1 for (a, b), (c, _) in zip(raw, adj) if a != b and c != a and c != b),
                               "kept": sum(1 for (a, b), (c, _) in zip(raw, adj) if a != b and c == a)}
    return out


def v4(hand_path):
    hand = [h for h in read(hand_path) if h.get("my_label")]
    titles = {r["appl_id"]: r["title"] for r in read(os.path.join(DATA, "validation_v4_set.csv"))}
    model, second = model_labels({h["appl_id"] for h in hand})
    rows = [(h, model[h["appl_id"]]) for h in hand if h["appl_id"] in model]
    n = len(rows)
    print("Hand labels:  %s (%d grants, reviewer %s)" % (os.path.relpath(hand_path, HERE), len(hand),
                                                          ", ".join(sorted({h["reviewer"] for h in hand}))))
    print("Model labels: rubric %s, %s (random-sample label files)" % (RUBRIC, MODEL))
    if n < len(hand):
        print("  %d hand-labeled grants have no model label" % (len(hand) - n))

    fields = [
        ("Main label", lambda h: RENAME.get(h["my_label"], h["my_label"]), lambda m: m["primary_label"]),
        ("Live animals (yes/no)", lambda h: "yes" if RENAME.get(h["my_label"], h["my_label"]) in ANIMAL else "no",
         lambda m: "yes" if m["primary_label"] in ANIMAL else "no"),
        ("AI/ML use", lambda h: h["uses_ai_ml"] or "blank", lambda m: m.get("uses_ai_ml") or "blank"),
        ("Disease area", lambda h: h["disease_area"] or "blank", lambda m: m.get("disease_area") or "blank"),
    ]
    print("\n%-24s %10s %15s %8s %16s  %s" % ("Field", "agree", "95% CI", "kappa", "kappa 95% CI", "strength"))
    results, dis = {}, []
    for name, fh, fm in fields:
        pairs = [(fh(h), fm(m)) for h, m in rows]
        same = sum(1 for a, b in pairs if a == b)
        po, k, (lo, hi) = kappa(pairs)
        clo, chi = wilson(same, n)
        results[name] = pairs
        print("%-24s %4d/%-3d %3.0f%%  %3.0f-%3.0f%% %8s %16s  %s" % (
            name, same, n, 100 * po, 100 * clo, 100 * chi, "%.2f" % k if k is not None else "-",
            "%.2f to %.2f" % (lo, hi) if k is not None else "-", strength(k)))
        for (a, b), (h, m) in zip(pairs, rows):
            if a != b:
                dis.append((name, h, m, a, b))

    print("\nMain label")
    confusion(results["Main label"], LABELS)
    ai = results["AI/ML use"]
    print("\nAI/ML use")
    confusion(ai, ["yes", "no", "unclear"])
    unclear = sum(1 for a, _ in ai if a == "unclear")
    if unclear:
        firm = [(a, b) for a, b in ai if a != "unclear"]
        po, k, _ = kappa(firm)
        print("  Leaving out the %d grants the hand labels marked 'unclear': %d/%d agree (%.0f%%), kappa %s"
              % (unclear, sum(1 for a, b in firm if a == b), len(firm), 100 * po, "%.2f" % k if k is not None else "-"))

    if second:
        both = [(model[i]["primary_label"], second[i]["primary_label"]) for i in second if i in model]
        print("\nModel consistency: %d of these grants were also classified in a keyword-matched file; "
              "the two runs gave the same main label for %d of them." % (len(both), sum(1 for a, b in both if a == b)))

    S = v4_summary(hand_path)
    if "after_review" in S:
        A = S["after_review"]
        print("\nAfter the project author's re-review of the %d main-label disagreements (adjudicated_label): %d changed to the model's label,"
              " %d to a third label, %d kept" % (A["reviewed"], A["changed_to_model"], A["changed_other"], A["kept"]))
        for key, name in (("main_label", "Main label"), ("live_animals", "Live animals (yes/no)")):
            b = A[key]
            print("  %-22s %d/%d (%.0f%%), kappa %.2f (%.2f to %.2f)" % (name, b["agree"], b["n"], 100.0 * b["agree"] / b["n"],
                                                                     b["kappa"], b["kappa_ci95"][0], b["kappa_ci95"][1]))
        print("  The re-review was done with the model's label and reason in view, so these figures lean optimistic;"
              " the raw figures above are the blind comparison.")

    out = os.path.join(DATA, "hand_vs_model_v4_disagreements.csv")
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["field", "appl_id", "title", "reviewer", "model", "reviewer_confidence", "reviewer_notes",
                    "model_main_label", "model_confidence", "model_reason", "adjudicated_label", "adjudication_note"])
        for name, h, m, a, b in dis:
            adj = h.get("adjudicated_label", "") if name in ("Main label", "Live animals (yes/no)") else ""
            if adj and name == "Live animals (yes/no)":
                adj = "yes" if adj in ANIMAL else "no"
            w.writerow([name, h["appl_id"], titles.get(h["appl_id"], m.get("title", "")), a, b, h.get("my_confidence", ""),
                        h.get("notes", ""), m["primary_label"], m.get("confidence", ""), m.get("reason", ""),
                        adj, h.get("adjudication_note", "") if adj else ""])
    print("\nDisagreements (%d)" % len(dis))
    for name, _, _ in fields:
        group = [d for d in dis if d[0] == name]
        if not group:
            continue
        print("\n  %s: %d" % (name, len(group)))
        for _, h, m, a, b in group:
            print("  - %s  %s" % (h["appl_id"], titles.get(h["appl_id"], "")[:88]))
            print("      reviewer: %s (%s)   model: %s (%s)" % (a, h.get("my_confidence", ""), b, m.get("confidence", "")))
            if name in ("Main label", "Live animals (yes/no)"):
                print("      model's reason: %s" % m.get("reason", "")[:220])
            if h.get("notes"):
                print("      your notes: %s" % h["notes"][:220])
    print("\nSaved to %s" % os.path.relpath(out, HERE))


def legacy(hand_path, labels_path):
    """The original 40-grant check against one label file."""
    if not labels_path:
        found = sorted(glob.glob(os.path.join(DATA, "labels_classify_sample_*_v*.csv")), key=os.path.getmtime)
        if not found:
            raise SystemExit("No label file found - run classify_grants.py first.")
        labels_path = found[-1]
    model = {r["appl_id"]: r for r in read(labels_path)}
    hand = [r for r in read(hand_path) if r["my_label"]]
    pairs = [(RENAME.get(h["my_label"], h["my_label"]), model[h["appl_id"]]) for h in hand if h["appl_id"] in model]
    lab = [(a, c["primary_label"]) for a, c in pairs]
    n = len(lab)
    po, k, _ = kappa(lab)
    pa, ka, _ = kappa([(a in ANIMAL, b in ANIMAL) for a, b in lab])
    print("Model labels: %s\nCompared %d grants (%d have no model label)\n" % (os.path.basename(labels_path), n, len(hand) - n))
    print("Same label:              %d / %d  (%.0f%%), kappa %.2f" % (round(po * n), n, 100 * po, k))
    print("Same on 'live animals?': %d / %d  (%.0f%%), kappa %s\n" % (round(pa * n), n, 100 * pa, "%.2f" % ka if ka is not None else "-"))
    confusion(lab, LABELS)
    hand_by_id = {h["appl_id"]: h for h in hand}
    dis = [(a, c) for a, c in pairs if a != c["primary_label"]]
    out = os.path.join(DATA, "hand_vs_claude_disagreements.csv")
    with open(out, "w", newline="") as f:   # same columns as before the v4 version of this script
        w = csv.writer(f)
        w.writerow(["appl_id", "title", "you", "your_confidence", "your_notes", "claude", "claude_confidence", "claude_reason"])
        for a, c in dis:
            h = hand_by_id[c["appl_id"]]
            w.writerow([c["appl_id"], c["title"], a, h.get("my_confidence", ""), h.get("notes", ""),
                        c["primary_label"], c.get("confidence", ""), c.get("reason", "")])
    for a, c in dis:
        print("\n- %s\n  you: %s | model: %s (%s)\n  model's reason: %s"
              % (c["title"][:100], a, c["primary_label"], c.get("confidence", ""), c.get("reason", "")))
    print("\nDisagreements saved to %s" % out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hand", default="", help="hand-label CSV (default: newest data/hand_labels_v4_*.csv)")
    ap.add_argument("--labels", default="", help="only for the original 40-grant sheet")
    args = ap.parse_args()
    hand = args.hand
    if not hand:
        found = sorted(glob.glob(os.path.join(DATA, "hand_labels_v4_*.csv")), key=os.path.getmtime)
        if not found:
            raise SystemExit("No data/hand_labels_v4_*.csv found.")
        hand = found[-1]
    hand = hand if os.path.isabs(hand) else os.path.join(HERE, hand)
    with open(hand, newline="") as f:
        cols = next(csv.reader(f))
    if "uses_ai_ml" in cols:
        v4(hand)
    else:
        legacy(hand, os.path.join(HERE, args.labels) if args.labels and not os.path.isabs(args.labels) else args.labels)


if __name__ == "__main__":
    main()

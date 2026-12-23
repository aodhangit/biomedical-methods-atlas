#!/usr/bin/env python3
"""
Check the site against the data. Standard library only, offline. Exit code 1 on any failure.
  python3 tools/check_numbers.py

1. Every yearly count in results/summary.json equals a fresh count from data/ (written separately from analyze.py).
2. The explorer files hold exactly the same grants and labels.
3. Sentences fixed in the page text still match the data (direction of each change, years, lab re-check counts).
4. The README's numbers equal the summary's.
5. No file over 50 MB; every local link in docs/ resolves; banned words are absent from the page templates.
"""
import csv, glob, json, os, re, sys

csv.field_size_limit(10 ** 8)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = []


def check(ok, msg):
    print(("PASS " if ok else "FAIL ") + msg)
    if not ok:
        fails.append(msg)


S = json.load(open(os.path.join(ROOT, "results", "summary.json")))
OTHER = {"VA", "FDA", "NIOSH", "CDC", "AHRQ", "HRSA", "SAMHSA", "ACF", "IHS", "EPA", "NSF", "NCCDPHP", "NCIPC", "NCHHSTP",
         "NCIRD", "NCEZID", "NCEH", "NCBDDD", "NCHS", "ATSDR", "GHC", "CGH", "CSELS", "OPHPR", "ONDIEH", "OID", "OSTLTS",
         "NCPDCID", "NCZVED", "COTPER"}

# 1. fresh count
labels = {}
for run in ("new_awards", "random_sample", "all_awards"):
    for f in sorted(glob.glob(os.path.join(ROOT, "data", "labels_%s_fy*_claude-haiku-5-5_v4.csv" % run))):
        with open(f, newline="") as fh:
            for r in csv.DictReader(fh):
                labels[r["appl_id"]] = (r["primary_label"], r["other_methods"])
fresh, ids = {}, {}
for y in S["years"]:
    n = k_an = k_lab = total = 0
    ids[y] = set()
    with open(os.path.join(ROOT, "data", "awards", "new_awards_fy%d.csv" % y), newline="") as fh:
        for r in csv.DictReader(fh):
            if r["institute"] in OTHER or r["core_project_num"].startswith("Z"):
                continue
            total += 1; ids[y].add(r["appl_id"])
            if r["appl_id"] in labels:
                p, m = labels[r["appl_id"]]
                n += 1; k_an += p in ("MIXED", "ANIMAL_ONLY")
                k_lab += any(x in m.split(";") for x in ("organoid", "organ_chip", "ipsc", "engineered_tissue"))
    fresh[y] = (total, n, k_an, k_lab)
bad = [y for y in S["years"] if fresh[y] != (S["by_year"][str(y)]["grants"], S["by_year"][str(y)]["labeled"],
       S["by_year"][str(y)]["live_animals"]["k"], S["by_year"][str(y)]["lab_based"]["k"])]
check(not bad, "yearly counts equal a fresh count in all %d years %s" % (len(S["years"]), bad))
check(sum(v[0] for v in fresh.values()) == S["total_grants"] and sum(v[1] for v in fresh.values()) == S["total_labeled"],
      "totals: %d grants, %d labeled" % (S["total_grants"], S["total_labeled"]))
for y in S["years"]:
    v = S["by_year"][str(y)]
    for k in ("live_animals", "lab_based"):
        if abs(v[k]["pct"] - 100 * v[k]["k"] / v[k]["n"]) > 0.005:
            bad.append((y, k))
check(not bad, "every share equals its count divided by labeled grants")

# 2. explorer files (grants_newest.json: newest year and lookup tables; grants_older.json: the other years)
bad = []
dn = json.load(open(os.path.join(ROOT, "docs", "data", "grants_newest.json")))
do = json.load(open(os.path.join(ROOT, "docs", "data", "grants_older.json")))
cols = {k: dn["rows"][k] + do["rows"][k] for k in dn["rows"]}
if len({len(v) for v in cols.values()}) != 1:
    bad.append("columns differ in length")
for y in S["years"]:
    idx = [i for i, f in enumerate(cols["fy"]) if f == y]
    got = (len(idx), sum(1 for i in idx if cols["an"][i] is not None), sum(1 for i in idx if cols["an"][i] == 1),
           sum(1 for i in idx if cols["lab"][i]))
    if got != fresh[y] or {str(cols["id"][i]) for i in idx} != ids[y]:
        bad.append((y, got, fresh[y]))
if set(cols["fy"][:len(dn["rows"]["fy"])]) != {S["years"][-1]}:
    bad.append("grants_newest.json is not only the newest year")
check(not bad, "explorer files hold the same grants, labels and counts as the summary %s" % bad)

# 3. fixed sentences
c = S["change"]
check(S["years"][0] == 2018 and S["years"][-1] == 2026, "years in the page text (2018, 2026) match the data")
check(c["live_animals_2018_2026"]["clear"] == "no clear change", "live animals 2018-2026: 'no clear change' is right")
check(c["lab_based_2018_2026"]["clear"] == "up", "lab-grown models 2018-2026: 'rose' is right")
check(c["live_animals_2024_2026"]["clear"] == "up" and S["live_animals_range"]["min_year"] == 2024,
      "live animals: 'from 2024, the lowest year, ... rose' is right")
L = S["check_lab_based"]; conf = (L["early"]["confirmed"]["k"] + L["recent"]["confirmed"]["k"]) / L["drawn_lab"]
nheld = L["drawn_lab"] - L["early"]["confirmed"]["k"] - L["recent"]["confirmed"]["k"]
check(nheld == 9 and L["drawn_lab"] == 40, "'9 of the 40 labels didn't hold up' is right (%d of %d, unweighted)" % (nheld, L["drawn_lab"]))
check(L["second_reading_total"] == L["drawn_lab"] + L["not_lab_checked"] + L["other_marked"],
      "second reading: %d = %d + %d + %d" % (L["second_reading_total"], L["drawn_lab"], L["not_lab_checked"], L["other_marked"]))
check(S["check_live_animals"]["model_yes_hand_no"] > S["check_live_animals"]["model_no_hand_yes"],
      "'the software may count live-animal use a little too often' is right")

# 4. README numbers
R = open(os.path.join(ROOT, "README.md")).read()
f1 = lambda v: "%.1f" % v
want = [f1(S["by_year"]["2018"]["live_animals"]["pct"]) + "%", f1(S["by_year"]["2026"]["live_animals"]["pct"]) + "%",
        f1(S["by_year"]["2018"]["lab_based"]["pct"]) + "%", f1(S["by_year"]["2026"]["lab_based"]["pct"]) + "%",
        "−" + f1(-c["live_animals_2018_2026"]["points"]), "−" + f1(-c["live_animals_2018_2026"]["ci"][0]),
        "+" + f1(c["live_animals_2018_2026"]["ci"][1]), f1(S["live_animals_range"]["min"]) + "%",
        f1(c["live_animals_2024_2026"]["points"]), "+" + f1(c["live_animals_2024_2026"]["ci"][0]),
        "+" + f1(c["live_animals_2024_2026"]["ci"][1]), f1(c["lab_based_2018_2026"]["points"]),
        "+" + f1(c["lab_based_2018_2026"]["ci"][0]), "+" + f1(c["lab_based_2018_2026"]["ci"][1]),
        "{:,}".format(S["total_grants"]), "{:,}".format(S["total_labeled"]),
        "%d of 100 grants before" % S["check_live_animals"]["blind"], "%d of 100 after" % S["check_live_animals"]["after"],
        "on %d grants" % S["check_live_animals"]["model_yes_hand_no"], "missed %d" % S["check_live_animals"]["model_no_hand_yes"],
        "%d of the 100" % S["check_live_animals"]["outside_group"],
        "%d of 20 early" % L["early"]["confirmed"]["k"], "%d of 20 recent" % L["recent"]["confirmed"]["k"],
        "the %d of those %d" % (L["judged_by_hand"], L["drawn_lab"]), "%d were grants the software" % L["not_lab_checked"],
        "%d grants have" % (S["total_grants"] - S["total_labeled"]), "%d of the %d grants with this label" % (nheld, L["drawn_lab"]),
        "looked at %d grants" % L["second_reading_total"], "The other %d were" % L["other_marked"],
        "Differences are calculated before rounding.",
        f1(S["by_year"]["2018"]["ai"]["pct"]) + "% in 2018", f1(S["by_year"]["2026"]["ai"]["pct"]) + "% in 2026",
        "up %s points (+%s to +%s)" % (f1(c["ai_2018_2026"]["points"]), f1(c["ai_2018_2026"]["ci"][0]), f1(c["ai_2018_2026"]["ci"][1])),
        "%d of 30 early" % S["check_ai_periods"]["early"]["confirmed"]["k"], "%d of 30 recent" % S["check_ai_periods"]["recent"]["confirmed"]["k"],
        "the %d where" % S["check_ai_periods"]["judged_by_hand"],
        "about %s%%" % f1(S["check_ai_periods"]["corrected_share"]["early"]["pct"]),
        "up %s points (95%% interval +%s to +%s)" % (f1(S["check_ai_periods"]["corrected_change"]["points"]),
            f1(S["check_ai_periods"]["corrected_change"]["ci"][0]), f1(S["check_ai_periods"]["corrected_change"]["ci"][1])),
        "%d of 30 grants labeled AI" % S["check_ai"]["confirmed"]]
missing = [w for w in want if w not in R]
check(not missing, "README numbers equal the summary (%d checked) %s" % (len(want), missing))

# 5. files, links, words
big = [os.path.relpath(os.path.join(d, f), ROOT) for d, _, fs in os.walk(ROOT) if "/.git" not in d
       for f in fs if os.path.getsize(os.path.join(d, f)) > 50 * 1024 * 1024]
check(not big, "no file over 50 MB %s" % big)
bad = []
for f in ("index.html", "brief.html", "explorer.html"):
    t = open(os.path.join(ROOT, "docs", f)).read()
    for u in re.findall(r'(?:href|src)="(?![a-z]+:)([^"#?]+)', t):
        if not os.path.exists(os.path.join(ROOT, "docs", u)):
            bad.append("%s -> %s" % (f, u))
check(not bad, "every local link in the pages resolves %s" % bad)
BANNED = r"\b(awards?|leverage|insights?|landscape|comprehensive|unlock|dive|shift toward|pipeline|census|NAMs Index|in silico|tracker)\b"
bad = []
for f in glob.glob(os.path.join(ROOT, "docs", "*_template.html")):
    t = re.sub(r"<(script|style)\b.*?</\1>", "", open(f).read(), flags=re.S | re.I) if f.endswith(".html") else ""
    t = re.sub(r"<[^>]+>", " ", t).replace("biomedical-methods-atlas", "")
    bad += ["%s: %s" % (os.path.basename(f), m.group(0)) for m in re.finditer(BANNED, t, re.I)]
check(not bad, "no banned words in page text %s" % bad)
print("\n" + ("ALL CHECKS PASSED" if not fails else "%d CHECK(S) FAILED" % len(fails)))
sys.exit(1 if fails else 0)


#!/usr/bin/env python3
"""
Build every number on the site, offline, from the files in data/. Standard library only.

  python3 analyze.py

Reads   data/awards/new_awards_fy<YEAR>.csv   every new NIH RePORTER grant (award type 1, no sub-projects), no abstracts
        data/labels_*_claude-haiku-5-5_v4.csv  rubric v4 labels (matched, random-sample and all-grants runs; later wins)
        data/hand_labels_v4_two_people.csv     the 100-grant blind check
        results/ai2_judged_scored.json         lab-based re-check (score_ai2_judged.py)
        data/hand_ai_owner.csv                 the 60-grant blind check of the AI label
Writes  results/summary.json                   every number the pages show
        docs/data/grants_newest.json            the explorer's grants for the newest fiscal year, plus lookup tables
        docs/data/grants_older.json             the explorer's grants for the other fiscal years
        docs/index.html, brief.html, explorer.html   from docs/*_template.html (__DATA__ and {{...}} filled in)

Group: new NIH grants to outside researchers (extramural), fiscal years 2018-2026. Left out: NIH's own labs
(intramural, core project number starting with Z, including the Clinical Center) and other agencies that report to
RePORTER (VA, FDA, AHRQ, CDC centers and others; NON_NIH below).
Measures (rubric v4 labels, unchanged):
  live animals   primary_label is MIXED or ANIMAL_ONLY (the planned work uses live non-human vertebrates)
  lab-based      other_methods names organoid, organ_chip, ipsc or engineered_tissue
"""
import csv, glob, json, math, os, re, sys

csv.field_size_limit(10 ** 8)
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
DOCS = os.path.join(HERE, "docs")
YEARS = list(range(2018, 2027))
RUBRIC = "v4"
COLLECTED = "2026-12-22"          # date the grant lists were pulled from NIH RePORTER
SITE = "https://biomethodsatlas.org/"
REPO = "https://github.com/aodhangit/biomedical-methods-atlas"
ANIMAL = {"ANIMAL_ONLY", "MIXED"}
HAND_RENAME = {"NAM_PRIMARY": "NON_ANIMAL", "ANIMAL_PRIMARY": "ANIMAL_ONLY"}
LAB = ["organoid", "organ_chip", "ipsc", "engineered_tissue"]
LAB_NAMES = {"organoid": "organoids", "organ_chip": "organ chips", "ipsc": "iPSC-derived cells",
             "engineered_tissue": "engineered tissue"}
ANIMAL_TYPES = ["mouse", "rat", "zebrafish", "nonhuman_primate", "other"]   # any other value named (rabbit, dog...) counts as "other"
STATES = {"AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
          "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia", "HI": "Hawaii",
          "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
          "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi",
          "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey",
          "NM": "New Mexico", "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
          "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
          "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
          "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming", "PR": "Puerto Rico", "GU": "Guam",
          "VI": "U.S. Virgin Islands", "AS": "American Samoa", "MP": "Northern Mariana Islands", "FM": "Micronesia",
          "MH": "Marshall Islands", "PW": "Palau"}
NON_NIH = {"VA", "FDA", "NIOSH", "CDC", "AHRQ", "HRSA", "SAMHSA", "ACF", "IHS", "EPA", "NSF",
           "NCCDPHP", "NCIPC", "NCHHSTP", "NCIRD", "NCEZID", "NCEH", "NCBDDD", "NCHS", "ATSDR", "GHC", "CGH",
           "CSELS", "OPHPR", "ONDIEH", "OID", "OSTLTS", "NCPDCID", "NCZVED", "COTPER"}
DISEASE_AREAS = {"cancer": "Cancer", "neuroscience_mental_health": "Neuroscience and mental health",
                 "aging_neurodegeneration": "Aging and neurodegeneration",
                 "infectious_disease_immunology": "Infectious disease and immunology",
                 "cardiovascular_lung_blood": "Heart, lung and blood",
                 "metabolic_kidney_digestive": "Metabolic, kidney and digestive",
                 "reproductive_child_health": "Reproductive and child health", "eye_ear_dental": "Eye, ear and dental",
                 "musculoskeletal_skin": "Muscle, bone and skin", "substance_use": "Substance use",
                 "environmental_health": "Environmental health", "genetics_basic_biology": "Genetics and basic biology",
                 "other": "Other"}
SMALL_WORDS = {"of", "at", "and", "the", "in", "for", "on", "de", "la", "y"}
KEEP_UPPER = {"NIH", "UCLA", "UCSF", "MIT", "USA", "LLC", "INC", "VA", "CUNY", "SUNY", "UT", "II", "III", "LSU", "UAB"}
IC_NAMES = {
    "NCI": "National Cancer Institute", "NHLBI": "National Heart, Lung, and Blood Institute",
    "NIAID": "National Institute of Allergy and Infectious Diseases",
    "NINDS": "National Institute of Neurological Disorders and Stroke", "NIA": "National Institute on Aging",
    "NIDDK": "National Institute of Diabetes and Digestive and Kidney Diseases",
    "NICHD": "National Institute of Child Health and Human Development", "NEI": "National Eye Institute",
    "NIGMS": "National Institute of General Medical Sciences", "NIMH": "National Institute of Mental Health",
    "NIDA": "National Institute on Drug Abuse", "NIAAA": "National Institute on Alcohol Abuse and Alcoholism",
    "NIAMS": "National Institute of Arthritis and Musculoskeletal and Skin Diseases",
    "NIDCR": "National Institute of Dental and Craniofacial Research",
    "NIDCD": "National Institute on Deafness and Other Communication Disorders",
    "NIEHS": "National Institute of Environmental Health Sciences",
    "NIBIB": "National Institute of Biomedical Imaging and Bioengineering",
    "NHGRI": "National Human Genome Research Institute",
    "NCATS": "National Center for Advancing Translational Sciences",
    "NCCIH": "National Center for Complementary and Integrative Health", "NLM": "National Library of Medicine",
    "NIMHD": "National Institute on Minority Health and Health Disparities", "FIC": "Fogarty International Center",
    "NINR": "National Institute of Nursing Research", "OD": "NIH Office of the Director",
    "CLC": "NIH Clinical Center", "VA": "Department of Veterans Affairs", "FDA": "Food and Drug Administration",
    "NIOSH": "National Institute for Occupational Safety and Health (CDC)",
}

DISEASE_FIX = {
    "mental_health": "neuroscience_mental_health", "mental_health_or_other_best_fit": "neuroscience_mental_health",
    "cognitive_or_neuro_placeholder": "neuroscience_mental_health", "chronic_pain_neuroscience": "neuroscience_mental_health",
    "chronic_pain_depression": "neuroscience_mental_health", "chronic pain": "neuroscience_mental_health",
    "pain": "neuroscience_mental_health",
    "chronic pain with psychological comorbidity (closest fit: neuroscience_mental_health)": "neuroscience_mental_health",
    "chronic pain in older adults is best fit under neuroscience_mental_health, but given the pain focus and "
    "psychiatric outcomes, neuroscience_mental_health is the closest single category": "neuroscience_mental_health",
    "cognitive_neuro_aging": "aging_neurodegeneration", "cognitive_dementia": "aging_neurodegeneration",
    "neurodegeneration_placeholder": "aging_neurodegeneration",
    "immune": "infectious_disease_immunology", "immunology": "infectious_disease_immunology",
    "immune_deficiency": "infectious_disease_immunology", "immunology_placeholder": "infectious_disease_immunology",
    "inflammation_immunology_other": "infectious_disease_immunology", "sepsis": "infectious_disease_immunology",
    "cancer_placeholder": "cancer",
    "kidney": "metabolic_kidney_digestive", "kidney_related_other": "metabolic_kidney_digestive",
    "respiratory": "cardiovascular_lung_blood", "cystic_fibrosis_placeholder": "cardiovascular_lung_blood",
    "cancer_or_infectious": "other", "injury_violence_prevention": "other", "sleep_disorder_not_listed": "other",
    "sleep_health_disparities": "other",
}


def is_nih_extramural(r):
    """NIH grants to outside researchers: not another agency, not NIH's own labs (core project number Z...)."""
    return r.get("institute") not in NON_NIH and not (r.get("core_project_num") or "").startswith("Z")


def clean_disease(v):
    """Off-list disease_area values (about 40 grants) mapped at read time; the label files are unchanged."""
    v = (v or "").strip()
    return v if v in DISEASE_AREAS else DISEASE_FIX.get(v, "other")


def nice_org(name):
    out = []
    for i, w in enumerate(re.split(r"(\s+|-|/)", name.lower())):
        if w.upper() in KEEP_UPPER or w.upper() in IC_NAMES:
            out.append(w.upper())
        elif i and w in SMALL_WORDS:
            out.append(w)
        else:
            out.append(w[:1].upper() + w[1:])
    return "".join(out)


def wilson(k, n, z=1.96):
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(100 * max(0.0, c - h), 6), round(100 * min(1.0, c + h), 6)]


def share(k, n):
    return {"k": k, "n": n, "pct": round(100 * k / n, 6), "ci": wilson(k, n)}   # full precision: rounded once, for display


def change(k1, n1, k2, n2, z=1.96):
    """Change in percentage points from share 1 to share 2, with a 95% (Wald) interval."""
    p1, p2 = k1 / n1, k2 / n2
    se = math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    d = p2 - p1
    lo, hi = d - z * se, d + z * se
    return {"points": round(100 * d, 6), "ci": [round(100 * lo, 6), round(100 * hi, 6)],
            "clear": "up" if lo > 0 else "down" if hi < 0 else "no clear change"}


def model_labels():
    out = {}
    for pat in ("labels_new_awards_fy*", "labels_random_sample_fy*", "labels_all_awards_fy*"):   # later wins
        for f in sorted(glob.glob(os.path.join(DATA, pat + "_claude-haiku-5-5_v4.csv"))):
            with open(f, newline="") as fh:
                for r in csv.DictReader(fh):
                    out[r["appl_id"]] = r
    return out


def uses_animals(lab):
    return lab["primary_label"] in ANIMAL


def lab_methods(lab):
    m = set((lab.get("other_methods") or "").split(";"))
    return [x for x in LAB if x in m]


def main():
    L = model_labels()
    grants = {y: [] for y in YEARS}
    all_new = {y: 0 for y in YEARS}
    for y in YEARS:
        with open(os.path.join(DATA, "awards", "new_awards_fy%d.csv" % y), newline="") as fh:
            for r in csv.DictReader(fh):
                all_new[y] += 1
                if is_nih_extramural(r):
                    grants[y].append(r)

    years = {}
    for y in YEARS:
        lab_rows = [L[r["appl_id"]] for r in grants[y] if r["appl_id"] in L]
        n = len(lab_rows)
        a = sum(map(uses_animals, lab_rows))
        lb = sum(1 for x in lab_rows if lab_methods(x))
        ai = sum(1 for x in lab_rows if x["uses_ai_ml"] == "yes")   # "unclear" counts as not AI
        years[y] = {"grants": len(grants[y]), "labeled": n, "all_new_grants_in_reporter": all_new[y],
                    "live_animals": share(a, n), "lab_based": share(lb, n), "ai": share(ai, n),
                    "lab_methods": {m: sum(1 for x in lab_rows if m in lab_methods(x)) for m in LAB}}
    y0, yn = YEARS[0], YEARS[-1]

    def ch(key, a, b):
        return change(years[a][key]["k"], years[a][key]["n"], years[b][key]["k"], years[b][key]["n"])
    an_pct = {y: years[y]["live_animals"]["pct"] for y in YEARS}
    summary = {
        "collected": COLLECTED, "rubric": RUBRIC, "site": SITE, "repo": REPO, "years": YEARS,
        "group": "New NIH grants to outside researchers (extramural), fiscal years %d-%d" % (y0, yn),
        "total_grants": sum(v["grants"] for v in years.values()),
        "total_labeled": sum(v["labeled"] for v in years.values()),
        "by_year": years,
        "change": {"live_animals_%d_%d" % (y0, yn): ch("live_animals", y0, yn),
                   "live_animals_2024_%d" % yn: ch("live_animals", 2024, yn),
                   "lab_based_%d_%d" % (y0, yn): ch("lab_based", y0, yn),
                   "ai_%d_%d" % (y0, yn): ch("ai", y0, yn)},
        "live_animals_range": {"min": min(an_pct.values()), "min_year": min(an_pct, key=an_pct.get),
                               "max": max(an_pct.values()), "max_year": max(an_pct, key=an_pct.get)},
    }

    # The 100-grant check: live animals yes/no, blind and after the author's review of disagreements
    hand = list(csv.DictReader(open(os.path.join(DATA, "hand_labels_v4_two_people.csv"), newline="")))
    v = {"n": 0, "blind": 0, "after": 0, "model_yes": 0, "model_yes_hand_no": 0, "model_no_hand_yes": 0,
         "hand_yes": 0}
    for h in hand:
        m = uses_animals(L[h["appl_id"]])
        hb = HAND_RENAME.get(h["my_label"], h["my_label"]) in ANIMAL
        ha = HAND_RENAME.get(h["adjudicated_label"] or h["my_label"], h["adjudicated_label"] or h["my_label"]) in ANIMAL
        v["n"] += 1; v["blind"] += hb == m; v["after"] += ha == m; v["model_yes"] += m; v["hand_yes"] += hb
        v["model_yes_hand_no"] += m and not hb; v["model_no_hand_yes"] += hb and not m
    in_group = {r["appl_id"] for y in YEARS for r in grants[y]}
    summary["check_disease"] = {"n": len(hand), "match": sum(clean_disease(h["disease_area"]) == clean_disease(L[h["appl_id"]]["disease_area"])
                                                            for h in hand)}
    v["outside_group"] = sum(1 for h in hand if h["appl_id"] not in in_group)
    summary["check_live_animals"] = {**v, "blind_share": share(v["blind"], v["n"]),
                                     "after_share": share(v["after"], v["n"])}
    # Lab-based re-check (results/ai2_judged_scored.json, written by score_ai2_judged.py)
    j = json.load(open(os.path.join(HERE, "results", "ai2_judged_scored.json")))
    summary["check_lab_based"] = {p: {"confirmed": j["periods"][p]["lab"]["model_yes_right"],
                                      "not_lab_found": j["periods"][p]["lab"]["model_no_right"]} for p in ("early", "recent")}
    dis = list(csv.DictReader(open(os.path.join(DATA, "ai2_disagreements.csv"), newline="")))
    summary["check_lab_based"]["judged_by_hand"] = sum(1 for r in dis if r["question"] == "lab-based")
    summary["check_lab_based"]["drawn_lab"] = sum(summary["check_lab_based"][p]["confirmed"]["n"] for p in ("early", "recent"))
    summary["check_lab_based"]["not_lab_checked"] = sum(summary["check_lab_based"][p]["not_lab_found"]["n"] for p in ("early", "recent"))
    key = list(csv.DictReader(open(os.path.join(DATA, "ai2_key.csv"), newline="")))
    summary["check_lab_based"]["second_reading_total"] = len(key)
    summary["check_lab_based"]["other_marked"] = sum(1 for r in key if r["group"] != "LAB" and r["appl_id"] in L and lab_methods(L[r["appl_id"]]))
    summary["check_lab_based"]["not_lab_found_any"] = sum(summary["check_lab_based"][p]["not_lab_found"]["n"] - summary["check_lab_based"][p]["not_lab_found"]["k"] for p in ("early", "recent"))

    # The 60-grant blind check of the AI label: 30 the software marked AI, 30 it did not
    ha = list(csv.DictReader(open(os.path.join(DATA, "hand_ai_owner.csv"), newline="")))
    yes = [h for h in ha if L[h["appl_id"]]["uses_ai_ml"] == "yes"]
    rest = [h for h in ha if L[h["appl_id"]]["uses_ai_ml"] != "yes"]
    summary["check_ai"] = {"marked": len(yes), "confirmed": sum(h["uses_ai"] == "yes" for h in yes),
                           "others": len(rest), "missed": sum(h["uses_ai"] == "yes" for h in rest)}

    # AI label in the second reading (same 200 grants as the lab-based re-check): 30 marked AI and 50 not, per period
    summary["check_ai_periods"] = {p: {"confirmed": j["periods"][p]["ai"]["model_yes_right"],
                                       "not_ai_found": j["periods"][p]["ai"]["model_no_right"]} for p in ("early", "recent")}
    summary["check_ai_periods"]["judged_by_hand"] = sum(1 for r in dis if r["question"] == "uses AI")
    ca = j["change_recent_minus_early"]["ai"]["corrected_points"]
    summary["check_ai_periods"]["corrected_change"] = {"points": ca[0], "ci": ca[1]}
    summary["check_ai_periods"]["corrected_share"] = {p: {"pct": j["periods"][p]["ai"]["corrected_share"][0],
                                                          "ci": j["periods"][p]["ai"]["corrected_share"][1]} for p in ("early", "recent")}

    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    json.dump(summary, open(os.path.join(HERE, "results", "summary.json"), "w"), indent=1)

    # Explorer data: two column files (newest year first, so it can show while the rest loads). No abstracts or notes.
    os.makedirs(os.path.join(DOCS, "data"), exist_ok=True)
    for f in glob.glob(os.path.join(DOCS, "data", "grants_fy*.json")):
        os.remove(f)
    dis_keys = list(DISEASE_AREAS)
    ics = sorted({r["institute"] for y in YEARS for r in grants[y]})
    sts = sorted({r["org_state"] for y in YEARS for r in grants[y]})
    orgs, oi = [], {}
    def cols(year_list):
        C = {k: [] for k in ("id", "core", "fy", "ic", "org", "st", "amt", "an", "at", "lab", "ai", "dis", "title")}
        for y in year_list:
            for r in sorted(grants[y], key=lambda r: (r.get("project_start_date") or "", r["appl_id"]), reverse=True):
                lab = L.get(r["appl_id"])
                org = nice_org(r["org"]) if r["org"] else ""
                if org not in oi:
                    oi[org] = len(orgs); orgs.append(org)
                C["id"].append(int(r["appl_id"])); C["core"].append(r["core_project_num"]); C["fy"].append(y)
                C["ic"].append(ics.index(r["institute"])); C["org"].append(oi[org]); C["st"].append(sts.index(r["org_state"]))
                C["amt"].append(int(float(r["award_amount"])) if r["award_amount"] else None)
                C["title"].append(r["title"]);
                if lab:
                    named = set((lab.get("animal_types") or "").split(";")) - {""}
                    at = sum(1 << i for i, t in enumerate(ANIMAL_TYPES)
                             if (t in named if t != "other" else bool(named - set(ANIMAL_TYPES[:4])))) if uses_animals(lab) else 0
                    C["an"].append(1 if uses_animals(lab) else 0); C["at"].append(at)
                    C["lab"].append(sum(1 << LAB.index(m) for m in lab_methods(lab)))
                    C["ai"].append({"yes": 1, "no": 0}.get(lab["uses_ai_ml"], 2))
                    C["dis"].append(dis_keys.index(clean_disease(lab["disease_area"])))
                else:
                    for k in ("an", "at", "lab", "ai", "dis"):
                        C[k].append(None)
        return C
    newest = cols([YEARS[-1]]); older = cols(YEARS[-2::-1])
    tables = {"years": YEARS, "ic": ics, "ic_names": [IC_NAMES.get(k, k) for k in ics], "st": sts,
              "st_names": [STATES.get(k, "Outside the US or not listed") if k else "Outside the US or not listed" for k in sts],
              "dis": [DISEASE_AREAS[k] for k in dis_keys], "dis_keys": dis_keys, "lab": [LAB_NAMES[m] for m in LAB],
              "animals": ["Mouse", "Rat", "Zebrafish", "Monkey or other primate", "Other vertebrate"]}
    json.dump({**tables, "orgs": orgs, "rows": newest}, open(os.path.join(DOCS, "data", "grants_newest.json"), "w"),
              separators=(",", ":"), ensure_ascii=False)
    json.dump({"rows": older}, open(os.path.join(DOCS, "data", "grants_older.json"), "w"), separators=(",", ":"), ensure_ascii=False)

    meta = {"lab": [LAB_NAMES[m] for m in LAB], "animal_types": ["mice", "rats", "zebrafish", "monkeys or other primates", "other vertebrates"],
            "disease": [DISEASE_AREAS[k] for k in dis_keys],
            "institutes": {k: IC_NAMES.get(k, k) for k in sorted({r["institute"] for y in YEARS for r in grants[y]})}}
    data = json.dumps({**summary, "meta": meta}, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
    d = COLLECTED.split("-")
    collected_text = "%d %s %s" % (int(d[2]), ["January", "February", "March", "April", "May", "June", "July", "August",
                                              "September", "October", "November", "December"][int(d[1]) - 1], d[0])
    for name in ("index", "brief", "explorer"):
        t = open(os.path.join(DOCS, name + "_template.html")).read()
        t = t.replace("__DATA__", data).replace("{{SITE}}", SITE).replace("{{REPO}}", REPO) \
             .replace("{{COLLECTED}}", collected_text).replace("{{N_GRANTS}}", "{:,}".format(summary["total_grants"]))
        left = re.findall(r"\{\{[A-Z_]+\}\}", t)
        if left:
            sys.exit("unknown placeholder in %s: %s" % (name, left))
        open(os.path.join(DOCS, name + ".html"), "w").write(t)
    print("grants %d, labeled %d; live animals %s%% -> %s%%; lab-based %s%% -> %s%%" % (
        summary["total_grants"], summary["total_labeled"], years[y0]["live_animals"]["pct"],
        years[yn]["live_animals"]["pct"], years[y0]["lab_based"]["pct"], years[yn]["lab_based"]["pct"]))


if __name__ == "__main__":
    main()

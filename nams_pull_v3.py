#!/usr/bin/env python3
"""
Biomedical Methods Atlas - step 5: full data pull
-------------------------------------
Adds to v2:
  1. Every year FY2018-FY2026 (matched grants), not just FY2024 and FY2026.
  2. NIH's own disease / spending categories (RCDC) and institution city/state,
     for the disease filter and the university leaderboard.
  3. A RANDOM SAMPLE of all new NIH awards each year (2,000 per year), so the
     findings no longer depend only on keyword-matched grants.

Run:   python3 nams_pull_v3.py            (about 10-15 minutes)
Update (used by update.sh): refresh only the matched grants and the new-award totals for some
years, leaving the random samples exactly as drawn:
       python3 nams_pull_v3.py --years 2026 --matched-only [--out DIR]
Every new award (free, resumable; writes data/all/, which git ignores):
       python3 nams_pull_v3.py --all-awards [--years ...] [--force]
Needs: Python 3.8+ only.
Output (in data/):
  new_awards_fy<YEAR>.csv      matched new awards, one file per year (overwrites v2 files
                               for 2024/2026 with the same grants plus new columns)
  random_sample_fy<YEAR>.csv   2,000 random new awards per year
  pull_v3_summary.json         counts and category coverage per year
"""
import argparse
import csv
import json
import os
import random
import re
import ssl
import sys
import time
import urllib.error
import urllib.request

API = "https://api.reporter.nih.gov/v2/projects/search"
YEARS = list(range(2018, 2027))
SAMPLE_PER_YEAR = 2000
SEED = 2027
SEARCH_FIELDS = "projecttitle,abstracttext"
PAGE = 500
OFFSET_CAP = 14500          # the API refuses offsets past ~15,000

NAM_TERMS = ["organoid", "organ-on-a-chip", "organ on a chip", "microphysiological",
             "in silico", "induced pluripotent stem cell", "iPSC-derived", "bioprinted",
             "tissue chip"]
ANIMAL_TERMS = ["mouse model", "murine model", "rat model", "nonhuman primate",
                "non-human primate", "zebrafish", "transgenic mice", "knockout mice"]

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "data")
FIELDS = ["ApplId", "ProjectNum", "CoreProjectNum", "FiscalYear", "AwardType",
          "ProjectTitle", "AbstractText", "AgencyIcAdmin", "AwardAmount",
          "Organization", "ProjectStartDate", "SpendingCategoriesDesc"]


def post(body, tries=5):
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(API, data=data, headers={
        "Content-Type": "application/json", "Accept": "application/json"})
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                result = json.load(resp)
            time.sleep(1.1)
            return result
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", errors="replace")[:400]
            if e.code in (429, 500, 502, 503, 504) and attempt < tries - 1:
                time.sleep(6 * (attempt + 1))
                continue
            sys.exit("\nAPI error %s: %s" % (e.code, msg))
        except urllib.error.URLError as e:
            reason = str(e.reason)
            if isinstance(e.reason, ssl.SSLError) or "CERTIFICATE" in reason.upper():
                sys.exit("\nSSL certificate error - run 'Install Certificates.command' "
                         "in Applications > Python 3.x, then rerun.")
            if attempt < tries - 1:
                time.sleep(6)
                continue
            sys.exit("\nNetwork error: %s" % reason)


def or_query(terms):
    return " OR ".join('"%s"' % t for t in terms)


def criteria(year, text=None):
    c = {"fiscal_years": [year], "exclude_subprojects": True, "award_types": ["1"]}
    if text:
        c["advanced_text_search"] = {"operator": "advanced", "search_field": SEARCH_FIELDS,
                                     "search_text": text}
    return c


def fetch_pages(crit, fields, order="asc"):
    """All results for crit, one direction; stops at the API's offset cap."""
    out, offset, total = [], 0, None
    while True:
        res = post({"criteria": crit, "include_fields": fields, "offset": offset, "limit": PAGE,
                    "sort_field": "appl_id", "sort_order": order})
        batch = res.get("results", []) or []
        total = int(res.get("meta", {}).get("total", 0))
        out.extend(batch)
        offset += PAGE
        if not batch or offset >= total or offset > OFFSET_CAP:
            return out, total


def fetch_all(crit, fields):
    """Gets past the 15,000 cap by reading from both ends (ascending, then descending)."""
    rows, total = fetch_pages(crit, fields, "asc")
    if len(rows) < total:
        more, _ = fetch_pages(crit, fields, "desc")
        seen = {r.get("appl_id") for r in rows}
        rows += [r for r in more if r.get("appl_id") not in seen]
    return rows, total


NAM_RE = re.compile(r"\b(" + "|".join(re.escape(t).replace(r"\-", r"[\s-]").replace(r"\ ", r"[\s-]")
                                       for t in NAM_TERMS) + r")s?\b", re.I)
ANIMAL_RE = re.compile(r"\b(" + "|".join(re.escape(t).replace(r"\-", r"[\s-]").replace(r"\ ", r"[\s-]")
                                          for t in ANIMAL_TERMS) + r")s?\b", re.I)


def flatten(p):
    title = p.get("project_title") or ""
    abstract = p.get("abstract_text") or ""
    n, a = bool(NAM_RE.search(title + " " + abstract)), bool(ANIMAL_RE.search(title + " " + abstract))
    ic = p.get("agency_ic_admin") or {}
    org = p.get("organization") or {}
    cats = p.get("spending_categories_desc") or ""
    if isinstance(cats, list):
        cats = ";".join(cats)
    return {
        "appl_id": p.get("appl_id"),
        "core_project_num": p.get("core_project_num") or p.get("project_num"),
        "fiscal_year": p.get("fiscal_year"),
        "award_type": p.get("award_type"),
        "institute": ic.get("abbreviation", "") if isinstance(ic, dict) else ic,
        "org": org.get("org_name", "") if isinstance(org, dict) else org,
        "org_city": org.get("org_city", "") if isinstance(org, dict) else "",
        "org_state": org.get("org_state", "") if isinstance(org, dict) else "",
        "org_country": org.get("org_country", "") if isinstance(org, dict) else "",
        "award_amount": p.get("award_amount"),
        "project_start_date": (p.get("project_start_date") or "")[:10],
        "spending_categories": cats.strip(),
        "keyword_label": "both" if n and a else "NAM only" if n else "animal only" if a else "neither",
        "title": title,
        "abstract": abstract,
    }


def keep_new_dedup(rows):
    seen, out = set(), []
    for r in rows:
        if str(r["award_type"]) != "1" or r["core_project_num"] in seen:
            continue
        seen.add(r["core_project_num"])
        out.append(r)
    return out


def write_csv(path, rows):
    if not rows:
        return
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def update_matched(years, out_dir):
    """Re-pull the matched new awards and the all-new-awards total for some years only.
    The random samples are not touched (re-drawing them would change which grants are sampled)."""
    os.makedirs(out_dir, exist_ok=True)
    summary_path = os.path.join(OUT_DIR, "pull_v3_summary.json")
    summary = json.load(open(summary_path)) if os.path.exists(summary_path) else {}
    for y in years:
        sys.stdout.write("  FY%d  matched ..." % y)
        sys.stdout.flush()
        raw, _ = fetch_all(criteria(y, or_query(NAM_TERMS + ANIMAL_TERMS)), FIELDS)
        matched = keep_new_dedup([flatten(p) for p in raw])
        write_csv(os.path.join(out_dir, "new_awards_fy%d.csv" % y), matched)
        total_new = int(post({"criteria": criteria(y), "include_fields": ["ApplId"], "offset": 0,
                              "limit": 1}).get("meta", {}).get("total", 0))
        old = summary.get(str(y), {})
        print(" %d (was %s) | all new awards %d (was %s)" % (len(matched), old.get("matched", "-"),
                                                            total_new, old.get("all_new_awards", "-")))
        entry = dict(old, matched=len(matched), all_new_awards=total_new,
                     updated=time.strftime("%Y-%m-%d"))
        if matched:
            entry["category_coverage_matched_pct"] = round(
                100.0 * sum(1 for r in matched if r["spending_categories"]) / len(matched), 1)
        summary[str(y)] = entry
    with open(os.path.join(out_dir, "pull_v3_summary.json"), "w") as f:
        json.dump(summary, f, indent=2)


def pull_all_awards(years, out_dir, force=False):
    """Every new award (type 1, no sub-projects), one file per year, for labeling the whole population.
    Free. Leaves the matched files, random samples and summary untouched.
    Resumable: a year whose file already exists is skipped unless force is set."""
    os.makedirs(out_dir, exist_ok=True)
    summary_path = os.path.join(OUT_DIR, "pull_v3_summary.json")
    summary = json.load(open(summary_path)) if os.path.exists(summary_path) else {}
    for y in years:
        path = os.path.join(out_dir, "all_awards_fy%d.csv" % y)
        if os.path.exists(path) and not force:
            print("  FY%d  already pulled (%s); skipped" % (y, os.path.relpath(path, HERE)))
            continue
        t0 = time.time()
        sys.stdout.write("  FY%d  all new awards ..." % y)
        sys.stdout.flush()
        raw, total = fetch_all(criteria(y), FIELDS)
        rows = keep_new_dedup([flatten(p) for p in raw])
        write_csv(path + ".tmp", rows)
        os.replace(path + ".tmp", path)
        expected = summary.get(str(y), {}).get("all_new_awards")
        print(" %d read of %d | %d after de-duplication (summary: %s)  (%.0fs)"
              % (len(raw), total, len(rows), expected, time.time() - t0))
        if len(raw) < total * 0.98:
            print("     note: only %d of %d awards could be read" % (len(raw), total))


def main():
    ap = argparse.ArgumentParser(description="Pull new NIH awards from RePORTER.")
    ap.add_argument("--years", type=int, nargs="+", help="only these fiscal years (needs --matched-only)")
    ap.add_argument("--matched-only", action="store_true",
                    help="refresh matched grants and totals; keep the random samples as drawn")
    ap.add_argument("--out", default=OUT_DIR, help="folder to write to (default: data/)")
    ap.add_argument("--all-awards", action="store_true",
                    help="pull every new award to data/all/all_awards_fy<YEAR>.csv")
    ap.add_argument("--force", action="store_true", help="with --all-awards: re-pull years already on disk")
    args = ap.parse_args()
    if args.all_awards:
        out = os.path.join(OUT_DIR, "all") if args.out == OUT_DIR else os.path.abspath(args.out)
        pull_all_awards(args.years or YEARS, out, args.force)
        return
    if args.matched_only:
        update_matched(args.years or YEARS, os.path.abspath(args.out))
        return
    if args.years or args.out != OUT_DIR:
        sys.exit("--years and --out only work with --matched-only: a full pull re-draws every random sample.")
    os.makedirs(OUT_DIR, exist_ok=True)
    rng = random.Random(SEED)
    summary = {}
    print("Biomedical Methods Atlas pull v3 - all years, disease categories, random sample (about 10-15 min)\n")
    for y in YEARS:
        t0 = time.time()
        sys.stdout.write("  FY%d  matched ..." % y)
        sys.stdout.flush()
        raw, _ = fetch_all(criteria(y, or_query(NAM_TERMS + ANIMAL_TERMS)), FIELDS)
        matched = keep_new_dedup([flatten(p) for p in raw])
        write_csv(os.path.join(OUT_DIR, "new_awards_fy%d.csv" % y), matched)

        sys.stdout.write(" %d | all new awards ..." % len(matched))
        sys.stdout.flush()
        ids, total_new = fetch_all(criteria(y), ["ApplId"])
        id_list = sorted({r.get("appl_id") for r in ids if r.get("appl_id")})
        pick = rng.sample(id_list, min(SAMPLE_PER_YEAR, len(id_list)))

        sys.stdout.write(" %d | sample ..." % total_new)
        sys.stdout.flush()
        sample_raw = []
        for i in range(0, len(pick), PAGE):
            chunk = pick[i:i + PAGE]
            res = post({"criteria": {"appl_ids": chunk}, "include_fields": FIELDS, "offset": 0, "limit": PAGE})
            sample_raw += res.get("results", []) or []
        sample = keep_new_dedup([flatten(p) for p in sample_raw])
        write_csv(os.path.join(OUT_DIR, "random_sample_fy%d.csv" % y), sample)

        cov = lambda rows: round(100.0 * sum(1 for r in rows if r["spending_categories"]) / len(rows), 1) if rows else 0
        summary[str(y)] = {"matched": len(matched), "all_new_awards": total_new, "ids_seen": len(id_list),
                           "sample_requested": len(pick), "sample_returned": len(sample),
                           "category_coverage_matched_pct": cov(matched), "category_coverage_sample_pct": cov(sample),
                           "updated": time.strftime("%Y-%m-%d")}
        print(" %d  (%.0fs)" % (len(sample), time.time() - t0))
        if len(id_list) < total_new * 0.98:
            print("     note: only %d of %d award IDs could be read" % (len(id_list), total_new))
        if len(sample_raw) < len(pick) * 0.95:
            print("     note: asked for %d sampled grants, got %d back" % (len(pick), len(sample_raw)))

    with open(os.path.join(OUT_DIR, "pull_v3_summary.json"), "w") as f:
        json.dump(summary, f, indent=2)

    print("\n=== RESULTS ===\n")
    print("%-6s %8s %10s %8s %14s" % ("FY", "matched", "all new", "sample", "NIH categories"))
    for y in YEARS:
        s = summary[str(y)]
        print("%-6d %8d %10d %8d %13.0f%%" % (y, s["matched"], s["all_new_awards"], s["sample_returned"],
                                              s["category_coverage_matched_pct"]))
    n_matched = sum(s["matched"] for s in summary.values())
    n_sample = sum(s["sample_returned"] for s in summary.values())
    print("\nGrants to classify: %d matched + %d random sample" % (n_matched, n_sample))
    print("Saved in: %s" % OUT_DIR)


if __name__ == "__main__":
    main()

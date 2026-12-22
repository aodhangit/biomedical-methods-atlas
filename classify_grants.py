#!/usr/bin/env python3
"""
Biomedical Methods Atlas - step 3: classify grants with Claude
--------------------------------------------------
Reads data/classify_sample.csv (or any CSV from nams_pull_v2.py) and asks Claude
to label each grant by its MAIN method, following RUBRIC.md.

Setup (once):
  Put your API key in a file called .env in this folder, one line:
      ANTHROPIC_API_KEY=sk-ant-...
  (.gitignore keeps that file off GitHub.)

Run:
  python3 classify_grants.py --limit 5        # test run on 5 grants first
  python3 classify_grants.py                  # the full sample
  python3 classify_grants.py --model claude-sonnet-5-5   # stronger, ~20x the cost
  python3 classify_grants.py --input data/new_awards_fy2026.csv
  python3 classify_grants.py --workers 2      # if you see lots of 'API busy' waits

It saves as it goes, so if it stops you can just run it again and it picks up
where it left off. Prints a running cost estimate.
"""
import argparse
import csv
import json
import os
import re
import ssl
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
import urllib.error
import urllib.request

API_URL = "https://api.anthropic.com/v1/messages"
HERE = os.path.dirname(os.path.abspath(__file__))

# USD per million tokens (input, output) - from Anthropic's pricing page, Dec 2026
PRICES = {
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-opus-5-5": (4.00, 20.00),
}

LABELS = ["NON_ANIMAL", "ANIMAL_ONLY", "MIXED", "NEITHER"]
RUBRIC_VERSION = "v4"
# Haiku 5.5 thinks before answering, and thinking counts toward this limit. At 1000,
# 528 of 39,406 batch replies (1.3%) were cut off on long abstracts. Only tokens used are billed.
MAX_TOKENS = 4000
OUT_FIELDS = ["appl_id", "core_project_num", "fiscal_year", "institute", "title",
              "keyword_label", "primary_label", "uses_live_animals",
              "other_methods", "animal_types", "uses_ai_ml", "ai_purpose", "disease_area",
              "confidence", "reason", "model"]


def label_row(obj, row, model):
    """One output row from a parsed reply and its input grant."""
    return {
        "appl_id": row["appl_id"],
        "core_project_num": row.get("core_project_num", ""),
        "fiscal_year": row.get("fiscal_year", ""),
        "institute": row.get("institute", ""),
        "title": row["title"],
        "keyword_label": row.get("keyword_label", ""),
        "primary_label": obj["primary_label"],
        "uses_live_animals": obj.get("uses_live_animals", ""),
        "other_methods": ";".join(obj.get("other_methods") or []),
        "animal_types": ";".join(obj.get("animal_types") or []),
        "uses_ai_ml": obj.get("uses_ai_ml", ""),
        "ai_purpose": ";".join(obj.get("ai_purpose") or []),
        "disease_area": obj.get("disease_area", ""),
        "confidence": obj.get("confidence", ""),
        "reason": obj.get("reason", ""),
        "model": model,
    }


def load_key():
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    env_path = os.path.join(HERE, ".env")
    if not key and os.path.exists(env_path):
        for line in open(env_path):
            if line.strip().startswith("ANTHROPIC_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not key:
        sys.exit("No API key found. Create a file called .env in this folder containing:\n"
                 "ANTHROPIC_API_KEY=your-key-here")
    return key


# Prompt caching: sends the prompt as two blocks, the fixed intro + rubric
# (cached) and the grant. The text the model sees is identical either way; a 5-grant test on 22 Dec 2026
# gave the same labels on all 30 fields with and without it. On for all_awards_* batches; NAMS_CACHE=1
# turns it on everywhere.
CACHE = os.environ.get("NAMS_CACHE") == "1"


def prompt_head(rubric):
    return ("You are labeling NIH grant abstracts for a research project on the shift from "
            "animal testing to New Approach Methodologies (NAMs).\n\n"
            "Follow this rubric exactly:\n\n<rubric>\n" + rubric + "\n</rubric>\n\n")


def prompt_content(rubric, row, cache=None):
    """The user message content: one string, or (cache on) two blocks with the rubric cached."""
    full = build_prompt(rubric, row)
    if not (CACHE if cache is None else cache):
        return full
    head = prompt_head(rubric)
    return [{"type": "text", "text": head, "cache_control": {"type": "ephemeral"}},
            {"type": "text", "text": full[len(head):]}]


def build_prompt(rubric, row):
    return (
        prompt_head(rubric) +
        "<grant>\nTitle: " + row["title"] + "\n\nAbstract: " + row["abstract"][:6000] +
        "\n</grant>\n\n"
        "Reply with ONLY a JSON object, no other text, with these keys:\n"
        '{"primary_label": one of ' + json.dumps(LABELS) + ', '
        '"uses_live_animals": "yes"|"no"|"unclear", '
        '"other_methods": [list], "animal_types": [list], '
        '"uses_ai_ml": "yes"|"no"|"unclear", "ai_purpose": [list], "disease_area": "one value", '
        '"confidence": "high"|"medium"|"low", '
        '"reason": "one sentence"}'
    )


def call_claude(key, model, prompt, tries=5):
    body = json.dumps({
        "model": model,
        "max_tokens": MAX_TOKENS,
        "messages": [{"role": "user", "content": prompt}],
    }).encode("utf-8")
    req = urllib.request.Request(API_URL, data=body, headers={
        "x-api-key": key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    })
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", errors="replace")[:400]
            if e.code in (429, 500, 502, 503, 529) and attempt < tries - 1:
                wait = 10 * (attempt + 1)
                print("   (API busy, waiting %ds)" % wait)
                time.sleep(wait)
                continue
            if e.code == 401:
                sys.exit("\nAPI key rejected (401). Check the key in your .env file.")
            if e.code == 400 and "credit" in msg.lower():
                sys.exit("\nOut of API credit - add credit on the Billing page in the Claude Console.")
            sys.exit("\nAPI error %s: %s" % (e.code, msg))
        except urllib.error.URLError as e:
            reason = str(e.reason)
            if isinstance(e.reason, ssl.SSLError) or "CERTIFICATE" in reason.upper():
                sys.exit("\nSSL certificate error - run 'Install Certificates.command' "
                         "in Applications > Python 3.x, then rerun.")
            if attempt < tries - 1:
                time.sleep(10)
                continue
            sys.exit("\nNetwork error: %s" % reason)


def parse_reply(resp):
    text = "".join(b.get("text", "") for b in resp.get("content", []) if b.get("type") == "text")
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if m:
        body = m.group(0)
    elif (resp.get("stop_reason") == "end_turn" and "{" in text and '"reason"' in text
          and text.rstrip().endswith('"')):
        # Haiku 5.5 sometimes ends a complete reply without the closing brace
        body = text[text.index("{"):].rstrip() + "}"
    else:
        return None
    try:
        obj = json.loads(body)
    except ValueError:
        # fallback: pull fields out one by one if the JSON is slightly malformed
        def grab(k):
            mm = re.search(r'"%s"\s*:\s*"([^"]*)"' % k, text)
            return mm.group(1) if mm else ""
        obj = {k: grab(k) for k in ("primary_label", "uses_live_animals", "uses_ai_ml",
                                    "disease_area", "confidence", "reason")}
        obj["reason"] = (obj["reason"] + " [parsed from malformed reply]").strip()
    if obj.get("primary_label") not in LABELS:
        return None
    return obj


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=os.path.join("data", "classify_sample.csv"))
    ap.add_argument("--model", default="claude-haiku-5-5")
    ap.add_argument("--limit", type=int, default=0, help="only label this many (for a test run)")
    ap.add_argument("--workers", type=int, default=4, help="grants labeled at the same time")
    args = ap.parse_args()

    in_path = os.path.join(HERE, args.input)
    base = os.path.splitext(os.path.basename(in_path))[0]
    out_path = os.path.join(HERE, "data", "labels_%s_%s_%s.csv" % (base, args.model, RUBRIC_VERSION))
    rubric = open(os.path.join(HERE, "RUBRIC.md")).read()
    key = load_key()

    rows = list(csv.DictReader(open(in_path, newline="")))
    done = set()
    if os.path.exists(out_path):
        done = {r["appl_id"] for r in csv.DictReader(open(out_path, newline=""))}
    todo = [r for r in rows if r["appl_id"] not in done]
    if args.limit:
        todo = todo[:args.limit]

    print("Model: %s | %d grants in file | %d already labeled | labeling %d now"
          % (args.model, len(rows), len(done), len(todo)))
    if not todo:
        print("Nothing to do.")
        return

    new_file = not os.path.exists(out_path)
    f = open(out_path, "a", newline="")
    w = csv.DictWriter(f, fieldnames=OUT_FIELDS)
    if new_file:
        w.writeheader()

    p_in, p_out = PRICES.get(args.model, (2.00, 10.00))
    stats = {"in": 0, "out": 0, "failed": 0}

    def handle(i, row, resp):
        usage = resp.get("usage", {})
        stats["in"] += usage.get("input_tokens", 0)
        stats["out"] += usage.get("output_tokens", 0)
        obj = parse_reply(resp)
        if obj is None:
            stats["failed"] += 1
            with open(os.path.join(HERE, "data", "failed_replies.log"), "a") as lf:
                raw = "".join(b.get("text", "") for b in resp.get("content", []) if b.get("type") == "text")
                lf.write("=== %s | stop_reason=%s\n%s\n\n" % (row["appl_id"], resp.get("stop_reason"), raw))
            print("  [%d/%d] could not read reply for %s - skipped (rerun to retry)"
                  % (i, len(todo), row["appl_id"]))
            return
        w.writerow(label_row(obj, row, args.model))
        f.flush()
        cost = stats["in"] / 1e6 * p_in + stats["out"] / 1e6 * p_out
        print("  [%d/%d] %-15s %-6s $%.3f so far  %s"
              % (i, len(todo), obj["primary_label"], obj.get("confidence", ""), cost, row["title"][:50]))

    def work(row):
        return row, call_claude(key, args.model, prompt_content(rubric, row))

    # several requests at once; results are written one at a time by this main thread
    ex = ThreadPoolExecutor(max_workers=max(1, args.workers))
    futures = [ex.submit(work, r) for r in todo]
    try:
        for i, fut in enumerate(as_completed(futures), 1):
            row, resp = fut.result()
            handle(i, row, resp)
    except (SystemExit, KeyboardInterrupt):
        for fu in futures:
            fu.cancel()
        ex.shutdown(wait=False)
        f.close()
        print("\nStopped. Everything labeled so far is saved - rerun to continue.")
        raise
    ex.shutdown()
    f.close()

    # summary over the whole output file
    labeled = list(csv.DictReader(open(out_path, newline="")))
    print("\n=== DONE === (%d failed this run - rerun to retry them)" % stats["failed"])
    print("Estimated cost this run: $%.2f  (%d input / %d output tokens)"
          % (stats["in"] / 1e6 * p_in + stats["out"] / 1e6 * p_out, stats["in"], stats["out"]))
    years = sorted({r["fiscal_year"] for r in labeled})
    for y in years:
        sub = [r for r in labeled if r["fiscal_year"] == y]
        counts = {lab: sum(1 for r in sub if r["primary_label"] == lab) for lab in LABELS}
        print("FY%s (%d): %s" % (y, len(sub), counts))
    print("Saved: %s" % out_path)


if __name__ == "__main__":
    main()

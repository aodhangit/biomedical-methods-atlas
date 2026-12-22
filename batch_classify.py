#!/usr/bin/env python3
"""
Biomedical Methods Atlas - classify many grants with the Message Batches API (half price)
-----------------------------------------------------------------------------
Same rubric, model and output files as classify_grants.py, but sends each input
file as one batch job. Batches usually finish within an hour (up to 24h) and
cost 50% less. You can close Terminal while they run.

  python3 batch_classify.py submit data/new_awards_fy*.csv data/random_sample_fy*.csv
  python3 batch_classify.py status      # check progress any time
  python3 batch_classify.py collect     # save finished results to the label files
  python3 batch_classify.py estimate <csvs>   # count unlabeled grants and estimate cost (free)

Only grants not yet labeled are sent, so re-running submit after collect retries
anything that failed. Batch IDs are kept in data/batches.json.
"""
import csv
import glob
import json
import os
import sys
import time
import urllib.error
import urllib.request

import classify_grants as cg

HERE = os.path.dirname(os.path.abspath(__file__))
BATCH_URL = "https://api.anthropic.com/v1/messages/batches"
STATE = os.path.join(HERE, "data", "batches.json")
MODEL = "claude-haiku-5-5"
BATCH_PRICE = {"claude-haiku-5-5": (0.05, 0.25), "claude-sonnet-5-5": (1.0, 5.0)}  # $/M tokens, batch rate
# measured in the v4 run (Dec 2026): $10.50 for 39,426 grants, about 3,100 input + 360 output tokens each
COST_PER_GRANT = 10.50 / 39426
# Prompt caching on the 1,806-token intro + rubric (count_tokens, 22 Dec 2026), Haiku 5.5 batch rates:
# a cache hit saves 1806 x ($0.05 - $0.005)/MTok; a cache write costs 1806 x ($0.0625 - $0.05)/MTok extra.
CACHE_HIT_SAVES, CACHE_WRITE_EXTRA = 1806 * 0.045e-6, 1806 * 0.0125e-6
# grants the model declines every time; excluded and disclosed in the README, so never re-sent
SKIP = {"10986180"}


def api(method, url, key, body=None, raw=False):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=300) as resp:
                payload = resp.read()
                return payload.decode("utf-8") if raw else json.loads(payload)
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", errors="replace")[:500]
            if e.code in (429, 500, 502, 503, 529) and attempt < 4:
                time.sleep(15 * (attempt + 1))
                continue
            if e.code == 401:
                sys.exit("API key rejected (401). Check the key in your .env file.")
            if "credit" in msg.lower():
                sys.exit("Out of API credit - add credit on the Billing page in the Claude Console.")
            sys.exit("API error %s: %s" % (e.code, msg))
        except urllib.error.URLError as e:
            if attempt < 4:
                time.sleep(15)
                continue
            sys.exit("Network error: %s" % e.reason)


def load_state():
    return json.load(open(STATE)) if os.path.exists(STATE) else []


def save_state(state):
    with open(STATE, "w") as f:
        json.dump(state, f, indent=2)


def out_path_for(input_path):
    base = os.path.splitext(os.path.basename(input_path))[0]
    return os.path.join(HERE, "data", "labels_%s_%s_%s.csv" % (base, MODEL, cg.RUBRIC_VERSION))


def labeled_ids(path):
    if not os.path.exists(path):
        return set()
    return {r["appl_id"] for r in csv.DictReader(open(path, newline=""))}


def done_ids(input_path):
    """Grants to skip for this input. An all_awards_* file also skips every grant
    already labeled under this model and rubric in any other label file, so nothing is labeled twice."""
    done = labeled_ids(out_path_for(input_path))
    if os.path.basename(input_path).startswith("all_awards_"):
        for f in glob.glob(os.path.join(HERE, "data", "labels_*_%s_%s.csv" % (MODEL, cg.RUBRIC_VERSION))):
            done |= labeled_ids(f)
    return done


def submit(paths, key, limit=0):
    rubric = open(os.path.join(HERE, "RUBRIC.md")).read()
    state = load_state()
    pending = {s["input"] for s in state if not s.get("collected")}
    files = sorted({p for pat in paths for p in glob.glob(pat)})
    if not files:
        sys.exit("No input files matched.")
    for path in files:
        rel = os.path.relpath(path, HERE)
        if rel in pending:
            print("  %-36s skipped (a batch for it is still open: run status / collect)" % rel)
            continue
        done = done_ids(path) | SKIP
        rows = [r for r in csv.DictReader(open(path, newline="")) if r["appl_id"] not in done]
        if limit:
            rows = rows[:limit]   # test run; the rest are sent later
        if not rows:
            print("  %-36s nothing new to label" % rel)
            continue
        cache = cg.CACHE or os.path.basename(path).startswith("all_awards_")
        requests = [{"custom_id": str(r["appl_id"]),
                     "params": {"model": MODEL, "max_tokens": cg.MAX_TOKENS,
                                "messages": [{"role": "user", "content": cg.prompt_content(rubric, r, cache)}]}}
                    for r in rows]
        res = api("POST", BATCH_URL, key, {"requests": requests})
        state.append({"input": rel, "batch_id": res["id"], "n": len(rows),
                      "submitted": time.strftime("%Y-%m-%d %H:%M"), "collected": False})
        save_state(state)
        print("  %-36s submitted %5d grants  (batch %s)" % (rel, len(rows), res["id"]))
    print("\nCheck progress with:  python3 batch_classify.py status")


def estimate(paths):
    """Free: how many grants submit would send, and roughly what they would cost."""
    files = sorted({p for pat in paths for p in glob.glob(pat)})
    total = 0
    for path in files:
        done = done_ids(path) | SKIP
        n = sum(1 for r in csv.DictReader(open(path, newline="")) if r["appl_id"] not in done)
        total += n
        print("  %-36s %5d unlabeled" % (os.path.basename(path), n))
    print("\n%d grants to classify. Estimated cost at batch rates: $%.2f (about $%.5f a grant)"
          % (total, total * COST_PER_GRANT, COST_PER_GRANT))
    if cg.CACHE or any(os.path.basename(p).startswith("all_awards_") for p in files):
        net = lambda h: h * CACHE_HIT_SAVES - (1 - h) * CACHE_WRITE_EXTRA
        print("With prompt caching: $%.2f at a 98%% cache hit rate to $%.2f at 30%% (batch hits are best-effort)"
              % (total * (COST_PER_GRANT - net(.98)), total * (COST_PER_GRANT - net(.30))))
    return total


def status(key):
    state = load_state()
    if not state:
        print("No batches yet.")
        return
    open_n = 0
    for s in state:
        if s.get("collected"):
            print("  %-36s collected" % s["input"])
            continue
        b = api("GET", BATCH_URL + "/" + s["batch_id"], key)
        c = b.get("request_counts", {})
        done = sum(c.get(k, 0) for k in ("succeeded", "errored", "canceled", "expired"))
        print("  %-36s %-11s %5d / %d done" % (s["input"], b.get("processing_status"), done, s["n"]))
        open_n += b.get("processing_status") != "ended"
    print("\n" + ("All finished: run  python3 batch_classify.py collect" if not open_n
                 else "%d still running. Check again in a few minutes." % open_n))


def log_failure(appl_id, batch_id, what, text):
    """Same log as classify_grants.py, so every unlabeled grant can be reviewed."""
    with open(os.path.join(HERE, "data", "failed_replies.log"), "a") as lf:
        lf.write("=== %s | batch %s | %s\n%s\n\n" % (appl_id, batch_id, what, text))


def collect(key):
    state = load_state()
    price_in, price_out = BATCH_PRICE.get(MODEL, (0.05, 0.25))
    tok_in = tok_out = tok_cw = tok_cr = saved = failed = 0
    for s in state:
        if s.get("collected"):
            continue
        b = api("GET", BATCH_URL + "/" + s["batch_id"], key)
        if b.get("processing_status") != "ended":
            print("  %-36s still %s, skipped" % (s["input"], b.get("processing_status")))
            continue
        src = {r["appl_id"]: r for r in csv.DictReader(open(os.path.join(HERE, s["input"]), newline=""))}
        out = out_path_for(s["input"])
        done = labeled_ids(out)
        new_file = not os.path.exists(out)
        with open(out, "a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cg.OUT_FIELDS)
            if new_file:
                w.writeheader()
            text = api("GET", b["results_url"], key, raw=True)
            n_ok = n_bad = 0
            for line in text.splitlines():
                if not line.strip():
                    continue
                item = json.loads(line)
                aid, res = item.get("custom_id"), item.get("result", {})
                row = src.get(aid)
                if row is None or aid in done:
                    continue
                if res.get("type") != "succeeded":
                    n_bad += 1
                    log_failure(aid, s["batch_id"], "result=%s" % res.get("type"),
                                json.dumps(res.get("error", {}))[:2000])
                    continue
                msg = res.get("message", {})
                u = msg.get("usage", {})
                tok_in += u.get("input_tokens", 0)
                tok_out += u.get("output_tokens", 0)
                tok_cw += u.get("cache_creation_input_tokens", 0) or 0
                tok_cr += u.get("cache_read_input_tokens", 0) or 0
                obj = cg.parse_reply(msg)
                if obj is None:
                    n_bad += 1
                    raw = "".join(b.get("text", "") for b in msg.get("content", [])
                                  if b.get("type") == "text")
                    log_failure(aid, s["batch_id"], "stop_reason=%s" % msg.get("stop_reason"), raw)
                    continue
                w.writerow(cg.label_row(obj, row, MODEL))
                done.add(aid)
                n_ok += 1
        s["collected"] = True
        s["saved"], s["failed"] = n_ok, n_bad
        save_state(state)
        saved += n_ok
        failed += n_bad
        print("  %-36s saved %5d  failed %d" % (s["input"], n_ok, n_bad))
    cost = (tok_in * price_in + tok_cw * price_in * 1.25 + tok_cr * price_in * 0.1 + tok_out * price_out) / 1e6
    print("\nSaved %d labels, %d failed. Estimated cost: $%.4f" % (saved, failed, cost))
    if saved + failed:
        print("Per grant: $%.6f. Tokens: %d input, %d cache write, %d cache read, %d output"
              % (cost / (saved + failed), tok_in, tok_cw, tok_cr, tok_out))
    if failed:
        print("Details are in data/failed_replies.log. "
              "Re-run submit on the same files to retry the failed ones.")


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ("submit", "status", "collect", "estimate"):
        sys.exit(__doc__)
    if sys.argv[1] == "estimate":
        estimate(sys.argv[2:] or [os.path.join(HERE, "data", "new_awards_fy*.csv")])
        return
    key = cg.load_key()
    if sys.argv[1] == "submit":
        args = sys.argv[2:]
        limit = 0
        if "--limit" in args:
            i = args.index("--limit")
            limit = int(args[i + 1])
            del args[i:i + 2]
        submit(args or [os.path.join(HERE, "data", "new_awards_fy*.csv")], key, limit)
    elif sys.argv[1] == "status":
        status(key)
    else:
        collect(key)


if __name__ == "__main__":
    main()

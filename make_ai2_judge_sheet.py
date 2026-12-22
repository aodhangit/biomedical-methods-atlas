#!/usr/bin/env python3
"""
Judging page for the 19 AI second opinion disagreements (owner's request, 22 Dec 2026)
-------------------------------------------------------------------------------------
Builds ai2_judge_tool.html from the AI check page (ai_check_tool.html, same tool). It shows each grant's title and
abstract only, in shuffled order (seed 2035), and asks BOTH questions for every grant (AI; lab-based with the
owner's pluripotent-stem-cell definition), so the page never shows which question was disputed, what the model said
or what the second opinion said. The reviewer is fixed to "owner". It saves in the browser
(localStorage nams_ai2_judge) and exports hand_ai2_judged_owner.csv (appl_id, reviewer, uses_ai, lab_based,
my_confidence, notes); move that file into data/.
Run:  python3 make_ai2_judge_sheet.py
"""
import csv
import json
import os
import random

csv.field_size_limit(10 ** 8)
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "ai_check_tool.html")
OUT = os.path.join(HERE, "ai2_judge_tool.html")

LAB_RULE = ("<li><b>Lab-based method: yes</b> when the planned work uses organoids, organ chips / microphysiological "
            "systems, engineered or bioprinted tissue, or cells derived from <b>pluripotent</b> stem cells (iPSCs or "
            "embryonic stem cells). Adult stem cells, and stem-cell-derived cells whose source isn't stated, are "
            "<b>no</b>. Ordinary cell lines, primary cells grown in a dish and tissue samples are <b>no</b>.</li>")


def main():
    ids = [r["appl_id"] for r in csv.DictReader(open(os.path.join(HERE, "data", "ai2_disagreements.csv")))]
    ids = sorted(set(ids), key=int)
    key = {r["appl_id"]: r["fiscal_year"] for r in csv.DictReader(open(os.path.join(HERE, "data", "ai2_key.csv")))}
    text = {}
    for y in sorted({key[i] for i in ids}):
        for r in csv.DictReader(open(os.path.join(HERE, "data", "all", "all_awards_fy%s.csv" % y), newline="")):
            if r["appl_id"] in ids:
                text[r["appl_id"]] = (r["title"], r["abstract"])
    random.Random(2035).shuffle(ids)
    data = [{"id": i, "title": text[i][0], "abstract": text[i][1]} for i in ids]
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    h = open(SRC).read()
    pairs = [
        ("<title>NAMs tracker - AI check</title>", "<title>Biomedical Methods Atlas - judging 19 grants</title>"),
        ('<h3 style="margin-top:0">Reviewer</h3>\n  <input type="text" id="who" value="owner" autocomplete="off">',
         '<h3 style="margin-top:0">Reviewer: owner</h3>\n  <input type="hidden" id="who" value="owner">'),
        ("<h3>2. Does it use a computer model beyond analysing its own data?</h3>",
         "<h3>2. Does the planned work use a lab-based method?</h3>"),
        ("<summary>How to decide (rubric v4)</summary>", "<summary>How to decide</summary>"),
        ("<li><b>Computer model: yes</b> only for a model that simulates or predicts biology as its own line of work "
         "(disease models, drug-response or toxicity prediction, biophysical simulation). Analysing the study's own "
         "data (statistics, sequencing, image analysis, including ML on that data) is <b>no</b>.</li>", LAB_RULE),
        ("in silico|mathematical models?|modell?ing|classif\\w*)\\b",
         "classif\\w*|organoids?|organ[- ]on[- ]a[- ]chip|organ chips?|microphysiological|iPSCs?|pluripotent|"
         "embryonic stem|stem[- ]cells?|engineered|bioprint\\w*|scaffolds?|hydrogels?)\\b"),
        ("const KEY='nams_hand_ai_v4_check';", "const KEY='nams_ai2_judge';"),
        ("S=o.labels||{};who=o.who||'owner';", "S=o.labels||{};who='owner';"),
        ("$('who').oninput=e=>{who=e.target.value.trim();save()};", ""),
        ("if(g('reviewer')){who=g('reviewer');$('who').value=who}", ""),
        ("const COLS=['appl_id','reviewer','uses_ai','computer_model','my_confidence','notes'];",
         "const COLS=['appl_id','reviewer','uses_ai','lab_based','my_confidence','notes'];"),
        ("S[id]={ai:g('uses_ai'),model:g('computer_model'),", "S[id]={ai:g('uses_ai'),model:g('lab_based'),"),
        ("a.download='hand_ai_'+who.toLowerCase().replace(/[^a-z0-9]+/g,'_')+'.csv';",
         "a.download='hand_ai2_judged_owner.csv';"),
        ("'No grants loaded. Run: python3 make_ai_check_sheet.py'", "'No grants loaded. Run: python3 make_ai2_judge_sheet.py'"),
        ("Download my AI labels (CSV)", "Download my answers (CSV)"),
    ]
    for a, b in pairs:
        assert h.count(a) == 1, a
        h = h.replace(a, b)
    start = '<script id="data" type="application/json">'
    a = h.index(start) + len(start)
    b = h.index("</script>", a)
    open(OUT, "w").write(h[:a] + blob + h[b:])
    print("Loaded %d grants into %s" % (len(data), os.path.relpath(OUT, HERE)))


if __name__ == "__main__":
    main()

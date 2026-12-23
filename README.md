# Biomedical Methods Atlas

**How new US-funded medical research gets done, 2018–2026**

**[Website](https://biomethodsatlas.org/) · [Search the grants](https://biomethodsatlas.org/explorer.html) · [Brief: method, checks and limits](https://biomethodsatlas.org/brief.html)**

Search 127,829 medical research grants by method. See which new NIH grants plan to use live animals, lab-grown
models or AI, and how that has changed since 2018.

The site has three pages: a summary with a search box, a grant explorer and a brief (*Animal use in new NIH grants, 2018-2026*) with
the method, checks and limits. This is a finished snapshot. It won't be updated.

## What we found
Every number below comes from `results/summary.json`, written by `analyze.py`. Differences are calculated before rounding.

- **Live animals:** 42.1% of new grants in 2018 and 41.2% in 2026 planned to use live animals. That is no clear
  change: −0.8 points (95% interval −2.0 to +0.3; the range the true change probably falls in). The share stayed between 39.2% (2024) and 42.1% (2018) every year.
  From 2024 to 2026 it rose 2.0 points (+0.9 to +3.2); our checks can't confirm a change this small, so we don't
  treat it as a trend.
- **Lab-grown models** (organoids, organ chips, cells grown from reprogrammed stem cells called iPSCs, or engineered tissue): 4.7% in 2018, 8.0% in
  2026, up 3.2 points (+2.7 to +3.8). 9 of the 40 grants with this label that were re-checked didn't hold up, at a
  similar rate in early and recent years, so the true shares are probably lower and the exact size of the rise is
  uncertain.
- **AI** (AI or machine learning used in the planned work): 3.6% in 2018, 11.0% in 2026, up 7.5 points (+6.9 to +8.1). The
  software marks AI somewhat too often, so the true shares are probably a little lower; the rise holds up in the
  checks below.

## Which grants
All 127,829 new grants that NIH awarded to outside researchers in fiscal years 2018 to 2026, as listed in
[NIH RePORTER](https://reporter.nih.gov/) on 22 December 2026 (award type 1). Not covered: renewals and continuing
payments, projects in NIH's own labs (core project number starting with Z), other funders (including other agencies
listed in RePORTER: VA, FDA, CDC centers, AHRQ and others; `NON_NIH` in `analyze.py`), and applications that weren't
funded. Supplements, transfers to a new organization and sub-projects of large grants are also left out. 8 grants have
no label, so shares are out of 127,821. The same grants are used everywhere: trends, checks and the explorer, which
searches all nine fiscal years at once.

## How the labels were made
AI helped label the grants, and a sample was checked by hand. An AI language model (Claude Haiku 5.5, from
Anthropic) read each grant's title and public summary and followed written labeling rules ([`RUBRIC.md`](RUBRIC.md),
version 4). The labels describe the planned
work. "Live animals" means experiments on living vertebrates other than people, such as mice, rats, fish, pigs or
monkeys. "Lab-grown models" means the planned work names organoids, organ chips, iPSC-derived cells, or engineered
or bioprinted tissue.

## How accurate the labels are
- **Live animals:** two people, one of them the author, labeled 100 randomly chosen grants
  together, agreeing on each label, without seeing the software's labels. Their labels are one set, not two independent
  checks. The software's live-animal label matched theirs on 93 of 100 grants before review, and on 97 of 100 after the
  author re-reviewed the disagreements with the software's label in view (that second figure is probably too generous).
  Before review, the software marked live animals on 5 grants where the reviewers found none and missed 2. 22 of the 100 grants
  are not in the group above (for example, projects in NIH's own labs).
- **Lab-grown models:** no full hand check. A second reading, done by AI software rather than a person, looked at 200 grants. 40 were drawn from
  grants the software marked (20 from 2018 to 2020, 20 from 2024 to 2026); the author judged by hand only the 11 of those 40 where
  the two readings disagreed. 154 were grants the software didn't mark. The other 6 were drawn for a separate check and
  were also marked as lab-grown models; we left them out because they were drawn a different way. The label held up for
  15 of 20 early (95% interval 53% to 89%) and 16 of 20 recent (58% to 92%). Among the 154 grants the software didn't
  mark, the second reading found none that should have been; no person checked those.
- **AI use in the research:** in a blind hand check, 24 of 30 grants labeled AI were confirmed, and none were missed
  among 30 others, so the true share is probably somewhat lower (`data/hand_ai_owner.csv`, checked by the author).
  The same software second reading also looked at the AI label: 30 grants marked AI from 2018 to 2020 and 30 from 2024 to
  2026, plus 50 unmarked grants without AI words in each period. The author judged by hand only the 8 where the two readings
  disagreed. The label held up for 26 of 30 early (70.3% to 94.7%) and 28 of 30 recent (78.7% to 98.2%), and none of the
  unmarked grants should have been marked. Allowing for these errors, the share rose from about 3.9% (2018 to 2020) to
  9.3% (2024 to 2026), up 5.5 points (95% interval +1.1 to +9.2). This is not a full hand check, and grants marked unclear
  count as not using AI.
- **No hand check:** the kind of animal named. The disease area matched on 87 of 100 in the 100-grant check.

## What this can't tell you
Summaries don't always mention every method. The labels can be wrong, and a change over time doesn't show what
caused it. NIH announced changes to how it weighs animal and human-based research in 2025; this snapshot doesn't test
whether they had any effect. Grants that start from July to September plan to use live animals less often in every
year, so comparing parts of a year can mislead. Lab-grown models follow our written rules (cells from iPSCs count;
embryonic or adult stem cells don't). Some summaries don't name an animal; then the label may be inferred from the type of
research described. Some grants labeled as using live animals name only invertebrates such as fruit flies or worms, which our rules don't count: 164 clear cases, and up to 955 if unclear ones are included. Leaving them out changes each year's share by less than 1 point. We count grants, not dollars.

## Files
| Path | What it is |
|---|---|
| `docs/` | The website (GitHub Pages). Edit `*_template.html`, `style.css`, `site.js` and `explorer.js`; `analyze.py` writes the rest, including the explorer data in `docs/data/`. |
| `analyze.py` | Builds every number and the explorer data from `data/`. Standard library only, offline. |
| `results/summary.json` | Every number on the site. |
| `results/ai2_judged_scored.json` | The lab-grown model re-check, from `score_ai2_judged.py`. |
| `data/awards/new_awards_fy*.csv` | Every new grant in RePORTER, all agencies, without summaries (`analyze.py` picks the group). |
| `data/labels_*_v4.csv` | The labels (labeling rules version 4), each with the software's short reason (three labeling runs; later files win). |
| `data/hand_labels_v4_two_people.csv`, `data/validation_v4_set.csv` | The 100-grant hand check and its grants. |
| `data/ai2_*`, `data/hand_ai2_judged_owner.csv` | The second reading and the author's judgments of the disagreements. |
| `data/hand_ai_owner.csv` | The 60-grant hand check of the AI label. |
| `RUBRIC.md` | The written labeling rules. |
| `nams_pull_v3.py` | Pulls grants from RePORTER (`--all-awards` writes `data/all/`, with summaries; about 500 MB, so not included). |
| `classify_grants.py`, `batch_classify.py` | The labeling scripts. Running them costs money (Anthropic API key in `.env`). |
| `compare_hand.py`, `make_validation_sheet.py`, `hand_label_tool.html` | The 100-grant hand check. |
| `make_ai_second_opinion_set.py`, `score_ai_second_opinion.py`, `make_ai2_judge_sheet.py`, `ai2_judge_tool.html`, `score_ai2_judged.py`, `make_ai_check_sheet.py` | The re-check of the lab-grown model label. Some need `data/all/`. |
| `tools/check_numbers.py` | Checks every site number against a fresh count. |

To rebuild the site: `python3 analyze.py`, then `python3 tools/check_numbers.py`. To view it:
`python3 -m http.server -d docs 8000` and open `http://localhost:8000/`.

## License and citation
Code: MIT ([`LICENSE`](LICENSE)). Data, labels, text and figures: CC BY 4.0 ([`LICENSE-DATA`](LICENSE-DATA)). Grant
details come from NIH RePORTER, a U.S. government source.

Cite as: Kawakyu-O'Connor, A. (2026). *Animal use in new NIH grants, 2018-2026*. Biomedical Methods Atlas [data and code].
https://biomethodsatlas.org/brief.html. Code and data: https://github.com/aodhangit/biomedical-methods-atlas (see [`CITATION.cff`](CITATION.cff)).

Biomedical Methods Atlas is an independent project by Aodhan Kawakyu-O'Connor. Not affiliated with NIH or FDA. Data from NIH RePORTER, collected
22 December 2026.

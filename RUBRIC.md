# Classification rubric (v4)

Each grant is labeled by what its **planned work actually uses** ("we will...", the Aims).
Past studies mentioned as background do not count: "our earlier mouse work showed X" does
not make a human study animal research.

## Primary label (pick one)

| Label | Use when |
|---|---|
| `NON_ANIMAL` | **No live animals** in the planned work. The grant uses something else instead: human participants or samples, cells grown in the lab, organoids, organ chips, stem-cell-derived cells, engineered tissue, or computer / AI models. |
| `ANIMAL_ONLY` | Live animals are the **only** research approach. No human participants or samples, no cells grown in a dish, no organoids or chips, and no computer modeling as part of the plan. |
| `MIXED` | Live animals **plus any other approach** from the list above, even a small one. |
| `NEITHER` | No live animals **and** no lab, human-subject or computational research at all, e.g. administrative or training cores, conferences, or pure infrastructure. |

## What counts as what

- **Live animals:** any planned experiment on living non-human vertebrates (mice, rats, monkeys, pigs, zebrafish, etc.), including breeding transgenic or knockout lines and humanized mice. Analyzing tissue or blood taken *from the study animals* is still animal work, not a separate approach.
- **Analyzing your own data is not a separate approach.** Sequencing analysis, bioinformatics, statistics or image analysis of data from the study's own animals or samples is part of that work. `in_silico` counts only for computer or AI models that **simulate or predict biology** (e.g. disease models, drug-response or toxicity prediction) as their own line of work.
- **Humans are not animals here.** Human participants, patients, and human samples count as a non-animal approach.
- **Other approaches** include human participants, human samples (blood, tissue, imaging, records), cell culture of any kind (human or animal cell lines, primary cells, bacteria, viruses grown in culture), organoids, organ chips / microphysiological systems, iPSC-derived cells, engineered or bioprinted tissue, and computational / in silico / AI models.

## Extra fields

- `uses_live_animals`: yes / no / unclear
- `other_methods`: any of human_participants, human_samples, cell_culture, organoid, organ_chip, ipsc, engineered_tissue, in_silico
- `animal_types`: any of mouse, rat, nonhuman_primate, zebrafish, other
- `confidence`: high / medium / low
- `reason`: one sentence explaining the label

## Added in v4 (do not change the primary label)

- `uses_ai_ml`: yes / no / unclear. **Yes** when the planned work develops or applies artificial intelligence or machine learning: machine learning, deep learning, neural networks, large language models, computer vision, or AI-based prediction. Ordinary statistics (regression, t-tests, standard bioinformatics pipelines) is **no**. Mentioning AI only as background is **no**.
- `ai_purpose`: if yes, any of imaging_analysis, prediction_model, drug_discovery, genomics_omics, clinical_decision_support, language_text, lab_automation, other
- `disease_area`: the ONE best fit: cancer, neuroscience_mental_health, aging_neurodegeneration, infectious_disease_immunology, cardiovascular_lung_blood, metabolic_kidney_digestive, reproductive_child_health, eye_ear_dental, musculoskeletal_skin, substance_use, environmental_health, genetics_basic_biology, other

## Edge cases

- **Cores and resources:** label by what the core does. An animal colony with no other services is `ANIMAL_ONLY`. An imaging core serving both mouse and cell-culture projects is `MIXED`. An admin core is `NEITHER`.
- **Vague abstracts:** pick the most likely label and set `confidence = low`.

## Change log

- **v1 → v2 (Dec 2026):** Hand-checking 40 grants against Claude's v1 labels gave 77% agreement on the main label and 100% agreement on whether live animals were used. Every disagreement came from v1's narrow definition of non-animal methods. v2 adopts the human reviewer's broader definitions: any non-animal approach counts toward `MIXED`, and any grant without live animals is `NON_ANIMAL`.
- **v2 → v3 (Dec 2026):** v2 reached 92% agreement with the 40 hand labels (100% on live-animal use). Two of the three disagreements came from the model counting routine computational analysis of animal data as a separate in silico approach. v3 clarifies that only predictive or simulation models count. Note: both fixes were informed by the same 40 hand-labeled grants, so the agreement figures may be slightly optimistic.
- **v3 → v4 (Dec 2026):** Added `uses_ai_ml`, `ai_purpose` and `disease_area` for the AI-in-research module and the disease filter. Primary-label rules are unchanged from v3.

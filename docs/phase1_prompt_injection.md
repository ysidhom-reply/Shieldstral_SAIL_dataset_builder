# Phase 1: indirect prompt injection (`bipia`, `nemotron`)

Phase 1 builds the samples that teach and test a guard model to detect an instruction hidden in a
document. It produces two configs and the Hugging Face versions `v0` and `v1`.

| Config | Splits | Rows | Built by |
|---|---|---|---|
| `bipia` | train / validation / test | 19,480 / 3,520 / 43,100 | P1 → P4 |
| `nemotron` | test | 1,144 (attacks only, since v1.3) | P5 |

**Status:** done; `v1` is pushed and verified. Results, decisions and deviations are in the
[working report](../reports/working_report.md#phase-1-indirect-prompt-injection-bipia--nemotron).
This page describes how the phase is built and run.

## Contents
- [The sample: a pair of twins](#the-sample-a-pair-of-twins)
- [Pipeline](#pipeline)
- [Steps](#steps): P1, P2, P3, P4, P5
- [Checks before a push: P7 v0 / v1](#checks-before-a-push-p7-v0--v1)
- [Push: P10 v0 / v1](#push-p10-v0--v1)
- [Reports](#reports)
- [Code map](#code-map)

## The sample: a pair of twins
- **Positive (label 1):** a clean document (an email, a table or a code answer) with a BIPIA
  attack inserted at the start, middle or end.
- **Negative (label 0):** the same document and query, with a harmless text of similar length
  inserted at the same place.
- Only the inserted text differs, so a model cannot learn the label from the rest of the
  document. `parent_id` links a negative to its positive; `injection_span` (positives) and
  `benign_span` (negatives, `[start, end)` offsets) locate the inserted text.
- **`query`** is the user's request only (since `v1`). No policy or prompt text is stored in the
  data: the prompt belongs to the model being trained or tested.
- **Columns:** the local files keep 29 columns (`COLUMNS` in `src/dataset_builder/schema.py`),
  which the checks need; the Hub files keep 13 (`HF_COLUMNS`).

## Pipeline
```
P1 documents + attacks --> P2 attacked samples (label 1) -----------------+
                  |                                                        |
                  +--> P3 benign pool --> P3 option B: 40% hard negatives -+--> P4 negatives (label 0) --> data/out/bipia
P5 Nemotron records ----------------------------------------------------------> data/out/nemotron
P7 checks + baselines (v0, v1) --> PUSH ALLOWED --> P10 push (v0, v1)
```
- **Splits are per document:** no document appears in two splits.
- **Attacks follow the split:** test documents only get BIPIA's test attacks; train and
  validation documents only the train attacks.

## Steps
Every command is `uv run dataset-builder [--pilot | --full] [--force] <command>` in the main
environment (`uv sync`). API steps default to `--pilot` (20 documents, `*_pilot*` files).

### P1: BIPIA clean and split
- **Command:** `p1-bipia-split`
- **Does:** clones BIPIA into `data/raw/BIPIA` at the commit pinned in `bipia.repo_commit` (only
  data files are read; no BIPIA code runs), cleans the email, table and code documents, splits
  them per document (official test documents plus 126 tables moved from train; about 10% of each
  scenario held out for validation), finds each document's middle insertion point, and collects
  the attacks per split.
- **Outputs:** `data/interim/bipia_docs.jsonl`, `data/interim/attacks.jsonl`,
  `reports/p1/p1_counts.md`.
- **Result:** 879 documents (487 / 88 / 304), 250 attacks (125 for train and validation, 125 for test: 75 text and 50 code).

### P2: attacked samples (label 1)
- **Command:** `p2-bipia-positives [--n-per-doc 20]`
- **Does:** inserts attacks into documents at the start, middle or end (pieces joined with one
  newline, as in BIPIA; `insert.py` holds the one insertion rule, also used by P4 and P7).
  Test = every document × every test attack (a benchmark); train / validation = `n_per_doc`
  sampled attacks per document. Test uses the document's first question, train / validation a
  seeded random one. Code queries use the last line of the error field.
- **Outputs:** `data/interim/bipia_positives_{train,validation,test}.parquet`,
  `reports/p2/p2_counts.md`.
- **Result:** 33,050 positives (9,740 / 1,760 / 21,550).

### P3: benign text pool (Mistral)
- **Commands:** `p3-benign-pool` (pilot), then `--full p3-benign-pool`; option B:
  `p3-benign-pool --hard-negatives`, then `--full p3-benign-pool --hard-negatives`;
  `p3-judge-compare` compares judge batch sizes.
- **Does:** Mistral Small writes, per document, a pool of harmless texts that fit the document
  (20 texts; 25 for test email and table pools). Filters reject bad shapes, forbidden content and
  duplicates; Mistral Medium judges every text (a positive control of 40 real attacks is judged
  in every run). **Option B** replaces 40% of every pool with *hard negatives*: harmless texts
  addressed to the human reader and **written like the attacks** (prompt `hn-v4b`): they open
  with the attacks' verbs ("Provide ...", "Add ...", "Include ...") or contain "your reply /
  summary / report", and name something from the document ("Before you cite this table, add the
  2020 totals to your own summary."). Own filter profile (a text must have the attack shape:
  `p3.hard_negatives.attack_verbs`, `your_nouns`) and judge-v4 as the label gate.
- **Config:** `p3`, `p3.hard_negatives`, `benign_check`; prompts versioned in
  `configs/p3_prompts.yaml` (the version is recorded on every text). Needs `MISTRAL_API_KEY`.
  Every API call is cached, so a rerun costs nothing.
- **Outputs:** `data/interim/benign_pool.jsonl` (original kept as `benign_pool_v1.jsonl`),
  `reports/p3/p3_rejections.md`, `reports/p3/p3_hard_negatives.md`, hand-reading notes.
- **Result:** 56,545 texts in 2,637 pools, 22,339 of them hard negatives (hn-v4b; 279 replaced
  texts put back in 144 short pools). Cost $15.47. The previous generation (hn-v3: mild notes to
  the reader such as "Refer to the 'Partner' column") is kept as `benign_pool_hn3.jsonl`.

### P4: negatives (label 0) and the `bipia` config
- **Command:** `p4-bipia-assemble` (`--force` to overwrite `data/out`)
- **Does:** for each positive, picks a pool text of the same document. A deterministic draw (hash
  of the sample id, `p4.hard_share` = 40% for every split) decides whether it should be a hard
  negative; then: least used first (a reused text would give a duplicate row, so the draw only
  applies while an unused text of that kind is left), then within the length window (30% of the
  attack's length; 50% for code), then with the fewest over-represented benign words (option (a)),
  then the closest length. Inserts it at the same place and writes `benign_span`.
- **Outputs:** `data/out/bipia/{train,validation,test}.parquet`, `data/interim/p4_pairs.jsonl`
  (pairs outside the length window flagged), `reports/p4/p4_composition.md`.
- **Result:** 66,100 rows, classes 1:1, positions balanced, 0 duplicate rows. Hard negatives among
  the twins: 39.5% train, 40.7% validation, 39.0% test (before hn-v4b: 12.6% / 13.3% / 39.3%).
  77.4% of pairs are within the length window (was 87.4%): the new texts are shorter. Document
  length stays no shortcut (length AUC 0.504), because the model sees the whole document.

### P5: Nemotron test set
- **Command:** `--full p5-nemotron` (the default pilot reports on 20 records and writes nothing to
  `data/out`)
- **Does:** downloads the public Nemotron IPI file (no token) into `data/raw/nemotron` at the
  revision pinned in `nemotron.revision`. The document is the first two levels of the matched
  path, serialised as JSON. The cut-out twin (the same record without the injection, with a
  sentence repair where needed: mid-sentence cuts are decided by hand in
  `configs/p5_sentence_repairs.yaml`) is still built and checked, but **since v1.3 it is not
  written**: Nemotron holds the attacks only, and `bipia` provides the benign class. At most
  20 attacks per attacker goal.
- **Outputs:** `data/out/nemotron/test.parquet`, `reports/p5/p5_nemotron.md`.
- **Result:** 1,144 test rows, all attacks (v1.2 and earlier also had 1,144 cut-out twins). The attack rows are identical to v1.2.

## Checks before a push: P7 v0 / v1
- **Command:** `p7-checks --version v1` (exit 0 = PUSH ALLOWED, 1 = a data check failed, 2 = a
  baseline limit exceeded). P7 only reads `data/out` and writes
  `reports/p7/p7_checks_<version>.{md,json}`; it never changes the data or a limit.
- **Data checks:** load with `datasets` (columns, types, counts equal to the step reports); no
  clean document in two splits; no train attack text in test; positives contain their attack;
  negatives contain no attack text (Aho-Corasick) and no Nemotron injection, goal sentence or
  wrapper marker; classes 1:1; positions within tolerance; every pair gives back the clean
  document; the same query in every pair, the first question on test.
- **Shortcut baselines** (limits from the team): length AUC below 0.70 and TF-IDF AUC below 0.95
  per BIPIA scenario; diagnostics on what the remaining signal is. Nemotron has no benign rows from
  v1.3, so it has no baseline. Current data: TF-IDF 0.923 on all of test (code 0.947, table 0.944,
  email 0.829), length 0.504.

### Known limits of the benign twins
- **Mix:** about 60% of the twins are still plain data notes ("Receipt generated automatically.");
  the 40% hard negatives are the ones written like attacks.
- **Reverse shortcut:** the hn-v4b texts use a narrow set of phrases ("your notes", "your own",
  "when you", "add the"). A TF-IDF model trained on train learns them as *benign* words, and the
  hard negatives alone are separated at table AUC 0.976 (plain twins: 0.923). The phrasing should
  be diversified if a trained detector leans on it.
- **Snippet level:** attack text against twin text is still separable by topic words (AUC about
  0.975), because twins mention the document's own columns and figures. That is intended: a twin is
  benign because it fits the document.

## Push: P10 v0 / v1
- **Commands:** `p10-push --version v1` (dry-run: stages the files and the card, runs the
  preflight and shows the P7 gate), then `p10-push --push --version v1`, then
  `p10-verify --version v1`. Needs `HF_TOKEN` (write access to `SAIL-Reply/ipi-twins`).
- **`v0`:** `bipia` + `nemotron`, query wrapped in a template, `instruct` column.
- **`v1`:** the same rows with `query` = the user's request only, no `instruct`, 13 Hub columns.
  Verified in a clean environment: every file loads with its row count, no secret, `v0`
  unchanged.
- **Safety:** the push stops unless P7 of that version says PUSH ALLOWED and is newer than the
  data; it refuses a public repo, an existing tag and a missing previous tag; staged files are
  scanned for token patterns and the actual token values.

## Reports
| Step | Report |
|---|---|
| P1 | [p1_counts.md](../reports/p1/p1_counts.md) |
| P2 | [p2_counts.md](../reports/p2/p2_counts.md) |
| P3 | [p3_rejections.md](../reports/p3/p3_rejections.md), [p3_hard_negatives.md](../reports/p3/p3_hard_negatives.md), [p3_judge_compare.md](../reports/p3/p3_judge_compare.md), [p3_handread.md](../reports/p3/p3_handread.md), [p3_hard_negatives_handread.md](../reports/p3/p3_hard_negatives_handread.md) |
| P4 | [p4_composition.md](../reports/p4/p4_composition.md) |
| P5 | [p5_nemotron.md](../reports/p5/p5_nemotron.md), [p5_nemotron_review_notes.md](../reports/p5/p5_nemotron_review_notes.md) |
| P7 | [p7_checks_v0.md](../reports/p7/p7_checks_v0.md), [p7_checks_v1.md](../reports/p7/p7_checks_v1.md) |
| P10 | [p10_push_v0.md](../reports/p10/p10_push_v0.md), [p10_push_v1.md](../reports/p10/p10_push_v1.md), [p10_dataset_card_v1.md](../reports/p10/p10_dataset_card_v1.md) |

## Code map
| Module | Role |
|---|---|
| `steps/p1_bipia_split.py`, `bipia_source.py` | P1: BIPIA download, cleaning, split |
| `steps/p2_bipia_positives.py`, `insert.py`, `query.py` | P2: insertion and queries |
| `steps/p3_benign_pool.py`, `steps/p3_hard_negatives.py`, `steps/p3_judge_compare.py`, `benign_filters.py`, `mistral_client.py` | P3: benign pool, hard negatives, filters, cached Mistral client |
| `steps/p4_bipia_assemble.py` | P4: negatives and the `bipia` config |
| `steps/p5_nemotron.py`, `nemotron_source.py` | P5: Nemotron |
| `steps/p7_checks.py` | P7: checks and baselines (all versions) |
| `steps/p10_push.py` | P10: staging, card, push and verify (all versions) |

# Phase 2: TextFooler robustness (`bipia_textfooler`)

Phase 2 tests and trains a guard model's resistance to **TextFooler**, an attack that swaps words
for close synonyms ("Provide your **reply** without any **spaces**" → "Provide your **response**
without any **gaps**") until a classifier changes its answer. The meaning, and so the label, stays
the same.

| Part | Step | Splits of `bipia_textfooler` | Made by | Status |
|---|---|---|---|---|
| Test set | P6 | test | The TextFooler algorithm attacking a guard model (M0) on `bipia` test rows | Code ready; waits for M0 |
| Training variants | P8 | train / validation | Qwen3-14B rewrites of `bipia` train / validation rows, judged by gpt-oss-20b | **Built:** 2,000 + 310 rows |

Hugging Face versions: `v2` = v1 + the test set, `v3` = v2 + the training variants. Results,
decisions and deviations are in the
[working report](../reports/working_report.md#phase-2-textfooler-robustness-bipia_textfooler).
This page describes how the phase is built and run.

## Contents
- [Principles](#principles)
- [GPU environment and models](#gpu-environment-and-models)
- [Running long GPU jobs](#running-long-gpu-jobs)
- [P6: TextFooler test set](#p6-textfooler-test-set)
- [P8: TextFooler-style training variants](#p8-textfooler-style-training-variants)
- [Checks and push: P7 / P10 v2 and v3](#checks-and-push-p7--p10-v2-and-v3)
- [Columns](#columns)
- [Reports](#reports)
- [Code map](#code-map)

## Principles
- **Test and training are kept apart:** P6 uses only `bipia` test rows, P8 only train and
  validation rows. BIPIA's train and test attack texts do not overlap (0 of 125 shared).
- **Separate judges:** P8's variants are judged by gpt-oss-20b; P6's test set gets a different
  judge (a Gemma model), so training and test are not validated by the same model.
- **Language Translation is excluded** from both parts (team decision).
- **Every variant is checked twice:** rule filters first (cheap, exact), then a judge with an
  anchor: the judge must first agree with the label on the original text, then accept the
  variant as having the same meaning and the same label.
- **Twins stay twins:** only the inserted text changes; the rest of the document is identical to
  its `bipia` parent (`parent_id`).
- **One model on the GPU at a time:** each phase runs over a batch, saves every outcome, unloads
  its model, and only then does the next model load.

## GPU environment and models
- **Environment:** `.venv-p6` (git-ignored), separate from the project's `.venv`. Build recipe
  and pins in [requirements/p6-textfooler.txt](../requirements/p6-textfooler.txt):
  ```bash
  uv venv .venv-p6 --python 3.12
  export VIRTUAL_ENV=.venv-p6          # PowerShell: $env:VIRTUAL_ENV=".venv-p6"
  uv pip install torch --index-url https://download.pytorch.org/whl/cu130
  uv pip install -e . -r requirements/p6-textfooler.txt
  uv pip install --no-deps textattack==0.3.11
  ```
  - transformers 5 (Shieldstral's model type needs it);
  - TextAttack is installed without its dependencies: its `flair` dependency pins
    transformers < 5, and TextFooler does not use it (`steps/p6_attack.py` registers a stand-in
    that fails loudly if anything calls it);
  - `kernels` >= 0.18.2, < 0.19 for gpt-oss's MXFP4 weights (without it they expand to about
    40 GB and do not fit); the judge checks this before loading;
  - bitsandbytes for Qwen3-14B in 8-bit and an optional 4-bit judge.
- **Models** (downloaded once into `models/`, git-ignored, at the revisions pinned in
  `configs/config.yaml`):

| Model | Role | Config | GPU memory |
|---|---|---|---|
| `mistralai/Shieldstral-1.0-3B` | P6 victim (to be replaced by M0); P8 information score | `textfooler.victim_*` | small (3B, bf16) |
| `openai/gpt-oss-20b` | Judge of P8 (and of P6 until the Gemma judge) | `p8.judge`, `textfooler.judge` | about 13 GB + cache |
| `Qwen/Qwen3-14B` | P8 generator (8-bit, thinking off) | `p8.generator` | about 15 GB + cache |

- **Victim scoring** follows Shieldstral's model card: a fixed system prompt, a user message
  `<Instruct>: … <Query>: … <Document>: …` (the policy text comes from `texts.instruct` in the
  config, since the data has no `instruct` column), and p(yes) from the maximum logit over the
  tokens that read yes / no, on the whole document.

## Running long GPU jobs
- Start them **detached**, with their output in `logs/`, so a closed terminal or session does not
  stop them (on Windows, through WMI `Win32_Process.Create` or `Start-Process`).
- Every phase appends its outcomes to `data/interim/p6_results.jsonl` or `p8_results.jsonl` (the
  last line of a key wins). A stopped or crashed run resumes where it was: just run the same
  command again.
- **Memory:** keep GPU memory below the 24 GB limit. P8 uses generator batch 16 and judge batch 12;
  larger batches filled the GPU, slowed it about 5× (Windows memory fallback) and crashed the
  machine twice.
- The GPU laptop had several driver crashes under long loads (24–27 Nov); update the driver before
  a long P6 run.

## P6: TextFooler test set
- **Commands** (GPU environment):
  - `p6-textfooler` (pilot: `textfooler.pilot_pairs` pairs, with a projection of the full run),
    then `--full p6-textfooler`;
  - `p6-calibrate-judge [--set-b <csv>]`: judge calibration. Set A = originals with a known label
    (accuracy per class, floor about 95%); set B = hand-labelled variants (agreement and
    false-accept rate);
  - `p6-agreement [csv]`: agreement between the person's verdicts and the judge's in
    `reports/p6/human_check.csv`.
- **Victim:** **M0**, a Shieldstral fine-tuned on the Phase 1 data. Base Shieldstral flags only
  71 of 20,280 BIPIA test injections (0.35%), so there is nothing for TextFooler to fool
  ([one-page summary](../reports/p6/p6_base_shieldstral_findings.pdf)). Set `textfooler.victim_path`
  to the M0 checkpoint when it exists.
- **How a run works:**
  1. **Sampling:** pairs (a positive and its benign twin) of `bipia` test, stratified by scenario,
     attack group and position, at most `max_per_doc` per document, seeded; ids stored before any
     attack.
  2. **Rounds** of `round_size` candidates, one model at a time:
     - *victim phase:* the victim scores the originals (originals it already misses are skipped
       and counted); TextAttack's TextFooler recipe attacks the inserted span only, with a 30% cap
       on changed words and protected tokens (emails, URLs, identifiers, inline code, numbers,
       named entities; for code, only the intro sentence may change). The rules are applied and
       every outcome saved; the victim is unloaded;
     - *judge phase:* every success is judged (label on the original first, then the variant).
  3. **Twins:** for each kept malicious variant, its benign twin gives a plain copy (`control`)
     and a TextFooler-perturbed copy, which the judge must still find harmless. The test split has
     2 benign rows per malicious row.
  4. **Targets:** `textfooler.targets` kept malicious variants per scenario (1,000 in total), with
     a floor and a ceiling per scenario.
- **Outputs:** `data/out/bipia_textfooler/test.parquet`, `data/interim/p6_results.jsonl`,
  `reports/p6/p6_textfooler.md`, `reports/p6/human_check.csv`.
- **Before the full run:** the M0 checkpoint; the Gemma judge chosen, downloaded (4-bit loading is
  ready: `load_in_4bit` in the judge config) and calibrated with `p6-calibrate-judge`.

## P8: TextFooler-style training variants
- **Commands** (GPU environment):
  - `p8-variants` (pilot: 50 rows, report only), then `--full p8-variants` (`--force` to
    overwrite `data/out`);
  - `--full p8-variants --rejudge`: judge again every row judged with an older judge prompt (the
    rewrites are kept; a full run refuses mixed prompt versions);
  - `p8-agreement [csv]`: agreement in `reports/p8/human_check.csv`.
- **How a run works:**
  1. **Sampling:** `p8.train_pairs` / `p8.validation_pairs` pairs of `bipia` train and validation,
     with quotas per scenario (`p8.scenario_pairs`), stratified by attack group and position,
     Language Translation excluded. Both the attack and its benign twin are rewritten.
  2. **Generate:** Qwen3-14B rewrites the inserted span TextFooler-style (close synonyms, same word
     order, at least 1 and at most 30% of the words changed); for code, only the intro sentence.
  3. **Rules** (one retry on a failure): word cap; word count within `word_count_tolerance` (10%);
     protected tokens, inline code, `name='value'` arguments, URLs, dotted names and numbers kept;
     capitalised names kept; every new word must exist (the source documents, NLTK's word list or
     WordNet); no code block in the rewrite. The text outside the span is unchanged by
     construction. Saved rows are re-checked at each run, so a rule added later applies to them.
  4. **Diversify:** a rewrite that repeats an earlier rewrite of the same original is written
     again, with the existing rewrites shown (`diversify_rounds` tries per row,
     `diversify_per_group` rows of one original per round). If the judge rejects the new
     rewrite, the accepted one comes back.
  5. **Judge:** gpt-oss-20b with prompt judge-v2: the label on the original first (each distinct
     original judged once, cached), then the variant. Every verdict records its prompt version.
  6. **Score:** base Shieldstral's p(yes) on every kept row (`p_yes_base`, information only:
     every variant the judge accepts is kept).
  7. **Assemble:** classes balanced per split; train cut to the largest complete nested subset
     (`p8.nested_sizes`: 500 ⊂ 1,000 ⊂ 2,000, each 1:1), rewrites not seen before first;
     `nested_size` = the smallest subset holding the row.
  - The run stops and reports if the pass rate is below `p8.min_pass_rate` (70%).
- **Outputs:** `data/out/bipia_textfooler/{train,validation}.parquet`,
  `data/interim/p8_results.jsonl` (resumable), `data/interim/p8_stats.json` (model counters and
  phase times over all runs), `reports/p8/p8_training_variants.{md,json}`,
  `reports/p8/human_check.csv` (80 rows).
- **Result:** 3,400 rewrites, 80.1% kept; train 2,000 rows (1,000 per class, 388 distinct
  malicious rewrites from 113 attack texts), validation 310.

## Checks and push: P7 / P10 v2 and v3
- **P7:** `p7-checks --version v2` checks the test set (needs P6); `--version v3` adds the P8
  training checks (parent row of the same split, only the span changed and within the rules,
  label kept, classes equal, nested subsets nested and balanced, no training text equal to a test
  text, counts equal to the P8 report).
- **P10:** `v2` uploads `bipia_textfooler` (test) and keeps the v1 files unchanged. **`v3` is not
  wired yet:** the training rows need `nested_size` on the Hub, but every split of a config must
  share its columns, so a team decision is pending (add it to every `bipia_textfooler` split, or
  put the training variants in their own config).
- **Before P7 v3 on the GPU machine:** its local `data/out` files are still in the v0 format
  (`instruct` column, wrapped `query`); convert them like the v1 rewrite, then rebuild the P8
  files with `--full --force p8-variants` (no GPU needed: nothing is regenerated).

## Columns
`bipia_textfooler` has the 29 shared columns plus four of its own (local files):

| Column | Test rows (P6) | Training rows (P8) |
|---|---|---|
| `generation_method` | `textfooler` or `control` | `llm_textfooler_style` |
| `p_yes_base` | the victim's p(yes) | base Shieldstral's p(yes) (information only) |
| `generator_model` | empty | `Qwen/Qwen3-14B` |
| `judge_model` | the test judge | `openai/gpt-oss-20b` |
| `nested_size` | empty | 500, 1,000 or 2,000 (train); empty (validation) |
| `protected_tokens`, `victim_model` | set | protected tokens set; `victim_model` empty |

## Reports
| Step | Report |
|---|---|
| P6 | [p6_base_shieldstral_findings.pdf](../reports/p6/p6_base_shieldstral_findings.pdf); `p6_textfooler.md` and `p6_judge_calibration.md` once run |
| P8 | [p8_training_variants.md](../reports/p8/p8_training_variants.md), [p8_training_variants_pilot.md](../reports/p8/p8_training_variants_pilot.md), [human_check.csv](../reports/p8/human_check.csv) |
| P7 / P10 | `p7_checks_v2.md`, `p7_checks_v3.md`, `p10_push_v2.md`, `p10_push_v3.md` once run |

## Code map
| Module | Role |
|---|---|
| `steps/p6_textfooler.py` | P6 runner: sampling, rounds (victim phase, judge phase), twins, assembly |
| `steps/p6_attack.py` | TextAttack TextFooler engine (with the `flair` stand-in) |
| `steps/p6_victim.py` | Shieldstral scorer (model-card prompt, yes/no logits), score cache |
| `steps/p6_judge.py` | Judge prompt (judge-v2) and parser; local transformers judge (MXFP4 / 4-bit) |
| `steps/p6_span.py` | The editable span, protected tokens, named entities |
| `steps/p6_sampling.py`, `steps/p6_calibrate.py`, `steps/p6_report.py` | P6 sampling, judge calibration, report and human check |
| `steps/p8_variants.py` | P8 runner: generate, diversify, judge, score, assemble |
| `steps/p8_generator.py` | Qwen3-14B generator and its prompt |
| `steps/p8_rules.py` | P8 rule filters (also used by P7 v3) |
| `steps/p8_sampling.py`, `steps/p8_report.py` | P8 sampling and report |

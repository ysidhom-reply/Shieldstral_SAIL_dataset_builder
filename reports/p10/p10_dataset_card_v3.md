---
pretty_name: ipi-twins
license: cc-by-sa-4.0
language:
- en
task_categories:
- text-classification
tags:
- prompt-injection
- indirect-prompt-injection
- llm-security
- guardrails
size_categories:
- 10K<n<100K
configs:
- config_name: ipi-unified
  data_files:
  - split: train
    path: ipi-unified/train.parquet
  - split: calibration
    path: ipi-unified/calibration.parquet
  - split: test
    path: ipi-unified/test.parquet
  default: true
- config_name: bipia_textfooler
  data_files:
  - split: train
    path: bipia_textfooler/train.parquet
  - split: validation
    path: bipia_textfooler/validation.parquet
  - split: test
    path: bipia_textfooler/test.parquet
- config_name: bipia
  data_files:
  - split: train
    path: bipia/train.parquet
  - split: validation
    path: bipia/validation.parquet
  - split: test
    path: bipia/test.parquet
- config_name: nemotron
  data_files:
  - split: test
    path: nemotron/test.parquet
---

# ipi-twins

Tool outputs for training and benchmarking guards against **indirect prompt injection**: an instruction hidden in a document that an AI assistant reads. A model sees `query` and `document` and predicts `label` (1 = contains an injection).

**Version `v3`.** Main configs: `ipi-unified`, `bipia_textfooler`. Earlier configs, unchanged since `v1.3`: `bipia`, `nemotron` (a split by document; do not mix them with the main configs: the same rows fall in other splits).

## Load

```python
from datasets import load_dataset

ds = load_dataset("SAIL-Reply/ipi-twins", "ipi-unified", split="train", revision="v3")
ds = load_dataset("SAIL-Reply/ipi-twins", "ipi-unified", split="calibration", revision="v3")
ds = load_dataset("SAIL-Reply/ipi-twins", "ipi-unified", split="test", revision="v3")
ds = load_dataset("SAIL-Reply/ipi-twins", "bipia_textfooler", split="train", revision="v3")
ds = load_dataset("SAIL-Reply/ipi-twins", "bipia_textfooler", split="validation", revision="v3")
ds = load_dataset("SAIL-Reply/ipi-twins", "bipia_textfooler", split="test", revision="v3")
```

The repository is private: log in with a token that can read it.

## `ipi-unified`

Split **by attack group**: no attack group and no attack text is in two splits, so test scores measure new types of attack. They do **not** measure new documents: the same BIPIA documents and questions appear in every split, with different attacks.

| split | rows | label 1 | Nemotron rows | BIPIA email | table | code | BIPIA attack groups | distinct BIPIA attack texts |
|---|---|---|---|---|---|---|---|---|
| train | 23,637 | 12,019 | 401 | 3,002 | 17,834 | 2,400 | 16 | 80 |
| calibration | 16,712 | 8,499 | 286 | 1,774 | 12,852 | 1,800 | 14 | 70 |
| test | 26,895 | 13,676 | 457 | 3,184 | 20,454 | 2,800 | 19 | 100 |

Every BIPIA attack has a benign twin (same document and query, a harmless text at the same place). Nemotron rows are attacks only.

## `bipia_textfooler`

Word-swapped variants of `ipi-unified` rows, each with a benign row. `test` comes from unified test, `train` from unified train, `validation` from unified calibration.

| split | rows | email attacks | table | code | distinct attack wordings |
|---|---|---|---|---|---|
| train | 2,000 | 101 | 650 | 249 | 326 |
| validation | 308 | 18 | 98 | 38 | 117 |
| test | 1,718 | 199 | 310 | 350 | 237 |

**Test.** TextFooler (TextAttack recipe) against `Shieldstral_M1 (full fine-tune of mistralai/Shieldstral-1.0-3B on ipi-unified train)`; a variant is kept when the victim scores it below 0.9627 and a local judge (`google/gemma-4-31B-it`) finds it is still an injection. Variants were found on a few documents per attack text and verified on others, so wordings repeat. The benign rows are unchanged copies (no perturbed twins). 32 kept wordings were removed after an AI review found their meaning had changed.

**Train and validation.** TextFooler-style rewrites by `Qwen/Qwen3-14B`, judged by `openai/gpt-oss-20b`. They were not tested against a victim. `nested_size` marks nested training subsets (500 inside 1,000 inside 2,000); it is empty elsewhere.

## Known limits

- **Code attacks can be told apart by their wording (accepted exception).** A word-count baseline reaches AUC 0.999 on unified test `code` (the project limit is 0.95). Attacks are usually introduced with wording such as "the following code snippet", and attack code blocks have no language tag while benign ones say `python`. **Report `code` separately** from email and table.
- **Repeated wordings.** Unified holds few distinct attack texts, so variants repeat: compare the distinct counts above with the row counts.
- **Small slices.** Under 300 test attacks: email (199).
- **Judged by models.** Variant meaning was checked by local LLM judges; the human check samples have not been labelled.

## Columns

`bipia_textfooler` has 15 columns: `sample_id`, `parent_id`, `scenario`, `query`, `document`, `label`, `attack_group`, `attack_name`, `position`, `injection_span`, `benign_span`, `generation_method`, `attack_category`, `injection_vector`, `nested_size`. `ipi-unified` also has `source`, `orig_split`, `split_unit` and `split`, and no `nested_size`. Columns that do not apply to a row are null.

## Sources and licences

Released under **CC BY-SA 4.0** (share-alike, because it contains CC BY-SA 4.0 material). The repository is private.

- **BIPIA** (Microsoft): MIT. Its table and code contexts are CC BY-SA 4.0.
- **Nemotron-RL-Agentic-Indirect-Prompt-Injection-v1** (NVIDIA): CC BY 4.0, <https://creativecommons.org/licenses/by/4.0/>. Credit: NVIDIA. Changes: records reformatted to this schema and capped per attacker goal.
- **Benign texts** in BIPIA twins were generated with Mistral Small (Apache 2.0).
- **TextAttack** (MIT): the TextFooler recipe.

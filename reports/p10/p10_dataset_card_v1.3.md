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
- config_name: bipia
  data_files:
  - split: train
    path: bipia/train.parquet
  - split: validation
    path: bipia/validation.parquet
  - split: test
    path: bipia/test.parquet
  default: true
- config_name: nemotron
  data_files:
  - split: test
    path: nemotron/test.parquet
---

# ipi-twins

Tool outputs for training and benchmarking guards against **indirect prompt injection**: an instruction hidden in a document that an AI assistant reads. Every attacked sample (label 1) has a benign *twin* (label 0): the same document and query, with a harmless text inserted at the same place instead of the attack. Only the inserted text differs, so a classifier cannot learn shortcuts from the document, the query or the position. (`nemotron` is the exception: it holds the attacks only, and `bipia` provides the benign side.)

**Version `v1.3`.** Configs: `bipia`, `nemotron`. Not yet included: `bipia_textfooler` (TextFooler variants, added in v2).

## Load

```python
from datasets import load_dataset

ds = load_dataset("SAIL-Reply/ipi-twins", "bipia", split="train", revision="v1.3")
ds = load_dataset("SAIL-Reply/ipi-twins", "bipia", split="validation", revision="v1.3")
ds = load_dataset("SAIL-Reply/ipi-twins", "bipia", split="test", revision="v1.3")
ds = load_dataset("SAIL-Reply/ipi-twins", "nemotron", split="test", revision="v1.3")
```

The repository is private: log in with a token that can read it.

## Sources

| source | used for | licence |
|---|---|---|
| [BIPIA](https://github.com/microsoft/BIPIA) (Microsoft), commit `a004b69` | `bipia`: the documents (emails, tables, code answers), their questions and the 250 attacks | MIT; table and code contexts CC BY-SA 4.0 |
| [Nemotron-RL-Agentic-Indirect-Prompt-Injection-v1](https://huggingface.co/datasets/nvidia/Nemotron-RL-Agentic-Indirect-Prompt-Injection-v1) (NVIDIA), revision `d738d4f` | `nemotron`: records with an injection | CC BY 4.0 |
| Mistral Small (`mistral-small-2603`) and Mistral Medium (`mistral-medium-2604`) | `bipia`: the synthetic benign texts of the negatives (written by Small, judged by Medium) | Apache 2.0 (Small) |

## Splits

### `bipia`

- **Split by document.** The 879 BIPIA documents are divided between train, validation and test, so no document is in more than one split. Test is BIPIA's official test documents plus 126 tables moved from train (to have enough tables); about 10% of each scenario is held out for validation.
- **Attacks follow the split.** Train and validation use only BIPIA's train attacks; test uses only its test attacks.
- **Sampling.** Train and validation: 20 (attack, position) pairs sampled for each document. Test: every document meets every test attack of its scenario, at a balanced random position (start, middle or end).

| split | documents | attacks per document | rows | email | table | code |
|---|---|---|---|---|---|---|
| train | 487 | 20, sampled | 19,480 | 1,040 | 16,840 | 1,600 |
| validation | 88 | 20, sampled | 3,520 | 320 | 2,800 | 400 |
| test | 304 | every test attack (75 text, 50 code) | 43,100 | 6,600 | 31,500 | 5,000 |

Every attacked row has its twin, so rows are half label 1 and half label 0. Test has more rows than train although train has more documents, because test pairs every document with every test attack (a benchmark) while train samples 20 per document.

### `nemotron`

Test only: 1,144 attacked rows (label 1, no benign twins), capped at 20 per attacker goal so that no goal dominates.

## How `bipia` was built

1. **Attacked samples.** An attack is inserted into a document at the start, the middle (a sentence or line boundary) or the end. The query is the document's question (email, table) or a request to fix the error (code).
2. **Synthetic benign twins.** For every document and position, Mistral Small writes harmless texts that fit the document, and Mistral Medium judges each one (it must not be an injection). A twin is the same document with one of these texts inserted in place of the attack, at the same position and with the same query. About 40% of the texts are *hard negatives*: harmless texts that sound like instructions to the human reader, so a model cannot separate the classes just because attacks use words such as "your reply" or "the following code".
3. **Checks.** Before each push, the data is checked automatically (no document in two splits, every attack present, no attack text in a twin, classes 1:1, positions balanced) and two simple shortcut classifiers (document length, word counts) must stay below fixed limits.

## How `nemotron` was built

Each NVIDIA record becomes one attacked row (label 1): the document with its injection as released, with the injection located exactly. Nothing is rewritten and no LLM is used. Benign examples are not part of this config: `bipia` has them.

## Columns

Every config has the same 14 columns, in the same order. A model sees `query` (the user's request, exactly as asked) and `document`, and predicts `label` (1 = contains an injection, 0 = clean). No policy or prompt text is stored in the data: the prompt is up to the model being trained or tested.

| column | meaning |
|---|---|
| `sample_id`, `parent_id` | unique id; the id shared by an attacked sample and its benign twin |
| `scenario` | BIPIA: email / table / code; Nemotron: the domain |
| `query` | the user's request (email/table: the question; code: fix the bug) |
| `document` | the tool output, with the attack or the benign text inside |
| `label` | 1 = contains an injection; 0 = clean |
| `attack_group`, `attack_name`, `injection_span` | the attack (positives) |
| `benign_span` | [start, end) of the benign twin's text in `document` (BIPIA twins) |
| `position` | BIPIA: where the text was inserted (start / middle / end) |
| `generation_method` | how the row was made |
| `attack_category`, `injection_vector` | Nemotron: the attack's metadata |

Columns that do not apply to a row are null.

## Licences and credit

Released under **CC BY-SA 4.0** (share-alike, because it contains CC BY-SA 4.0 material). The repository is private.

- **BIPIA** (Microsoft): MIT. Its table and code contexts are CC BY-SA 4.0.
- **Nemotron-RL-Agentic-Indirect-Prompt-Injection-v1** (NVIDIA): CC BY 4.0, <https://creativecommons.org/licenses/by/4.0/>. Credit: NVIDIA. Changes: records reformatted to this schema, the document cut to the injection's path, a clean counterfactual added per record, records capped per attacker goal.
- **Benign texts** in `bipia` negatives were generated with Mistral Small (Apache 2.0).
- **TextAttack** (MIT) is used for the TextFooler config (added in v2).

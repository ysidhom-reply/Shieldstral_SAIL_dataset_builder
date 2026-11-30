# ipi-twins dataset builder

Builds the private Hugging Face dataset
[`SAIL-Reply/ipi-twins`](https://huggingface.co/datasets/SAIL-Reply/ipi-twins). It is used to
train and benchmark Shieldstral as a guard against indirect prompt injection and TextFooler-style
rewording. Every attacked sample has a benign twin: same document and query, harmless text at
the same place.

| Config | Splits | Built by |
|---|---|---|
| `bipia` | train / validation / test | P1-P4 |
| `nemotron` | test | P5 |
| `bipia_textfooler` | test (P6, pending); train / validation (P8, built) | P6, P8 |

Progress, decisions and deviations: [reports/working_report.md](reports/working_report.md).

## Setup

```bash
uv sync                          # Python 3.12 + all deps (incl. dev)
uv run pre-commit install        # optional
uv run dataset-builder check-config
```

All settings live in [configs/config.yaml](configs/config.yaml): seed 42, paths, fixed texts,
models, filters, limits and expected counts. P3's prompts are in
[configs/p3_prompts.yaml](configs/p3_prompts.yaml) (every prompt is versioned, and the version is
recorded on each generated text).

Secrets come from a git-ignored `.env` file at the repository root (copy `.env.example`), or from
an environment variable of the same name, which takes precedence. They are never logged, cached
or written by the code:

| Variable | Needed for |
|---|---|
| `MISTRAL_API_KEY` | P3 only (write and judge benign texts). P6 and P8 use local models |
| `HF_TOKEN` | P10 push and verify only (fine-grained, write access to `SAIL-Reply/ipi-twins`) |

### Environments

- **Main environment** (`uv sync`): every step except P6 and P8.
- **GPU environment** (`.venv-p6`, git-ignored): P6 and P8 run local models on a CUDA GPU
  (tested on a 24 GB RTX 5090 laptop). The build recipe and the version pins (transformers 5,
  `kernels` for gpt-oss's MXFP4 weights, bitsandbytes, TextAttack without its dependencies) are
  in [requirements/p6-textfooler.txt](requirements/p6-textfooler.txt). Then:

  ```bash
  .venv-p6/Scripts/dataset-builder --full p8-variants      # or p6-textfooler
  ```

- **Models** (downloaded once into `models/`, git-ignored, at the revisions pinned in the
  config): Shieldstral (P6 victim, P8 information score), gpt-oss-20b (judge), Qwen3-14B (P8
  generator).
- **Long GPU runs:** start them detached with their output in `logs/`, so a closed terminal does
  not stop them. Every GPU phase saves its results as it goes, and a rerun resumes. Only one
  model is on the GPU at a time.

## Layout

```
configs/
  config.yaml           single source of truth (seed, paths, texts, filters, limits, counts)
  p3_prompts.yaml       P3 prompts A/B, hard-negative prompts A-hn/B-hn, judges (versioned)
  p5_sentence_repairs.yaml  hand decisions for Nemotron mid-sentence cuts
requirements/
  p6-textfooler.txt     the GPU environment of P6 and P8 (.venv-p6)
models/                 local model weights (git-ignored)
logs/                   logs of long runs (git-ignored)
data/raw/               downloads: BIPIA, Nemotron, NLTK data (git-ignored)
data/interim/           intermediate files and API caches (git-ignored)
data/out/               final configs; never overwritten without --force (git-ignored)
reports/
  p1/ ... p10/          the current .md and .json report of each step
  archive/              superseded reports (pilots, one-off migrations, earlier pushes)
  working_report.{md,pdf,html}
src/dataset_builder/
  config.py             load_config(), require_secret()
  schema.py             Sample model, COLUMNS (local files), HF_COLUMNS (Hub files), instruct_text()
  io.py                 prepare_out() (--force guard), jsonl/parquet I/O, rng(step), pilot()
  reports.py            write_counts_report(), check_expected(), report_path()
  insert.py             insert() / remove(): the one insertion rule (P2, P4, P7)
  benign_filters.py     P3 filters (shape, forbidden content, duplicates)
  mistral_client.py     cached, retried Mistral API client
  steps/                one module per step (p1_..., p10_...)
  cli.py                Typer CLI
tests/                  one test file per step
```

## Running a step

Global options go before the command:

```bash
uv run dataset-builder [--pilot | --full] [--force] [--config PATH] <command>
```

- `--pilot` is the default for every step that calls an API or runs long. It runs on
  `pilot_size` (20) documents and writes `*_pilot*` files. Read the report, then re-run with
  `--full`.
- Every step writes a report in `reports/<step>/` and checks its counts against
  `expected_counts` in the config. If a count differs from the brief, the step stops with
  `CountMismatchError`. Counts are never adjusted silently.
- Randomness comes from `io.rng("<step>")`: one deterministic stream per step, derived from the
  seed. Every API call is cached on disk, so a re-run costs nothing and gives the same output.

## Steps

| Step | Command | Outputs |
|---|---|---|
| P1 BIPIA clean and split | `p1-bipia-split` | `data/interim/bipia_docs.jsonl`, `data/interim/attacks.jsonl`, `reports/p1/p1_counts.md` |
| P2 BIPIA attacked samples (label 1) | `p2-bipia-positives [--n-per-doc 20]` | `data/interim/bipia_positives_{train,validation,test}.parquet`, `reports/p2/p2_counts.md` |
| P3 BIPIA benign text pool (Mistral) | `p3-benign-pool` (pilot), then `--full p3-benign-pool` | `data/interim/benign_pool.jsonl`, `reports/p3/p3_rejections.md`, `reports/p3/p3_handread.md` |
| P3 option B: hard negatives | `p3-benign-pool --hard-negatives` (pilot), then `--full p3-benign-pool --hard-negatives` | replaces 40% of every pool in `benign_pool.jsonl` (original kept as `benign_pool_v1.jsonl`), `reports/p3/p3_hard_negatives.md` |
| P4 BIPIA negatives + `bipia` config | `p4-bipia-assemble` (`--force` to overwrite) | `data/out/bipia/{train,validation,test}.parquet` (with `benign_span`), `data/interim/p4_pairs.jsonl`, `reports/p4/p4_composition.md` |
| P5 Nemotron test set | `--full p5-nemotron` | `data/out/nemotron/test.parquet`, `reports/p5/p5_nemotron.md` |
| P6 TextFooler test variants (GPU environment) | `p6-textfooler` (pilot, 20 samples), then `--full p6-textfooler` | `data/out/bipia_textfooler/test.parquet`, `data/interim/p6_results.jsonl` (resumable), `reports/p6/p6_textfooler.md` |
| P8 TextFooler-style training variants (GPU environment) | `p8-variants` (pilot, 50 rows), then `--full p8-variants` (`--rejudge` after a judge-prompt change) | `data/out/bipia_textfooler/{train,validation}.parquet`, `data/interim/p8_results.jsonl` (resumable), `reports/p8/p8_training_variants.md`, `reports/p8/human_check.csv` |
| P7 checks and shortcut baselines | `p7-checks --version v1` (v2 needs P6, v3 needs P6 and P8) | `reports/p7/p7_checks_<version>.{md,json}`; exit 0 = PUSH ALLOWED, 1 = a data check failed, 2 = a baseline limit exceeded |
| P10 push to Hugging Face (versions v0, v1, v2) | `p10-push --version v1` (dry-run), then `p10-push --push --version v1`, then `p10-verify --version v1`; v2 the same with `--version v2` | `data/interim/p10_stage/` (files this version adds + card), `reports/p10/p10_push_<version>.md`, `reports/p10/p10_dataset_card_<version>.md` |

Every command is run as `uv run dataset-builder <command>` (P6 and P8: in the GPU environment,
see above). P10 v3 (the P8 files) is not wired yet: see the working report.

P1 clones BIPIA into `data/raw/BIPIA` and checks it is at the commit pinned in
`bipia.repo_commit`. Only data files are read; no BIPIA code is run.

P5 downloads the public Nemotron IPI file (no token) into `data/raw/nemotron` at the revision
pinned in `nemotron.revision`. Mid-sentence cuts must be decided by hand in
`configs/p5_sentence_repairs.yaml`. The default `--pilot` run reports on 20 records and writes
nothing to `data/out`.

## Rules

- Who writes and who judges: Mistral Small writes the benign texts (P3) and Mistral Medium
  judges them. P6's test variants come from the TextFooler algorithm only (no LLM writes them).
  P8's training variants are written by Qwen3-14B and judged by gpt-oss-20b; P6's test set gets
  a different judge (a Gemma model), so training and test are not validated by the same model.
- P8 uses only `bipia` train and validation documents, P6 only test documents. BIPIA's train and
  test attack texts do not overlap.
- P3's original texts use the brief's filters. The hard negatives (option B) use a narrower
  profile (`p3.hard_negatives` in the config) and judge-v4; see the P3 reports.
- Test documents get only BIPIA's test attacks. Train and validation documents get only the
  train attacks. No document appears in two splits.
- P7 only reads `data/out` and writes reports: it never changes the data or a limit.
- Nothing is pushed to Hugging Face outside P10, and a push needs the P7 report of that version
  to say **PUSH ALLOWED**. `p10-push` is a dry-run unless `--push` is given; it stops if a step
  report has a failed check, a count differs, a column is not in the schema, or a staged file
  contains something that looks like a secret. It refuses a public repo or an existing tag.
- **Versions:** `v0` = `bipia` + `nemotron` (query wrapped in a template, `instruct` column);
  `v1` = the same rows with `query` = the user's request only, no `instruct`, and only the Hub
  columns (`HF_COLUMNS` in `schema.py`); `v2` = v1 + `bipia_textfooler` (test); `v3` adds P8. A
  version is pushed once and tagged with its name; no tag is moved. `v2` only adds
  `bipia_textfooler`, and `p10-verify --version v2` checks that the v1 files are unchanged. The
  early `v0.1` push (before this scheme) is recorded in `reports/archive/p10/v0.1/`.
- The P7 gate is enforced in code: `p10-push --push` stops unless `p7_checks_<version>.json`
  says PUSH ALLOWED and is newer than the data it checked. A dry-run always runs and shows the
  gate.

## Development

```bash
uv run pytest
uv run ruff check . && uv run ruff format .
```

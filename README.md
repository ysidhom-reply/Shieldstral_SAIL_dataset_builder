# ipi-twins dataset builder

Builds the private Hugging Face dataset
[`SAIL-Reply/ipi-twins`](https://huggingface.co/datasets/SAIL-Reply/ipi-twins), used to train
and benchmark Shieldstral as a guard against **indirect prompt injection**: instructions hidden in
a document (an email, a table, a code answer) that an AI assistant reads for its user.

**Every attacked sample has a benign twin:** the same document and query, with a harmless text
inserted at the same place. Only the inserted text differs, so a model cannot learn the label
from the rest of the document.

## The two phases

| | [Phase 1: indirect prompt injection](docs/phase1_prompt_injection.md) | [Phase 2: TextFooler robustness](docs/phase2_textfooler.md) |
|---|---|---|
| Question | Does the guard detect an instruction hidden in a document? | Does it still detect it when words are swapped for synonyms? |
| Configs | `bipia` (train / validation / test), `nemotron` (test) | `bipia_textfooler` (train / validation / test) |
| Steps | P1–P5, then P7 and P10 for v0 to v1.3 | P6 (test set), P8 (training variants), then P7 and P10 for v3 and v4 |
| Runs on | Mistral API (P3), CPU | Local models on a CUDA GPU |
| Status | ✅ Done; `v1.3` | ✅ Done; `v4` pushed and verified |

The main dataset is now **`ipi-unified`**: the same data split by attack group instead of by
document. `bipia` and `nemotron` stay available, unchanged.

### Phase 1: indirect prompt injection
BIPIA documents get BIPIA attacks inserted at the start, middle or end (P1, P2); Mistral writes a
pool of harmless texts per document, 40% of them *hard negatives* written like the attacks
(attack verbs, "your reply / report") but aimed at the human reader (P3); P4 pairs every attack
with a harmless twin, with the same hard-negative share in every split. Nemotron's
agentic injections give a second, out-of-distribution test set (P5). 66,100 `bipia` rows and
1,144 `nemotron` rows (attacks only; `bipia` has the benign class).
**Details: [docs/phase1_prompt_injection.md](docs/phase1_prompt_injection.md).**

### Phase 2: TextFooler robustness
TextFooler rewords the inserted text with close synonyms until a classifier changes its answer.
The **test set** (P6) is made by the TextFooler algorithm attacking M1, a fine-tuned Shieldstral,
on `ipi-unified` test rows; the **training variants** (P8) are TextFooler-style rewrites of its
train and calibration rows written by Qwen3-14B and judged by gpt-oss-20b.
**Details: [docs/phase2_textfooler.md](docs/phase2_textfooler.md).**

### Progress and decisions
Results, decisions, deviations from the brief and open points, per phase:
[reports/working_report.md](reports/working_report.md) (also as
[HTML](reports/working_report.html) and [PDF](reports/working_report.pdf)). Every step also
writes its own report in `reports/<step>/`.

## Versions on Hugging Face

| Version | Content | Phase | Status |
|---|---|---|---|
| `v0` | `bipia` + `nemotron` (query wrapped in a template, `instruct` column) | 1 | Pushed |
| `v1` | The same rows: `query` = the user's request only, no `instruct` | 1 | Pushed and verified |
| `v1.1` | Regenerated benign twins | 1 | Pushed and verified |
| `v1.2` | Adds `benign_span` | 1 | Pushed and verified |
| `v1.3` | `nemotron` as attacks only | 1 | Pushed and verified |
| `v2` | Planned on the old split | 2 | Never pushed |
| `v3` | `ipi-unified` + `bipia_textfooler` | 2 | Pushed; TextFooler test invalid (wrong query to the victim) |
| `v4` | TextFooler test rebuilt; `ipi-unified` unchanged | 2 | Pushed and verified |

A version is pushed once and tagged with its name, so a training can pin it; no tag is moved. The
early `v0.1` push is recorded in `reports/archive/p10/v0.1/`. Code attacks can be told apart by
their wording (accepted exception): report `code` separately.

## Setup

```bash
uv sync                          # Python 3.12 + all deps (incl. dev)
uv run pre-commit install        # optional
uv run dataset-builder check-config
```

- **Settings:** everything lives in [configs/config.yaml](configs/config.yaml): seed 42, paths,
  fixed texts, models and their pinned revisions, filters, limits and expected counts. P3's
  prompts are versioned in [configs/p3_prompts.yaml](configs/p3_prompts.yaml).
- **Secrets** come from a git-ignored `.env` file at the repository root (copy `.env.example`),
  or from an environment variable of the same name, which takes precedence. They are never
  logged, cached or written by the code.

| Variable | Needed for |
|---|---|
| `MISTRAL_API_KEY` | P3 only (write and judge benign texts) |
| `HF_TOKEN` | Model downloads, and P10 push and verify (write access to `SAIL-Reply/ipi-twins`) |

- **Environments:**
  - **main** (`uv sync`): Phase 1, P7 and P10;
  - **GPU** (`.venv-p6`, git-ignored): P6 and P8. Build recipe and version pins in
    [requirements/p6-textfooler.txt](requirements/p6-textfooler.txt); models and GPU notes in
    [docs/phase2_textfooler.md](docs/phase2_textfooler.md#gpu-environment-and-models).

## Running a step

```bash
uv run dataset-builder [--pilot | --full] [--force] [--config PATH] <command>
```

- Global options go **before** the command.
- `--pilot` is the default for every step that calls an API or runs long: it runs on a small
  sample and writes `*_pilot*` files. Read the report, then re-run with `--full`.
- Every step writes a report in `reports/<step>/` and checks its counts against the config. If a
  count differs from the brief, the step stops (`CountMismatchError`); counts are never adjusted
  silently.

| Phase | Step | Command |
|---|---|---|
| 1 | P1 BIPIA clean and split | `p1-bipia-split` |
| 1 | P2 attacked samples | `p2-bipia-positives [--n-per-doc 20]` |
| 1 | P3 benign text pool (+ hard negatives) | `p3-benign-pool [--hard-negatives]` |
| 1 | P4 negatives and the `bipia` config | `p4-bipia-assemble` |
| 1 | P5 Nemotron test set | `--full p5-nemotron` |
| 2 | P6 TextFooler test set (GPU) | `p6-textfooler`, `p6-calibrate-judge`, `p6-agreement` |
| 2 | P8 TextFooler-style training variants (GPU) | `p8-variants [--rejudge]`, `p8-agreement` |
| both | P7 checks and shortcut baselines | `p7-checks --version v1` (or `v3`) |
| both | P10 push to Hugging Face | `p10-push --version v1` (dry-run), `p10-push --push --version v1`, `p10-verify --version v1` |

What each step does, its inputs, outputs and settings: see the phase pages.

## Rules

- **Deterministic:** seed 42; one random stream per step (`io.rng("<step>")`); every API call
  cached on disk, so a re-run costs nothing and gives the same output. GPU steps save every
  outcome and resume after a stop.
- **No overwrite:** `data/out` is never overwritten without `--force`.
- **No leakage:** no document appears in two splits; test documents only get BIPIA's test
  attacks. Phase 2 keeps this: P6 uses only test rows, P8 only train and validation rows.
- **Who writes and who judges:** Mistral Small writes the benign texts and Mistral Medium judges
  them (P3). P6's test variants come from the TextFooler algorithm only; P8's training variants
  are written by Qwen3-14B and judged by gpt-oss-20b; P6's test set gets a different judge (a
  Gemma model).
- **P7 only reads:** it checks `data/out` and writes reports; it never changes the data or a limit.
- **Push gate:** nothing reaches Hugging Face outside P10, and `p10-push --push` stops unless
  `reports/p7/p7_checks_<version>.json` says **PUSH ALLOWED** and is newer than the data. It also
  stops on a failed step report, a count or column mismatch, or anything that looks like a
  secret, and refuses a public repo or an existing tag. A dry-run always runs first.

## Layout

```
configs/                config.yaml (single source of truth), P3 prompts, Nemotron repairs
docs/                   phase1_prompt_injection.md, phase2_textfooler.md (detailed, per phase)
requirements/           p6-textfooler.txt: the GPU environment of P6 and P8
src/dataset_builder/
  config.py, schema.py  settings; Sample model, COLUMNS (local files), HF_COLUMNS (Hub files)
  io.py, reports.py     --force guard, jsonl/parquet I/O, seeded streams; reports and counts
  insert.py, query.py   the one insertion rule; the query of a sample
  steps/                one module per step (p1_..., p10_...)
  cli.py                Typer CLI
tests/                  one test file per step
reports/                working_report.{md,html,pdf}; p1/ ... p10/ per step; archive/
data/raw/, data/interim/, data/out/   downloads, intermediate files, final configs (git-ignored)
models/, logs/          local model weights, logs of long runs (git-ignored)
```

## Development

```bash
uv run pytest
uv run ruff check . && uv run ruff format .
```

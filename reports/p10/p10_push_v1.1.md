# Report: p10_push_v1.1

## Run

- Repository: `SAIL-Reply/ipi-twins` (private: True)
- Version / tag: `v1.1`
- Configs in this version: `bipia`, `nemotron`
- Uploaded by this push: `bipia` and the card
- Last action: verify

## P7 gate

- P7 v1.1: **PUSH ALLOWED**. A push is allowed.

## Preflight

Step reports have no failed checks; every local file has the 29 schema columns in order, the reported row count, classes 1:1, one split and source value, and unique `sample_id`s. The staged files keep the 13 Hub columns.

| file | rows | label 1 | label 0 | MB |
|---|---|---|---|---|
| bipia/train | 19,480 | 9,740 | 9,740 | 9.1 |
| bipia/validation | 3,520 | 1,760 | 1,760 | 1.7 |
| bipia/test | 43,100 | 21,550 | 21,550 | 19.0 |
| nemotron/test | 2,288 | 1,144 | 1,144 | 0.4 |

## Dataset card

`README.md`, sha256 `0053c107d5f32575…`, staged in `data/interim/p10_stage`; a copy is kept in `reports/p10/p10_dataset_card_v1.1.md`.

## Secret scan

Staged files: **none found** (token patterns and the actual `HF_TOKEN` / `MISTRAL_API_KEY` values).

## Push

- Commit: `98823f6602e98c014d172368210b8016914691c7`
- Tag: `v1.1`
- URL: https://huggingface.co/datasets/SAIL-Reply/ipi-twins/commit/98823f6602e98c014d172368210b8016914691c7

## Verify (clean environment, `load_dataset` at revision `v1.1`)

| config/split | rows loaded |
|---|---|
| bipia/train | 19,480 |
| bipia/validation | 3,520 |
| bipia/test | 43,100 |
| nemotron/test | 2,288 |

- Repository private: True
- Remote files: `.gitattributes`, `README.md`, `bipia/test.parquet`, `bipia/train.parquet`, `bipia/validation.parquet`, `nemotron/test.parquet`
- Secret scan of the remote files: none found
- v1 loaded again at revision `v1`: bipia/train 19,480, bipia/validation 3,520, bipia/test 43,100, nemotron/test 2,288
- v1 files not re-uploaded, compared between `v1` and `v1.1` (sha256): 1 files, **unchanged**
- Result: **PASSED**

## Deviations from the brief

- **Repository name:** `SAIL-Reply/ipi-twins` instead of `<org>/ipi-shieldstral` (team decision).
- **Verify:** the clean environment is `uv run --isolated --no-project --with datasets` with a fresh Hugging Face cache.
- **Earlier push:** an early `v0.1` (29 columns, original pool) was pushed before the version scheme existed; its record is in `reports/archive/p10/v0.1/`. `v0` replaces it in `main`; the `v0.1` tag keeps it reachable.
- **v1:** the v0 data re-uploaded with `query` = the user's request only (the template wrapper removed by a regex, documents unchanged), no `instruct` column, and only the Hub columns. TextFooler moved to v2 and P8 to v3. The `v0` tag is unchanged.
- **v1.1:** `bipia` re-uploaded with regenerated benign twins (prompts hn-v4b: written like the attacks, 40% in every split; the pool, the quota and the checks are in the dataset card). The attack rows are identical to v1; only the twin rows differ. `nemotron` is unchanged, and the `v1` tag stays as it was.

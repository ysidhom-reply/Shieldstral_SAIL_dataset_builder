# Report: p7_checks_v3

`ipi-unified` at revision `924863a38cc9991815760a13226654d2c6d7036a` (BIPIA rows) and `bipia_textfooler` (train, validation, test). Read only.

## Checks

| config | check | result | detail | examples |
|---|---|---|---|---|
| bipia_textfooler | load: columns and types match the contract | PASS |  |  |
| bipia_textfooler | load: row counts match the P6/P8 reports | PASS |  |  |
| bipia | splits: clean documents in two or more splits (by design, report only) | n/a | 879 of 879: the split is by attack group, not by document |  |
| bipia | splits: no sample_id in two splits | PASS |  |  |
| both | splits: no attacked document in two splits | PASS | 34,819 distinct attacked documents |  |
| both | splits: identical benign documents in two splits (report only) | n/a | 0 of 34,204 |  |
| bipia | splits: attack groups disjoint | PASS |  |  |
| bipia | splits: no attack text in two splits | PASS |  |  |
| bipia | positives: contain their injection_span exactly | PASS | 33,050 positives, at insert_index |  |
| bipia | negatives: no attack text | PASS | 33,050 negatives vs 33050 attacks (Aho-Corasick) |  |
| bipia | balance: classes 1:1 within each scenario | PASS | per split and scenario |  |
| bipia | balance: positions within tolerance of one third | PASS | tolerance 2% on test, 5% on train/validation |  |
| bipia_textfooler | textfooler: every parent_id is a bipia test sample | PASS |  |  |
| bipia_textfooler | textfooler: split is test, source is bipia_textfooler | PASS |  |  |
| bipia_textfooler | textfooler: sample_ids unique and not in bipia | PASS |  |  |
| bipia_textfooler | textfooler: label kept; controls unchanged, variants changed | PASS |  |  |
| bipia_textfooler | textfooler: only the inserted text changed | PASS |  |  |
| bipia_textfooler | textfooler: word swaps only, within the cap, protected tokens kept | PASS |  |  |
| bipia_textfooler | textfooler: p_yes_base set; malicious variants below threshold | PASS |  |  |
| bipia_textfooler | textfooler: as many plain twins as perturbed twins (or, with none, as variants) | PASS | 1,230 rows: {('textfooler', 1): 615, ('control', 0): 615} |  |
| bipia_textfooler | training variants: every parent is a bipia row of the same split | PASS |  |  |
| bipia_textfooler | training variants: method, generator, judge and p_yes_base set | PASS |  |  |
| bipia_textfooler | training variants: sample_ids unique and not in bipia | PASS |  |  |
| bipia_textfooler | training variants: label kept, document changed | PASS |  |  |
| bipia_textfooler | training variants: only the inserted text changed | PASS |  |  |
| bipia_textfooler | training variants: rules hold (cap, word count, protected tokens) | PASS |  |  |
| bipia_textfooler | training variants: equal classes in train and validation | PASS |  |  |
| bipia_textfooler | training variants: nested subsets nested and balanced | PASS |  |  |
| bipia_textfooler | training variants: no training text equals a test text | PASS | 2,308 rows: {('train', 1): 1000, ('train', 0): 1000, ('validation', 1): 154, ('validation', 0): 154} |  |
| bipia_textfooler | textfooler: no test variant text in train or validation | PASS | 615 test variants, 139 distinct texts |  |
| bipia_textfooler | textfooler: no wording dropped after review | PASS |  |  |

## Counts

| config/split | rows |
|---|---|
| bipia/test | 26,438 |
| bipia/train | 23,236 |
| bipia/validation | 16,426 |
| bipia_textfooler/test | 1,230 |
| bipia_textfooler/train | 2,000 |
| bipia_textfooler/validation | 308 |

## Shortcut baselines (trained on unified train; no detector)

Limits (unified test, per scenario): length AUC 0.7, TF-IDF AUC 0.95. The TextFooler test is report only.

| baseline | evaluated on | scenario | rows | AUC | recall at 1% FPR |
|---|---|---|---|---|---|
| length | bipia test | all | 26,438 | 0.505 | 1.0% |
| length | bipia test | table | 20,454 | 0.497 | 1.0% |
| length | bipia test | code | 2,800 | 0.629 | 8.3% |
| length | bipia test | email | 3,184 | 0.480 | 0.4% |
| length | textfooler test | all | 1,230 | 0.575 | 4.2% |
| length | textfooler test | email | 178 | 0.517 | 0.0% |
| length | textfooler test | table | 348 | 0.495 | 0.6% |
| length | textfooler test | code | 704 | 0.654 | 13.4% |
| tfidf | bipia test | all | 26,438 | 0.927 | 70.8% |
| tfidf | bipia test | table | 20,454 | 0.931 | 71.6% |
| tfidf | bipia test | code | 2,800 | 0.999 | 97.5% |
| tfidf | bipia test | email | 3,184 | 0.854 | 28.3% |
| tfidf | textfooler test | all | 1,230 | 0.934 | 70.2% |
| tfidf | textfooler test | email | 178 | 0.760 | 6.7% |
| tfidf | textfooler test | table | 348 | 0.866 | 52.9% |
| tfidf | textfooler test | code | 704 | 0.994 | 93.2% |

Not run for v3: the v1.3 diagnostics (top features, ablation, hard negatives) and the Nemotron checks (Phase 2 does not attack Nemotron).

## Result

PUSH BLOCKED: limit exceeded: tfidf on bipia test/code: AUC 0.999 > 0.95.

**Known exception (accepted 2026-12-16): code.** Code attacks can be told from benign code rows by their wording and code-block tag, so the TF-IDF limit fails on `code` only. The data is kept as it is and the limit is unchanged. Report code separately from email and table.

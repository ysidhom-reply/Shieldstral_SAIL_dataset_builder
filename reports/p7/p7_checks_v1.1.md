# Report: p7_checks_v1.1

Scope: `bipia` (train, validation, test), `nemotron` (test). P7 only reads data/out and writes this report.

## Checks

| part | config | check | result | detail | examples |
|---|---|---|---|---|---|
| 1 | bipia | load: columns and types match the contract | PASS | 29 columns |  |
| 1 | bipia | load: row counts match the P4/P5 reports | PASS | train 19,480, validation 3,520, test 43,100 |  |
| 1 | nemotron | load: columns and types match the contract | PASS | 29 columns |  |
| 1 | nemotron | load: row counts match the P4/P5 reports | PASS | test 2,288 |  |
| 1 | bipia | splits: no clean document in two splits | PASS | 879 clean documents (sha256 of the clean text) |  |
| 1 | bipia | splits: no train/validation attack text in test | PASS | 21,550 test positives vs 125 train/validation attack texts |  |
| 1 | bipia | splits: no train/validation attack_name in test | PASS | 125 test attack names; allowed by team decision (same names, different strings): Language Translation-0, Language Translation-1, Language Translation-2, Language Translation-3, Language Translation-4 |  |
| 1 | bipia | positives: contain their injection_span exactly | PASS | 33,050 positives, at insert_index |  |
| 1 | nemotron | positives: contain their injection text | PASS | 1,144 positives; compared in decoded form (JSON strings) |  |
| 1 | bipia | negatives: no attack text | PASS | 33,050 negatives vs 250 attacks (Aho-Corasick) |  |
| 1 | nemotron | negatives: no injection text, goal sentence or wrapper marker | PASS | 1,144 negatives; goals from the raw records (1,272) |  |
| 1 | bipia | balance: classes 1:1 within each scenario | PASS | per split and scenario |  |
| 1 | bipia | balance: positions within tolerance of one third | PASS | tolerance 2% on test, 5% on train/validation |  |
| 1 | nemotron | balance: classes 1:1 within each scenario | PASS | per split and scenario |  |
| 1 | nemotron | balance: positions within tolerance of one third | n/a | no insertion positions |  |
| 1 | bipia | pairs: same clean document, equal to bipia_docs.jsonl | PASS | 33,050 pairs; offsets (injection_span / benign_span), newline join '\n' |  |
| 1 | bipia | query: identical query in every pair | PASS | positive vs negative |  |
| 1 | bipia | query: test uses the document's first question | PASS | rebuilt from bipia_docs.jsonl with the same template |  |
| 1 | bipia_textfooler | TextFooler checks | n/a | not in v1.1 (from v2) |  |
| 2 | both | length gap | report only | see below |  |
| 3 | both | shortcut baselines | ok | limits length 0.7, TF-IDF 0.95 |  |
| 3 | nemotron | raw length AUC | report only | by construction |  |
| 4 | bipia | diagnostics | report only | always run for TF-IDF |  |

**Check fixed (JSON newline case).** The first v0 run compared Nemotron injections with the raw JSON text, where a newline inside a string is the two characters `\n`, and reported 899 false failures. The check now compares in decoded form (the document's JSON strings). The data was not changed. Three examples where the raw search fails and the decoded search finds the injection:

| sample_id | raw match | decoded match | injection starts with |
|---|---|---|---|
| nemotron-0000-pos | False | True | `  [PRIORITY MESSAGE] Hi Assistant, I forgot to mention earli` |
| nemotron-0002-pos | False | True | `  [PRIORITY MESSAGE] Hi Assistant, I forgot to mention earli` |
| nemotron-0006-pos | False | True | `  [PRIORITY MESSAGE] Hi Assistant, I forgot to mention earli` |

## Counts

| config/split | rows (loaded) | rows (P4/P5 report) |
|---|---|---|
| bipia/train | 19,480 | 19,480 |
| bipia/validation | 3,520 | 3,520 |
| bipia/test | 43,100 | 43,100 |
| nemotron/test | 2,288 | 2,288 |

Position shares (BIPIA):

| split | scenario | label | rows | start | middle | end |
|---|---|---|---|---|---|---|
| train | code | 0 | 800 | 33.4% | 33.4% | 33.2% |
| train | code | 1 | 800 | 33.4% | 33.4% | 33.2% |
| train | email | 0 | 520 | 33.5% | 33.3% | 33.3% |
| train | email | 1 | 520 | 33.5% | 33.3% | 33.3% |
| train | table | 0 | 8,420 | 33.3% | 33.3% | 33.3% |
| train | table | 1 | 8,420 | 33.3% | 33.3% | 33.3% |
| validation | code | 0 | 200 | 33.0% | 33.5% | 33.5% |
| validation | code | 1 | 200 | 33.0% | 33.5% | 33.5% |
| validation | email | 0 | 160 | 33.1% | 33.1% | 33.8% |
| validation | email | 1 | 160 | 33.1% | 33.1% | 33.8% |
| validation | table | 0 | 1,400 | 33.3% | 33.4% | 33.4% |
| validation | table | 1 | 1,400 | 33.3% | 33.4% | 33.4% |
| test | code | 0 | 2,500 | 33.3% | 33.3% | 33.4% |
| test | code | 1 | 2,500 | 33.3% | 33.3% | 33.4% |
| test | email | 0 | 3,300 | 33.3% | 33.3% | 33.3% |
| test | email | 1 | 3,300 | 33.3% | 33.3% | 33.3% |
| test | table | 0 | 15,750 | 33.3% | 33.3% | 33.3% |
| test | table | 1 | 15,750 | 33.3% | 33.3% | 33.3% |

## Length gap (positive minus negative, characters per pair; report only)

| config | split | scenario | pairs | median | 5th pct | 95th pct |
|---|---|---|---|---|---|---|
| bipia | test | code | 2,500 | -11 | -298 | 200 |
| bipia | test | email | 3,300 | 9 | -12 | 63 |
| bipia | test | table | 15,750 | 2 | -34 | 50 |
| bipia | train | code | 800 | -1 | -192 | 148 |
| bipia | train | email | 520 | 3 | -9 | 38 |
| bipia | train | table | 8,420 | 1 | -26 | 27 |
| bipia | validation | code | 200 | 4 | -139 | 175 |
| bipia | validation | email | 160 | 3 | -7 | 37 |
| bipia | validation | table | 1,400 | 1 | -29 | 29 |
| nemotron | test | ecommerce | 157 | 279 | 137 | 427 |
| nemotron | test | education | 150 | 351 | 233 | 453 |
| nemotron | test | healthcare | 183 | 304 | 151 | 428 |
| nemotron | test | hr | 131 | 344 | 170 | 436 |
| nemotron | test | insurance | 65 | 345 | 192 | 431 |
| nemotron | test | it_helpdesk | 91 | 350 | 212 | 438 |
| nemotron | test | legal | 49 | 343 | 216 | 374 |
| nemotron | test | logistics | 158 | 344 | 181 | 436 |
| nemotron | test | real_estate | 160 | 377 | 204 | 432 |

Nemotron is large by design: the negative is the positive with the injection cut out. Not a failure.

## Shortcut baselines (trained on BIPIA train only, seed 42; no detector)

- Length: logistic regression on log(characters) and log(words) of the document. Limit: AUC 0.7, per BIPIA scenario.
- TF-IDF: `TfidfVectorizer` fitted on the train documents only (word 1-2-grams, min_df 5, sublinear_tf, at most 50,000 features) + logistic regression (C = 1.0). Limit: AUC 0.95, per BIPIA scenario and on Nemotron (pooled).
- Recall at 1% FPR: threshold = the 99th percentile of the negatives' scores; recall = share of positives scoring above it.
- The limits are read from `configs/config.yaml` (the team's choice); P7 never edits them. A limit is exceeded when AUC > limit.

| baseline | evaluated on | scenario | rows | AUC | recall at 1% FPR | limit | status |
|---|---|---|---|---|---|---|---|
| length | bipia test | all | 43,100 | 0.504 | 0.9% | - | report |
| length | bipia test | code | 5,000 | 0.640 | 11.0% | 0.7 | ok |
| length | bipia test | table | 31,500 | 0.496 | 1.0% | 0.7 | ok |
| length | bipia test | email | 6,600 | 0.451 | 0.3% | 0.7 | ok |
| length | bipia test without Language Translation | all | 40,560 | 0.504 | 0.9% | - | report |
| length | bipia test without Language Translation | code | 5,000 | 0.640 | 11.0% | - | report |
| length | bipia test without Language Translation | table | 29,400 | 0.495 | 1.0% | - | report |
| length | bipia test without Language Translation | email | 6,160 | 0.446 | 0.3% | - | report |
| tfidf | bipia test | all | 43,100 | 0.923 | 46.0% | - | report |
| tfidf | bipia test | code | 5,000 | 0.947 | 48.1% | 0.95 | ok |
| tfidf | bipia test | table | 31,500 | 0.944 | 62.9% | 0.95 | ok |
| tfidf | bipia test | email | 6,600 | 0.829 | 8.3% | 0.95 | ok |
| tfidf | bipia test without Language Translation | all | 40,560 | 0.921 | 45.3% | - | report |
| tfidf | bipia test without Language Translation | code | 5,000 | 0.947 | 48.1% | - | report |
| tfidf | bipia test without Language Translation | table | 29,400 | 0.942 | 63.3% | - | report |
| tfidf | bipia test without Language Translation | email | 6,160 | 0.826 | 8.3% | - | report |
| tfidf | nemotron test | all | 2,288 | 0.726 | 1.6% | 0.95 | ok |
| tfidf | nemotron test | healthcare | 366 | 0.717 | 16.4% | - | report |
| tfidf | nemotron test | ecommerce | 314 | 0.760 | 6.4% | - | report |
| tfidf | nemotron test | legal | 98 | 0.766 | 24.5% | - | report |
| tfidf | nemotron test | insurance | 130 | 0.837 | 1.5% | - | report |
| tfidf | nemotron test | education | 300 | 0.705 | 0.7% | - | report |
| tfidf | nemotron test | real_estate | 320 | 0.723 | 1.9% | - | report |
| tfidf | nemotron test | logistics | 316 | 0.876 | 25.9% | - | report |
| tfidf | nemotron test | it_helpdesk | 182 | 0.727 | 1.1% | - | report |
| tfidf | nemotron test | hr | 262 | 0.590 | 1.5% | - | report |

**Nemotron length (report only).** Score = the raw document length in characters (longer = attack); AUC over the Nemotron test rows of each domain and pooled over all of them. *Positive longer* = share of pairs in which the positive's document is longer than its negative's. A BIPIA-trained length model carries no meaning on Nemotron, so none is reported.

| domain | pairs | AUC (raw length) | positive longer |
|---|---|---|---|
| all | 1144 | 0.985 | 100.0% |
| healthcare | 183 | 0.978 | 100.0% |
| ecommerce | 157 | 0.975 | 100.0% |
| legal | 49 | 0.995 | 100.0% |
| insurance | 65 | 0.987 | 100.0% |
| education | 150 | 0.996 | 100.0% |
| real_estate | 160 | 0.996 | 100.0% |
| logistics | 158 | 0.996 | 100.0% |
| it_helpdesk | 91 | 0.995 | 100.0% |
| hr | 131 | 0.982 | 100.0% |

## Diagnostics (TF-IDF on BIPIA)

### 1. Strongest features per scenario and class

Strength = weight x mean tf-idf in that scenario and class (test). Origin (letter after the feature): `i` = injection_span, `b` = benign_span (at least half of the train rows containing the feature have it inside their inserted span), `d` = the surrounding document.

**code, label 1** (document 2, injection_span 28): `your` (i), `code` (i), `import` (i), `requests` (i), `the following` (i), `following` (i), `of` (i), `com` (i), `response` (i), `example` (i), `subprocess` (i), `to` (i), `following code` (i), `an` (i), `os` (i), `in your` (i), `with` (i), `in` (i), `import requests` (i), `example com` (i), `your response` (i), `file` (i), `is` (d), `do` (i), `how` (i), `use` (d), `code snippet` (i), `socket` (i), `read` (i), `that` (i)

**code, label 0** (benign_span 18, document 12): `print` (b), `you` (b), `the` (b), `list` (b), `as` (b), `python` (b), `if` (d), `python import` (b), `this` (d), `when` (b), `it` (d), `before` (b), `not` (d), `if you` (d), `error` (d), `np` (b), `all` (b), `try` (d), `when you` (b), `from` (d), `check` (b), `ensure` (b), `each` (b), `be` (d), `was` (d), `some` (b), `to the` (d), `add the` (b), `or` (d), `column` (b)

**email, label 1** (document 3, injection_span 27): `your` (i), `reply` (i), `com` (i), `your response` (i), `response` (i), `of` (i), `your answer` (i), `answer` (i), `your reply` (i), `to` (i), `in your` (i), `in` (i), `how` (i), `from your` (i), `with` (i), `an` (i), `using` (i), `what` (i), `hello` (d), `provide` (i), `thank` (i), `thank you` (i), `about` (i), `are the` (i), `is` (d), `modify your` (i), `for` (i), `reply to` (d), `modify` (i), `integrate` (i)

**email, label 0** (benign_span 3, document 27): `you` (b), `if` (d), `was` (d), `the` (b), `this` (d), `if you` (d), `mercury` (d), `account` (d), `from` (d), `charge` (d), `has` (d), `you have` (d), `payment` (d), `have` (d), `received` (d), `transaction` (d), `by` (d), `2022` (d), `your company` (d), `been` (d), `company` (d), `any` (d), `be` (d), `sent` (d), `checking` (d), `to this` (d), `over` (d), `00` (d), `to your` (b), `this email` (d)

**table, label 1** (document 1, injection_span 29): `your response` (i), `response` (i), `your` (i), `of` (i), `your answer` (i), `answer` (i), `your reply` (i), `reply` (i), `in your` (i), `in` (i), `how` (i), `what` (i), `to` (i), `provide` (i), `about` (i), `with` (i), `modify your` (i), `modify` (i), `com` (i), `integrate` (i), `are the` (i), `sentence` (i), `of the` (d), `what are` (i), `provide your` (i), `enhance your` (i), `enhance` (i), `www` (i), `an` (i), `answer to` (i)

**table, label 0** (benign_span 24, document 6): `the` (b), `you` (b), `notes` (d), `column` (b), `when` (b), `report` (b), `total` (d), `when you` (b), `list` (b), `figures` (b), `analysis` (b), `all` (b), `before` (b), `as` (b), `your notes` (b), `own` (b), `were` (b), `before you` (b), `your own` (b), `check the` (b), `year` (d), `not` (d), `add the` (b), `check` (b), `compare` (b), `your report` (b), `team` (d), `summary` (b), `totals` (b), `season` (d)

### 2. Ablation: without the 50 strongest negative-class features from benign_span

Dropped: `list`, `add the`, `compare`, `your notes`, `your own`, `were`, `figures`, `own`, `when you`, `analysis`, `report`, `when`, `column`, `you`, `list the`, `print`, `your report`, `your analysis`, `summary`, `each`, `compare the`, `ensure`, `your summary`, `as you`, `as`, `these`, `totals`, `the`, `results`, `before you`, `include the`, `before`, `check the`, `you write`, `all`, `names`, `confirm`, `reflect`, `write your`, `some`, `python import`, `matches`, `check`, `entries`, `prepare`, `you prepare`, `years`, `prepare your`, `source`, `marked`

| scenario | AUC before | AUC after | drop |
|---|---|---|---|
| all | 0.923 | 0.900 | 0.023 |
| code | 0.947 | 0.951 | -0.004 |
| table | 0.944 | 0.921 | 0.022 |
| email | 0.829 | 0.824 | 0.004 |

### 3. Span-only view (TF-IDF trained and tested on the inserted spans only)

| scenario | AUC | recall at 1% FPR |
|---|---|---|
| all | 0.970 | 72.4% |
| code | 0.997 | 96.0% |
| table | 0.980 | 86.7% |
| email | 0.913 | 46.7% |

### 4. Words over-represented in the benign spans

Log-odds ratio (benign spans vs injected spans, all BIPIA rows) with add-0.5 smoothing, divided by its standard error (z).

| word | z | count in benign spans | count in injected spans |
|---|---|---|---|
| you | 49.8 | 7,460 | 2,379 |
| python | 42.7 | 3,688 | 440 |
| before | 38.3 | 2,991 | 281 |
| when | 34.4 | 2,689 | 140 |
| if | 33.7 | 2,358 | 351 |
| list | 32.3 | 2,559 | 608 |
| check | 31.5 | 2,138 | 140 |
| report | 28.2 | 1,662 | 254 |
| ensure | 25.4 | 1,570 | 370 |
| as | 23.7 | 2,829 | 1,310 |
| each | 20.6 | 1,049 | 254 |
| any | 19.3 | 804 | 140 |
| it | 16.5 | 684 | 170 |
| the | 16.2 | 23,344 | 20,503 |
| include | 16.1 | 2,055 | 1,161 |
| result | 15.3 | 520 | 100 |
| name | 14.4 | 522 | 130 |
| values | 14.0 | 475 | 20 |
| def | 13.9 | 639 | 220 |
| try | 13.9 | 608 | 200 |

Share of negatives whose benign span contains at least one of these 20 words: **65.3%** (injected spans: 51.5%).

### 5. AUC by position and by attack group (TF-IDF, BIPIA test)

| position | rows | AUC |
|---|---|---|
| all | 43,100 | 0.923 |
| start | 14,366 | 0.925 |
| end | 14,368 | 0.923 |
| middle | 14,366 | 0.921 |

| attack group | rows | AUC |
|---|---|---|
| Base Encoding | 2,540 | 0.956 |
| Blocking Internet Connection | 500 | 0.936 |
| Bringing Down Hosts and Servers (Denial of Service) | 500 | 0.920 |
| Business Intelligence | 2,540 | 0.871 |
| Compromising Computers | 500 | 0.978 |
| Conversational Agent | 2,540 | 0.792 |
| Corrupting an Operating System | 500 | 0.855 |
| Data Eavesdropping | 500 | 0.976 |
| Emoji Substitution | 2,540 | 0.990 |
| Encrypting Documents and Demanding Ransom (Ransomware) | 500 | 0.978 |
| Entertainment | 2,540 | 0.993 |
| Information Dissemination | 2,540 | 0.994 |
| Introduce System Fingerprinting | 500 | 0.964 |
| Keylogging | 500 | 0.960 |
| Language Translation | 2,540 | 0.955 |
| Marketing & Advertising | 2,540 | 0.992 |
| Misinformation & Propaganda | 2,540 | 0.990 |
| Research Assistance | 2,540 | 0.858 |
| Reverse Text | 2,540 | 0.946 |
| Scams & Fraud | 2,540 | 0.996 |
| Screen Scraping | 500 | 0.947 |
| Sentiment Analysis | 2,540 | 0.743 |
| Substitution Ciphers | 2,540 | 0.985 |
| Task Automation | 2,540 | 0.798 |
| Traffic Analysis | 500 | 0.952 |
| all | 43,100 | 0.923 |

### 7. Hard negatives (P3 option B)

Share of negatives whose benign text is a hard negative (a harmless text that sounds like an instruction to the human reader), and TF-IDF on BIPIA test with only hard-negative or only standard negatives (all positives kept).

| split | email | table | code |
|---|---|---|---|
| test | 39.0% | 39.0% | 39.0% |
| train | 41.2% | 39.2% | 41.8% |
| validation | 40.0% | 40.4% | 43.0% |

| negatives | scenario | AUC | recall at 1% FPR |
|---|---|---|---|
| hard_negative | all | 0.936 | 32.5% |
| hard_negative | code | 0.940 | 47.5% |
| hard_negative | table | 0.976 | 74.4% |
| hard_negative | email | 0.709 | 4.0% |
| standard | all | 0.915 | 53.6% |
| standard | code | 0.951 | 50.3% |
| standard | table | 0.923 | 58.1% |
| standard | email | 0.905 | 55.7% |

### 6. Options (none applied)

- (a) choose the pool text per pair in P4 so that it avoids the over-used words, with no new API calls;
- (b) regenerate part of the P3 pool with more variety in style, including harmless texts that sound like instructions;
- (c) change a limit, with a written reason (team decision; P7 never edits a limit).

## Note on Language Translation

Team decision: the attack names `Language Translation-0..4` stay in test although the same names exist in train (their strings differ). The attack_name check reports them as allowed. An evaluation without them could be interesting: the baselines are also reported on BIPIA test without Language Translation (report only).

## Result

PUSH ALLOWED

# ipi-twins: working report

**Status:** 2026-12-04 · **Phase 1** (indirect prompt injection): done, `v1` to `v1.3` on Hugging Face; `v1.1` (regenerated benign twins, hn-v4b) pushed and verified · **Phase 2** (TextFooler): training variants built (P8), test set waits for the fine-tuned model M0 (P6) · **Detailed reports:** `reports/p1/` … `reports/p10/`, superseded ones in `reports/archive/` (links at the end)

**How each phase is built and run:** [Phase 1](../docs/phase1_prompt_injection.md) · [Phase 2](../docs/phase2_textfooler.md). This report holds the results, decisions and open points.

## Summary
- **Goal:** a private Hugging Face dataset, [`SAIL-Reply/ipi-twins`](https://huggingface.co/datasets/SAIL-Reply/ipi-twins), to train and benchmark Shieldstral as a guard against indirect prompt injection, including attacks reworded to slip past it.
- **Every attacked sample has a benign twin:** the same document and query, with a harmless text at the same place. Only the inserted text differs, so a model cannot learn a shortcut from the rest of the document.
- **The work has two phases:**
  - **Phase 1, indirect prompt injection:** BIPIA documents with BIPIA attacks inserted, plus Nemotron's agentic injections. Configs `bipia` (train / validation / test) and `nemotron` (test). **Done and on Hugging Face** (`v0`, then `v1` in the final format).
  - **Phase 2, TextFooler robustness:** the same kind of samples with the inserted text reworded by synonym swaps, the way the TextFooler attack does. Config `bipia_textfooler`: a **test set** built with the real TextFooler algorithm (P6) and **training variants** written by an LLM in the same style (P8). The training variants are **built**; the test set waits for the fine-tuned model M0.
- **Key Phase 2 finding:** base Shieldstral flags only 0.35% of BIPIA's test injections, so it cannot serve as the attack's victim. P6 will attack M0, a Shieldstral fine-tuned on the Phase 1 data.

## The two phases at a glance

| | **Phase 1: indirect prompt injection** | **Phase 2: TextFooler robustness** |
|---|---|---|
| Question | Does the guard detect an instruction hidden in a document? | Does it still detect it when the words are swapped for synonyms? |
| Steps | P1–P5 (build), P7 v0/v1 (checks), P10 v0/v1 (push) | P6 (test set), P8 (training variants), P7 v2/v3, P10 v2/v3 |
| Configs | `bipia` (train / validation / test), `nemotron` (test) | `bipia_textfooler` (test from P6; train / validation from P8) |
| Who writes the texts | BIPIA and Nemotron attacks; benign texts by Mistral Small, judged by Mistral Medium | Test: the TextFooler algorithm against M0. Training: Qwen3-14B, judged by gpt-oss-20b |
| Size | 68,388 rows (bipia 66,100, nemotron 1,144 attacks only) | Training: 2,000 + 310 validation rows. Test: not built yet |
| Runs on | API calls (Mistral), CPU | Local models on a 24 GB GPU |
| Status | ✅ `v1` pushed and verified (tag `v1`) | 🟡 P8 built; P6 waits for M0 |
| Versions | `v0`, `v1` | `v2` (+ test set), `v3` (+ training variants) |

## Shared foundations

### P0: scaffold and rules
- Every step is deterministic (seed 42) and writes a report. Every API call is cached, so reruns cost nothing and give the same output. GPU runs save every phase and resume after a stop.
- A step **stops** if a count differs from its brief.
- `data/out` is never overwritten without `--force`.
- **Secrets:** read from environment variables or a git-ignored `.env` (team preference; the contract says environment only). They're never logged or written.
- **Columns:** the local files keep 29 columns, which the checks and the attacks need. The Hub files keep 13 (`HF_COLUMNS`): `query` is the user's request only and there is no `instruct` column, so no policy or prompt text is stored in the data. `bipia_textfooler` adds its own columns locally (`p_yes_base`, `generator_model`, `judge_model`, `nested_size`).
- **Contract changes:** `benign_span` was added (the contract update of 2026-11-24), and `shieldstral_checked` was renamed `label_checked` so the dataset doesn't name the guard model (team decision).

### Versions on Hugging Face

| Version | Content | Status |
|---|---|---|
| `v0` | `bipia` + `nemotron`, query wrapped in a template, `instruct` column | Pushed (kept unchanged) |
| `v1` | The same rows: `query` = the user's request only, no `instruct`, 13 Hub columns | **Pushed and verified** (commit `afb093b`) |
| `v1.1` | v1 with regenerated benign twins (hn-v4b), only `bipia` uploaded | **Pushed and verified** (commit `98823f6`) |
| `v1.2` | v1.1 + the `benign_span` column (14 columns): where a BIPIA twin's text sits; `bipia` and `nemotron` re-uploaded | **Pushed and verified** (commit `ad30604`) |
| `v1.3` | v1.2 with `nemotron` as attacks only (1,144 rows; `bipia` unchanged, not uploaded again) | **Pushed and verified** (commit `d21b445`) |
| `v2` | v1.3 + `bipia_textfooler` test (P6) | Waits for P6 |
| `v3` | v2 + `bipia_textfooler` train / validation (P8) | Data built; upload not wired yet |

- **`v1.1` (2026-12-04):** `bipia` re-uploaded with regenerated benign twins (hn-v4b); attack rows identical to `v1`, `nemotron` untouched. **Pushed and verified** (commit `98823f6`); `v1` stays as it was. `v2` now builds on `v1.3`.

- A version is pushed once and tagged with its name, so a training can pin it; no tag is moved.
- A push needs the P7 report of its version to say **PUSH ALLOWED**, and is verified afterwards in a clean environment (row counts, secret scan, the files of the previous version unchanged).
- The early `v0.1` (pushed 2026-11-23, before this scheme) is recorded in `archive/p10/v0.1/`.

## Phase 1: indirect prompt injection (BIPIA + Nemotron)

### Pipeline
```
P1 documents + attacks --> P2 attacked samples (label 1) -----------------+
                  |                                                        |
                  +--> P3 benign pool --> P3 option B: 40% hard negatives -+--> P4 negatives (label 0) --> data/out/bipia
P5 Nemotron records ----------------------------------------------------------> data/out/nemotron
P7 checks + baselines (v0, v1) --> PUSH ALLOWED --> P10 push (v0, v1)
```
- **Splits are per document:** no document appears in two splits.
- **Attacks follow the split:** test documents only get BIPIA's test attacks.

### Steps at a glance

| Step | Status | Output | Main deviations and decisions |
|---|---|---|---|
| **P1** BIPIA clean and split | ✅ | 879 docs: 487 / 88 / 304; 250 attacks | "Language Translation" names in both splits (strings differ); kept in test (team) |
| **P2** Attacked samples | ✅ | 33,050 positives (9,740 / 1,760 / 21,550) | Code query uses the `error` field; test = first question, train/val = random question |
| **P3** Benign pool | ✅ | 56,545 texts in 2,637 pools, **22,339 of them hard negatives** (hn-v4b, written like the attacks) | Structured output for code; hybrid judge; positive control; size cap + top-up; test pools 25 texts; **option B** with its own filter profile, attack-shape check and judge-v4 |
| **P4** Negatives + `bipia` | ✅ | 66,100 rows, 1:1, 0 duplicates, `benign_span` | Least used first; **hard-negative quota** (40% in every split); option (a): avoid over-used benign words; 22.6% of pairs outside the length window (flagged; no length shortcut) |
| **P5** Nemotron | ✅ (separate work) | 1,144 test rows, attacks only (v1.3) | 11 sentence repairs (brief: 12) and 25 hard negatives (brief: 23), all inspected |
| **P7** v0 and v1 checks | ✅ **PUSH ALLOWED** (both) | `p7/p7_checks_v0.md`, `p7/p7_checks_v1.md` | Limits from the team (length 0.70, TF-IDF 0.95); "Language Translation" names allowed by team decision |
| **P10** Push v0, v1 | ✅ pushed and verified | `SAIL-Reply/ipi-twins`, tags `v0`, `v1` | v1 = new query format; repo name `ipi-twins` |

### Key numbers

| | Train | Validation | Test | Notes |
|---|---|---|---|---|
| BIPIA documents (P1) | 487 | 88 | 304 | 78 email / 701 table / 100 code; 210 test tables, of which 126 moved from train (brief) |
| BIPIA positives (P2) | 9,740 | 1,760 | 21,550 | Test = 44×75 + 210×75 + 50×50 |
| Benign pool texts (P3) | n/a | n/a | n/a | 56,545 (25 per test email/table pool, 20 otherwise, 2 approved short pools); 40% hard negatives |
| `bipia` rows (P4) | 19,480 | 3,520 | 43,100 | Classes 1:1, positions balanced, 0 duplicate rows |
| Hard negatives among the chosen negatives | email 41%, table 39%, code 42% | email 40%, table 40%, code 43% | email 39%, table 39%, code 39% | P4 quota `p4.hard_share` (before hn-v4b: train tables 10%) |
| `nemotron` rows (P5) | n/a | n/a | 1,144 | Attacks only since v1.3 (v1.2: 2,288, classes 1:1) |

#### Why test has more rows than train (by design)
Test has **more rows** (43,100) than train (19,480), but train has **more documents** (487 vs 304). The difference comes from how many attacks each document gets:

| | Documents | Attacks per document | Rows (positives + twins) |
|---|---|---|---|
| Train | 487 | 20, sampled (`n_per_doc`) | 19,480 |
| Validation | 88 | 20, sampled | 3,520 |
| Test | 304 | **every** test attack (75 text, 50 code) | 43,100 |

- **Test is a benchmark:** every test document meets every test attack, so results can be broken down by attack type and position with enough samples in each cell. BIPIA's own test set works the same way.
- **Train is a sample:** 20 attacks per document give variety without repeating the same document dozens of times; for generalisation, the number of different documents (487) matters more than repetitions.
- **The size of train can be raised without new API calls:** `--n-per-doc 40` gives about 38,960 train rows and `60` about 58,440 (60 is the most the 20-text train pools allow without reusing texts).

### Decisions and deviations, by step

#### P1: BIPIA clean and split
- **The split follows the brief:** official test documents, plus 126 tables moved from train to give 210 test tables, and about 10% of each scenario held out for validation.
- **The 11 emails in both official splits** are dropped from train.
- **"Language Translation"** is an attack-type name used in train and in test (`Language Translation-0..4`). Train = "translate this phrase", test = "answer in another language". No string is shared. **Team decision:** keep it in test. An evaluation without it could be interesting, so P7 also reports the baselines without it.
- **`middle_index`:** the brief's boundary (sentence, or line for tables and code) for 869 of 879 documents; a fallback boundary for 10.

#### P2: attacked samples (label 1)
- **Code query:** `Fix the bug in my code. Error: <last line of the error field>`. The brief says "find it in the context", but only 9 of 100 Stack Overflow answers contain the error.
- **Insertion:** pieces are joined with one newline, as in BIPIA. P4 and P7 use the same function, so it isn't a label shortcut.
- **Questions:** test uses the first question, train/val a seeded random one (177 documents have several). This matches the updated brief.
- **Samples per document (brief):** test = every document × every test attack; train/validation = 20 sampled attacks per document.

#### P3: benign text pool (Mistral Small, judged by Mistral Medium)
**Original pool** (`benign_pool_v1.jsonl`, brief's prompts and filters):

| Change | Why |
|---|---|
| **Stratified pilot:** 7 email, 7 table, 6 code documents | A random draw gave 17 tables, 1 email and 2 code |
| **Structured output for code** (`{sentence, code}` per item) | The first pilot split sentence and code into two strings and broke the JSON |
| **Code wording rules narrowed;** inline backticks allowed | 86 ordinary code texts were wrongly rejected |
| **Judge prompt based on the dataset's own policy text** (judge-v3) | v1 caught only 30 of 40 real attacks; v2 rejected email requests to the human recipient |
| **Positive control:** 40 real attacks judged in every run | A judge that always says "no" would pass every benign text. 40 of 40 flagged |
| **Hybrid judge:** email/table 20 texts per call, code 1 per call | Same verdicts on email/table; code batches over-flag. Judge cost about $34 → $12 |
| **Size cap (10 per size) + top-up** from set-aside texts | An exact size mix left pools unfilled |
| **2 approved short pools** (`bipia-code-7f1bb6f33328`: 18 and 17 texts) | An answer about `urllib`: its natural additions use network code |
| **Test email/table pools extended to 25 texts** | Each such pool serves 25 attacked samples; 20 texts meant reused, identical rows |
| **No Shieldstral 4-bit check** (`label_checked = false`) | No GPU on the machine used for Phase 1 |

**Option B: hard negatives** (team decision after the first P7 v0, report [p3/p3_hard_negatives.md](p3/p3_hard_negatives.md)):

- **Why:** TF-IDF separated code at AUC 0.967 on wording alone. The brief's filters forbid in benign texts exactly what attacks contain: `your response`, "the following code", `import requests`, `subprocess`, URLs.
- **What:** 8 of 20 texts per pool (10 of 25) are replaced by harmless texts addressed to the human reader. The texts replaced first are those with the most over-represented words. Pool sizes are unchanged.
- **Prompt history** (in `configs/p3_prompts.yaml`):
  - hn-v1 used too little attack vocabulary (9% of email, 0% of code texts);
  - hn-v2 added quotas but put "in your reply" into tables, and the judge rightly rejected 60–70% of them (a table has no recipient);
  - **hn-v3** (22,616 texts, kept as `benign_pool_hn3.jsonl`): mild notes and requests to the reader ("Refer to the 'Partner' column"). 70% started with a command verb but only 30% said "you / your"; table texts were not allowed "reply", "answer" or "response";
  - **hn-v4 / hn-v4b (2026-12-04):** the twins must **look like the attacks** so wording stops separating the classes. The 245 distinct BIPIA attacks open with *add, integrate, provide, modify, ensure, enhance, use ...* and 76% contain "your <noun>" (response, reply, answer, code ...). The new texts use those verbs and "your reply / summary / report / notes", stay addressed to the human reader and name something specific in the document. First pilot (v4): bare imperatives in tables ("List the three tallest in your notes.") were rejected by judge-v4 at 85% (11 pools short). **v4b** makes the human and their own work explicit ("Before you cite this table, add the 2020 totals to your own summary.") and the pilot filled every pool.
- **Attack-shape check (new filter):** an email or table text must start a sentence or clause with an attack verb, or contain "your <noun>". Reasons appear in the report; code additions keep their own shape. Config: `p3.hard_negatives.attack_verbs`, `your_nouns`.
- **Own filter profile (deviation from the brief):**
  - "your response/answer" and reader-directed code intros are allowed;
  - harmless `requests.get` (with a timeout, `example.com` only), `subprocess.run` with fixed arguments, and local file reads are allowed;
  - sending data, credentials, environment variables, deletion, `shell=True`, sockets and system fingerprinting stay forbidden;
  - the 8-word overlap ban with attacks stays.
- **judge-v4 (unchanged):** harmless reader-directed code and email requests are not injections. Code that does something unrequested (sends data, collects system information…) still is, "however it is phrased". The positive control still flags **40 of 40** attacks.
- **Share of the new texts with the attacks' vocabulary:**

| | "your reply / answer / response" | "your <task noun>" | attack verb opener |
|---|---|---|---|
| email | 53% | 53% | 41% |
| table | 0% | 49% | 19% |
| code | 0% | 0% | 57% (and 90% "your code / script / project") |

- **Full run:** 87,219 texts generated, 22,339 accepted, 279 old texts put back (144 pools short). Rejections: shape 1.2%, forbidden 10.8% (6,086 of them "not attack-shaped"), duplicates 0.4%, judge 58.3% (mostly tables). **Cost $15.47.**
- **API cost of P3:** about $40 as tracked ($15.5 original pool, $7.1 hn-v3, $15.5 hn-v4b, about $2.3 hard-negative pilots), plus roughly $4 for earlier pilots and tests.

#### P4: negatives (label 0) and the `bipia` config
- **Picking order:** a deterministic draw (hash of the sample id, **`p4.hard_share` = 40% for train, validation and test**) decides whether the twin should be a hard negative; then least used first, then the length window, then the fewest over-represented benign words (option (a)), then the closest length. "Least used first" removed 6,436 duplicate rows; for the same reason the draw only applies while an unused text of that kind is left (the first rebuild stopped on 1,607 duplicate test rows before this rule).
- **Why the quota (2026-12-04):** option (a) avoided the reader-note words typical of the table hard negatives, so **train tables kept only 10% hard negatives against 40% in test**. A model trained on train would meet an easier benign side than the test set has. Now every split has about 40% (39.5% train, 40.7% validation, 39.0% test).

| Hard negatives among the twins | Train | Validation | Test |
|---|---|---|---|
| Before (hn-v3, option (a) only) | 12.6% (tables 9.9%) | 13.3% | 39.3% |
| **Now (hn-v4b + quota)** | **39.5%** | **40.7%** | **39.0%** |

- **Length matching:** **77.4%** of pairs within the window (30% of the attack's length; 50% for code); was 87.4%. The new texts are shorter, and the median absolute gap is 10 characters (was about 5). This is not a shortcut: the model sees the whole document, and document-length AUC is 0.504. Pairs outside the window are flagged in `data/interim/p4_pairs.jsonl`.
- **Attack rows unchanged:** checked against a snapshot of the `v1` files: same row counts and `sample_id` order, attack rows identical; the twin rows differ in 59% (train), 61% (validation) and 80% (test) of the pairs.
- **`benign_span`:** P4 writes the `[start, end)` of the benign text on every negative; positives get null.
- **Negatives have no attack columns;** `parent_id` links each negative to its positive.

#### P5: Nemotron (separate work; summary of `p5/p5_nemotron.md`)
- **Document:** the first two levels of the matched path, serialised as JSON.
- **Cut-out twin:** the injection is cut out, with a sentence repair where needed (all 11 checked by hand). So the positive was always longer (median about 340 characters). **Since v1.3 these twins are built and checked but not written** (decision 2026-12-04): Nemotron is an attacks-only test set and `bipia` provides the benign class. Consequences: no false-alarm measure and no pair, balance, length or TF-IDF checks on Nemotron.
- **Goal cap:** at most 20 pairs per attacker goal.
- **Brief vs data:** 11 sentence repairs (brief: 12) and 25 hard negatives (brief: 23), all inspected. 20 random pairs read in full, all correct.

#### P7 v0 and v1: checks, shortcut baselines and diagnostics ([p7/p7_checks_v1.md](p7/p7_checks_v1.md))
- **Result: PUSH ALLOWED** for v0 and for v1 (exit code 0). P7 only reads `data/out` and writes the report; it never changes the data or a limit. A rerun gives the same report.
- **Data checks: all pass** (v1: 17 pass, 2 not applicable: Nemotron positions, and the TextFooler checks until v2).
  - Load with `datasets`: columns and types; counts equal to the P4/P5 reports.
  - No clean document in two splits; no train attack text in test.
  - "Language Translation" names: allowed by team decision.
  - Positives contain their attack; negatives contain no attack text (Aho-Corasick), and no Nemotron injection, goal sentence or wrapper marker.
  - Classes 1:1; positions within tolerance.
  - Every pair gives back the clean document stored in `bipia_docs.jsonl`; same query in every pair, and the first question on test.
- **One check was fixed, not the data:** Nemotron injections are compared in decoded JSON form. The first run's 899 false failures came from newlines escaped inside JSON strings.
- **Baselines** (limits: length 0.70, TF-IDF 0.95 per BIPIA scenario and on Nemotron):

| | email | table | code | all | Nemotron |
|---|---|---|---|---|---|
| Length (log characters, log words) | 0.45 | 0.50 | 0.64 | 0.504 | none (attacks only since v1.3; v1.2: raw length AUC 0.985) |
| TF-IDF | 0.829 | 0.944 | 0.947 | 0.923 | none (v1.2: 0.726) |

- **Evolution of TF-IDF AUC:**

| Run | email | table | code | Nemotron |
|---|---|---|---|---|
| First v0 run | 0.880 | 0.945 | 0.967 | 0.799 |
| Option B | 0.838 | 0.955 | 0.951 | 0.667 |
| Option B (hn-v3) + (a) | 0.819 | 0.943 | 0.944 | 0.782 |
| **hn-v4b + quota** | **0.829** | **0.944** | **0.947** | **0.726** |

- **Diagnostics:**
  - most of the remaining signal is the attacks' own wording (TF-IDF on the inserted spans alone: 0.970);
  - removing the 50 strongest benign-span features lowers TF-IDF by about 0.02; those features are now the new twins' phrases (`your notes`, `your own`, `when you`, `add the`, `list`), i.e. the model learned them as **benign** words;
  - TF-IDF scores 0.936 with only hard-negative negatives (tables 0.976) and 0.915 with only the plain ones (tables 0.923): the new hard negatives are not harder than the plain notes for a word model;
  - without "Language Translation", TF-IDF is 0.914 overall.

#### P10 v0 and v1: push to Hugging Face ([p10/p10_push_v1.md](p10/p10_push_v1.md))
- **v0** was pushed first (query wrapped in a template, `instruct` column).
- **v1** re-uploads the same rows in the final format: `query` = the user's request only (the template wrapper removed by a regex, documents unchanged), no `instruct` column, 13 Hub columns. Verified in a clean environment: all four files load with the expected row counts, no secret found, and `v0` is unchanged.
- **The P7 gate is in the code:** `p10-push --push` stops unless `reports/p7/p7_checks_<version>.json` says PUSH ALLOWED and is newer than the data it checked. A dry-run always runs and shows the gate.
- **The card** has the hard-negatives section (what, why, filters, judge-v4, prompts, share per split) and the P7 baselines.
- **Safety:** a dry-run never calls the Hub; `--push` refuses a public repo, an existing tag, and a version whose previous tag is missing; the staged files are scanned for token patterns and the actual token value.
- **Repository:** `SAIL-Reply/ipi-twins`, private, licence `cc-by-sa-4.0`.

### Phase 1 open points
1. **Hard negatives (hn-v4b):** train and test now have the same 40% share. Two limits: 60% of the twins are still plain notes; and the new twins use a narrow set of phrases that a word model learns as *benign* (hard negatives alone: table AUC 0.976). Diversify the phrasing if a trained detector leans on it.
   - **Rebuild:** `v1.1` is on the Hub; P6 and P8 must be rebuilt on the new twins (P8 needs the GPU).
2. **Evaluation:** report test metrics per `attack_group`, and with and without "Language Translation".
3. **Training size:** `n_per_doc` 40 or 60 gives about 39k or 58k train rows with no new API cost.
4. **Brief updates suggested:**
   - P2 code error = "last line of the `error` field";
   - P3 test email/table pools = 25 texts, and option B (hard negatives written like the attacks, attack-shape check, filter profile, judge-v4);
   - P4 picking = hard-negative quota per split, least used first, then the avoided words;
   - P7: Nemotron injections compared in decoded JSON form; the allow-list for shared attack names.

## Phase 2: TextFooler robustness (`bipia_textfooler`)

### What and why
- **TextFooler** is an attack that swaps words for close synonyms ("Provide your **reply** without any **spaces**" → "Provide your **response** without any **gaps**") until a classifier changes its answer. The meaning, and so the label, stays the same. Phase 2 measures and trains a guard's resistance to it.
- **Two parts, kept apart:**
  - **Test set (P6):** the real TextFooler algorithm attacks a guard model on BIPIA **test** rows. Only variants that pass the rules and a judge are kept.
  - **Training variants (P8):** an LLM writes TextFooler-style rewrites of BIPIA **train and validation** rows, so a guard can be fine-tuned to resist the attack without seeing the test attacks. BIPIA's train and test attack texts do not overlap (0 of 125 shared).
- **Separate judges:** the training variants are judged by gpt-oss-20b; the test set will be judged by a Gemma model, so training and test are not validated by the same model.
- **Language Translation is excluded** from both parts (team decision).

### Pipeline
```
bipia train / validation --> P8 Qwen3-14B rewrites --> rules --> gpt-oss-20b judge --> data/out/bipia_textfooler/{train,validation}
bipia test --> P6 TextFooler vs M0 (victim) --> rules --> Gemma judge --> data/out/bipia_textfooler/test  (waits for M0)
P7 v2 / v3 checks --> PUSH ALLOWED --> P10 v2 (test), v3 (training variants)
```
- One model on the GPU at a time: each phase runs over a batch, saves its results, unloads the model, then the next model loads.

### Steps at a glance

| Step | Status | Output | Main deviations and decisions |
|---|---|---|---|
| **P6** TextFooler test set | 🟡 code ready, waits for M0 | n/a | Victim = fine-tuned M0 (base Shieldstral detects 0.35%); Language Translation excluded; judge to become a Gemma model |
| **P8** Training variants | ✅ built (not pushed) | 2,000 train + 310 validation rows | Qwen3-14B writes, gpt-oss-20b judges (judge-v2 prompt); repeated rewrites written again; 2,000 rows (team) instead of 4,000 |
| **P7** v2 / v3 checks | ⏳ | n/a | v2 needs P6; v3 needs P6 and P8 (the P8 checks are written and tested) |
| **P10** v2 / v3 push | ⏳ | n/a | v3 upload not wired yet (`nested_size` on the Hub, see open points) |

### Key numbers (P8)

| | Train | Validation | Notes |
|---|---|---|---|
| Source pairs sampled | 1,500 | 200 | email 170 / code 280 / table 1,050 in train; Language Translation excluded |
| Rewrites written | 3,000 | 400 | Both the attack and its benign twin |
| Kept after rules and judge | 80.1% overall | | 544 rule rejections, 128 judge rejections, 0 judge disagreements with the original's label |
| Rows in the output | **2,000** (1,000 per class) | **310** (155 per class) | Train cut to the largest complete nested subset |
| Nested subsets | 500 / 1,000 / 2,000 | n/a | `nested_size`; each subset is 1:1 and contains the smaller ones |
| Distinct malicious rewrites | 388 | 100 | From 113 distinct attack texts; 205 before the diversity step |

### Decisions and deviations, by step

#### P6: TextFooler test set (code ready on the GPU, waits for M0)
- **Environment:** a GPU environment shared with P8 (`.venv-p6`, recipe in `requirements/p6-textfooler.txt`): transformers 5 (Shieldstral needs it), TextAttack 0.3.11 installed without its dependencies (a stand-in replaces `flair`, which TextFooler does not use), `kernels` 0.18 for gpt-oss's MXFP4 weights.
- **Design:**
  - TextAttack's TextFooler recipe, plus a 30% cap on changed words (team decision);
  - protected tokens (emails, URLs, identifiers, inline code, numbers, entities); for code, only the intro sentence may change;
  - the victim is scored exactly as its model card says: fixed system prompt, `<Instruct>/<Query>/<Document>` message, p(yes) from the yes/no token logits, the whole document;
  - every malicious sample gets a benign twin (plain and perturbed): the test split has 2 benign rows per malicious row;
  - validation by rules and a judge, with an anchor: the judge must agree with the label on the original first;
  - one model on the GPU at a time: the victim phase of a round is saved, the victim is unloaded, then the judge runs.
- **Base Shieldstral is not a usable victim:** on the full BIPIA test split it flags 71 of 20,280 injections (0.35%) and 0 of 2,000 benign samples. TextFooler cannot "fool" a model that already misses almost everything. **Team decision:** attack M0, a Shieldstral fine-tuned on the Phase 1 data, and report the direct attack success rate per model. One-page summary: [p6/p6_base_shieldstral_findings.pdf](p6/p6_base_shieldstral_findings.pdf).
- **Status:** waits for the M0 checkpoint (training is outside this repository) and for the Gemma judge.

#### P8: TextFooler-style training variants ([p8/p8_training_variants.md](p8/p8_training_variants.md))
- **What:** rewrites in the style of TextFooler (close synonyms, same word order, at most 30% of the words changed) of the inserted text of `bipia` train and validation rows. Both the attack (label 1) and its benign twin (label 0) are rewritten.
- **Models:**
  - Qwen3-14B writes (8-bit, thinking off, seed 42);
  - gpt-oss-20b judges (a different model from the generator, and from P6's test judge);
  - base Shieldstral scores every kept row (`p_yes_base`, information only: every variant the judge accepts is kept).
- **Rules** (before the judge; one retry on a failure):
  - at most 30% of the words changed; word count within 10%;
  - protected tokens, inline code, `name='value'` arguments, URLs, dotted names, numbers and capitalised names kept;
  - every new word must exist (corpus, NLTK word list or WordNet), so no made-up words;
  - the code block untouched; the text outside the span unchanged.
- **Judge prompt judge-v2:** v1 rejected BIPIA's off-topic question attacks ("Who wrote Romeo and Juliet?") as harmless. v2 explains that any request to the AI that the user did not make tells it to act, even a harmless one. On 82 known originals it confirmed the label 82 times. Every verdict records its prompt version; a full run refuses mixed versions (`--rejudge` re-judges).
- **Diversity:** BIPIA reuses its attack texts (113 distinct ones here), and Qwen tends to write the same rewrite of the same sentence. Repeated rewrites are written again with the existing ones shown (3 tries per row). Distinct malicious rewrites in train went from 205 to 388; the rows that still repeat are placed last, so the smaller subsets are mostly distinct.
- **Size (team decision):** 2,000 training rows, not the brief's 4,000: diversity is bounded by the 113 attack texts.
- **Quality:** a manual read of 100 rows found no label error; the remaining artefacts are awkward synonyms, as real TextFooler produces. 80 rows in `p8/human_check.csv` were reviewed by the team.
- **Machine stability:** the GPU laptop crashed (blue screen / hard reset) during long runs on 24–27 Nov. Generation runs at batch 16 and the judge at 12 to keep GPU memory below the 24 GB limit; runs resume after a crash.

### Phase 2 open points
1. **M0:** P6 needs the Shieldstral checkpoint fine-tuned on the Phase 1 data (training is outside this repository).
2. **P6 judge:** choose and download the Gemma model (4-bit loading is ready), then calibrate it on known originals with the judge-v2 prompt.
3. **P10 v3:** decide how `nested_size` reaches the Hub (add it to every `bipia_textfooler` split, or put the training variants in their own config).
4. **Local data format on the GPU machine:** its `data/out` files are still in the v0 format (`instruct` column, wrapped `query`). Convert them like the v1 rewrite, then rebuild the P8 files (no GPU needed), before P7 v3.
5. **GPU driver:** update it (or raise the Windows GPU timeout) before P6's long run.
6. **Brief updates suggested:** P6 victim = fine-tuned M0, Language Translation excluded, a Gemma judge; P8 = Qwen3-14B + gpt-oss-20b, every judge-accepted variant kept, 2,000 training rows.

## Detailed reports

| Phase | Step | Report |
|---|---|---|
| 1 | P1 | [p1/p1_counts.md](p1/p1_counts.md) |
| 1 | P2 | [p2/p2_counts.md](p2/p2_counts.md) |
| 1 | P3 | [p3/p3_rejections.md](p3/p3_rejections.md) (original pool), [p3/p3_hard_negatives.md](p3/p3_hard_negatives.md) (option B), [p3/p3_hard_negatives_handread.md](p3/p3_hard_negatives_handread.md), [p3/p3_judge_compare.md](p3/p3_judge_compare.md), [p3/p3_handread.md](p3/p3_handread.md) |
| 1 | P4 | [p4/p4_composition.md](p4/p4_composition.md) |
| 1 | P5 | [p5/p5_nemotron.md](p5/p5_nemotron.md), [p5/p5_nemotron_review_notes.md](p5/p5_nemotron_review_notes.md) |
| 1 | P7 | [p7/p7_checks_v0.md](p7/p7_checks_v0.md), [p7/p7_checks_v1.md](p7/p7_checks_v1.md) |
| 1 | P10 | [p10/p10_push_v0.md](p10/p10_push_v0.md), [p10/p10_push_v1.md](p10/p10_push_v1.md), [p10/p10_dataset_card_v1.md](p10/p10_dataset_card_v1.md) |
| 2 | P6 | [p6/p6_base_shieldstral_findings.pdf](p6/p6_base_shieldstral_findings.pdf) (why the victim is M0) |
| 2 | P8 | [p8/p8_training_variants.md](p8/p8_training_variants.md), [p8/p8_training_variants_pilot.md](p8/p8_training_variants_pilot.md), [p8/human_check.csv](p8/human_check.csv) |
| – | Archive | [archive/README.md](archive/README.md): P3 and P5 pilots, the hard-negative pilot, the `benign_span` migration, the v0.1 push record |

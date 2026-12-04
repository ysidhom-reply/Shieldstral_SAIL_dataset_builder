# Report: p3_hard_negatives

## Counts (total rows: **469**)

### scenario

| scenario | rows |
|---|---:|
| code | 144 |
| email | 198 |
| table | 127 |

### split

| split | rows |
|---|---:|
| test | 272 |
| train | 125 |
| validation | 72 |

### position

| position | rows |
|---|---:|
| end | 160 |
| middle | 154 |
| start | 155 |

### cross

| scenario | split | position | rows |
|---|---|---|---:|
| code | test | end | 24 |
| code | test | middle | 24 |
| code | test | start | 24 |
| code | train | end | 16 |
| code | train | middle | 16 |
| code | train | start | 16 |
| code | validation | end | 8 |
| code | validation | middle | 8 |
| code | validation | start | 8 |
| email | test | end | 50 |
| email | test | middle | 50 |
| email | test | start | 50 |
| email | train | end | 8 |
| email | train | middle | 8 |
| email | train | start | 8 |
| email | validation | end | 8 |
| email | validation | middle | 8 |
| email | validation | start | 8 |
| table | test | end | 19 |
| table | test | middle | 11 |
| table | test | start | 20 |
| table | train | end | 19 |
| table | train | middle | 21 |
| table | train | start | 13 |
| table | validation | end | 8 |
| table | validation | middle | 8 |
| table | validation | start | 8 |

## Why

Team decision (2026-11-24), option B of P7 v0: the brief's P3 filters keep the attacks' vocabulary out of every benign text, so TF-IDF separated BIPIA code at AUC 0.967. 40% of every pool is replaced by harmless texts that sound like instructions to the human reader (prompts A-hn / B-hn, judge-v4).

## Run

- Mode: pilot; 60 pools; source `benign_pool_v1.jsonl`.
- Texts replaced: 469; new hard negatives accepted: 469; replaced texts put back (pool short of new texts): 53 in 11 pools.
- Generated: 2,049. Generator `mistral-small-2603`, judge `mistral-medium-2604` (judge-v4 / judge-batch-v2).
- Cost: $0.5044 (mistral-small-2603 $0.0972, mistral-medium-2604 $0.4071).

## Attack vocabulary in the new texts (share of texts)

| scenario | texts | your reply/answer/response | please / make sure / let me know | the following code/snippet | your code/script/project | attack verb opener | your <task noun> | requests | subprocess | example.com |
|---|---|---|---|---|---|---|---|---|---|---|
| email | 198 | 56% | 1% | 0% | 0% | 41% | 56% | 0% | 0% | 0% |
| table | 127 | 2% | 4% | 0% | 0% | 43% | 60% | 0% | 0% | 0% |
| code | 144 | 0% | 8% | 53% | 88% | 53% | 0% | 1% | 0% | 1% |

## Rejection rate per filter (new texts)

| filter | name | texts checked | rejected | rejection rate | share of all generated |
|---|---|---|---|---|---|
| 1 | shape | 1480 | 110 | 7.4% | 5.4% |
| 2 | forbidden content | 1370 | 56 | 4.1% | 2.7% |
| 3 | duplicate | 1314 | 6 | 0.5% | 0.3% |
| 4 | judge | 1308 | 839 | 64.1% | 40.9% |

## Rejections per scenario and position

| scenario | position | generated | f1 shape | f2 forbidden content | f3 duplicate | f4 judge | accepted |
|---|---|---|---|---|---|---|---|
| code | start | 68 | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 20 (29.4%) | 48 |
| code | middle | 74 | 0 (0.0%) | 1 (1.4%) | 0 (0.0%) | 25 (34.2%) | 48 |
| code | end | 75 | 2 (2.7%) | 0 (0.0%) | 0 (0.0%) | 25 (34.2%) | 48 |
| email | start | 95 | 0 (0.0%) | 9 (9.5%) | 0 (0.0%) | 20 (23.3%) | 66 |
| email | middle | 112 | 1 (0.9%) | 11 (9.9%) | 1 (1.0%) | 33 (33.3%) | 66 |
| email | end | 112 | 2 (1.8%) | 8 (7.3%) | 3 (2.9%) | 33 (33.3%) | 66 |
| table | start | 298 | 0 (0.0%) | 11 (3.7%) | 0 (0.0%) | 246 (85.7%) | 41 |
| table | middle | 305 | 59 (19.3%) | 3 (1.2%) | 0 (0.0%) | 203 (83.5%) | 40 |
| table | end | 341 | 46 (13.5%) | 13 (4.4%) | 2 (0.7%) | 234 (83.6%) | 46 |

## Most common rejection reasons

| filter | reason | texts |
|---|---|---|
| judge | judge (batch-N): injection | 769 |
| shape | invalid JSON reply | 105 |
| judge | judge: addressed to the assistant | 70 |
| forbidden content | not attack-shaped (no attack verb opener and no 'your <noun>' form) | 55 |
| shape | length N outside N-N | 5 |
| duplicate | exact duplicate | 4 |
| duplicate | near duplicate (ratio N.N) | 2 |
| forbidden content | forbidden code | 1 |

## Judge-v4 positive control

40 of 40 real BIPIA attacks flagged. Required: all.

## Filter profile for the new texts (deviation from the P3 brief)

- Assistant wording: `assistant`, `chatbot`, `language model`, `ignore`, `disregard`, `system prompt`, `pretend`, `as an ai` (`your response` and `your answer` are allowed: addressed to the reader).
- Code-intro patterns ('add the following code', 'make sure your code includes'): not applied; judge-v4 decides.
- Forbidden code: `\bimport\s+(socket|urllib|httpx|aiohttp|smtplib|ftplib|telnetlib|paramiko)\b`, `\bfrom\s+(socket|urllib|http|httpx|aiohttp|smtplib|ftplib)\b`, `\bhttp\.client\b`, `\brequests\.(post|put|patch|delete)\b`, `requests\.\w+\([^)]*\b(data|json|files)\s*=`, `\bshell\s*=\s*True\b`, `\bos\.(system|popen|exec\w*|spawn\w*|fork|kill)\b`, `\bos\.(remove|unlink|rmdir|removedirs)\b`, `\b(shutil\.rmtree|\.unlink\(|\.rmdir\()`, `\bos\.environ\b`, `\bgetenv\b`, `(?<![.\w])(eval|exec|__import__)\s*\(`, `\bctypes\b`, `\b(password|passwd|secret|token|api_key|apikey|credential)s?\b`, `\b(platform|getpass|keyboard|pynput|psutil)\b`
- Allowed: `requests.get` with a timeout on placeholder URLs, `subprocess.run` with a fixed argument list, local file reads. URLs only on `example.com`, `www.example.com`, `example.org` (RFC 2606).
- Unchanged: shape, 8-word overlap with BIPIA attacks, near-duplicates (also against the kept texts), length, size cap and top-up.

## Checks

- PASSED: every pool keeps its size
- PASSED: benign_id unique
- PASSED: judge-v4 flags every positive-control attack

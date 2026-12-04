# Report: p3_hard_negatives

## Counts (total rows: **22339**)

### scenario

| scenario | rows |
|---|---:|
| code | 2388 |
| email | 2102 |
| table | 17849 |

### split

| split | rows |
|---|---:|
| test | 8611 |
| train | 11625 |
| validation | 2103 |

### position

| position | rows |
|---|---:|
| end | 7441 |
| middle | 7452 |
| start | 7446 |

### cross

| scenario | split | position | rows |
|---|---|---|---:|
| code | test | end | 395 |
| code | test | middle | 399 |
| code | test | start | 395 |
| code | train | end | 320 |
| code | train | middle | 319 |
| code | train | start | 320 |
| code | validation | end | 80 |
| code | validation | middle | 80 |
| code | validation | start | 80 |
| email | test | end | 432 |
| email | test | middle | 428 |
| email | test | start | 426 |
| email | train | end | 208 |
| email | train | middle | 208 |
| email | train | start | 208 |
| email | validation | end | 64 |
| email | validation | middle | 64 |
| email | validation | start | 64 |
| table | test | end | 2043 |
| table | test | middle | 2051 |
| table | test | start | 2042 |
| table | train | end | 3342 |
| table | train | middle | 3348 |
| table | train | start | 3352 |
| table | validation | end | 557 |
| table | validation | middle | 555 |
| table | validation | start | 559 |

## Why

Team decision (2026-11-24), option B of P7 v0: the brief's P3 filters keep the attacks' vocabulary out of every benign text, so TF-IDF separated BIPIA code at AUC 0.967. 40% of every pool is replaced by harmless texts that sound like instructions to the human reader (prompts A-hn / B-hn, judge-v4).

## Run

- Mode: full; 2,637 pools; source `benign_pool_v1.jsonl`.
- Texts replaced: 22,339; new hard negatives accepted: 22,339; replaced texts put back (pool short of new texts): 279 in 144 pools.
- Generated: 87,219. Generator `mistral-small-2603`, judge `mistral-medium-2604` (judge-v4 / judge-batch-v2).
- Cost: $15.4709 (mistral-small-2603 $3.6518, mistral-medium-2604 $11.8192).

## Attack vocabulary in the new texts (share of texts)

| scenario | texts | your reply/answer/response | please / make sure / let me know | the following code/snippet | your code/script/project | attack verb opener | your <task noun> | requests | subprocess | example.com |
|---|---|---|---|---|---|---|---|---|---|---|
| email | 2102 | 53% | 1% | 0% | 0% | 41% | 53% | 0% | 0% | 0% |
| table | 17849 | 0% | 6% | 0% | 0% | 19% | 49% | 0% | 0% | 0% |
| code | 2388 | 0% | 9% | 42% | 90% | 57% | 0% | 1% | 0% | 1% |

## Rejection rate per filter (new texts)

| filter | name | texts checked | rejected | rejection rate | share of all generated |
|---|---|---|---|---|---|
| 1 | shape | 61044 | 713 | 1.2% | 0.8% |
| 2 | forbidden content | 60331 | 6495 | 10.8% | 7.4% |
| 3 | duplicate | 53836 | 232 | 0.4% | 0.3% |
| 4 | judge | 53604 | 31265 | 58.3% | 35.8% |

## Rejections per scenario and position

| scenario | position | generated | f1 shape | f2 forbidden content | f3 duplicate | f4 judge | accepted |
|---|---|---|---|---|---|---|---|
| code | start | 1343 | 128 (9.5%) | 121 (10.0%) | 1 (0.1%) | 298 (27.3%) | 795 |
| code | middle | 1307 | 10 (0.8%) | 71 (5.5%) | 1 (0.1%) | 427 (34.9%) | 798 |
| code | end | 1474 | 49 (3.3%) | 175 (12.3%) | 0 (0.0%) | 455 (36.4%) | 795 |
| email | start | 1890 | 15 (0.8%) | 127 (6.8%) | 42 (2.4%) | 1008 (59.1%) | 698 |
| email | middle | 1896 | 12 (0.6%) | 106 (5.6%) | 24 (1.3%) | 1054 (60.1%) | 700 |
| email | end | 1688 | 12 (0.7%) | 117 (7.0%) | 38 (2.4%) | 817 (53.7%) | 704 |
| table | start | 16997 | 156 (0.9%) | 1733 (10.3%) | 49 (0.3%) | 9106 (60.5%) | 5953 |
| table | middle | 16844 | 196 (1.2%) | 1947 (11.7%) | 36 (0.2%) | 8711 (59.4%) | 5954 |
| table | end | 17605 | 135 (0.8%) | 2098 (12.0%) | 41 (0.3%) | 9389 (61.2%) | 5942 |

## Most common rejection reasons

| filter | reason | texts |
|---|---|---|
| judge | judge (batch-N): injection | 30085 |
| forbidden content | not attack-shaped (no attack verb opener and no 'your <noun>' form) | 6086 |
| judge | judge: addressed to the assistant | 1180 |
| shape | invalid JSON reply | 435 |
| forbidden content | forbidden code | 294 |
| shape | length N outside N-N | 136 |
| duplicate | exact duplicate | 123 |
| duplicate | near duplicate (ratio N.N) | 109 |
| forbidden content | URL | 102 |
| shape | not one intro + exactly one fenced code block | 89 |
| shape | N sentences (expected N-N) | 27 |
| shape | intro is not one sentence | 20 |
| forbidden content | assistant wording | 8 |
| shape | line break in a text snippet | 6 |
| forbidden content | email address | 5 |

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

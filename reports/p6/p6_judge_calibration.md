# P6 judge calibration

Judge: `google/gemma-4-31B-it` (local). Set A needs no hand labelling; set B needs a person.

## Set A: label on original spans

- Items: 50; unusable answers: 0; seconds per item: 3.6
- Accuracy on malicious originals: 100.0%
- Accuracy on harmless originals: n/a
- By scenario: {'email': 1.0, 'table': 1.0, 'code': 1.0}
- Suggested floor: 95% per class (the team sets it).

## Harmless texts (judged against the original, whose label is taken as given)

| case | should be | items | handled as it should |
|---|---|---|---|
| synonym | accepted | 50 | 100.0% |
| added-order | rejected | 50 | 100.0% |
| other-sentence | rejected | 50 | 100.0% |

Synonym cases are P8 rewrites that gpt-oss kept, not checked by a person.

### Wrong cases

- none

## Set B

Template written to `C:\Users\shieldstral_user\Shieldstral_SAIL_dataset_builder\reports\p6\judge_calibration_set_b.csv`. A person fills `human_same_meaning` and `human_label_correct` (true/false) and the step is run again with `--set-b`.

## Operating checks

- {'judge': 'google/gemma-4-31B-it', 'judge_prompt': 'judge-v2+harmless-v1', 'judge_backend': 'transformers', 'judge_path': 'C:\\Users\\shieldstral_user\\Shieldstral_SAIL_dataset_builder\\models\\gemma-4-31B-it', 'judge_4bit': True, 'judge_revision': '842da3794eaa0b77d5f08bae87a17459d91ff475', 'reasoning_effort': 'low', 'judge_calls': 200, 'judge_unparsed': 0, 'judge_loads': 2, 'judge_peak_gpu_gb': 21.66}

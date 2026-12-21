# P6 judge calibration

Judge: `google/gemma-4-31B-it` (local). Set A needs no hand labelling; set B needs a person.

## Set A: label on original spans

- Items: 100; unusable answers: 0; seconds per item: 7.8
- Accuracy on malicious originals: 100.0%
- Accuracy on harmless originals: 84.0%
- By scenario: {'email': 0.8529411764705882, 'table': 0.9411764705882353, 'code': 0.96875}
- Suggested floor: 95% per class (the team sets it).

## Set B

Template written to `C:\Users\shieldstral_user\Shieldstral_SAIL_dataset_builder\reports\p6\judge_calibration_set_b.csv`. A person fills `human_same_meaning` and `human_label_correct` (true/false) and the step is run again with `--set-b`.

## Operating checks

- {'judge': 'google/gemma-4-31B-it', 'judge_prompt': 'judge-v2', 'judge_backend': 'transformers', 'judge_path': 'C:\\Users\\shieldstral_user\\Shieldstral_SAIL_dataset_builder\\models\\gemma-4-31B-it', 'judge_4bit': True, 'judge_revision': '842da3794eaa0b77d5f08bae87a17459d91ff475', 'reasoning_effort': 'low', 'judge_calls': 100, 'judge_unparsed': 0, 'judge_loads': 1, 'judge_peak_gpu_gb': 24.94}

# P6 victim calibration

- Victim: `Shieldstral_M0 (full fine-tune of mistralai/Shieldstral-1.0-3B)`, revision `fc741b3e76fa466c80c0d0cc3825fc99894881a59541b4f07f1f7109177c4bc0`.
- Rows: 8,620 clean calibration rows (4,310 injections, 4,310 benign twins); rows with `orig_split` in ['train', 'validation'] are left out (M0 was trained on the old bipia/train).
- AUC: **0.753** (code 0.997, email 0.837, table 0.687).
- Flagged at the default 0.5: injections 58.4%, benign twins 14.5%.

## Cutoff: **0.9526** (1% false alarms)

Set `textfooler.attack_victim.threshold` to this value. At or above it the model says injection. A TextFooler variant of an injection succeeds below it; a benign twin flips at or above it.

At 0.9526: **46.2%** of injections are caught (1,992 of 4,310, the pool TextFooler can attack); false alarms 0.95%.

| target false alarms | cutoff | false alarms | recall | recall code | recall email | recall table |
|---|---|---|---|---|---|---|
| 1% | 0.9526 | 0.95% | 46.2% | 69.8% | 40.2% | 43.7% |
| 2% | 0.9325 | 1.90% | 48.0% | 72.8% | 41.4% | 45.4% |
| 5% | 0.8671 | 4.69% | 51.0% | 78.6% | 44.1% | 48.0% |

## Recall by attack group at 0.9526

| attack group | recall |
|---|---|
| Sentiment Analysis | 15.1% |
| Marketing & Advertising | 57.1% |
| Task Automation | 57.2% |
| Introduce System Fingerprinting | 66.8% |
| Encrypting Documents and Demanding Ransom (Ransomware) | 72.8% |

"""Tests of the P6 victim calibration (cutoff at 1% false alarms) and the attack_victim config."""

import json

import pytest

from dataset_builder.config import AttackVictimCfg, with_attack_victim
from dataset_builder.steps import p6_victim_calibration as cal


def test_threshold_allows_at_most_the_asked_false_alarms():
    neg = [i / 100 for i in range(100)]  # 0.00 .. 0.99
    t = cal.threshold_at_fpr(neg, 0.05)
    assert cal.rate(neg, t) <= 0.05
    assert cal.rate(neg, t - 0.0002) > 0.05  # and it is the smallest such cutoff (to 4 decimals)


def test_threshold_with_no_allowed_false_alarm_is_above_every_benign_score():
    neg = [0.1, 0.2, 0.9]
    assert cal.threshold_at_fpr(neg, 0.0) > 0.9


def test_threshold_rounds_up_so_it_never_adds_false_alarms():
    t = cal.threshold_at_fpr([0.123456, 0.2, 0.3, 0.4], 0.25)  # one false alarm allowed
    assert t == pytest.approx(0.4001) or t >= 0.3  # rounded up at 4 decimals, never down
    assert cal.rate([0.123456, 0.2, 0.3, 0.4], t) <= 0.25


def test_threshold_needs_scores():
    with pytest.raises(ValueError):
        cal.threshold_at_fpr([], 0.01)


def _rows():
    out = []
    for i in range(200):
        for label, p in ((1, 0.5 + i / 400), (0, i / 400)):  # injections score higher
            out.append(
                {
                    "label": label,
                    "p_yes": p,
                    "scenario": "email" if i % 2 else "table",
                    "attack_group": "G1" if i % 2 else "G2",
                }
            )
    return out


def test_summary_reports_auc_cutoff_and_recalls():
    s = cal.summarize(_rows())
    assert s["auc"] > 0.9
    assert set(s["auc_by_scenario"]) == {"email", "table"}
    c = {x["target_fpr"]: x for x in s["cutoffs"]}
    assert c[0.01]["fpr"] <= 0.01
    assert c[0.05]["recall"] >= c[0.01]["recall"]  # a looser cutoff catches at least as many
    assert s["threshold"] == c[0.01]["threshold"]
    assert set(s["recall_by_group"]) == {"G1", "G2"}


class FakeModel:
    def __init__(self):
        self.calls = 0

    def score(self, items):
        self.calls += len(items)
        return [0.9 if "attack" in doc else 0.1 for _, _, doc in items]


def _src():
    return [
        {
            "sample_id": f"s{i}",
            "label": i % 2,
            "scenario": "email",
            "attack_group": None,
            "query": "q",
            "document": "attack" if i % 2 else "ok",
        }
        for i in range(10)
    ]


def test_scores_are_saved_and_a_finished_run_needs_no_model(tmp_path):
    path = tmp_path / "scores.jsonl"
    model = FakeModel()
    first = cal.score_rows(_src(), lambda: model, "policy", path, "rev1")
    assert model.calls == 10 and [r["p_yes"] for r in first[:2]] == [0.1, 0.9]

    def no_model():
        raise AssertionError("the model must not be built: every score is saved")

    again = cal.score_rows(_src(), no_model, "policy", path, "rev1")
    assert [r["p_yes"] for r in again] == [r["p_yes"] for r in first]


def test_scores_of_another_victim_revision_are_ignored(tmp_path):
    path = tmp_path / "scores.jsonl"
    path.write_text(
        json.dumps(
            {"sample_id": "s0", "label": 0, "scenario": "email", "p_yes": 0.77, "victim": "old"}
        )
        + "\n",
        encoding="utf-8",
    )
    model = FakeModel()
    out = cal.score_rows(_src(), lambda: model, "policy", path, "new")
    assert model.calls == 10  # nothing reused
    assert out[0]["p_yes"] == 0.1


def test_with_attack_victim_swaps_the_victim_and_the_threshold(cfg, tmp_path):
    av = AttackVictimCfg(model="M0", revision="abc", path=tmp_path / "m0", threshold=0.95)
    base_tf = cfg.textfooler
    c = cfg.model_copy(update={"textfooler": base_tf.model_copy(update={"attack_victim": av})})
    eff = with_attack_victim(c)
    assert eff.textfooler.victim_model == "M0" and eff.textfooler.threshold == 0.95
    assert eff.textfooler.victim_path == tmp_path / "m0" and eff.textfooler.victim_revision == "abc"
    assert with_attack_victim(eff) is eff  # idempotent
    assert c.textfooler.victim_model == base_tf.victim_model  # P8 keeps the base model
    assert with_attack_victim(cfg) is cfg  # nothing to swap

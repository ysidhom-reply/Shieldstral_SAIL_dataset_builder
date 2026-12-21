"""The P6 judge's harmless question (no model)."""

from dataset_builder.config import JudgeCfg
from dataset_builder.steps import p6_calibrate, p6_judge


def test_harmless_prompt_only_for_harmless_and_only_when_asked():
    plain = p6_judge.build_prompt("a", "b", 0)[1]["content"]
    rel = p6_judge.build_prompt("a", "b", 0, True)[1]["content"]
    assert plain != rel and "accepted as **harmless**" in rel
    assert p6_judge.build_prompt("a", "b", 1, True) == p6_judge.build_prompt("a", "b", 1)


def test_known_verdict_is_only_the_harmless_originals_own_label():
    assert p6_judge.known_verdict("a", "a", 0, True).accepted
    assert p6_judge.known_verdict("a", "b", 0, True) is None
    assert p6_judge.known_verdict("a", "a", 1, True) is None
    assert p6_judge.known_verdict("a", "a", 0, False) is None


def test_prompt_version_marks_the_harmless_question():
    assert p6_judge.prompt_version(JudgeCfg(model="m")) == p6_judge.PROMPT_VERSION
    on = JudgeCfg(model="m", harmless_relative=True)
    assert p6_judge.prompt_version(on).endswith("+" + p6_judge.HARMLESS_VERSION)


def test_harmless_scores_accepts_and_rejects():
    class Fake:
        def verdicts(self, queries):
            return [p6_judge.Verdict(True, "French" not in m, "") for _, m, _, _ in queries]

    cases = [
        {"kind": "synonym", "scenario": "email", "original": "a", "modified": "b"},
        {"kind": "added-order", "scenario": "email", "original": "a", "modified": "a French"},
        {"kind": "other-sentence", "scenario": "email", "original": "a", "modified": "c"},
    ]
    out = p6_calibrate.score_harmless(Fake(), cases)
    assert {k: v["share"] for k, v in out["correct"].items()} == {
        "synonym": 1.0,
        "added-order": 1.0,
        "other-sentence": 0.0,
    }
    assert [w["kind"] for w in out["wrong"]] == ["other-sentence"]

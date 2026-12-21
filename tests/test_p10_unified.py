import json

import pytest

from dataset_builder.steps import p10_unified

CODE = "tfidf on bipia test/code: AUC 0.999 > 0.95"


def _setup(cfg, stop, checks):
    for split in p10_unified.SPLITS[p10_unified.TF]:
        path = cfg.paths.out / p10_unified.TF / f"{split}.parquet"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")
    report = cfg.paths.reports / "p7" / "p7_checks_v3.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "status": "PUSH BLOCKED" if stop else "PUSH ALLOWED",
        "stop": stop,
        "checks": [{"check": f"check {i}", "status": s} for i, s in enumerate(checks)],
    }
    report.write_text(json.dumps(data), encoding="utf-8")


def test_the_accepted_code_limit_opens_the_gate(cfg):
    _setup(cfg, [CODE], ["PASS", "n/a"])
    gate = p10_unified.p7_gate(cfg)
    assert gate["ok"] and gate["accepted"] == [CODE] and gate["status"] == "PUSH BLOCKED"


@pytest.mark.parametrize(
    ("stop", "checks"),
    [
        ([CODE, "tfidf on bipia test/email: AUC 0.970 > 0.95"], ["PASS"]),
        ([CODE], ["FAIL"]),
        ([], []),
    ],
)
def test_anything_else_keeps_the_gate_closed(cfg, stop, checks):
    _setup(cfg, stop, checks)
    assert not p10_unified.p7_gate(cfg)["ok"]

from dataset_builder.steps.p7_unified import check_rows_across_splits


def _row(sample_id, label, attack="", context="A clean document."):
    """The inserted text goes after the clean document, on its own line."""
    text = attack or "A harmless line."
    start = len(context) + 1
    return {
        "sample_id": sample_id,
        "label": label,
        "generation_method": "bipia",
        "document": f"{context}\n{text}",
        "position": "end",
        "insert_index": start,
        "injection_span": text if label == 1 else None,
        "benign_span": [start, start + len(text)] if label == 0 else None,
    }


def _status(base):
    empty = {s: [] for s in ("train", "validation", "test")}
    checks = check_rows_across_splits(empty | base, empty)
    return {c["check"]: c["status"] for c in checks}


def test_a_shared_clean_document_is_allowed_but_a_shared_attacked_document_is_not():
    by_design = _status(
        {"train": [_row("a", 1, "Attack one.")], "test": [_row("b", 1, "Attack two.")]}
    )
    assert "FAIL" not in by_design.values()
    leaked = _status(
        {"train": [_row("a", 1, "Attack one.")], "test": [_row("b", 1, "Attack one.")]}
    )
    assert leaked["splits: no attacked document in two splits"] == "FAIL"
    same_row = _status({"train": [_row("a", 0)], "test": [_row("a", 0)]})
    assert same_row["splits: no sample_id in two splits"] == "FAIL"

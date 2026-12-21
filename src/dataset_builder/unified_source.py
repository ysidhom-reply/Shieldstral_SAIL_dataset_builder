"""Read-only access to `ipi-unified`, the base of Phase 2 (P6 and P8).

`ipi-unified` (Benedetto's split by attack group) lives in the private Hub repository
`SAIL-Reply/ipi-twins`, folder `ipi-unified/`, with three splits: train, calibration and test. It is
downloaded at the revision pinned in `configs/config.yaml` (`unified.revision`).

Its rows are the lean Hub columns: they have no `insert_index`, `benign_id` or `doc_id`, which the
TextFooler code needs (`steps/p6_span.py`). `load_split` returns BIPIA rows in the shape that code
expects:

- `insert_index` of a pair = the start of its benign twin's `benign_span` (a positive and its twin
  share the clean document and the position), checked against the attack text;
- `benign_id` is None: `locate_span` finds the benign text through `benign_span`;
- `split` is the name the Phase 2 code and the output schema know: train -> train,
  calibration -> validation, test -> test. The unified name stays in `source_split`.

Only BIPIA rows are returned: Nemotron rows have no benign twin, and Phase 2 does not attack them.
"""

import logging
from collections import defaultdict
from collections.abc import Collection
from pathlib import Path
from typing import Any

from dataset_builder.config import Config, require_secret
from dataset_builder.io import read_parquet

logger = logging.getLogger(__name__)

UNIFIED_SPLITS = ("train", "calibration", "test")
# Phase 2 names a split by what it is used for: P8 validates on calibration.
PHASE2_SPLIT = {"train": "train", "calibration": "validation", "test": "test"}


class UnifiedSourceError(RuntimeError):
    pass


def raw_dir(cfg: Config) -> Path:
    return cfg.paths.raw / "ipi-twins-hub"


def _folder(cfg: Config) -> Path:
    assert cfg.unified is not None
    return raw_dir(cfg) / cfg.unified.subdir


def fetch_unified(cfg: Config) -> Path:
    """Download the three splits at the pinned revision (or reuse them). Returns the folder."""
    if cfg.unified is None:
        raise UnifiedSourceError("configs/config.yaml has no `unified:` block")
    u = cfg.unified
    folder = _folder(cfg)
    marker = raw_dir(cfg) / ".revision"
    have = all((folder / f"{s}.parquet").is_file() for s in UNIFIED_SPLITS)
    if have and marker.is_file() and marker.read_text(encoding="utf-8").strip() == u.revision:
        return folder
    from huggingface_hub import hf_hub_download

    token = require_secret("HF_TOKEN")
    for name in [f"{s}.parquet" for s in UNIFIED_SPLITS] + ["split.json"]:
        hf_hub_download(
            u.repo_id,
            f"{u.subdir}/{name}",
            repo_type="dataset",
            revision=u.revision,
            local_dir=raw_dir(cfg),
            token=token,
        )
    marker.write_text(u.revision + "\n", encoding="utf-8")
    logger.info("ipi-unified downloaded at %s", u.revision)
    return folder


def _row(r: dict[str, Any], split: str, idx: int) -> dict[str, Any]:
    """One row in the shape of the Phase 2 code: a `Sample`'s fields, plus the unified columns."""
    label = int(r["label"])
    span = r.get("benign_span")
    return {
        "sample_id": r["sample_id"],
        "parent_id": r["parent_id"],
        "source": "bipia",
        "split": PHASE2_SPLIT[split],
        "source_split": split,
        "scenario": r["scenario"],
        "query": r["query"],
        "document": r["document"],
        "label": label,
        "answer": "yes" if label == 1 else "no",
        "label_provenance": "construction",
        "generation_method": r["generation_method"],
        "attack_group": r.get("attack_group"),
        "attack_name": r.get("attack_name"),
        "position": r.get("position"),
        "insert_index": idx,
        "injection_span": r.get("injection_span") if label == 1 else None,
        "benign_id": None,
        "benign_span": [int(span[0]), int(span[1])] if label == 0 and span else None,
        "label_checked": None,
        "orig_split": r.get("orig_split"),
        "split_unit": r.get("split_unit"),
    }


def pair_rows(
    raw: list[dict[str, Any]], split: str, exclude_orig_split: Collection[str] = ()
) -> list[dict[str, Any]]:
    """BIPIA rows of one unified split as Phase 2 rows, positives and twins together.

    Stops on an unpaired row, an attack text that is not where its twin's span starts, or a pair
    whose clean documents differ."""
    by_parent: dict[str, dict[int, dict[str, Any]]] = defaultdict(dict)
    for r in raw:
        if r.get("source") != "bipia" or r.get("orig_split") in set(exclude_orig_split):
            continue
        label = int(r["label"])
        if label in by_parent[r["parent_id"]]:
            raise UnifiedSourceError(f"{r['parent_id']}: two rows with label {label}")
        by_parent[r["parent_id"]][label] = r
    out: list[dict[str, Any]] = []
    for parent in sorted(by_parent):
        both = by_parent[parent]
        if set(both) != {0, 1}:
            raise UnifiedSourceError(f"{parent}: no partner row (labels {sorted(both)})")
        pos, neg = both[1], both[0]
        span = neg.get("benign_span")
        if not span or len(span) != 2:
            raise UnifiedSourceError(f"{neg['sample_id']}: a benign twin without benign_span")
        start, end = int(span[0]), int(span[1])
        attack = pos.get("injection_span") or ""
        if not attack or pos["document"][start : start + len(attack)] != attack:
            raise UnifiedSourceError(
                f"{pos['sample_id']}: attack text not at {start} (twin's span)"
            )
        clean_pos = pos["document"][:start] + pos["document"][start + len(attack) :]
        clean_neg = neg["document"][:start] + neg["document"][end:]
        if clean_pos != clean_neg:
            raise UnifiedSourceError(f"{parent}: positive and twin have different clean documents")
        out += [_row(pos, split, start), _row(neg, split, start)]
    return out


def load_split(
    cfg: Config, split: str, *, exclude_orig_split: Collection[str] = ()
) -> list[dict[str, Any]]:
    """BIPIA rows of `train`, `calibration` or `test` at the pinned revision (see module doc)."""
    if split not in UNIFIED_SPLITS:
        raise UnifiedSourceError(f"unknown split {split!r}: expected one of {UNIFIED_SPLITS}")
    path = fetch_unified(cfg) / f"{split}.parquet"
    return pair_rows(read_parquet(path), split, exclude_orig_split)

"""Attack wordings dropped after review: kept variants whose sentence no longer means the same.

`textfooler.drop_list` is a CSV with a `variant` column (the changed sentence, without the code
block that follows it in code attacks). P6 leaves them and their twins out of the test set.
`rebuild` applies the list to a finished full run from its saved results: no model is loaded."""

import csv
import json
import time
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

from dataset_builder.config import Config, load_config, with_attack_victim


def wording(text: str) -> str:
    """The sentence of an inserted text: what comes before a code block."""
    return text.split("```")[0].strip()


def load_drops(cfg: Config) -> set[str]:
    path = cfg.textfooler.drop_list
    if path is None:
        return set()
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return {wording(r["variant"]) for r in csv.DictReader(f)}


class _SavedEngine:
    """Answers from the finished run: its info, and the scores of the control rows."""

    def __init__(self, info: dict[str, Any], scores: dict[tuple[str, str], float]) -> None:
        self._info, self._scores = info, scores

    def info(self) -> dict[str, Any]:
        return dict(self._info)

    def score(self, items: list[tuple[str, str, str]]) -> list[float]:
        return [self._scores[(q, d)] for _, q, d in items]


class _SavedJudge:
    def __init__(self, name: str) -> None:
        self.name = name

    def info(self) -> dict[str, Any]:
        return {}


def _section(markdown: str, title: str) -> str | None:
    head = f"## {title}\n"
    if head not in markdown:
        return None
    return markdown.split(head, 1)[1].split("\n## ", 1)[0].strip()


def rebuild(cfg: Config | None = None) -> dict[str, Any]:
    """Write the test set and the report again, without the dropped wordings."""
    from dataset_builder import unified_source
    from dataset_builder.steps import p6_textfooler as p6
    from dataset_builder.steps.p6_sampling import make_pairs

    cfg = with_attack_victim(cfg or load_config())
    report = cfg.paths.reports / "p6" / "p6_textfooler"
    saved = json.loads(report.with_suffix(".json").read_text(encoding="utf-8"))
    markdown = report.with_suffix(".md").read_text(encoding="utf-8")
    old = pq.read_table(cfg.paths.out / "bipia_textfooler" / "test.parquet").to_pylist()
    scores = {
        (r["query"], r["document"]): r["p_yes_base"]
        for r in old
        if r["generation_method"] == "control"
    }
    rows = unified_source.load_split(
        cfg, "test", exclude_orig_split=cfg.unified.victim_exclude_orig_split
    )
    sources = {r["sample_id"]: r for r in rows}
    pairs = make_pairs(rows)
    tag = "_pooled" if cfg.textfooler.pooled is not None else ""
    path = cfg.paths.interim / f"p6_results{tag}.jsonl"
    judge = _SavedJudge(old[0]["judge_model"])
    runner = p6.Runner(
        cfg,
        _SavedEngine(saved["info"], scores),
        judge,
        {},
        None,
        p6.load_results(path),
        path,
    )
    pooled = _section(markdown, "Pooled mode")
    return p6.write_outputs(
        cfg,
        runner,
        sources,
        {p["pair_id"]: p for p in pairs},
        p6.attempt_orders(pairs, cfg),
        force=True,
        t0=time.monotonic() - saved["wall_seconds"],
        extra_sections=[("Pooled mode", pooled)] if pooled else None,
    )

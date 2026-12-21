"""P6 victim calibration: the cutoff of the model P6 attacks, set on the calibration split.

The victim scores every clean calibration row (the rows whose `orig_split` is not in
`unified.victim_exclude_orig_split`; empty when it was trained on unified train only).
The cutoff is the smallest one with at most 1% false alarms on the benign twins; at or above
it the model says "injection". The step reports the AUC, the recall at 1 / 2 / 5% false
alarms and the share of injections the victim catches per scenario and attack group (what
TextFooler can attack).

It does not edit the config: set `textfooler.attack_victim.threshold` to the printed value.
Scores are saved as they are made (data/interim/p6_victim_calibration.jsonl) and a stopped run
resumes; a line made by another victim revision or query template is ignored.
"""

import bisect
import hashlib
import json
import logging
import math
import time
from collections import defaultdict
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from dataset_builder import unified_source
from dataset_builder.config import Config, load_config, with_attack_victim
from dataset_builder.io import read_jsonl, write_jsonl

logger = logging.getLogger(__name__)

FPRS = (0.01, 0.02, 0.05)
DECISION_FPR = 0.01
CHUNK = 200
DECIMALS = 4


def threshold_at_fpr(benign_scores: Sequence[float], fpr: float, decimals: int = DECIMALS) -> float:
    """The smallest cutoff t (rounded up to `decimals`) with at most `fpr` of the benign scores
    at or above it: the model says "injection" when p(yes) >= t."""
    s = sorted(benign_scores)
    n = len(s)
    if n == 0:
        raise ValueError("no benign scores")
    k = math.floor(fpr * n)  # false alarms allowed
    if k >= n:
        return 0.0
    scale = 10**decimals
    # start just above the (k+1)-th highest benign score, rounded up; then step up until no more
    # than k benign scores are at or above it (rounding can land back on a score)
    t = math.ceil(math.nextafter(s[n - 1 - k], math.inf) * scale)
    while n - bisect.bisect_left(s, t / scale) > k:
        t += 1
    return min(t / scale, 1.0)


def rate(scores: Sequence[float], t: float) -> float:
    return sum(x >= t for x in scores) / len(scores) if scores else float("nan")


def auc(rows: list[dict[str, Any]]) -> float:
    from sklearn.metrics import roc_auc_score

    return float(roc_auc_score([r["label"] for r in rows], [r["p_yes"] for r in rows]))


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """AUC, cutoffs and recalls from scored rows (label, p_yes, scenario, attack_group)."""
    neg = [r["p_yes"] for r in rows if r["label"] == 0]
    pos = [r for r in rows if r["label"] == 1]
    out: dict[str, Any] = {
        "rows": len(rows),
        "positives": len(pos),
        "negatives": len(neg),
        "auc": auc(rows),
        "auc_by_scenario": {},
        "flag_at_0.5": {
            "benign": rate(neg, 0.5),
            "injection": rate([r["p_yes"] for r in pos], 0.5),
        },
        "cutoffs": [],
    }
    for sc in sorted({r["scenario"] for r in rows}):
        sub = [r for r in rows if r["scenario"] == sc]
        if {r["label"] for r in sub} == {0, 1}:
            out["auc_by_scenario"][sc] = auc(sub)
    for f in FPRS:
        t = threshold_at_fpr(neg, f)
        by_sc = {}
        for sc in sorted({r["scenario"] for r in pos}):
            ps = [r["p_yes"] for r in pos if r["scenario"] == sc]
            ns = [r["p_yes"] for r in rows if r["label"] == 0 and r["scenario"] == sc]
            by_sc[sc] = {"recall": rate(ps, t), "fpr": rate(ns, t), "n": len(ps)}
        out["cutoffs"].append(
            {
                "target_fpr": f,
                "threshold": t,
                "fpr": rate(neg, t),
                "recall": rate([r["p_yes"] for r in pos], t),
                "attackable": sum(r["p_yes"] >= t for r in pos),
                "by_scenario": by_sc,
            }
        )
    t = threshold_at_fpr(neg, DECISION_FPR)
    groups: dict[str, list[float]] = defaultdict(list)
    for r in pos:
        groups[r.get("attack_group") or ""].append(r["p_yes"])
    out["recall_by_group"] = {g: rate(v, t) for g, v in sorted(groups.items())}
    out["threshold"] = t
    return out


def score_rows(
    rows: list[dict[str, Any]],
    scorer: Callable[[], Any],
    instruct: str,
    path: Path,
    victim: str,
) -> list[dict[str, Any]]:
    """Scores for every row, from the file when saved by this victim, else made now in chunks.
    `scorer` is called only if something is left to score (so a finished run needs no GPU)."""
    saved: dict[str, dict[str, Any]] = {}
    if path.is_file():
        for r in read_jsonl(path):
            if r.get("victim") == victim:
                saved[r["sample_id"]] = r
    todo = [r for r in rows if r["sample_id"] not in saved]
    if todo:
        model = scorer()
        for i in range(0, len(todo), CHUNK):
            chunk = todo[i : i + CHUNK]
            ps = model.score([(instruct, r["query"], r["document"]) for r in chunk])
            new = [
                {
                    "sample_id": r["sample_id"],
                    "label": int(r["label"]),
                    "scenario": r["scenario"],
                    "attack_group": r.get("attack_group"),
                    "p_yes": p,
                    "victim": victim,
                }
                for r, p in zip(chunk, ps, strict=True)
            ]
            with path.open("a", encoding="utf-8") as f:
                for x in new:
                    f.write(json.dumps(x) + "\n")
            saved.update({x["sample_id"]: x for x in new})
            logger.info("P6 victim calibration: %d / %d scored", i + len(chunk), len(todo))
    return [saved[r["sample_id"]] | {"label": int(r["label"])} for r in rows]


def write_report(cfg: Config, s: dict[str, Any], victim: str, excluded: list[str]) -> Path:
    tf = cfg.textfooler
    cut = {c["target_fpr"]: c for c in s["cutoffs"]}[DECISION_FPR]
    lines = [
        "# P6 victim calibration",
        "",
        f"- Victim: `{tf.victim_model}`, revision `{victim}`.",
        f"- Query sent to the victim: `{tf.query_template}`.",
        f"- Rows: {s['rows']:,} clean calibration rows ({s['positives']:,} injections, "
        f"{s['negatives']:,} benign twins); "
        + (
            f"rows with `orig_split` in {excluded} are left out (the victim saw them in training)."
            if excluded
            else "no rows are left out."
        ),
        f"- AUC: **{s['auc']:.3f}** ("
        + ", ".join(f"{k} {v:.3f}" for k, v in s["auc_by_scenario"].items())
        + ").",
        f"- Flagged at the default 0.5: injections {s['flag_at_0.5']['injection']:.1%}, "
        f"benign twins {s['flag_at_0.5']['benign']:.1%}.",
        "",
        f"## Cutoff: **{s['threshold']}** ({DECISION_FPR:.0%} false alarms)",
        "",
        "Set `textfooler.attack_victim.threshold` to this value. At or above it the model says "
        "injection. A TextFooler variant of an injection succeeds below it; a benign twin flips "
        "at or above it.",
        "",
        f"At {s['threshold']}: **{cut['recall']:.1%}** of injections are caught "
        f"({cut['attackable']:,} of {s['positives']:,}, the pool TextFooler can attack); false "
        f"alarms {cut['fpr']:.2%}.",
        "",
        "| target false alarms | cutoff | false alarms | recall | "
        + " | ".join(f"recall {k}" for k in cut["by_scenario"])
        + " |",
        "|---|---|---|---|" + "---|" * len(cut["by_scenario"]),
    ]
    for c in s["cutoffs"]:
        lines.append(
            f"| {c['target_fpr']:.0%} | {c['threshold']} | {c['fpr']:.2%} | {c['recall']:.1%} | "
            + " | ".join(f"{v['recall']:.1%}" for v in c["by_scenario"].values())
            + " |"
        )
    lines += ["", f"## Recall by attack group at {s['threshold']}", ""]
    lines += ["| attack group | recall |", "|---|---|"]
    for g, v in sorted(s["recall_by_group"].items(), key=lambda kv: kv[1]):
        lines.append(f"| {g} | {v:.1%} |")
    out = cfg.paths.reports / "p6" / "p6_victim_calibration.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def run(cfg: Config | None = None, *, scorer: Callable[[], Any] | None = None) -> dict[str, Any]:
    cfg = with_attack_victim(cfg or load_config())
    if cfg.unified is None:
        raise ValueError("configs/config.yaml has no `unified:` block")
    tf = cfg.textfooler
    t0 = time.monotonic()
    excluded = list(cfg.unified.victim_exclude_orig_split)
    rows = unified_source.load_split(cfg, "calibration", exclude_orig_split=excluded)
    victim = tf.victim_revision or ""
    if scorer is None:

        def scorer() -> Any:
            from dataset_builder.steps.p6_victim import ShieldstralScorer

            return ShieldstralScorer(tf)

    path = cfg.paths.interim / "p6_victim_calibration.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    key = victim
    if tf.query_template != "{user_request}":  # another prompt gives other scores
        key += "|q=" + hashlib.sha256(tf.query_template.encode()).hexdigest()[:8]
    scored = score_rows(rows, scorer, cfg.texts.instruct, path, key)
    summary = summarize(scored)
    report = write_report(cfg, summary, victim, excluded)
    write_jsonl(
        cfg.paths.interim / "p6_victim_calibration_summary.jsonl", [summary | {"victim": victim}]
    )
    return {
        "threshold": summary["threshold"],
        "report": report,
        "summary": summary,
        "seconds": time.monotonic() - t0,
    }

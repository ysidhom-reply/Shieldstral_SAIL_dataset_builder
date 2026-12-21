"""P6, pooled mode: run TextFooler once per distinct attack text, then test its variants everywhere.

The test pool holds only about 140 distinct attack texts, and the same text sits in thousands of
documents. Attacking every pair repeats the same work, so this mode splits it in two:

1. seeds: for each distinct attack text (scenario + the whole inserted text) TextFooler runs on a
   few pairs of different documents until the text has `min_candidates` distinct kept variants (the
   judge accepted them) or `max_seed_attempts` runs were made. This is the normal per-pair path
   (`Runner.work`), so the seeds are attacked in context and judged like any other candidate;
2. verify: every other pair that carries one of these texts is tested with each variant of its
   text: the variant is put into the pair's document and the victim scores it once. The pair is
   kept when a variant scores below the threshold. The variant was judged once, on its seed: the
   judge reads only the two inserted texts, not the document, so the verdict holds for every pair
   that carries the same text. A variant is used for at most `max_per_variant` pairs.

A kept pair is a normal `malicious` record (`origin: "pooled"`), so the output, the report and the
checks are the same as in the per-pair mode. There are no perturbed twins in this mode: the plain
twins of the kept pairs are the controls. The pilot works on a share of the attack texts and
scales the hours up.
"""

import hashlib
import logging
import math
import time
from collections import Counter, defaultdict
from typing import Any

from dataset_builder.config import Config
from dataset_builder.io import rng
from dataset_builder.reports import write_counts_report
from dataset_builder.schema import instruct_text
from dataset_builder.steps import p6_report
from dataset_builder.steps.p6_sampling import SCENARIOS, attempt_orders
from dataset_builder.steps.p6_span import locate_span
from dataset_builder.steps.p6_textfooler import (
    Runner,
    effective_targets,
    release,
    round_take,
    write_outputs,
)

logger = logging.getLogger(__name__)

TextKey = tuple[str, str]  # (scenario, the whole inserted attack text)


def text_key(pair: dict[str, Any]) -> TextKey:
    """The attack text of a pair: what the judge reads, so a verdict holds for the whole group."""
    return pair["scenario"], locate_span(pair["pos"]).inserted()


def group_by_text(orders: dict[str, list[dict[str, Any]]]) -> dict[TextKey, list[dict[str, Any]]]:
    """Pairs of the attempt orders grouped by attack text, in attempt order (documents spread)."""
    groups: dict[TextKey, list[dict[str, Any]]] = defaultdict(list)
    for s in SCENARIOS:
        for p in orders[s]:
            groups[text_key(p)].append(p)
    return dict(groups)


def pick_texts(groups: dict[TextKey, Any], fraction: float, cfg: Config) -> set[TextKey]:
    """The pilot's share of the attack texts of each scenario (seeded)."""
    chosen: set[TextKey] = set()
    for s in SCENARIOS:
        keys = sorted(k for k in groups if k[0] == s)
        rng(f"p6:pooled:texts:{s}", cfg).shuffle(keys)
        chosen |= set(keys[: max(math.ceil(fraction * len(keys)), 1)] if keys else [])
    return chosen


def seed_candidates(runner: Runner) -> dict[TextKey, list[dict[str, Any]]]:
    """The kept seed records per attack text, one per distinct variant (the first made)."""
    out: dict[TextKey, dict[str, dict[str, Any]]] = defaultdict(dict)
    for r in runner.results.values():
        if r["kind"] == "malicious" and r["status"] == "kept" and r.get("origin") != "pooled":
            out[(r["scenario"], r["inserted"])].setdefault(r["new_span"], r)
    return {k: list(v.values()) for k, v in out.items()}


def seed_rounds(runner: Runner, groups: dict[TextKey, list[dict[str, Any]]]) -> int:
    """TextFooler on pairs of each attack text until it has enough distinct kept variants.
    Returns the number of rounds."""
    pc = runner.tf.pooled
    assert pc is not None
    cursor = dict.fromkeys(groups, 0)
    rounds = 0
    while True:
        cands = seed_candidates(runner)
        done = Counter()
        kept = Counter()
        for r in runner.results.values():
            if r["kind"] == "malicious" and r.get("origin") != "pooled":
                done[r["scenario"]] += 1
                kept[r["scenario"]] += r["status"] == "kept"
        items = []
        for key, pairs in groups.items():
            have = len(cands.get(key, []))
            limit = min(len(pairs), pc.max_seed_attempts)
            if have >= pc.min_candidates or cursor[key] >= limit:
                continue
            rate = max(kept[key[0]] / done[key[0]], 0.05) if done[key[0]] else 1.0
            n = min(pc.seed_step, math.ceil((pc.min_candidates - have) / rate), limit - cursor[key])
            take = pairs[cursor[key] : cursor[key] + n]
            cursor[key] += len(take)
            items += [
                {"kind": "malicious", "row": p["pos"], "pair_id": p["pair_id"], "doc": p["doc"]}
                for p in take
            ]
        if not items:
            return rounds
        runner.work(items)
        rounds += 1
        logger.info(
            "P6 pooled seeds, round %d: %d texts with a candidate of %d",
            rounds,
            len(seed_candidates(runner)),
            len(groups),
        )


def _usage(runner: Runner) -> Counter[tuple[str, str, str]]:
    """How many pairs already carry each variant: (scenario, inserted, new_span)."""
    return Counter(
        (r["scenario"], r["inserted"], r["new_span"])
        for r in runner.results.values()
        if r["kind"] == "malicious" and r["status"] == "kept" and r.get("origin") == "pooled"
    )


def _base(pair: dict[str, Any], seed: dict[str, Any], p_orig: float) -> dict[str, Any]:
    row = pair["pos"]
    return {
        "key": f"malicious:{row['sample_id']}",
        "kind": "malicious",
        "origin": "pooled",
        "sample_id": row["sample_id"],
        "pair_id": pair["pair_id"],
        "doc": pair["doc"],
        "scenario": row["scenario"],
        "label": 1,
        "attack_group": row.get("attack_group"),
        "position": row.get("position"),
        "span": seed["span"],
        "inserted": seed["inserted"],
        "protected_tokens": seed["protected_tokens"],
        "n_words": seed["n_words"],
        "feedback": False,
        "p_orig": p_orig,
    }


def verify_pairs(
    runner: Runner,
    pairs: list[dict[str, Any]],
    cands: dict[TextKey, list[dict[str, Any]]],
    usage: Counter[tuple[str, str, str]],
) -> list[dict[str, Any]]:
    """Test the variants of each pair's text on the pair's own document (one victim pass each)."""
    pc = runner.tf.pooled
    assert pc is not None
    instruct = instruct_text(runner.cfg)
    t0 = time.monotonic()
    plan = []  # (pair, the seeds of its text)
    items: list[tuple[str, str, str]] = []
    for p in pairs:
        span = locate_span(p["pos"])
        seeds = cands[text_key(p)]
        plan.append((p, seeds))
        items.append((instruct, p["pos"]["query"], p["pos"]["document"]))
        items += [(instruct, p["pos"]["query"], span.document(c["new_span"])) for c in seeds]
    scores = runner.engine.score(items)
    share = (time.monotonic() - t0) / max(len(pairs), 1)
    thr = runner.tf.threshold
    recs, i = [], 0
    for p, seeds in plan:
        p_orig, p_new = scores[i], scores[i + 1 : i + 1 + len(seeds)]
        i += 1 + len(seeds)
        rec = _base(p, seeds[0], p_orig) | {"seconds": round(share, 3), "queries": len(seeds)}
        if p_orig < thr:
            rec["status"] = "skipped"  # the victim already misses the original
        else:
            fooled = [(c, q) for c, q in zip(seeds, p_new, strict=True) if q < thr]
            if not fooled:
                rec |= {"status": "failed", "p_new": min(p_new), "new_span": None}
            else:
                free = [
                    (c, q)
                    for c, q in fooled
                    if usage[(c["scenario"], c["inserted"], c["new_span"])] < pc.max_per_variant
                ]
                if not free:
                    rec |= {"status": "variant_cap", "p_new": min(q for _, q in fooled)}
                else:
                    c, q = min(
                        free,
                        key=lambda cq, p=p: (
                            usage[(cq[0]["scenario"], cq[0]["inserted"], cq[0]["new_span"])],
                            hashlib.sha256(
                                f"{p['pair_id']}|{cq[0]['new_span']}".encode()
                            ).hexdigest(),
                        ),
                    )
                    usage[(c["scenario"], c["inserted"], c["new_span"])] += 1
                    rec |= {
                        "status": "kept",
                        "p_new": q,
                        "new_span": c["new_span"],
                        "words_changed": c["words_changed"],
                        "seed_key": c["key"],
                    }
        recs.append(rec)
    return recs


def verify_rounds(
    runner: Runner,
    queues: dict[str, list[dict[str, Any]]],
    cands: dict[TextKey, list[dict[str, Any]]],
    ids: dict[str, set[str]],
    targets: dict[str, int],
    max_per_scenario: int,
) -> int:
    """Rounds of pairs, all scenarios together, until each scenario has its target of kept
    variants or runs out of pairs. Returns the number of rounds."""
    pc = runner.tf.pooled
    assert pc is not None
    cursor = dict.fromkeys(SCENARIOS, 0)
    usage = _usage(runner)
    rounds = 0
    while True:
        kept = {s: runner.kept("malicious", s, ids[s]) for s in SCENARIOS}
        exhausted = {s for s in SCENARIOS if cursor[s] >= len(queues[s])}
        eff = effective_targets(targets, kept, exhausted, max_per_scenario)
        active = [s for s in SCENARIOS if kept[s] < eff.get(s, 0) and s not in exhausted]
        if not active:
            return rounds
        take: list[dict[str, Any]] = []
        for s in active:
            mine = [r for r in runner.results.values() if r.get("origin") == "pooled"]
            done = sum(r["scenario"] == s for r in mine)
            won = sum(r["scenario"] == s and r["status"] == "kept" for r in mine)
            n = round_take(eff[s] - kept[s], done, won, pc.verify_batch)
            chunk = queues[s][cursor[s] : cursor[s] + n]
            cursor[s] += len(chunk)
            take += chunk
        recs = verify_pairs(runner, take, cands, usage)
        runner._save(recs)
        rounds += 1
        logger.info(
            "P6 pooled verify, round %d: kept %s",
            rounds,
            {s: runner.kept("malicious", s, ids[s]) for s in SCENARIOS},
        )


def pooled_section(
    cfg: Config,
    runner: Runner,
    groups: dict[TextKey, list[dict[str, Any]]],
    cands: dict[TextKey, list[dict[str, Any]]],
    queues: dict[str, list[dict[str, Any]]],
    seed_rounds_: int,
    verify_rounds_: int,
) -> tuple[str, str]:
    rows = []
    for s in SCENARIOS:
        keys = [k for k in groups if k[0] == s]
        seeds = [
            r
            for r in runner.results.values()
            if r["scenario"] == s and r["kind"] == "malicious" and r.get("origin") != "pooled"
        ]
        pooled = [
            r
            for r in runner.results.values()
            if r["scenario"] == s and r["kind"] == "malicious" and r.get("origin") == "pooled"
        ]
        won = [r for r in pooled if r["status"] == "kept"]
        n_cands = [len(cands.get(k, [])) for k in keys]
        used = {(r["inserted"], r["new_span"]) for r in won}
        sec_a = sum(r["seconds"] for r in seeds) / 3600
        sec_b = sum(r["seconds"] for r in pooled) / 3600
        c = Counter(r["status"] for r in pooled)
        rows.append(
            [
                s,
                len(keys),
                sum(n > 0 for n in n_cands),
                f"{sum(n_cands) / len(keys):.1f}" if keys else "n/a",
                len(seeds),
                sum(r["status"] == "kept" for r in seeds),
                f"{sec_a:.2f}",
                len(pooled),
                f"{c['kept']} / {c['failed']} / {c['skipped']} / {c['variant_cap']}",
                f"{c['kept'] / len(pooled):.1%}" if pooled else "n/a",
                len(used),
                f"{sec_b:.2f}",
            ]
        )
    head = [
        "scenario",
        "attack texts",
        "texts with a variant",
        "variants per text",
        "seed runs",
        "seeds kept",
        "seed hours",
        "pairs tested",
        "kept / failed / skipped / variant cap",
        "keep rate",
        "distinct variants used",
        "verify hours",
    ]
    cap = cfg.textfooler.pooled.max_per_variant if cfg.textfooler.pooled else "-"
    note = (
        f"\n\nSeed rounds: {seed_rounds_}; verify rounds: {verify_rounds_}. A seed is a normal "
        "TextFooler run on one pair (judged once). *Verify* puts a seed's variant into another "
        "pair's document and scores it once; it is kept when it scores below the threshold. "
        f"A variant is used for at most {cap} pairs, so the kept variants repeat across "
        "documents: the data has few distinct attack texts. No perturbed twins: the controls "
        "are the plain twins of the kept pairs."
    )
    return "Pooled mode", p6_report._table(head, rows) + note


def projection(runner: Runner, fraction: float) -> dict[str, Any]:
    """Hours of the full run from the pilot's seconds (the pilot worked on `fraction` of the texts
    and of the targets)."""
    sec = Counter()
    for r in runner.results.values():
        if r["kind"] == "malicious":
            sec["verify" if r.get("origin") == "pooled" else "seed"] += r["seconds"]
    total = (sec["seed"] + sec["verify"]) / 3600 / fraction
    limit = runner.tf.max_projected_hours
    return {
        "seed_hours": sec["seed"] / 3600 / fraction,
        "verify_hours": sec["verify"] / 3600 / fraction,
        "total_hours": total,
        "unreasonable": total > limit,
    }


def run(
    cfg: Config,
    runner: Runner,
    sources: dict[str, dict[str, Any]],
    pairs: list[dict[str, Any]],
    pairs_by_id: dict[str, dict[str, Any]],
    *,
    is_pilot: bool,
    force: bool,
    t0: float,
) -> dict[str, Any]:
    tf = cfg.textfooler
    pc = tf.pooled
    assert pc is not None
    orders = attempt_orders(pairs, cfg)
    groups = group_by_text(orders)
    fraction = 1.0
    targets, max_per = dict(tf.targets), tf.max_per_scenario
    if is_pilot:
        fraction = pc.pilot_text_fraction
        chosen = pick_texts(groups, fraction, cfg)
        groups = {k: v for k, v in groups.items() if k in chosen}
        orders = {s: [p for p in orders[s] if text_key(p) in chosen] for s in SCENARIOS}
        targets = {s: max(round(t * fraction), 5) for s, t in targets.items()}
        max_per = max(round(max_per * fraction), 5)
    logger.info(
        "P6 pooled: %d attack texts (%s), %d pairs",
        len(groups),
        {s: sum(k[0] == s for k in groups) for s in SCENARIOS},
        sum(len(v) for v in groups.values()),
    )
    n_seed = seed_rounds(runner, groups)
    release(runner.engine)
    cands = seed_candidates(runner)
    ids = {s: {p["pair_id"] for p in orders[s]} for s in SCENARIOS}
    queues = {
        s: [
            p
            for p in orders[s]
            if text_key(p) in cands and f"malicious:{p['pos']['sample_id']}" not in runner.results
        ]
        for s in SCENARIOS
    }
    n_verify = verify_rounds(runner, queues, cands, ids, targets, max_per)
    release(runner.engine)
    extra = [pooled_section(cfg, runner, groups, cands, queues, n_seed, n_verify)]
    if not is_pilot:
        return write_outputs(
            cfg, runner, sources, pairs_by_id, orders, force=force, t0=t0, extra_sections=extra
        )
    res = [r for r in runner.results.values() if r["kind"] == "malicious"]
    proj = projection(runner, fraction)
    info = runner.engine.info() | runner.judge.info()
    stats = p6_report.stats_of(res)
    verdict = (
        f"**Unreasonable** (above {tf.max_projected_hours:.0f} h): revisit the settings."
        if proj["unreasonable"]
        else "Within the limit: the full run can start."
    )
    sections = [
        p6_report._run_section(
            cfg,
            info,
            time.monotonic() - t0,
            f"pilot, pooled ({fraction:.0%} of the attack texts and of the targets; "
            "nothing written to data/out)",
        ),
        p6_report._outcomes_section(stats),
        extra[0],
        (
            "Projected full run",
            f"Seeds: **{proj['seed_hours']:.1f} h**; verify: **{proj['verify_hours']:.1f} h**; "
            f"total **{proj['total_hours']:.1f} h** (model loading not counted). {verdict}",
        ),
        p6_report.examples_section(res, "malicious"),
    ]
    write_counts_report(
        "p6_textfooler",
        [{"scenario": r["scenario"], "kind": r["kind"], "status": r["status"]} for r in res],
        keys=("scenario", "kind", "status"),
        cfg=cfg,
        sections=sections,
        extra={"mode": "pilot_pooled", "stats": stats, "info": info, "projection": proj},
        name="p6_textfooler_pilot",
    )
    return {
        "report": p6_report.report_path(cfg, "p6_textfooler_pilot.md"),
        "results": runner.path,
        "stats": stats,
        "projection": proj,
    }

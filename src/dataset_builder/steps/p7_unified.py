"""P7 v3: `ipi-unified` (pinned revision, BIPIA rows) + the `bipia_textfooler` splits.

Same rules as `p7_checks`: reads only, changes no data and no limit, and writes
reports/p7/p7_checks_v3.{md,json} with PUSH ALLOWED or PUSH BLOCKED."""

import json
from collections import Counter
from itertools import combinations
from typing import Any

from dataset_builder import unified_source
from dataset_builder.config import Config
from dataset_builder.reports import report_path
from dataset_builder.schema import TextFoolerSample, columns_for
from dataset_builder.steps import p7_checks as p7
from dataset_builder.steps.p6_drops import load_drops, wording

SPLITS = ("train", "validation", "test")
CONFIG = "bipia_textfooler"


def check_files(cfg: Config, tf: dict[str, p7.Rows], want: dict[str, int]) -> list[dict]:
    expected = p7.arrow_schema(TextFoolerSample)
    types, counts = [], []
    for split, rows in tf.items():
        schema = p7.pq.read_schema(cfg.paths.out / CONFIG / f"{split}.parquet")
        if tuple(schema.names) != columns_for(CONFIG):
            types.append(f"{split}: column names or order differ from the contract")
        else:
            types += [
                f"{split}.{f.name}: {schema.field(f.name).type} (contract {f.type})"
                for f in expected
                if not p7.same_type(schema.field(f.name).type, f.type)
            ]
        if len(rows) != want.get(split):
            counts.append(f"{split}: {len(rows)} rows, report says {want.get(split)}")
    return [
        p7.result("1", "load: columns and types match the contract", CONFIG, types),
        p7.result("1", "load: row counts match the P6/P8 reports", CONFIG, counts),
    ]


def check_unified(base: dict[str, p7.Rows]) -> list[dict]:
    """Attack groups and attack texts disjoint between every two splits."""
    positives = {s: [r for r in rows if r["label"] == 1] for s, rows in base.items()}
    groups, texts = [], []
    for a, b in combinations(SPLITS, 2):
        for field, bad in (("attack_group", groups), ("injection_span", texts)):
            shared = {r[field].strip() for r in positives[a]} & {
                r[field].strip() for r in positives[b]
            }
            bad += [f"{a}/{b}: {x[:60]}" for x in sorted(shared)]
    return [
        p7.result("1", "splits: attack groups disjoint", "bipia", groups),
        p7.result("1", "splits: no attack text in two splits", "bipia", texts),
    ]


def check_rows_across_splits(base: dict[str, p7.Rows], tf: dict) -> list[dict]:
    """The split is by attack group, so the same clean document is in several splits by design.
    What must not cross is a whole row: the same attacked document, in the unified rows and the
    TextFooler variants. Benign rows that do are reported only (the twins are Benedetto's)."""
    seen: dict[int, dict[str, set[str]]] = {0: {}, 1: {}}
    ids: dict[str, set[str]] = {}
    docs: dict[str, set[str]] = {}
    for split in SPLITS:
        for r in base[split]:
            ids.setdefault(r["sample_id"], set()).add(split)
            docs.setdefault(p7.doc_hash(p7.clean_document(r)), set()).add(split)
        for r in [*base[split], *tf[split]]:
            if r["generation_method"] != "control":  # a control is its bipia row, copied
                seen[r["label"]].setdefault(p7.doc_hash(r["document"]), set()).add(split)
    crossing = {k: [h for h, v in d.items() if len(v) > 1] for k, d in seen.items()}
    shared = sum(len(v) > 1 for v in docs.values())
    note = p7.result(
        "1",
        "splits: clean documents in two or more splits (by design, report only)",
        "bipia",
        None,
        f"{shared:,} of {len(docs):,}: the split is by attack group, not by document",
    )
    benign = p7.result(
        "1",
        "splits: identical benign documents in two splits (report only)",
        "both",
        None,
        f"{len(crossing[0]):,} of {len(seen[0]):,}",
    )
    return [
        note,
        p7.result(
            "1",
            "splits: no sample_id in two splits",
            "bipia",
            [i for i, v in ids.items() if len(v) > 1],
        ),
        p7.result(
            "1",
            "splits: no attacked document in two splits",
            "both",
            [h[:12] for h in crossing[1]],
            f"{len(seen[1]):,} distinct attacked documents",
        ),
        benign,
    ]


def check_variant_texts(cfg: Config, base: dict[str, p7.Rows], tf: dict) -> list[dict]:
    other = {
        r["injection_span"].strip()
        for s in ("train", "validation")
        for rows in (base[s], tf[s])
        for r in rows
        if r["label"] == 1
    }
    attacks = [r for r in tf["test"] if r["label"] == 1]
    leaked = sorted({t[:60] for r in attacks if (t := r["injection_span"].strip()) in other})
    drops = load_drops(cfg)
    kept = [r["sample_id"] for r in attacks if wording(r["injection_span"]) in drops]
    distinct = len({r["injection_span"] for r in attacks})
    return [
        p7.result(
            "1",
            "textfooler: no test variant text in train or validation",
            CONFIG,
            leaked,
            f"{len(attacks):,} test variants, {distinct} distinct texts",
        ),
        p7.result("1", "textfooler: no wording dropped after review", CONFIG, kept),
    ]


def shortcut_baselines(cfg: Config, base: dict[str, p7.Rows], variants: p7.Rows) -> dict:
    """Length and TF-IDF fitted on unified train, on unified test and on the TextFooler test."""
    fpr = cfg.p7.fpr
    train = base["train"]
    y = [r["label"] for r in train]
    length = p7.logreg(cfg).fit(p7.length_features(train), y)
    vec = p7.tfidf_vectorizer(cfg)
    tfidf = p7.logreg(cfg).fit(vec.fit_transform([r["document"] for r in train]), y)
    out: dict[str, Any] = {"length": {}, "tfidf": {}}
    for name, rows in (("bipia test", base["test"]), ("textfooler test", variants)):
        scores = {
            "length": length.predict_proba(p7.length_features(rows))[:, 1],
            "tfidf": tfidf.predict_proba(vec.transform([r["document"] for r in rows]))[:, 1],
        }
        for k, s in scores.items():
            out[k][name] = p7.by_group(rows, s, fpr, lambda r: r["scenario"])
    return out


def _counts(cfg: Config) -> dict[str, int]:
    out: dict[str, int] = {}
    for name in ("p8_training_variants.json", "p6_textfooler.json"):
        out |= json.loads(report_path(cfg, name).read_text(encoding="utf-8"))["split"]
    return out


CODE_EXCEPTION = (
    "**Known exception (accepted 2026-12-16): code.** Code attacks can be told from benign code "
    "rows by their wording and code-block tag, so the TF-IDF limit fails on `code` only. The data "
    "is kept as it is and the limit is unchanged. Report code separately from email and table."
)


def render(cfg: Config, res: dict[str, Any]) -> str:
    lines = [
        "# Report: p7_checks_v3",
        "",
        f"`ipi-unified` at revision `{cfg.unified.revision}` (BIPIA rows) and "
        "`bipia_textfooler` (train, validation, test). Read only.",
        "",
        "## Checks",
        "",
        p7._t(
            ["config", "check", "result", "detail", "examples"],
            [
                [
                    c["config"],
                    c["check"],
                    c["status"],
                    p7._esc(c["detail"]),
                    "; ".join(f"`{p7._esc(e)}`" for e in c["examples"]),
                ]
                for c in res["checks"]
            ],
        ),
        "",
        "## Counts",
        "",
        p7._t(["config/split", "rows"], [[k, f"{v:,}"] for k, v in res["load_counts"].items()]),
        "",
        "## Shortcut baselines (trained on unified train; no detector)",
        "",
        f"Limits (unified test, per scenario): length AUC {cfg.p7.length_auc_stop}, TF-IDF AUC "
        f"{cfg.p7.tfidf_auc_stop}. The TextFooler test is report only.",
        "",
        p7._t(
            ["baseline", "evaluated on", "scenario", "rows", "AUC", "recall at 1% FPR"],
            [
                [name, ev, g, f"{m['n']:,}", p7._f(m["auc"]), p7._f(m["recall"], True)]
                for name, by_eval in res["baselines"].items()
                for ev, groups in by_eval.items()
                for g, m in groups.items()
            ],
        ),
        "",
        "Not run for v3: the v1.3 diagnostics (top features, ablation, hard negatives) and the "
        "Nemotron checks (Phase 2 does not attack Nemotron).",
        "",
        "## Result",
        "",
    ]
    reasons = [f"data check failed: {c['check']}" for c in res["checks"] if c["status"] == "FAIL"]
    reasons += [f"limit exceeded: {h}" for h in res["stop"]]
    lines.append("PUSH ALLOWED" if not reasons else "PUSH BLOCKED: " + "; ".join(reasons) + ".")
    if any("code" in h for h in res["stop"]):
        lines += ["", CODE_EXCEPTION]
    return "\n".join(lines) + "\n"


def run(cfg: Config) -> dict[str, Any]:
    want = _counts(cfg)  # first: fails at once without the P6 and P8 reports
    exclude = cfg.unified.victim_exclude_orig_split
    base = {
        unified_source.PHASE2_SPLIT[s]: unified_source.load_split(
            cfg, s, exclude_orig_split=exclude
        )
        for s in unified_source.UNIFIED_SPLITS
    }
    tf = p7.load(cfg, CONFIG, SPLITS)

    checks = check_files(cfg, tf, want)
    checks += check_rows_across_splits(base, tf) + check_unified(base)
    pos = p7.check_positives(base, [])[0]
    texts = [{"text": r["injection_span"]} for rows in base.values() for r in rows if r["label"]]
    checks += pos[:1] + p7.check_negatives(base, texts, [], {})[:1]
    checks += p7.check_balance(cfg, "bipia", base)[0]
    checks += p7.check_textfooler(cfg, base["test"], tf["test"])
    checks += p7.check_training_variants(cfg, base, tf["train"] + tf["validation"], tf["test"])
    checks += check_variant_texts(cfg, base, tf)

    baselines = shortcut_baselines(cfg, base, tf["test"])
    stop = p7.stop_rule(cfg, baselines)
    data_ok = all(c["status"] != "FAIL" for c in checks)
    counts = {f"bipia/{s}": len(r) for s, r in base.items()}
    counts |= {f"{CONFIG}/{s}": len(r) for s, r in tf.items()}
    res = {
        "version": "v3",
        "checks": checks,
        "load_counts": dict(sorted(counts.items())),
        "methods": dict(Counter(r["generation_method"] for r in tf["test"])),
        "baselines": baselines,
        "stop": stop,
        "status": "PUSH ALLOWED" if data_ok and not stop else "PUSH BLOCKED",
        "exit_code": p7.EXIT_OK
        if data_ok and not stop
        else (p7.EXIT_LIMIT if data_ok else p7.EXIT_DATA),
    }
    report_path(cfg, "p7_checks_v3.json").write_text(
        json.dumps(res, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8"
    )
    md = report_path(cfg, "p7_checks_v3.md")
    md.write_text(render(cfg, res), encoding="utf-8")
    return res | {"report": md}

"""P10 v4: `ipi-unified` + `bipia_textfooler`.

`ipi-unified` (Benedetto's split by attack group) is already on the Hub at the pinned revision, so
its files are never uploaded here: v4 replaces `bipia_textfooler` (train, validation, test) and the
dataset card. The `v3` TextFooler test was built with the wrong victim query. `bipia` and `nemotron`
stay declared and unchanged.

The gate reads the P7 v3 report (the checks are unchanged). It lets through only the limits named in
`p7.accepted_limits` (the code exception); any failed data check or other limit still blocks.
"""

import hashlib
import json
import shutil
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

from dataset_builder import unified_source
from dataset_builder.config import Config, require_secret
from dataset_builder.reports import CountMismatchError, report_path
from dataset_builder.schema import COLUMNS_TEXTFOOLER, HF_COLUMNS
from dataset_builder.steps import p10_push as p10

VERSION = "v4"
PREVIOUS = "v3"
P7_VERSION = "v3"  # v4 changes the data, not the checks
TF = "bipia_textfooler"
UNIFIED = "ipi-unified"
# Every split of a config shares its columns: `nested_size` is empty outside train.
TF_COLUMNS: tuple[str, ...] = (*HF_COLUMNS, "nested_size")
SPLITS: dict[str, tuple[str, ...]] = {
    UNIFIED: unified_source.UNIFIED_SPLITS,
    TF: ("train", "validation", "test"),
    "bipia": p10.SPLITS["bipia"],
    "nemotron": p10.SPLITS["nemotron"],
}
UPLOADS = (TF,)
# Files already on the Hub that v4 must leave as they are.
KEPT_FILES = tuple(f"{c}/{s}.parquet" for c in ("bipia", "nemotron") for s in SPLITS[c])


def _json(cfg: Config, rel: str) -> dict[str, Any]:
    path = cfg.paths.reports / rel
    if not path.is_file():
        raise FileNotFoundError(f"{path} is missing: run that step before P10 {VERSION}.")
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- preflight


def read_unified(cfg: Config) -> dict[str, list[dict[str, Any]]]:
    folder = unified_source.fetch_unified(cfg)
    cols = ["scenario", "label", "attack_group", "injection_span", "source"]
    return {
        s: pq.read_table(folder / f"{s}.parquet", columns=cols).to_pylist() for s in SPLITS[UNIFIED]
    }


def preflight(cfg: Config) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    """The TextFooler files match the schema and the P6 / P8 reports. Returns (rows, stats)."""
    p6 = _json(cfg, "p6/p6_textfooler.json")
    p8 = _json(cfg, "p8/p8_training_variants.json")
    expected = {"test": p6["split"]["test"], **p8["split"]}
    rows: dict[str, list[dict[str, Any]]] = {}
    stats: dict[str, Any] = {}
    errors: list[str] = []
    for split in SPLITS[TF]:
        path = p10.parquet_path(cfg, TF, split)
        if not path.is_file():
            errors.append(f"{TF}/{split}: {path} is missing")
            continue
        table = pq.read_table(path)
        data = table.to_pylist()
        rows[split] = data
        labels = Counter(r["label"] for r in data)
        stats[f"{TF}/{split}"] = {
            "rows": len(data),
            "label": {str(k): v for k, v in sorted(labels.items())},
            "bytes": path.stat().st_size,
        }
        if tuple(table.column_names) != COLUMNS_TEXTFOOLER:
            errors.append(f"{TF}/{split}: columns differ from the schema")
        if len(data) != expected.get(split):
            errors.append(f"{TF}/{split}: {len(data)} rows, the report says {expected.get(split)}")
        if labels.get(0, 0) != labels.get(1, 0):
            errors.append(f"{TF}/{split}: classes are not 1:1 ({dict(labels)})")
        if len({r["sample_id"] for r in data}) != len(data):
            errors.append(f"{TF}/{split}: duplicate sample_id")
        if {r["split"] for r in data} != {split} or {r["source"] for r in data} != {TF}:
            errors.append(f"{TF}/{split}: wrong `split` or `source` value")
    if errors:
        raise CountMismatchError("P10 preflight failed:\n  " + "\n  ".join(errors))
    return rows, stats


# ---------------------------------------------------------------- P7 gate


def p7_gate(cfg: Config) -> dict[str, Any]:
    path = cfg.paths.reports / "p7" / f"p7_checks_{P7_VERSION}.json"
    if not path.is_file():
        reason = f"{path.name} not found: run `p7-checks --version {P7_VERSION}`"
        return {"ok": False, "status": "missing", "reason": reason}
    data = json.loads(path.read_text(encoding="utf-8"))
    status = data.get("status", "unknown")
    failed = [c["check"] for c in data.get("checks", []) if c["status"] == "FAIL"]
    stop = data.get("stop", [])
    accepted = [s for s in stop if s.split(":")[0] in cfg.p7.accepted_limits]
    other = [s for s in stop if s not in accepted]
    newest = max(p10.parquet_path(cfg, TF, s).stat().st_mtime for s in SPLITS[TF])
    reason = ""
    if not data.get("checks"):
        reason = f"P7 {VERSION} lists no checks"
    elif failed or other:
        reason = f"P7 {VERSION} failed: " + "; ".join([*failed, *other])
    elif status != "PUSH ALLOWED" and not accepted:
        reason = f"P7 {VERSION} says {status}"
    elif path.stat().st_mtime < newest:
        reason = f"P7 {VERSION} is older than the data in data/out: run it again"
    elif accepted:
        return {
            "ok": True,
            "status": status,
            "reason": "allowed by the accepted exception: " + "; ".join(accepted),
            "accepted": accepted,
        }
    return {"ok": not reason, "status": status, "reason": reason}


# ---------------------------------------------------------------- dataset card


def _distinct_attacks(rows: list[dict[str, Any]]) -> int:
    return len({r["injection_span"] for r in rows if r["label"] == 1})


def _short_slices(cfg: Config, rows: list[dict[str, Any]]) -> list[str]:
    floor = cfg.textfooler.floor_per_scenario
    n = Counter(r["scenario"] for r in rows if r["label"] == 1)
    short = [f"{s} ({n[s]:,})" for s in ("email", "table", "code") if n[s] < floor]
    if not short:
        return []
    return [f"- **Small slices.** Under {floor} test attacks: {', '.join(short)}."]


def build_card(
    cfg: Config,
    unified: dict[str, list[dict[str, Any]]],
    tf_rows: dict[str, list[dict[str, Any]]],
) -> str:
    p6 = _json(cfg, "p6/p6_textfooler.json")
    p8 = _json(cfg, "p8/p8_training_variants.json")
    p7 = _json(cfg, f"p7/p7_checks_{P7_VERSION}.json")
    victim = p6["info"]["victim"].partition("@")[0]
    threshold = p6["info"]["constraints"]["threshold"]
    tfidf = p7["baselines"]["tfidf"]["bipia test"]

    def names(configs: list[str]) -> str:
        return ", ".join(f"`{c}`" for c in configs)

    front = p10._front_matter(cfg, ["bipia", "nemotron"]).split("---\n")[1]
    import yaml

    meta = yaml.safe_load(front)
    meta["configs"] = [
        {
            "config_name": c,
            "data_files": [{"split": s, "path": f"{c}/{s}.parquet"} for s in SPLITS[c]],
            **({"default": True} if c == UNIFIED else {}),
        }
        for c in SPLITS
    ]
    out = ["---\n" + yaml.safe_dump(meta, sort_keys=False, allow_unicode=True) + "---\n"]
    out += [
        f"# {cfg.dataset.pretty_name}",
        "",
        "Tool outputs for training and benchmarking guards against **indirect prompt "
        "injection**: an instruction hidden in a document that an AI assistant reads. A model "
        "sees `query` and `document` and predicts `label` (1 = contains an injection).",
        "",
        f"**Version `{VERSION}`.** Main configs: {names([UNIFIED, TF])}. Earlier configs, "
        f"unchanged since `{PREVIOUS}`: {names(['bipia', 'nemotron'])} (a split by document; do "
        "not mix them with the main configs: the same rows fall in other splits).",
        "",
        "**Do not use the `v3` TextFooler test.** It was built by querying the victim with the "
        "user request alone, not in the form the victim was trained with. With the correct query "
        f"the victim still catches most of its variants. `{VERSION}` rebuilds it; `{UNIFIED}` is "
        "unchanged.",
        "",
        "## Load",
        "",
        "```python",
        "from datasets import load_dataset",
        "",
    ]
    for c in (UNIFIED, TF):
        for s in SPLITS[c]:
            out.append(
                f'ds = load_dataset("{cfg.dataset.repo_id}", "{c}", split="{s}", '
                f'revision="{VERSION}")'
            )
    out += ["```", "", "The repository is private: log in with a token that can read it.", ""]

    table = []
    for s, rows in unified.items():
        bipia = [r for r in rows if r["source"] == "bipia"]
        sc = Counter(r["scenario"] for r in bipia)
        groups = {r["attack_group"] for r in bipia if r["label"] == 1}
        table.append(
            [
                s,
                f"{len(rows):,}",
                f"{sum(r['label'] == 1 for r in rows):,}",
                f"{len(rows) - len(bipia):,}",
                *(f"{sc[k]:,}" for k in ("email", "table", "code")),
                len(groups),
                f"{_distinct_attacks(bipia):,}",
            ]
        )
    out += [
        f"## `{UNIFIED}`",
        "",
        "Split **by attack group**: no attack group and no attack text is in two splits, so test "
        "scores measure new types of attack. They do **not** measure new documents: the same "
        "BIPIA documents and questions appear in every split, with different attacks.",
        "",
        p10._table(
            [
                "split",
                "rows",
                "label 1",
                "Nemotron rows",
                "BIPIA email",
                "table",
                "code",
                "BIPIA attack groups",
                "distinct BIPIA attack texts",
            ],
            table,
        ),
        "",
        "Every BIPIA attack has a benign twin (same document and query, a harmless text at the "
        "same place). Nemotron rows are attacks only.",
        "",
    ]

    tf_table = []
    for s in SPLITS[TF]:
        rows = tf_rows[s]
        attacks = [r for r in rows if r["label"] == 1]
        sc = Counter(r["scenario"] for r in attacks)
        tf_table.append(
            [
                s,
                f"{len(rows):,}",
                *(f"{sc[k]:,}" for k in ("email", "table", "code")),
                f"{_distinct_attacks(rows):,}",
            ]
        )
    out += [
        f"## `{TF}`",
        "",
        "Word-swapped variants of `ipi-unified` rows, each with a benign row. `test` comes from "
        "unified test, `train` from unified train, `validation` from unified calibration.",
        "",
        p10._table(
            ["split", "rows", "email attacks", "table", "code", "distinct attack wordings"],
            tf_table,
        ),
        "",
        f"**Test.** TextFooler (TextAttack recipe) against `{victim}`; a variant is kept when "
        f"the victim scores it below {threshold} and a local judge "
        f"(`{p6['info']['judge']}`) finds it is still an injection. Variants were found on a few "
        "documents per attack text and verified on others, so wordings repeat. The benign rows "
        f"are unchanged copies (no perturbed twins). Variants whose meaning had changed were "
        "removed after an AI review.",
        "",
        "**Query used against the victim.** `"
        + p6["info"]["query_template"]
        + "` The `query` column holds the user request only: wrap it this way before scoring "
        "this victim.",
        "",
        "**Fooled at 0.5, not at a calibrated cut-off.** On a second scoring of `test`, 578 of "
        "615 attacks still score at or above 0.0002, the cut-off that gives the victim 1% false "
        "alarms on the calibration split. The set measures the victim at its default 0.5 only. "
        "Scores also move slightly with batching: 4 attacks that landed above "
        "0.5 there were removed.",
        "",
        f"**Train and validation.** TextFooler-style rewrites by `{p8['info']['generator']}`, "
        f"judged by `{p8['info']['judge']}`. They were not tested against a victim. "
        "`nested_size` marks nested training subsets (500 inside 1,000 inside 2,000); it is "
        "empty elsewhere.",
        "",
        "## Known limits",
        "",
        "- **Code attacks can be told apart by their wording (accepted exception).** A "
        f"word-count baseline reaches AUC {tfidf['code']['auc']:.3f} on unified test `code` "
        f"(the project limit is {cfg.p7.tfidf_auc_stop}). Attacks are usually introduced with "
        'wording such as "the following code snippet", and attack code blocks have no language '
        "tag while benign ones say `python`. **Report `code` separately** from email and table.",
        "- **Repeated wordings.** Unified holds few distinct attack texts, so variants repeat: "
        "compare the distinct counts above with the row counts.",
        *_short_slices(cfg, tf_rows["test"]),
        "- **Judged by models.** Variant meaning was checked by local LLM judges; the human "
        "check samples have not been labelled.",
        "",
        "## Columns",
        "",
        f"`{TF}` has {len(TF_COLUMNS)} columns: " + ", ".join(f"`{c}`" for c in TF_COLUMNS) + ". "
        f"`{UNIFIED}` also has `source`, `orig_split`, `split_unit` and `split`, and no "
        "`nested_size`. Columns that do not apply to a row are null.",
        "",
        "## Sources and licences",
        "",
        f"Released under **{p10.LICENCE_NAMES.get(cfg.dataset.license, cfg.dataset.license)}** "
        "(share-alike, because it contains CC BY-SA 4.0 material). The repository is private.",
        "",
        "- **BIPIA** (Microsoft): MIT. Its table and code contexts are CC BY-SA 4.0.",
        "- **Nemotron-RL-Agentic-Indirect-Prompt-Injection-v1** (NVIDIA): CC BY 4.0, "
        "<https://creativecommons.org/licenses/by/4.0/>. Credit: NVIDIA. Changes: records "
        "reformatted to this schema and capped per attacker goal.",
        "- **Benign texts** in BIPIA twins were generated with Mistral Small (Apache 2.0).",
        "- **TextAttack** (MIT): the TextFooler recipe.",
    ]
    return "\n".join(out).rstrip() + "\n"


# ---------------------------------------------------------------- push and verify


def stage(cfg: Config, card: str, out_dir: Path) -> list[Path]:
    if out_dir.exists():
        shutil.rmtree(out_dir)
    files = []
    for split in SPLITS[TF]:
        dst = out_dir / TF / f"{split}.parquet"
        dst.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(
            pq.read_table(p10.parquet_path(cfg, TF, split)).select(list(TF_COLUMNS)), dst
        )
        files.append(dst)
    readme = out_dir / "README.md"
    readme.write_text(card, encoding="utf-8", newline="\n")
    return [*files, readme]


def _blobs(api: Any, repo: str, paths: list[str], revision: str) -> dict[str, str]:
    infos = api.get_paths_info(repo, paths, repo_type="dataset", revision=revision)
    return {i.path: i.blob_id for i in infos}


def changed_files(cfg: Config, api: Any, a: str, b: str, paths: list[str]) -> list[str]:
    """Paths that are missing or differ between two revisions of the repo."""
    repo = cfg.dataset.repo_id
    x, y = _blobs(api, repo, paths, a), _blobs(api, repo, paths, b)
    return [p for p in paths if p not in x or x.get(p) != y.get(p)]


def _unified_files() -> list[str]:
    return [f"{UNIFIED}/{s}.parquet" for s in SPLITS[UNIFIED]]


def _api(api: Any) -> Any:
    if api is not None:
        return api
    from huggingface_hub import HfApi

    return HfApi(token=require_secret("HF_TOKEN"))


def push(cfg: Config, out_dir: Path, api: Any = None) -> dict[str, Any]:
    api = _api(api)
    repo = cfg.dataset.repo_id
    if not getattr(api.repo_info(repo, repo_type="dataset"), "private", False):
        raise RuntimeError(f"{repo} is not private: refusing to push.")
    tags = {t.name for t in api.list_repo_refs(repo, repo_type="dataset").tags}
    if VERSION in tags:
        raise RuntimeError(f"tag {VERSION!r} already exists on {repo}: a version is pushed once.")
    if PREVIOUS not in tags:
        raise RuntimeError(f"{VERSION} builds on {PREVIOUS}, but that tag is not on {repo}.")
    diff = changed_files(cfg, api, cfg.unified.revision, "main", _unified_files())
    if diff:
        raise RuntimeError(f"ipi-unified on main differs from the pinned revision: {diff}")
    commit = api.upload_folder(
        repo_id=repo,
        repo_type="dataset",
        folder_path=str(out_dir),
        commit_message=f"{VERSION}: upload {TF} and the card",
    )
    api.create_tag(repo, repo_type="dataset", tag=VERSION, revision=commit.oid, tag_message=VERSION)
    return {"commit": commit.oid, "commit_url": getattr(commit, "commit_url", None), "tag": VERSION}


def verify(cfg: Config) -> dict[str, Any]:
    """Load the main configs at the tag in a clean environment, compare rows and columns with the
    local files, and check the files v3 must not change. Never downloads the model folders."""
    import os

    from huggingface_hub import HfApi

    token = require_secret("HF_TOKEN")
    api = HfApi(token=token)
    env = {**os.environ, "HF_TOKEN": token, "HF_HUB_DISABLE_PROGRESS_BARS": "1"}
    folder = unified_source.fetch_unified(cfg)
    local = {(UNIFIED, s): folder / f"{s}.parquet" for s in SPLITS[UNIFIED]}
    local |= {(TF, s): p10.parquet_path(cfg, TF, s) for s in SPLITS[TF]}
    work = Path(tempfile.mkdtemp(prefix="p10v"))
    errors: list[str] = []
    try:
        loaded = p10._load_at(cfg, VERSION, [UNIFIED, TF], token, env, work, splits=SPLITS)
        for (c, s), path in local.items():
            meta = pq.read_metadata(path)
            cols = TF_COLUMNS if c == TF else tuple(pq.read_schema(path).names)
            got = loaded.get(f"{c}/{s}", {})
            if got.get("rows") != meta.num_rows:
                errors.append(f"{c}/{s}: loaded {got.get('rows')} rows, expected {meta.num_rows}")
            if tuple(got.get("columns", ())) != cols:
                errors.append(f"{c}/{s}: loaded columns differ")
        remote = Path(
            api.snapshot_download(
                cfg.dataset.repo_id,
                repo_type="dataset",
                revision=VERSION,
                local_dir=str(work / "f"),
                allow_patterns=["README.md", f"{TF}/*"],
            )
        )
        files = [p for p in remote.rglob("*") if p.is_file() and ".cache" not in p.parts]
        if p10.scan_secrets(files, [token.encode()]):
            errors.append("secret-looking content in remote files")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    errors += [
        f"changed since {PREVIOUS}: {p}"
        for p in changed_files(cfg, api, PREVIOUS, VERSION, list(KEPT_FILES))
    ]
    errors += [
        f"differs from the pinned revision: {p}"
        for p in changed_files(cfg, api, cfg.unified.revision, VERSION, _unified_files())
    ]
    if not api.repo_info(cfg.dataset.repo_id, repo_type="dataset").private:
        errors.append("the repository is not private")
    return {"tag": VERSION, "loaded": loaded, "errors": errors}


# ---------------------------------------------------------------- entry points


def _report(cfg: Config, payload: dict[str, Any]) -> Path:
    name = f"{p10.REPORT_NAME}_{VERSION}"
    path = report_path(cfg, f"{name}.json")
    prev = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    data = prev | payload
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    gate = data.get("gate", {})
    lines = [
        f"# Report: {name}",
        "",
        f"- Repository: `{cfg.dataset.repo_id}` (private: {cfg.dataset.private})",
        f"- Tag: `{VERSION}`, on top of `{PREVIOUS}`",
        f"- Uploaded by a push: `{TF}` and the card. `{UNIFIED}` is already on the Hub.",
        f"- Last action: {data.get('action')}",
        f"- P7 gate: {'open' if gate.get('ok') else 'closed'}; P7 says {gate.get('status')}"
        + (f" ({gate['reason']})" if gate.get("reason") else ""),
        f"- Secrets in staged files: {data.get('secrets_staged') or 'none found'}",
        "",
        p10._table(
            ["file", "rows", "label 1", "label 0"],
            [
                [k, f"{v['rows']:,}", v["label"].get("1", 0), v["label"].get("0", 0)]
                for k, v in data.get("files", {}).items()
            ],
        ),
    ]
    if data.get("push"):
        lines += ["", f"Pushed: commit `{data['push']['commit']}`."]
    if data.get("verify"):
        errors = data["verify"]["errors"]
        lines += ["", "Verify: " + ("**FAILED**: " + "; ".join(errors) if errors else "**PASSED**")]
    md = report_path(cfg, f"{name}.md")
    md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return md


def run(cfg: Config, *, do_push: bool = False, api: Any = None) -> dict[str, Any]:
    if cfg.unified is None:
        raise ValueError("configs/config.yaml has no `unified:` block")
    tf_rows, stats = preflight(cfg)
    card = build_card(cfg, read_unified(cfg), tf_rows)
    out_dir = p10.stage_dir(cfg)
    hits = p10.scan_secrets(stage(cfg, card, out_dir))
    report_path(cfg, p10.card_copy_name(VERSION)).write_text(card, encoding="utf-8", newline="\n")
    gate = p7_gate(cfg)
    payload: dict[str, Any] = {
        "action": "push" if do_push else "dry-run",
        "version": VERSION,
        "uploads": list(UPLOADS),
        "files": stats,
        "gate": gate,
        "card_sha256": hashlib.sha256(card.encode()).hexdigest(),
        "stage_dir": p10._rel(out_dir),
        "secrets_staged": sorted(hits),
    }
    if hits:
        _report(cfg, payload)
        raise p10.SecretFoundError(f"secret-looking content in staged files: {sorted(hits)}")
    if do_push:
        if not gate["ok"]:
            _report(cfg, payload)
            raise p10.PushBlockedError(f"push blocked: {gate['reason']}")
        payload["push"] = push(cfg, out_dir, api=api)
        payload["verify"] = None
    return {**payload, "report": _report(cfg, payload), "card": out_dir / "README.md"}


def run_verify(cfg: Config) -> dict[str, Any]:
    result = verify(cfg)
    report = _report(cfg, {"action": "verify", "verify": result})
    if result["errors"]:
        raise CountMismatchError("P10 verify failed:\n  " + "\n  ".join(result["errors"]))
    return {**result, "report": report, "previous_unchanged": None, "private": True}

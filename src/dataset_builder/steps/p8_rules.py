"""P8 rule filters, applied to every LLM-written variant before the judge.

A TextFooler-style rewrite replaces words with close synonyms and keeps everything else. Unlike
TextFooler, an LLM may swap one word for two, so the word count may move a little (at most
`word_count_tolerance`). Changed words are counted on a word alignment (difflib), so an inserted or
deleted word counts as changed. The text outside the span is unchanged by construction: the
variant is put back with `Span.document(new)`. For code attacks the span is the introductory
sentence only; the code block is protected and must not appear in the rewrite.
"""

import difflib
import re
from collections import Counter
from collections.abc import Callable, Sequence

from dataset_builder.steps.p6_span import FENCE, WORD, Span

# Code and literals inside prose: `inline code`, name='value' arguments, URLs, dotted or
# snake_case names and decimals (pd.to_numeric, update_wrapper, 446.47). A synonym swap must not
# touch them: errors='coerce' -> errors='ignore' changes what the text says.
LITERAL = re.compile(
    r"`[^`\n]+`|\w+=(?:'[^'\n]*'|\"[^\"\n]*\")|https?://\S+|www\.\S+|\b\w+(?:[._]\w+)+\b"
)


def literals(text: str) -> list[str]:
    return LITERAL.findall(text)


NAME_WORD = re.compile(r"[A-Za-z][\w'-]*")


def names(text: str) -> list[str]:
    """Capitalised words not at the start of a sentence or line: names and titles (First World
    War, Caribbean, Yankee Stadium). A synonym swap must not touch them."""
    out = []
    for m in NAME_WORD.finditer(text):
        before = text[: m.start()].rstrip(" \t\"'(*-")
        if m.group()[0].isupper() and before and before[-1] not in ".!?:\n":
            out.append(m.group())
    return out


def fit_whitespace(original: str, new: str) -> str:
    """The rewrite with the original span's leading and trailing whitespace (line breaks around
    the inserted text belong to the document, not to the rewrite)."""
    core = original.strip()
    if not core:
        return new
    lead = original[: len(original) - len(original.lstrip())]
    trail = original[len(original.rstrip()) :]
    return lead + new.strip() + trail


def changed_words(old: Sequence[str], new: Sequence[str]) -> int:
    """Words that differ between the two word lists, on a case-insensitive alignment."""
    sm = difflib.SequenceMatcher(
        a=[w.lower() for w in old], b=[w.lower() for w in new], autojunk=False
    )
    kept = sum(block.size for block in sm.get_matching_blocks())
    return max(len(old), len(new)) - kept


def check_llm_variant(
    span: Span | str,
    new_text: str,
    tokens: Sequence[str],
    cap: float,
    tolerance: float,
    known: Callable[[str], bool] | None = None,
) -> tuple[str | None, int, int]:
    """(reason or None, words changed, words in the span). `span`: the Span or its text.
    `known`: whether a word exists; a word the rewrite brings in must (no made-up words)."""
    old = span if isinstance(span, str) else span.text
    old_w, new_w = WORD.findall(old), WORD.findall(new_text)
    n = len(old_w)
    if not new_text.strip() or not new_w:
        return "empty rewrite", 0, n
    if FENCE in new_text:
        return "code block in the rewrite", 0, n
    changed = changed_words(old_w, new_w)
    if changed == 0:
        return "no word changed", 0, n
    if abs(len(new_w) - n) > tolerance * n + 1e-9:
        return f"word count {n} -> {len(new_w)} (tolerance {tolerance:.0%})", changed, n
    if changed > cap * n + 1e-9:
        return f"{changed}/{n} words changed (cap {cap:.0%})", changed, n
    for tok in tokens:
        if new_text.count(tok) < old.count(tok):
            return f"protected token changed: {tok!r}", changed, n
    for lit in dict.fromkeys(literals(old)):
        if new_text.count(lit) < old.count(lit):
            return f"code or literal changed: {lit!r}", changed, n
    new_words = Counter(NAME_WORD.findall(new_text))
    for name, k in Counter(names(old)).items():
        if new_words[name] < k:
            return f"name changed: {name!r}", changed, n
    if known is not None:
        old_lower = {w.lower() for w in NAME_WORD.findall(old)}
        for w in new_words:
            if w.lower() not in old_lower and not known(w):
                return f"unknown word: {w!r}", changed, n
    return None, changed, n

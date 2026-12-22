"""Deterministic lexical retrieval and evaluation over capability cards."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any

from .model import Card, EVAL_SCHEMA, load_structured

ASCII_TOKEN = re.compile(r"[a-z0-9][a-z0-9_+#./-]*")
CJK_RUN = re.compile(r"[\u3400-\u9fff]+")
STOP = {
    "a", "an", "the", "and", "or", "of", "to", "in", "on", "for", "with",
    "by", "is", "are", "be", "as", "at", "it", "this", "that", "from",
    "when", "then", "use", "used", "using", "how", "what", "why", "do",
}


def tokenize(text: str) -> list[str]:
    text = str(text or "").lower()
    tokens: list[str] = []
    for match in ASCII_TOKEN.finditer(text):
        value = match.group(0).strip("._-")
        if not value:
            continue
        tokens.append(value)
        for part in re.split(r"[-_./]+", value):
            if len(part) >= 2:
                tokens.append(part)
    for match in CJK_RUN.finditer(text):
        run = match.group(0)
        tokens.append(run)
        if len(run) >= 2:
            tokens.extend(run[i : i + 2] for i in range(len(run) - 1))
    out: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        if token in STOP or token in seen:
            continue
        seen.add(token)
        out.append(token)
    return out


def card_tokens(card: Card) -> dict[str, float]:
    """Weighted token map for a card's retrieval metadata."""
    meta = card.metadata
    fields: list[tuple[Any, float]] = [
        (meta.get("signals", []), 5.0),
        (meta.get("aliases", []), 5.0),
        (meta.get("title", ""), 3.0),
        (meta.get("tags", []), 2.5),
        (meta.get("domain", []), 2.0),
        (meta.get("preconditions", []), 1.5),
        (meta.get("failure_boundaries", []), 1.0),
        (meta.get("summary", ""), 1.5),
    ]
    weights: dict[str, float] = {}
    for value, weight in fields:
        values = value if isinstance(value, list) else [value]
        for item in values:
            if not isinstance(item, str):
                continue
            for token in tokenize(item):
                if weight > weights.get(token, 0.0):
                    weights[token] = weight
    return weights


@dataclass
class SearchHit:
    card: Card
    score: float
    why: list[str]

    def as_dict(self, rank: int) -> dict[str, Any]:
        return {
            "rank": rank,
            "id": self.card.id,
            "target_id": self.card.target_id,
            "title": self.card.title,
            "score": round(self.score, 4),
            "why": self.why[:10],
            "relpath": self.card.relpath,
        }


def search(cards: list[Card], query: str, top_k: int = 5, min_score: float = 0.0) -> list[SearchHit]:
    q_tokens = tokenize(query)
    q_joined = " ".join(str(query).lower().split())
    hits: list[SearchHit] = []
    for card in cards:
        weights = card_tokens(card)
        matched = [token for token in q_tokens if token in weights]
        if not matched:
            continue
        score = sum(weights[token] for token in matched)
        # Mild reward for covering a larger fraction of the query terms.
        score *= 0.75 + 0.25 * (len(matched) / max(1, len(q_tokens)))
        # Anti-signals are negative cues: they never positively retrieve a card.
        # Penalize query terms that occur only in anti-signals (not in positive metadata),
        # so a generic "Dirty Pipe" or generic stack-ROP query does not outrank the
        # DF/FMASK-specific cards that list those lookalikes as anti-signals.
        anti_tokens: set[str] = set()
        for item in card.metadata.get("anti_signals", []) or []:
            if isinstance(item, str):
                anti_tokens.update(tokenize(item))
        anti_only = anti_tokens - set(weights)
        anti_hits = [token for token in q_tokens if token in anti_only]
        if anti_hits:
            score *= 0.75 ** min(len(anti_hits), 8)
        # Exact phrase bonus on high-signal metadata (or its normalized text).
        high_signal = " ".join(
            str(v)
            for key in ("title", "signals", "aliases", "tags")
            for v in (card.metadata.get(key) or [])
            if isinstance(v, str)
        ).lower()
        if len(q_joined) >= 4 and q_joined in high_signal:
            score += 6.0
        why = [f"token:{token}" for token in matched[:8]]
        for key in ("signals", "aliases", "title", "preconditions", "failure_boundaries"):
            values = card.metadata.get(key) or []
            values = values if isinstance(values, list) else [values]
            for value in values:
                if isinstance(value, str) and q_joined and q_joined in value.lower():
                    why.append(f"phrase:{key}")
                    break
        hits.append(SearchHit(card=card, score=score, why=why))
    hits.sort(key=lambda hit: (-hit.score, hit.card.id))
    hits = [hit for hit in hits if hit.score >= min_score]
    return hits[: max(1, top_k)]


def load_eval_file(path) -> dict[str, Any]:
    from pathlib import Path

    data = load_structured(Path(path))
    if not isinstance(data, dict):
        raise ValueError("eval file must be a mapping")
    if data.get("schema") != EVAL_SCHEMA:
        raise ValueError(f"eval schema must be {EVAL_SCHEMA!r}")
    queries = data.get("queries", [])
    if not isinstance(queries, list):
        raise ValueError("eval queries must be a list")
    for i, item in enumerate(queries):
        if not isinstance(item, dict) or not item.get("id") or not item.get("query"):
            raise ValueError(f"eval query #{i} needs id and query")
        kind = item.get("kind", "positive")
        if kind == "positive" and not item.get("expect"):
            raise ValueError(f"positive query {item.get('id')!r} needs expect")
        if kind == "negative" and not item.get("forbid"):
            raise ValueError(f"negative query {item.get('id')!r} needs forbid")
        if kind not in ("positive", "negative"):
            raise ValueError(f"eval query {item.get('id')!r} has invalid kind")
    return data


def run_eval(cards: list[Card], eval_data: dict[str, Any]) -> dict[str, Any]:
    default_top_k = int(eval_data.get("top_k", 3))
    default_min_score = float(eval_data.get("min_score", 1.0))
    statuses = eval_data.get("statuses", ["active"])
    if not isinstance(statuses, list):
        statuses = ["active"]
    eligible = [c for c in cards if c.metadata.get("status") in statuses]
    thresholds = eval_data.get("thresholds") or {}
    min_positive = float(thresholds.get("positive_hit_rate", 1.0))
    max_negative_fp = int(thresholds.get("max_negative_fp", 0))
    results: list[dict[str, Any]] = []
    pos_total = pos_hit = neg_total = neg_fp = 0

    def matches(pairs: list[tuple[str, str | None]], values: list[str]) -> bool:
        for cid, tid in pairs:
            for value in values:
                if cid == value or tid == value:
                    return True
                # A short id may match a full target id's basename (legacy/canonical mix).
                if "/" not in value and (cid.split("/")[-1] == value or (tid or "").split("/")[-1] == value):
                    return True
        return False

    for item in eval_data.get("queries", []):
        kind = item.get("kind", "positive")
        top_k = int(item.get("top_k", default_top_k))
        hits = search(eligible, str(item["query"]), top_k=top_k, min_score=float(item.get("min_score", default_min_score)))
        pairs = [(hit.card.id, hit.card.target_id) for hit in hits]
        if kind == "positive":
            pos_total += 1
            expect = [str(x) for x in item.get("expect", [])]
            rank = None
            for idx, (cid, tid) in enumerate(pairs, 1):
                if matches([(cid, tid)], expect):
                    rank = idx
                    break
            hit = rank is not None
            pos_hit += int(hit)
            results.append({
                "id": item["id"], "kind": kind, "query": item["query"],
                "expect": expect, "top_k": top_k, "hit": hit, "rank": rank,
                "results": [h.as_dict(i) for i, h in enumerate(hits, 1)],
            })
        else:
            neg_total += 1
            forbid = [str(x) for x in item.get("forbid", [])]
            fp = matches(pairs, forbid)
            neg_fp += int(fp)
            results.append({
                "id": item["id"], "kind": kind, "query": item["query"],
                "forbid": forbid, "top_k": top_k, "false_positive": fp,
                "results": [h.as_dict(i) for i, h in enumerate(hits, 1)],
            })
    positive_rate = (pos_hit / pos_total) if pos_total else 1.0
    passed = positive_rate >= min_positive and neg_fp <= max_negative_fp
    return {
        "schema": "capdist.eval.report/v1",
        "cards": len(cards),
        "eligible_cards": len(eligible),
        "statuses": statuses,
        "summary": {
            "positive_total": pos_total,
            "positive_hits": pos_hit,
            "positive_hit_rate": round(positive_rate, 4),
            "negative_total": neg_total,
            "negative_false_positives": neg_fp,
            "min_positive_hit_rate": min_positive,
            "max_negative_fp": max_negative_fp,
            "passed": passed,
        },
        "queries": results,
    }

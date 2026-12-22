"""Canonical card/source model, validation and policy checks."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from . import yaml_subset

CARD_SCHEMA = "capdist.card/v1"
ADAPTER_SCHEMA = "capdist.adapter/v1"
EVAL_SCHEMA = "capdist.eval/v1"
REGISTRY_SCHEMA = "capdist.registry/v1"
SOURCE_SCHEMA = "capdist.source/v1"

CARD_TYPES = ("method", "reference", "checklist", "anti-pattern", "case")
DELIVERIES = ("injectable", "reference", "skill-entry")
MATURITIES = ("L1", "L2", "L3", "L4")
EVIDENCE_LEVELS = ("E0", "E1", "E2", "E3")
STATUSES = ("draft", "active", "needs_recheck", "superseded", "retired")
SCOPES = ("host-only", "verified-local", "target-verified", "version-bound", "build-bound", "untested")

KEBAB = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LIST_FIELDS = (
    "domain", "delivery", "scope", "signals", "anti_signals", "aliases",
    "preconditions", "verification", "failure_boundaries", "counterexamples",
    "related", "source_refs", "recheck_when", "tags",
)
STRING_FIELDS = (
    "id", "type", "title", "maturity", "evidence_level", "status",
    "last_reviewed", "owner", "skill", "reference", "file", "review_after",
    "superseded_by", "lifecycle_note", "summary",
)

PRIVACY_RULES: list[tuple[str, str, str]] = [
    ("flag_literal", r"(?i)\b(?:flag|ctf|0ops)\{[^}\r\n]{1,200}\}", "error"),
    ("wp_domain", r"(?i)\b(?:kore\.one|0ctf|easypwn|ohmycsv)\b", "error"),
    ("wp_url", r"(?i)https?://[^\s)]*(?:writeup|wp|ctf|kore\.one)[^\s)]*", "error"),
    ("writeup_word", r"(?i)\b(?:writeup|write-up)\b", "warning"),
    ("session_id", r"\bsession-[0-9a-f]{8}-[0-9a-f-]{20,}\b", "error"),
    ("credential_assignment", r"(?i)\b(?:password|passwd|api[_-]?key|access[_-]?token|secret)\s*[:=]\s*[\"']?[^\s\"']{4,}", "error"),
    ("host_abs_path", r"(?:/root/src/|/mnt/c/Users/|C:\\\\Users\\\\)", "warning"),
    ("bearer_token", r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{12,}", "error"),
]


@dataclass
class Card:
    metadata: dict[str, Any]
    body: str
    path: Path
    relpath: str
    legacy: bool = False
    target_id: str | None = None
    skill: str | None = None
    reference: str | None = None
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    meta_path: Path | None = None
    meta_kind: str | None = None

    @property
    def id(self) -> str:
        return str(self.metadata.get("id", ""))

    @property
    def type(self) -> str:
        return str(self.metadata.get("type", "reference"))

    @property
    def title(self) -> str:
        return str(self.metadata.get("title", ""))

    @property
    def text(self) -> str:
        return self.metadata_to_text() + "\n" + self.body

    def metadata_to_text(self) -> str:
        parts: list[str] = [self.title, self.id, self.type]
        for key in ("domain", "signals", "anti_signals", "aliases", "preconditions", "tags", "failure_boundaries", "counterexamples"):
            value = self.metadata.get(key)
            if isinstance(value, list):
                parts.extend(str(v) for v in value)
        for key in ("summary", "skill", "reference"):
            value = self.metadata.get(key)
            if isinstance(value, str):
                parts.append(value)
        return "\n".join(parts)

    def sha256(self) -> str:
        return hashlib.sha256(self.path.read_bytes()).hexdigest() if self.path.exists() else hashlib.sha256(self.text.encode()).hexdigest()

    def as_dict(self, include_body: bool = False) -> dict[str, Any]:
        data = dict(self.metadata)
        data["path"] = self.relpath
        data["legacy"] = self.legacy
        if self.target_id:
            data["target_id"] = self.target_id
        if self.skill:
            data["skill"] = self.skill
        if self.reference:
            data["reference"] = self.reference
        data["bytes"] = len(self.body.encode("utf-8"))
        data["sha256"] = self.sha256()
        if self.meta_kind:
            data["metadata_source"] = self.meta_kind
        if include_body:
            data["body"] = self.body
        return data


def kebab(text: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip()).strip("-").lower()
    return value or "card"


def first_heading(text: str, fallback: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return fallback.replace("-", " ").replace("_", " ")


def load_yaml(path: Path) -> Any:
    return yaml_subset.loads(path.read_text(encoding="utf-8"))


def load_structured(path: Path) -> Any:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        return json.loads(text)
    return yaml_subset.loads(text)


def default_meta(path: Path, inferred: dict[str, Any] | None = None) -> dict[str, Any]:
    title = first_heading(path.read_text(encoding="utf-8", errors="ignore"), path.stem) if path.exists() else path.stem
    meta: dict[str, Any] = {
        "schema": CARD_SCHEMA,
        "id": kebab(path.stem),
        "type": "reference",
        "title": title,
        "domain": [],
        "delivery": ["reference"],
        "maturity": "L1",
        "evidence_level": "E0",
        "scope": ["untested"],
        "signals": [],
        "anti_signals": [],
        "aliases": [],
        "preconditions": [],
        "verification": [],
        "failure_boundaries": [],
        "counterexamples": [],
        "related": [],
        "source_refs": [],
        "status": "active",
        "recheck_when": [],
    }
    if inferred:
        for key, value in inferred.items():
            if value is not None:
                meta[key] = value
    return meta


def make_card(
    path: Path,
    root: Path,
    sidecar_meta: dict[str, Any] | None = None,
    inferred: dict[str, Any] | None = None,
) -> Card:
    text = path.read_text(encoding="utf-8", errors="replace")
    relpath = path.resolve().relative_to(root.resolve()).as_posix() if root.resolve() in path.resolve().parents or path.resolve() == root.resolve() else str(path)
    meta: dict[str, Any] | None = None
    body = text
    legacy = False
    meta_path: Path | None = None
    meta_kind: str | None = None
    if sidecar_meta is not None:
        meta = dict(sidecar_meta)
        sidecar_path = meta.pop("_sidecar_path", None)
        meta.pop("file", None)
        if meta.get("schema") == CARD_SCHEMA:
            try:
                fm, stripped = yaml_subset.load_frontmatter(text)
                if fm and fm.get("schema") == CARD_SCHEMA:
                    body = stripped
            except yaml_subset.YamlError:
                pass
        else:
            meta = None
        if meta is not None:
            meta_kind = "sidecar"
            meta_path = Path(sidecar_path) if sidecar_path else None
    if meta is None:
        try:
            fm, stripped = yaml_subset.load_frontmatter(text)
        except yaml_subset.YamlError:
            fm, stripped = None, text
        if fm and fm.get("schema") == CARD_SCHEMA:
            meta = fm
            body = stripped
            meta_kind = "frontmatter"
            meta_path = path
    if meta is None:
        meta = default_meta(path, inferred)
        legacy = True
    else:
        for key in LIST_FIELDS:
            value = meta.get(key)
            if value is None:
                meta[key] = []
            elif isinstance(value, str):
                meta[key] = [value]
        if meta.get("schema") != CARD_SCHEMA:
            meta["schema"] = CARD_SCHEMA
    return Card(metadata=meta, body=body.lstrip("\n"), path=path, relpath=relpath, legacy=legacy, meta_path=meta_path, meta_kind=meta_kind)


def is_active(card: Card) -> bool:
    return card.metadata.get("status") == "active"


def _as_list(value: Any) -> list[Any] | None:
    return value if isinstance(value, list) else None


def _nonempty_strings(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(v, str) and v.strip() for v in value)


def _headings(body: str) -> list[str]:
    return [line[3:].strip().lower() for line in body.splitlines() if line.startswith("## ")]


def validate_links(text: str, path: Path) -> list[str]:
    errors: list[str] = []
    for match in re.finditer(r"\[[^\]]*\]\(([^)]+)\)", text):
        target = match.group(1).strip()
        if not target or target.startswith(("#", "http://", "https://", "mailto:", "data:")):
            continue
        if target.startswith("<") and target.endswith(">"):
            target = target[1:-1].strip()
        if "{" in target or target == "..." or target.startswith("command:"):
            continue
        target_path = target.split("#", 1)[0]
        if not target_path:
            continue
        resolved = (path.parent / target_path).resolve()
        if not resolved.exists():
            errors.append(f"broken link {target!r} in {path.name}")
    return errors


def privacy_errors(card: Card, policy: dict[str, Any]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if card.type == "case" and policy.get("allow_case_private", True):
        return errors, warnings
    text = card.metadata_to_text() + "\n" + card.body
    allowed = set(policy.get("allow_privacy_labels", []) or [])
    extra = policy.get("extra_forbidden_patterns", []) or []
    rules = [(f"extra_{i}", str(pattern), "error") for i, pattern in enumerate(extra)]
    for label, pattern, severity in list(PRIVACY_RULES) + rules:
        if label in allowed:
            continue
        for match in re.finditer(pattern, text):
            snippet = match.group(0)[:60]
            message = f"privacy:{label} matched {snippet!r}"
            if severity == "error":
                errors.append(message)
            else:
                warnings.append(message)
    return errors, warnings


def validate_card(
    card: Card,
    policy: dict[str, Any],
    strict: bool = False,
    check_links: bool = True,
    today: date | None = None,
) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    meta = card.metadata
    today = today or date.today()
    if card.legacy:
        if strict:
            errors.append("legacy card lacks capdist metadata (front matter or sidecar)")
        else:
            warnings.append("legacy card: metadata inferred; add capdist metadata for strict lint/eval")
        if not card.body.strip():
            errors.append("empty card body")
        if check_links:
            errors.extend(validate_links(card.body, card.path))
        return errors, warnings

    if meta.get("schema") != CARD_SCHEMA:
        errors.append(f"schema must be {CARD_SCHEMA!r}")
    for key in STRING_FIELDS:
        if key in meta and meta[key] is not None and not isinstance(meta[key], str):
            errors.append(f"{key} must be a string")
    for key in LIST_FIELDS:
        if key in meta and not isinstance(meta[key], list):
            errors.append(f"{key} must be a list")
    card_id = meta.get("id")
    if not isinstance(card_id, str) or not KEBAB.match(card_id):
        errors.append("id must be kebab-case")
    ctype = meta.get("type")
    if ctype not in CARD_TYPES:
        errors.append(f"type must be one of {CARD_TYPES}")
    if not isinstance(meta.get("title"), str) or not meta.get("title", "").strip():
        errors.append("title is required")
    delivery = meta.get("delivery")
    if not _nonempty_strings(delivery) or any(v not in DELIVERIES for v in delivery or []):
        errors.append(f"delivery must be a non-empty list from {DELIVERIES}")
    if ctype == "case" and "injectable" in (delivery or []):
        errors.append("case cards must not be injectable")
    if meta.get("maturity") is not None and meta["maturity"] not in MATURITIES:
        errors.append(f"maturity must be one of {MATURITIES}")
    if meta.get("evidence_level") is not None and meta["evidence_level"] not in EVIDENCE_LEVELS:
        errors.append(f"evidence_level must be one of {EVIDENCE_LEVELS}")
    if meta.get("status") not in STATUSES:
        errors.append(f"status must be one of {STATUSES}")
    if meta.get("scope") is not None:
        bad_scope = [s for s in meta.get("scope", []) if s not in SCOPES]
        if bad_scope:
            errors.append(f"unknown scope values: {bad_scope}")
    if not isinstance(meta.get("last_reviewed"), str) or not DATE_RE.match(meta.get("last_reviewed", "")):
        errors.append("last_reviewed must be YYYY-MM-DD")
    else:
        try:
            date.fromisoformat(meta["last_reviewed"])
        except ValueError:
            errors.append("last_reviewed is not a valid date")
    review_after = meta.get("review_after")
    if review_after is not None:
        if not isinstance(review_after, str) or not DATE_RE.match(review_after):
            errors.append("review_after must be YYYY-MM-DD")
        else:
            try:
                parsed_after = date.fromisoformat(review_after)
                if parsed_after < today:
                    warnings.append(f"review overdue: review_after={review_after} is before {today.isoformat()}")
            except ValueError:
                errors.append("review_after is not a valid date")
    for key in ("signals", "anti_signals", "aliases", "preconditions", "verification", "failure_boundaries", "counterexamples", "related", "source_refs", "recheck_when", "tags"):
        value = meta.get(key, [])
        if value and not all(isinstance(v, str) and v.strip() for v in value):
            errors.append(f"{key} entries must be non-empty strings")
    if not card.body.strip():
        errors.append("empty card body")
    heads = _headings(card.body)
    if ctype == "method":
        for key in ("signals", "preconditions", "verification", "failure_boundaries", "counterexamples"):
            if not _nonempty_strings(meta.get(key)):
                errors.append(f"method requires non-empty {key}")
        if not _nonempty_strings(meta.get("source_refs")):
            errors.append("method requires non-empty source_refs")
        if len(heads) < 2 or len(card.body.strip()) < 200:
            errors.append("method body needs at least two '## ' sections and actionable detail (>=200 chars)")
    elif ctype in ("reference", "checklist", "anti-pattern"):
        if not _nonempty_strings(meta.get("signals")):
            errors.append(f"{ctype} requires non-empty signals")
        if not (_nonempty_strings(meta.get("failure_boundaries")) or _nonempty_strings(meta.get("counterexamples"))):
            errors.append(f"{ctype} requires failure_boundaries or counterexamples")
    elif ctype == "case":
        if "injectable" in (delivery or []):
            errors.append("case cards must not be injectable")
    if "injectable" in (delivery or []):
        if not _nonempty_strings(meta.get("signals")):
            errors.append("injectable card requires non-empty signals")
        if not _nonempty_strings(meta.get("anti_signals")):
            warnings.append("injectable card has no anti_signals; retrieval false positives are harder to suppress")
        if not _nonempty_strings(meta.get("aliases")):
            warnings.append("injectable card has no aliases")
    max_bytes = int(policy.get("max_injectable_bytes", 20480))
    if "injectable" in (delivery or []) and len(card.body.encode("utf-8")) > max_bytes:
        errors.append(f"injectable card body {len(card.body.encode('utf-8'))} bytes exceeds max_injectable_bytes={max_bytes}")
    p_errors, p_warnings = privacy_errors(card, policy)
    errors.extend(p_errors)
    warnings.extend(p_warnings)
    if check_links:
        errors.extend(validate_links(card.body, card.path))
    status = meta.get("status")
    # Draft cards may be intentionally incomplete while being authored. Keep
    # structural/privacy/link errors, but make content-completeness findings
    # warnings until activation. `--strict` still escalates warnings to errors.
    if status == "draft":
        downgrade_prefixes = (
            "method requires", "method body needs", "reference requires",
            "checklist requires", "anti-pattern requires",
            "injectable card requires", "empty card body",
        )
        kept: list[str] = []
        for err in errors:
            if err.startswith(downgrade_prefixes):
                warnings.append("draft: " + err)
            else:
                kept.append(err)
        errors = kept
        warnings.append("status is draft; not delivered until reviewed/activated")
    elif status == "needs_recheck":
        warnings.append("status is needs_recheck; excluded from delivery/eval until revalidated")
    elif status in ("superseded", "retired"):
        warnings.append(f"status is {status}; excluded from delivery/eval")
    if status == "active":
        interval = int(policy.get("review_interval_days", 180))
        try:
            last = date.fromisoformat(str(meta.get("last_reviewed", "")))
            if (today - last).days > interval:
                warnings.append(f"review interval exceeded: last_reviewed={last.isoformat()} older than {interval} days")
        except ValueError:
            pass
    if strict:
        errors.extend(f"warning-as-error: {w}" for w in warnings)
        warnings = []
    return errors, warnings


def validate_source_refs(cards: list[Card], ledger_path: Path | None, policy: dict[str, Any]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if not ledger_path:
        return errors, warnings
    if not ledger_path.exists():
        warnings.append(f"private source ledger not found: {ledger_path}")
        return errors, warnings
    try:
        data = load_structured(ledger_path)
    except Exception as exc:  # noqa: BLE001 - report malformed ledger
        errors.append(f"cannot read source ledger {ledger_path.name}: {exc}")
        return errors, warnings
    known: set[str] = set()
    if isinstance(data, dict):
        entries = data.get("sources", [])
    elif isinstance(data, list):
        entries = data
    else:
        entries = []
    if not isinstance(entries, list):
        errors.append("source ledger sources must be a list")
        return errors, warnings
    for entry in entries:
        if isinstance(entry, dict) and isinstance(entry.get("id"), str):
            known.add(entry["id"])
    for card in cards:
        if card.legacy:
            continue
        refs = card.metadata.get("source_refs", [])
        if not isinstance(refs, list):
            continue
        for ref in refs:
            if isinstance(ref, str) and ref and ref not in known:
                warnings.append(f"source ref {ref!r} in {card.id} missing from private ledger")
    return errors, warnings


def duplicate_warnings(cards: list[Card]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    seen: dict[str, str] = {}
    alias_map: dict[str, list[str]] = {}
    for card in cards:
        key = card.target_id or card.id
        if key in seen:
            errors.append(f"duplicate card id {key!r} ({seen[key]} and {card.relpath})")
        else:
            seen[key] = card.relpath
        if card.legacy:
            continue
        for alias in card.metadata.get("aliases", []) or []:
            if not isinstance(alias, str):
                continue
            norm = " ".join(alias.lower().split())
            if norm:
                alias_map.setdefault(norm, []).append(card.id)
    for alias, ids in alias_map.items():
        unique = sorted(set(ids))
        if len(unique) > 1:
            warnings.append(f"alias {alias!r} shared by {unique}")
    return errors, warnings


def render_card(meta: dict[str, Any], body: str) -> str:
    fm = yaml_subset.dumps(meta)
    return f"---\n{fm}\n---\n\n{body.strip()}\n"


def render_sidecar(meta: dict[str, Any], relpath: str) -> str:
    data = dict(meta)
    data["file"] = relpath
    return yaml_subset.dumps(data) + "\n"


def load_source_ledger(path: Path | None) -> list[dict[str, Any]]:
    if not path or not path.exists():
        return []
    data = load_structured(path)
    if isinstance(data, dict):
        entries = data.get("sources", [])
    else:
        entries = data
    return entries if isinstance(entries, list) else []


def registry(cards: list[Card], profile: str, root: Path, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    data: dict[str, Any] = {
        "schema": REGISTRY_SCHEMA,
        "profile": profile,
        "root": str(root),
        "cards": [card.as_dict() for card in cards],
    }
    if extra:
        data.update(extra)
    return data

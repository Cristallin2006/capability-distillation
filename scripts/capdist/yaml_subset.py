"""Small, dependency-free YAML subset for capability-distillation metadata.

Supports the subset used by card front matter, sidecars, adapter configs and
evaluation files: nested mappings, block sequences (including sequences of
mappings), inline ``[a, b]`` lists, quoted/plain scalars, booleans and null.
It intentionally rejects anchors, tags, block scalars and multi-document YAML.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any


class YamlError(ValueError):
    """Raised when input is outside the supported YAML subset."""


@dataclass
class _Line:
    indent: int
    text: str
    no: int


_PLAIN_SAFE = re.compile(r"^[A-Za-z0-9_./@+ -]+$")
_NUMBER = re.compile(r"^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?$")


def _strip_comment(raw: str) -> str:
    quote = None
    escaped = False
    for i, ch in enumerate(raw):
        if quote == '"':
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                quote = None
        elif quote == "'":
            if ch == "'":
                quote = None
        else:
            if ch in ('"', "'"):
                quote = ch
            elif ch == "#" and (i == 0 or raw[i - 1].isspace()):
                return raw[:i].rstrip()
    if quote is not None:
        raise YamlError("unterminated quoted scalar")
    return raw.rstrip()


def _prepare(text: str) -> list[_Line]:
    lines: list[_Line] = []
    for no, raw in enumerate(text.splitlines(), 1):
        if "\t" in raw[: len(raw) - len(raw.lstrip(" \t"))]:
            raise YamlError(f"tab indentation is not supported (line {no})")
        stripped = _strip_comment(raw)
        if not stripped.strip():
            continue
        if stripped.strip() in ("---", "..."):
            if lines:
                raise YamlError(f"multiple YAML documents are not supported (line {no})")
            continue
        indent = len(stripped) - len(stripped.lstrip(" "))
        lines.append(_Line(indent, stripped.strip(), no))
    return lines


def _split_key(text: str, no: int) -> tuple[str, str]:
    quote = None
    escaped = False
    for i, ch in enumerate(text):
        if quote == '"':
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                quote = None
        elif quote == "'":
            if ch == "'":
                quote = None
        elif ch in ('"', "'"):
            quote = ch
        elif ch == ":" and (i + 1 == len(text) or text[i + 1].isspace()):
            key = text[:i].strip()
            if not key:
                raise YamlError(f"empty mapping key (line {no})")
            if len(key) >= 2 and key[0] == key[-1] and key[0] in ('"', "'"):
                key = _parse_quoted(key, no)
            return key, text[i + 1 :].strip()
    raise YamlError(f"expected 'key: value' (line {no}): {text!r}")


def _split_top(text: str, no: int) -> list[str]:
    out: list[str] = []
    quote = None
    escaped = False
    depth = 0
    start = 0
    for i, ch in enumerate(text):
        if quote == '"':
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                quote = None
        elif quote == "'":
            if ch == "'":
                quote = None
        elif ch in ('"', "'"):
            quote = ch
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
        elif ch == "," and depth == 0:
            out.append(text[start:i].strip())
            start = i + 1
    if quote is not None or depth != 0:
        raise YamlError(f"unbalanced inline value (line {no})")
    out.append(text[start:].strip())
    return out


def _parse_quoted(text: str, no: int) -> str:
    if text.startswith('"'):
        try:
            value = json.loads(text)
        except json.JSONDecodeError as exc:
            raise YamlError(f"invalid double-quoted scalar (line {no}): {exc}") from exc
        if not isinstance(value, str):
            raise YamlError(f"expected string scalar (line {no})")
        return value
    if text.startswith("'"):
        if len(text) < 2 or not text.endswith("'"):
            raise YamlError(f"invalid single-quoted scalar (line {no})")
        return text[1:-1].replace("''", "'")
    raise YamlError(f"quoting error (line {no})")


def _parse_scalar(text: str, no: int) -> Any:
    text = text.strip()
    if not text:
        return None
    if text[0] in ('"', "'"):
        return _parse_quoted(text, no)
    if text.startswith("["):
        if not text.endswith("]"):
            raise YamlError(f"unterminated inline list (line {no})")
        inner = text[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(part, no) for part in _split_top(inner, no)]
    if text.startswith("{"):
        if not text.endswith("}"):
            raise YamlError(f"unterminated inline map (line {no})")
        inner = text[1:-1].strip()
        if not inner:
            return {}
        result: dict[str, Any] = {}
        for part in _split_top(inner, no):
            key, value = _split_key(part, no)
            result[key] = _parse_scalar(value, no)
        return result
    lowered = text.lower()
    if lowered in ("null", "~"):
        return None
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if _NUMBER.match(text):
        return float(text) if "." in text else int(text)
    if text.startswith(("[", "{", "&", "*", "!", "|", ">")):
        raise YamlError(f"unsupported YAML feature (line {no}): {text!r}")
    return text


class _Parser:
    def __init__(self, lines: list[_Line]):
        self.lines = lines
        self.i = 0
        self.n = len(lines)

    def peek(self) -> _Line | None:
        return self.lines[self.i] if self.i < self.n else None

    def parse_block(self, indent: int) -> Any:
        line = self.peek()
        if line is None or line.indent < indent:
            return None
        if line.indent > indent:
            raise YamlError(f"unexpected indentation at line {line.no}")
        if line.text == "-" or line.text.startswith("- "):
            return self.parse_sequence(indent)
        if _looks_like_mapping(line.text):
            return self.parse_mapping(indent)
        self.i += 1
        return _parse_scalar(line.text, line.no)

    def parse_mapping(self, indent: int) -> dict[str, Any]:
        result: dict[str, Any] = {}
        while True:
            line = self.peek()
            if line is None or line.indent < indent:
                break
            if line.indent > indent:
                raise YamlError(f"unexpected indentation at line {line.no}")
            if line.text == "-" or line.text.startswith("- "):
                break
            key, raw_value = _split_key(line.text, line.no)
            if key in result:
                raise YamlError(f"duplicate key {key!r} (line {line.no})")
            self.i += 1
            if raw_value == "":
                nxt = self.peek()
                if nxt is not None and nxt.indent > indent:
                    result[key] = self.parse_block(nxt.indent)
                else:
                    result[key] = None
            else:
                result[key] = _parse_scalar(raw_value, line.no)
                nxt = self.peek()
                if nxt is not None and nxt.indent > indent:
                    raise YamlError(f"unexpected nested block after scalar {key!r} (line {nxt.no})")
        return result

    def parse_sequence(self, indent: int) -> list[Any]:
        result: list[Any] = []
        while True:
            line = self.peek()
            if line is None or line.indent != indent or not (line.text == "-" or line.text.startswith("- ")):
                break
            rest = line.text[1:].strip()
            self.i += 1
            if rest == "":
                nxt = self.peek()
                if nxt is not None and nxt.indent > indent:
                    result.append(self.parse_block(nxt.indent))
                else:
                    result.append(None)
                continue
            if _looks_like_mapping(rest):
                item: dict[str, Any] = {}
                key, raw_value = _split_key(rest, line.no)
                if raw_value == "":
                    nxt = self.peek()
                    if nxt is not None and nxt.indent > indent:
                        item[key] = self.parse_block(nxt.indent)
                    else:
                        item[key] = None
                else:
                    item[key] = _parse_scalar(raw_value, line.no)
                nxt = self.peek()
                if nxt is not None and nxt.indent > indent:
                    # Remaining keys of this sequence item share the next indent.
                    extra = self.parse_mapping(nxt.indent)
                    for k, v in extra.items():
                        if k in item:
                            raise YamlError(f"duplicate key {k!r} in sequence item (line {line.no})")
                        item[k] = v
                result.append(item)
            else:
                result.append(_parse_scalar(rest, line.no))
                nxt = self.peek()
                if nxt is not None and nxt.indent > indent:
                    raise YamlError(f"unexpected nested block after sequence scalar (line {nxt.no})")
        return result


def _looks_like_mapping(text: str) -> bool:
    try:
        _split_key(text, 0)
        return True
    except YamlError:
        return False


def loads(text: str) -> Any:
    """Parse YAML subset text into Python values."""
    lines = _prepare(text)
    if not lines:
        return None
    parser = _Parser(lines)
    value = parser.parse_block(lines[0].indent)
    if parser.peek() is not None:
        raise YamlError(f"trailing content at line {parser.peek().no}")
    return value


def load_frontmatter(text: str) -> tuple[dict[str, Any] | None, str]:
    """Split optional YAML front matter from Markdown.

    Returns ``(metadata, body)``. A document without leading ``---`` returns
    ``(None, text)``. Front matter must decode to a mapping.
    """
    if not text.startswith("---"):
        return None, text
    lines = text.splitlines(keepends=True)
    if lines[0].strip() != "---":
        return None, text
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        raise YamlError("unterminated front matter")
    meta = loads("".join(lines[1:end]))
    if not isinstance(meta, dict):
        raise YamlError("front matter must be a mapping")
    body = "".join(lines[end + 1 :])
    return meta, body.lstrip("\n")


def _needs_quotes(value: str) -> bool:
    if value == "" or value.strip() != value:
        return True
    lowered = value.lower()
    if lowered in ("true", "false", "null", "~", "---", "..."):
        return True
    if _NUMBER.match(value):
        return True
    if value.startswith(("-", "?", ":", "#", "&", "*", "!", "|", ">", "@", "`", "[", "]", "{", "}")):
        return True
    if not _PLAIN_SAFE.match(value):
        return True
    if ": " in value or " #" in value:
        return True
    return False


def _scalar(value: Any) -> str:
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    if isinstance(value, str):
        if "\n" in value or _needs_quotes(value):
            return json.dumps(value, ensure_ascii=False)
        return value
    raise YamlError(f"unsupported scalar type: {type(value).__name__}")


def dumps(value: Any, indent: int = 0) -> str:
    """Dump supported values to deterministic YAML subset text."""
    prefix = " " * indent
    if isinstance(value, dict):
        if not value:
            return "{}"
        lines: list[str] = []
        for key, item in value.items():
            if not isinstance(key, str) or not key:
                raise YamlError("mapping keys must be non-empty strings")
            key_text = _scalar(key)
            if isinstance(item, dict) and item:
                lines.append(f"{prefix}{key_text}:")
                lines.append(dumps(item, indent + 2))
            elif isinstance(item, list) and item:
                lines.append(f"{prefix}{key_text}:")
                lines.append(dumps(item, indent + 2))
            else:
                lines.append(f"{prefix}{key_text}: {_scalar(item) if not isinstance(item, (dict, list)) else ('{}' if isinstance(item, dict) else '[]')}")
        return "\n".join(lines)
    if isinstance(value, list):
        if not value:
            return "[]"
        lines = []
        for item in value:
            if isinstance(item, dict) and item:
                first = True
                for key, val in item.items():
                    key_text = _scalar(key)
                    lead = "- " if first else "  "
                    first = False
                    if isinstance(val, dict) and val:
                        lines.append(f"{prefix}{lead}{key_text}:")
                        lines.append(dumps(val, indent + 4))
                    elif isinstance(val, list) and val:
                        lines.append(f"{prefix}{lead}{key_text}:")
                        lines.append(dumps(val, indent + 4))
                    else:
                        rendered = "{}" if isinstance(val, dict) else ("[]" if isinstance(val, list) else _scalar(val))
                        lines.append(f"{prefix}{lead}{key_text}: {rendered}")
            elif isinstance(item, list) and item:
                lines.append(f"{prefix}-")
                lines.append(dumps(item, indent + 2))
            else:
                lines.append(f"{prefix}- {_scalar(item) if not isinstance(item, (dict, list)) else ('{}' if isinstance(item, dict) else '[]')}")
        return "\n".join(lines)
    return prefix + _scalar(value)

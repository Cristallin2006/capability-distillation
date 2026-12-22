"""Adapter config loading, path resolution and shared helpers."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .. import model, yaml_subset

ADAPTER_SCHEMA = model.ADAPTER_SCHEMA
PROFILES = ("plain-skill", "ctf-exp")


class ConfigError(ValueError):
    pass


@dataclass
class AdapterConfig:
    path: Path
    data: dict[str, Any]
    root: Path
    profile: str

    def resolve(self, value: str | Path | None, default: str | None = None) -> Path | None:
        """Resolve a config path relative to the target root."""
        if value is None:
            value = default
        if value is None:
            return None
        path = Path(value).expanduser()
        if path.is_absolute():
            return path
        return (self.root / path).resolve()

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def section(self, key: str) -> dict[str, Any]:
        value = self.data.get(key)
        return value if isinstance(value, dict) else {}


def find_config(start: Path | None = None) -> Path | None:
    cur = (start or Path.cwd()).resolve()
    for candidate in [cur, *cur.parents]:
        path = candidate / ".capdist" / "adapter.yaml"
        if path.is_file():
            return path
    return None


def load_config(path: str | Path | None = None) -> AdapterConfig:
    config_path = Path(path).resolve() if path else find_config()
    if config_path is None:
        raise ConfigError("no adapter config found; pass --config or run 'cdistill init'")
    if not config_path.is_file():
        raise ConfigError(f"adapter config not found: {config_path}")
    raw = yaml_subset.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ConfigError("adapter config must be a mapping")
    if raw.get("schema") not in (None, ADAPTER_SCHEMA):
        raise ConfigError(f"adapter schema must be {ADAPTER_SCHEMA!r}, got {raw.get('schema')!r}")
    profile = raw.get("profile")
    if profile not in PROFILES:
        profile = detect_profile(config_path.parent.parent if config_path.parent.name == ".capdist" else config_path.parent)
        if profile is None:
            raise ConfigError(f"profile must be one of {PROFILES}; set it in adapter config")
        raw["profile"] = profile
    root_value = raw.get("root")
    if root_value is None:
        root_value = ".." if config_path.parent.name == ".capdist" else "."
    root = Path(root_value).expanduser()
    if not root.is_absolute():
        root = (config_path.parent / root).resolve()
    else:
        root = root.resolve()
    if not root.is_dir():
        raise ConfigError(f"target root does not exist: {root}")
    return AdapterConfig(path=config_path, data=raw, root=root, profile=profile)


def detect_profile(root: Path) -> str | None:
    root = Path(root)
    if (root / "tools" / "build_method_library.py").is_file() or (root / "method-library" / "method-index.json").is_file():
        return "ctf-exp"
    if (root / "SKILL.md").is_file():
        return "plain-skill"
    return None


def load_sidecar_index(config: AdapterConfig) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Load metadata sidecars keyed by normalized file path, relative path and stem."""
    sidecar_dir = config.resolve(config.get("sidecar_dir"), default=".capdist/cards")
    index: dict[str, dict[str, Any]] = {}
    warnings: list[str] = []
    if not sidecar_dir or not sidecar_dir.is_dir():
        return index, warnings
    for path in sorted(p for p in sidecar_dir.iterdir() if p.is_file() and p.suffix.lower() in (".yaml", ".yml", ".json")):
        try:
            meta = model.load_structured(path)
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"cannot parse sidecar {path.name}: {exc}")
            continue
        if not isinstance(meta, dict):
            warnings.append(f"sidecar {path.name} must be a mapping")
            continue
        file_value = meta.get("file")
        if isinstance(file_value, str) and file_value and "{" not in file_value:
            rel = Path(file_value)
            resolved = (config.root / rel).resolve() if not rel.is_absolute() else rel.resolve()
            try:
                rel_key = resolved.relative_to(config.root.resolve()).as_posix()
            except ValueError:
                rel_key = resolved.as_posix()
            index[rel_key] = meta
            index.setdefault(f"file:{rel_key}", meta)
        stem = meta.get("id") if isinstance(meta.get("id"), str) else path.stem
        if stem:
            index.setdefault(f"id:{stem}", meta)
    for path in sorted(p for p in sidecar_dir.iterdir() if p.is_file() and p.suffix.lower() in (".yaml", ".yml", ".json")):
        meta = index.get(f"id:{path.stem}")
        if meta is None:
            try:
                parsed = model.load_structured(path)
            except Exception:  # noqa: BLE001
                parsed = None
            if isinstance(parsed, dict):
                meta = parsed
        if meta is not None:
            index.setdefault(f"stem:{path.stem}", meta)
            if isinstance(meta.get("id"), str):
                index.setdefault(f"stem:{meta['id']}", meta)
    return index, warnings


def lookup_sidecar(index: dict[str, dict[str, Any]], path: Path, root: Path) -> dict[str, Any] | None:
    try:
        rel = path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        rel = path.resolve().as_posix()
    for key in (rel, f"file:{rel}", f"stem:{path.stem}"):
        if key in index:
            return index[key]
    if path.stem:
        return index.get(f"id:{path.stem}")
    return None


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def check_skill_entry(path: Path, policy: dict[str, Any]) -> tuple[list[str], list[str], dict[str, Any]]:
    errors: list[str] = []
    warnings: list[str] = []
    info: dict[str, Any] = {"path": str(path)}
    if not path.is_file():
        errors.append(f"skill entry not found: {path}")
        return errors, warnings, info
    text = path.read_text(encoding="utf-8")
    try:
        meta, body = yaml_subset.load_frontmatter(text)
    except yaml_subset.YamlError as exc:
        errors.append(f"invalid SKILL.md front matter: {exc}")
        return errors, warnings, info
    if not meta:
        errors.append("SKILL.md requires YAML front matter with name and description")
        return errors, warnings, info
    name = meta.get("name")
    desc = meta.get("description")
    info.update({"name": name, "description_length": len(desc) if isinstance(desc, str) else 0})
    if not isinstance(name, str) or not model.KEBAB.match(name):
        errors.append("SKILL.md name must be kebab-case")
    max_desc = int(policy.get("skill_description_max_chars", 500))
    if not isinstance(desc, str) or not desc.strip():
        errors.append("SKILL.md description is required")
    elif len(desc) > max_desc:
        errors.append(f"SKILL.md description is {len(desc)} chars (max {max_desc})")
    if not body.strip():
        errors.append("SKILL.md body is empty")
    errors.extend(model.validate_links(body, path))
    info["bytes"] = len(body.encode("utf-8"))
    return errors, warnings, info

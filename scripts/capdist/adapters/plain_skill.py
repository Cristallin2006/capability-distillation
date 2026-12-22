"""Adapter for ordinary skill repositories (SKILL.md + references/cards)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .. import model
from ..search import load_eval_file, run_eval
from . import base


class PlainSkillAdapter:
    profile = "plain-skill"

    def __init__(self, config: base.AdapterConfig):
        self.config = config
        self.root = config.root
        self.policy: dict[str, Any] = {
            "max_injectable_bytes": 20480,
            "skill_description_max_chars": 500,
            "allow_case_private": True,
            "allow_privacy_labels": [],
            **config.section("policy"),
        }
        dirs = config.get("cards_dirs") or config.get("cards_dir") or config.get("cards") or ["references"]
        if isinstance(dirs, str):
            dirs = [dirs]
        self.cards_dirs = [config.resolve(d) for d in dirs]
        self.sidecars, self.sidecar_warnings = base.load_sidecar_index(config)
        self.skill_path = config.resolve(config.get("skill_entry") or config.section("skill").get("entry"), default="SKILL.md")
        self.eval_path = config.resolve(config.get("eval"), default=".capdist/evals.yaml")
        self.ledger_path = config.resolve(config.get("private_ledger"))
        self.registry_path = config.resolve(config.section("outputs").get("registry"), default=".capdist/registry.json")
        self.metadata_format = config.get("metadata_format", "frontmatter")

    def card_files(self) -> list[Path]:
        files: list[Path] = []
        for directory in self.cards_dirs:
            if not directory or not directory.is_dir():
                continue
            for path in sorted(directory.rglob("*.md")):
                if path.name == "SKILL.md":
                    continue
                if any(part.startswith(".") or part in ("node_modules", "__pycache__") for part in path.parts):
                    continue
                files.append(path)
        return files

    def load_cards(self, include_legacy: bool = True) -> list[model.Card]:
        cards: list[model.Card] = []
        for path in self.card_files():
            sidecar = base.lookup_sidecar(self.sidecars, path, self.root)
            card = model.make_card(path, self.root, sidecar_meta=sidecar)
            if card.legacy and not include_legacy:
                continue
            cards.append(card)
        return cards

    def _eval_for_cards(self, cards: list[model.Card], queries_path: Path | None = None) -> dict[str, Any] | None:
        path = queries_path or self.eval_path
        if not path or not Path(path).is_file():
            return None
        data = load_eval_file(path)
        report = run_eval(cards, data)
        report["eval_path"] = str(path)
        return report

    def lint(self, strict: bool = False, include_eval: bool = True) -> dict[str, Any]:
        cards = self.load_cards(include_legacy=True)
        errors: list[str] = []
        warnings: list[str] = list(self.sidecar_warnings)
        for card in cards:
            card_errors, card_warnings = model.validate_card(card, self.policy, strict=strict)
            errors.extend(f"{card.relpath}: {e}" for e in card_errors)
            warnings.extend(f"{card.relpath}: {w}" for w in card_warnings)
            if card.legacy:
                warnings.append(f"{card.relpath}: legacy card (inferred metadata); add capdist front matter for strict mode")
        dup_errors, dup_warnings = model.duplicate_warnings(cards)
        errors.extend(dup_errors)
        warnings.extend(dup_warnings)
        src_errors, src_warnings = model.validate_source_refs(cards, self.ledger_path, self.policy)
        errors.extend(src_errors)
        warnings.extend(src_warnings)
        skill_errors, skill_warnings, skill_info = base.check_skill_entry(self.skill_path, self.policy)
        errors.extend(skill_errors)
        warnings.extend(skill_warnings)
        if skill_path_exists := self.skill_path.is_file():
            linked = self.skill_path.read_text(encoding="utf-8", errors="ignore")
            unlinked = [c.relpath for c in cards if not c.legacy and c.metadata.get("status") == "active" and c.relpath.split("/")[-1] not in linked]
            if unlinked:
                warnings.append(f"cards not linked from SKILL.md: {unlinked[:8]}")
        eval_report = self._eval_for_cards(cards) if include_eval else None
        if include_eval and eval_report is None:
            warnings.append(f"eval file not found: {self.eval_path}")
        if eval_report and not eval_report["summary"]["passed"]:
            errors.append("retrieval eval failed: " + str(eval_report["summary"]))
        return {
            "ok": not errors,
            "profile": self.profile,
            "root": str(self.root),
            "counts": {
                "cards": len(cards),
                "legacy": sum(1 for c in cards if c.legacy),
                "active": sum(1 for c in cards if c.metadata.get("status") == "active"),
                "draft": sum(1 for c in cards if c.metadata.get("status") == "draft"),
                "needs_recheck": sum(1 for c in cards if c.metadata.get("status") == "needs_recheck"),
                "superseded_or_retired": sum(1 for c in cards if c.metadata.get("status") in ("superseded", "retired")),
                "errors": len(errors),
                "warnings": len(warnings),
            },
            "errors": errors,
            "warnings": warnings,
            "skill": skill_info if skill_path_exists else skill_info,
            "eval": eval_report,
            "cards": [c.as_dict() for c in cards],
        }

    def build(self, apply: bool = False) -> dict[str, Any]:
        cards = self.load_cards(include_legacy=True)
        data = model.registry(cards, self.profile, self.root, {
            "skill": {"entry": self.skill_path.relative_to(self.root).as_posix() if self.skill_path and self.skill_path.exists() else "SKILL.md"},
            "generated_by": "cdistill build",
        })
        output = self.registry_path
        plan = {
            "ok": True,
            "profile": self.profile,
            "root": str(self.root),
            "apply": apply,
            "outputs": [{
                "path": str(output),
                "action": "write-registry",
                "cards": len(cards),
                "legacy": sum(1 for c in cards if c.legacy),
            }],
            "registry": data,
        }
        if apply and output:
            base.write_json(output, data)
            plan["applied"] = True
        else:
            plan["applied"] = False
        return plan

    def eval(self, queries_path: str | Path | None = None) -> dict[str, Any]:
        cards = self.load_cards(include_legacy=True)
        report = self._eval_for_cards(cards, Path(queries_path).resolve() if queries_path else None)
        if report is None:
            raise base.ConfigError(f"eval file not found: {queries_path or self.eval_path}")
        return report

    def new_card_target(self, meta: dict[str, Any]) -> tuple[Path, Path | None]:
        if not self.cards_dirs:
            raise base.ConfigError("no cards directory configured")
        card_path = self.cards_dirs[0] / f"{meta['id']}.md"
        if self.metadata_format == "sidecar":
            sidecar = self.config.resolve(self.config.get("sidecar_dir"), default=".capdist/cards") / f"{meta['id']}.yaml"
            return card_path, sidecar
        return card_path, None

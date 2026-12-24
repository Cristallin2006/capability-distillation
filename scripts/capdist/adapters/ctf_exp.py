"""Adapter for the DSH-CTF-Mode-Exp method library (or compatible layout)."""

from __future__ import annotations

import re
import hashlib
from pathlib import Path
from typing import Any

from .. import model
from ..search import load_eval_file, run_eval
from . import base


CATALOG_EXTRA_FIELDS = ("evidence_level", "scope", "verification", "last_reviewed", "review_after", "status")


class CtfExpAdapter:
    profile = "ctf-exp"

    def __init__(self, config: base.AdapterConfig):
        self.config = config
        self.root = config.root
        self.policy: dict[str, Any] = {
            "max_injectable_bytes": 20480,
            "allow_case_private": True,
            "allow_privacy_labels": [],
            **config.section("policy"),
        }
        self.sidecars, self.sidecar_warnings = base.load_sidecar_index(config)
        self.method_index_path = config.resolve(config.get("method_index"), default="method-library/method-index.json")
        self.catalog_path = config.resolve(config.get("catalog"), default="plugins/analysis-memory/knowledge-catalog.json")
        self.manifest_path = config.resolve(config.get("manifest"), default="tools/install-manifest.json")
        self.eval_path = config.resolve(config.get("eval"), default=".capdist/evals.yaml")
        self.ledger_path = config.resolve(config.get("private_ledger"))
        self.registry_path = config.resolve(config.section("outputs").get("registry"), default=".capdist/registry.json")
        self.commands: dict[str, Any] = config.section("commands")
        self.scan_legacy = bool(config.get("scan_legacy", False))
        self.expected_catalog_hash = config.get("expected_catalog_hash")

    def catalog_hash(self) -> str | None:
        if not self.method_index_path or not self.method_index_path.is_file():
            return None
        return hashlib.sha256(self.method_index_path.read_bytes()).hexdigest()

    def _load_json_or(self, path: Path | None, default: Any) -> Any:
        if not path or not path.is_file():
            return default
        return base.read_json(path)

    def target_state(self) -> dict[str, Any]:
        index = self._load_json_or(self.method_index_path, {})
        catalog = self._load_json_or(self.catalog_path, {})
        manifest = self._load_json_or(self.manifest_path, [])
        methods = index.get("methods", []) if isinstance(index, dict) else []
        method_by_id = {m.get("id"): m for m in methods if isinstance(m, dict) and m.get("id")}
        catalog_cards = catalog.get("cards", []) if isinstance(catalog, dict) else []
        catalog_by_id = {c.get("id"): c for c in catalog_cards if isinstance(c, dict) and c.get("id")}
        return {
            "index": index,
            "methods": methods,
            "method_by_id": method_by_id,
            "catalog": catalog,
            "catalog_cards": catalog_cards,
            "catalog_by_id": catalog_by_id,
            "manifest": manifest if isinstance(manifest, list) else [],
            "catalog_hash": self.catalog_hash(),
        }

    def _derive_target_id(self, path: Path) -> tuple[str, str, str] | None:
        try:
            rel = path.resolve().relative_to(self.root.resolve()).as_posix()
        except ValueError:
            return None
        parts = rel.split("/")
        if len(parts) >= 3 and parts[0] == "skills" and parts[2] == "references":
            skill = parts[1]
            reference = "/".join(parts[2:])
            return f"{skill}/{reference[:-3]}", skill, reference
        return None

    def load_cards(self, include_legacy: bool = True) -> list[model.Card]:
        state = self.target_state()
        cards: list[model.Card] = []
        seen_paths: set[str] = set()
        legacy_count = 0
        for method in state["methods"]:
            if not isinstance(method, dict):
                continue
            path = self.root / str(method.get("path", ""))
            if not path.is_file():
                continue
            seen_paths.add(path.resolve().as_posix())
            sidecar = base.lookup_sidecar(self.sidecars, path, self.root)
            if sidecar is not None:
                card = model.make_card(path, self.root, sidecar_meta=sidecar)
                card.target_id = str(method.get("id"))
                card.skill = str(method.get("skill"))
                card.reference = str(method.get("reference"))
                if not card.metadata.get("skill"):
                    card.metadata["skill"] = card.skill
                if not card.metadata.get("reference"):
                    card.metadata["reference"] = card.reference
            else:
                inferred = {
                    "id": str(method.get("id")),
                    "type": "method",
                    "title": str(method.get("title") or path.stem),
                    "domain": [str(method.get("skill"))],
                    "delivery": ["injectable" if method.get("injectable") else "reference"],
                    "maturity": "L2",
                    "evidence_level": "E1",
                    "scope": ["untested"],
                    "signals": list(method.get("tags") or []),
                    "aliases": list(method.get("tags") or []),
                    "summary": str(method.get("summary") or ""),
                    "skill": method.get("skill"),
                    "reference": method.get("reference"),
                    "status": "active",
                }
                card = model.make_card(path, self.root, inferred=inferred)
                card.target_id = str(method.get("id"))
                card.skill = str(method.get("skill"))
                card.reference = str(method.get("reference"))
                legacy_count += 1
            if card.legacy and not include_legacy:
                continue
            cards.append(card)
        # Scan for files not yet present in the generated method index. Canonical
        # sidecar/front-matter cards are included so they can be planned/validated;
        # legacy unindexed files are surfaced as target warnings.
        self.unindexed: list[str] = []
        self.index_missing: list[str] = []
        case_paths = {
            str(c.get("path")) for c in state["index"].get("caseLibraries", [])
            if isinstance(c, dict) and c.get("path")
        } if isinstance(state["index"], dict) else set()
        for skill_dir in sorted(p for p in (self.root / "skills").glob("*") if p.is_dir()):
            refs = skill_dir / "references"
            if not refs.is_dir():
                continue
            for path in sorted(refs.rglob("*.md")):
                rel = path.resolve().relative_to(self.root.resolve()).as_posix()
                if rel in case_paths or path.resolve().as_posix() in seen_paths:
                    continue
                derived = self._derive_target_id(path)
                if not derived:
                    continue
                target_id, skill, reference = derived
                sidecar = base.lookup_sidecar(self.sidecars, path, self.root)
                card = model.make_card(path, self.root, sidecar_meta=sidecar)
                if card.legacy:
                    self.unindexed.append(rel)
                    continue
                card.target_id = target_id
                card.skill = skill
                card.reference = reference
                card.metadata.setdefault("skill", skill)
                card.metadata.setdefault("reference", reference)
                self.index_missing.append(target_id)
                cards.append(card)
        self.legacy_count = legacy_count
        return cards

    def _catalog_entry(self, card: model.Card, id_value: str | None = None) -> dict[str, Any]:
        meta = card.metadata
        skill, reference, target_id = self._card_target(card)
        tags = list(meta.get("tags") or [])
        if not tags:
            for alias in list(meta.get("aliases") or []):
                if isinstance(alias, str) and alias not in tags:
                    tags.append(alias)
        entry = {
            "id": id_value or card.id or target_id,
            "skill": skill,
            "reference": reference,
            "title": card.title,
            "signals": list(meta.get("signals") or []),
            "aliases": list(meta.get("aliases") or []),
            "preconditions": list(meta.get("preconditions") or []),
            "failure_boundaries": list(meta.get("failure_boundaries") or []),
            "counterexamples": list(meta.get("counterexamples") or []),
            "tags": tags[:32],
        }
        for key in CATALOG_EXTRA_FIELDS:
            value = meta.get(key)
            if value not in (None, [], ""):
                entry[key] = list(value) if isinstance(value, list) else value
        return {k: v for k, v in entry.items() if v not in (None, [], "")}

    @staticmethod
    def _find_catalog_entry(card: model.Card, skill: str, reference: str, target_id: str, catalog_cards: list[dict[str, Any]]) -> dict[str, Any] | None:
        for entry in catalog_cards:
            if not isinstance(entry, dict):
                continue
            if entry.get("id") == target_id:
                return entry
            if entry.get("skill") == skill and entry.get("reference") == reference:
                return entry
            if entry.get("id") == card.id and entry.get("skill") in (None, skill):
                return entry
        return None

    def _card_target(self, card: model.Card) -> tuple[str, str, str]:
        if card.skill and card.reference:
            reference = card.reference
            target_id = card.target_id or f"{card.skill}/{reference[:-3]}"
            return card.skill, reference, target_id
        derived = self._derive_target_id(card.path)
        if derived:
            return derived[1], derived[2], derived[0]
        meta = card.metadata
        skill = str(meta.get("skill") or "unknown")
        reference = str(meta.get("reference") or f"references/{card.id}.md")
        return skill, reference, f"{skill}/{reference[:-3]}"

    def _target_checks(self, cards: list[model.Card], state: dict[str, Any]) -> tuple[list[str], list[str], dict[str, Any]]:
        errors: list[str] = []
        warnings: list[str] = list(self.sidecar_warnings)
        active_ids = {c.target_id for c in cards if not c.legacy and c.metadata.get("status") == "active" and c.target_id}
        plan: dict[str, Any] = {
            "catalog_add": [], "catalog_update": [], "manifest_add": [],
            "aliases_missing": [], "index_missing": [tid for tid in getattr(self, "index_missing", []) if tid in active_ids],
            "non_active": [], "catalog_hash": state.get("catalog_hash"),
            "expected_catalog_hash": self.expected_catalog_hash,
        }
        if self.expected_catalog_hash and state.get("catalog_hash") != self.expected_catalog_hash:
            msg = (
                "catalog_hash mismatch: host/expected "
                f"{self.expected_catalog_hash[:16]}... vs current method-index {str(state.get('catalog_hash'))[:16]}...; "
                "rebuild target library and refresh/restart the host before relying on live retrieval"
            )
            warnings.append(msg)
        canon = [c for c in cards if not c.legacy]
        method_by_id = state["method_by_id"]
        catalog_by_id = state["catalog_by_id"]
        manifest = set(str(x) for x in state["manifest"])
        for card in canon:
            skill, reference, target_id = self._card_target(card)
            card.target_id = target_id
            card.skill = skill
            card.reference = reference
            existing = self._find_catalog_entry(card, skill, reference, target_id, state["catalog_cards"])
            card_status = card.metadata.get("status")
            card_path = f"skills/{skill}/{reference}"
            if card_status != "active":
                plan["non_active"].append({"id": target_id, "status": card_status})
                if existing is not None or card_path in manifest:
                    warnings.append(f"{card_status} card {target_id} is still present in target catalog/manifest; remove or reactivate explicitly")
                if card_status == "draft":
                    warnings.append(f"draft card {target_id} is not delivered to catalog/manifest")
                continue
            entry = self._catalog_entry(card, id_value=existing.get("id") if existing else card.id)
            if existing is None and entry.get("id"):
                plan["catalog_add"].append(entry)
                warnings.append(f"card {target_id} missing from catalog; run build --apply")
            elif existing is not None:
                changed = any(existing.get(k) != entry.get(k) for k in ("title", "signals", "aliases", "preconditions", "failure_boundaries", "counterexamples", "tags", *CATALOG_EXTRA_FIELDS) if k in entry)
                if changed:
                    plan["catalog_update"].append(entry)
                    warnings.append(f"card {target_id} catalog metadata differs; build --apply will update fields")
            if card_path not in manifest:
                plan["manifest_add"].append(card_path)
                warnings.append(f"card {card_path} missing from install manifest; build --apply will add")
            if target_id not in method_by_id:
                plan["index_missing"].append(target_id)
                warnings.append(f"card {target_id} not in method-index; rebuild target library after apply")
            else:
                indexed_tags = set(str(x) for x in (method_by_id[target_id].get("tags") or []))
                catalog_aliases = set(str(x) for x in ((existing or {}).get("aliases") or []))
                missing_aliases = [a for a in card.metadata.get("aliases", []) if a not in indexed_tags and a not in catalog_aliases]
                if missing_aliases:
                    plan["aliases_missing"].append({"id": target_id, "aliases": missing_aliases})
                    warnings.append(f"card {target_id} aliases not in method-index tags (rebuild/alias map): {missing_aliases[:4]}")
        return errors, warnings, plan

    def lint(self, strict: bool = False, include_eval: bool = True) -> dict[str, Any]:
        cards = self.load_cards(include_legacy=True)
        state = self.target_state()
        errors: list[str] = []
        warnings: list[str] = list(self.sidecar_warnings)
        if not state["methods"]:
            errors.append(f"method index missing/empty: {self.method_index_path}")
        if not state["catalog_cards"]:
            warnings.append(f"catalog missing/empty: {self.catalog_path}")
        if not state["manifest"]:
            warnings.append(f"install manifest missing/empty: {self.manifest_path}")
        for method in state["methods"]:
            if isinstance(method, dict) and method.get("path") and not (self.root / str(method["path"])).is_file():
                errors.append(f"method-index entry points to missing file: {method.get('path')}")
        for card in cards:
            if card.legacy:
                if self.scan_legacy:
                    ce, cw = model.validate_card(card, self.policy, strict=strict, check_links=False)
                    errors.extend(f"{card.relpath}: {e}" for e in ce)
                    warnings.extend(f"{card.relpath}: {w}" for w in cw)
                continue
            ce, cw = model.validate_card(card, self.policy, strict=strict)
            errors.extend(f"{card.relpath}: {e}" for e in ce)
            warnings.extend(f"{card.relpath}: {w}" for w in cw)
        if self.legacy_count:
            msg = f"{self.legacy_count} legacy cards have no capdist sidecar/front matter (inferred metadata; skipped strict card checks)"
            if strict:
                errors.append(msg)
            else:
                warnings.append(msg)
        dup_errors, dup_warnings = model.duplicate_warnings(cards)
        errors.extend(dup_errors)
        warnings.extend(dup_warnings)
        src_errors, src_warnings = model.validate_source_refs(cards, self.ledger_path, self.policy)
        errors.extend(src_errors)
        warnings.extend(src_warnings)
        _, target_warnings, plan = self._target_checks(cards, state)
        warnings.extend(target_warnings)
        if strict:
            errors.extend(f"warning-as-error: {w}" for w in target_warnings)
        eval_report = None
        if include_eval and self.eval_path and self.eval_path.is_file():
            eval_report = run_eval(cards, load_eval_file(self.eval_path))
            eval_report["eval_path"] = str(self.eval_path)
            if not eval_report["summary"]["passed"]:
                errors.append("retrieval eval failed: " + str(eval_report["summary"]))
        elif include_eval:
            warnings.append(f"eval file not found: {self.eval_path}")
        for path in plan.get("index_missing", []):
            if not any(w.startswith(f"card {path} not in method-index") for w in warnings):
                warnings.append(f"card {path} not in method-index")
        return {
            "ok": not errors,
            "profile": self.profile,
            "root": str(self.root),
            "counts": {
                "cards": len(cards),
                "canonical": sum(1 for c in cards if not c.legacy),
                "legacy": sum(1 for c in cards if c.legacy),
                "active": sum(1 for c in cards if c.metadata.get("status") == "active"),
                "draft": sum(1 for c in cards if c.metadata.get("status") == "draft"),
                "needs_recheck": sum(1 for c in cards if c.metadata.get("status") == "needs_recheck"),
                "superseded_or_retired": sum(1 for c in cards if c.metadata.get("status") in ("superseded", "retired")),
                "catalog": len(state["catalog_cards"]),
                "manifest": len(state["manifest"]),
                "errors": len(errors),
                "warnings": len(warnings),
            },
            "errors": errors,
            "warnings": warnings,
            "eval": eval_report,
            "target_plan": plan,
            "cards": [c.as_dict() for c in cards],
        }

    def build(self, apply: bool = False) -> dict[str, Any]:
        cards = self.load_cards(include_legacy=True)
        state = self.target_state()
        errors, warnings, plan = self._target_checks(cards, state)
        registry_data = model.registry(cards, self.profile, self.root, {
            "target": {
                "method_index": str(self.method_index_path),
                "catalog": str(self.catalog_path),
                "manifest": str(self.manifest_path),
                "method_count": len(state["methods"]),
                "catalog_count": len(state["catalog_cards"]),
                "legacy_count": self.legacy_count,
                "catalog_hash": state.get("catalog_hash"),
                "expected_catalog_hash": self.expected_catalog_hash,
                "expected_catalog_hash_match": (self.expected_catalog_hash == state.get("catalog_hash")) if self.expected_catalog_hash else None,
            },
            "generated_by": "cdistill build",
        })
        catalog = state["catalog"] if isinstance(state["catalog"], dict) and state["catalog"] else {"version": 1, "cards": []}
        catalog_cards = list(state["catalog_cards"])
        by_id = {c.get("id"): i for i, c in enumerate(catalog_cards) if isinstance(c, dict) and c.get("id")}
        for entry in plan["catalog_add"]:
            if entry.get("id") and entry["id"] not in by_id:
                by_id[entry["id"]] = len(catalog_cards)
                catalog_cards.append(entry)
        for entry in plan["catalog_update"]:
            if entry.get("id") in by_id:
                existing = catalog_cards[by_id[entry["id"]]]
                merged = dict(existing)
                for key in ("title", "signals", "aliases", "preconditions", "failure_boundaries", "counterexamples", "tags", *CATALOG_EXTRA_FIELDS):
                    if key in entry:
                        merged[key] = entry[key]
                catalog_cards[by_id[entry["id"]]] = merged
        catalog_out = dict(catalog)
        catalog_out["cards"] = catalog_cards
        manifest = list(state["manifest"])
        for path in plan["manifest_add"]:
            if path not in manifest:
                manifest.append(path)
        manifest = [str(x) for x in manifest]
        outputs = [{"path": str(self.registry_path), "action": "write-registry", "cards": len(cards), "legacy": self.legacy_count}]
        if plan["catalog_add"] or plan["catalog_update"]:
            outputs.append({"path": str(self.catalog_path), "action": "merge-catalog", "add": len(plan["catalog_add"]), "update": len(plan["catalog_update"])})
        if plan["manifest_add"]:
            outputs.append({"path": str(self.manifest_path), "action": "add-manifest-paths", "add": len(plan["manifest_add"])})
        post_actions: list[str] = []
        if self.expected_catalog_hash and self.expected_catalog_hash != state.get("catalog_hash"):
            post_actions.append("host catalog hash differs from expected; rebuild target library and refresh/restart the host")
        if plan.get("non_active"):
            post_actions.append("review non-active cards still present in target catalog/manifest and remove them explicitly if needed")
        if plan["index_missing"] or plan["aliases_missing"] or plan["catalog_add"] or plan["catalog_update"] or plan["manifest_add"]:
            build_cmd = self.commands.get("build")
            if build_cmd:
                post_actions.append("run configured build: " + (build_cmd if isinstance(build_cmd, str) else " ".join(map(str, build_cmd))))
            else:
                post_actions.append("run target method-library build so method-index/catalog/aliases/tests include the cards")
            if plan["aliases_missing"]:
                post_actions.append("add aliases to target alias source (ctf-exp: tools/build_method_library.py ALIASES) before rebuilding")
            post_actions.append("run target test suite (method/library/retrieval tests) and refresh host catalog before a live session")
        plan_out = {
            "ok": True,
            "profile": self.profile,
            "root": str(self.root),
            "apply": apply,
            "outputs": outputs,
            "plan": plan,
            "post_apply_actions": post_actions,
            "registry": registry_data,
            "catalog_hash": state.get("catalog_hash"),
            "expected_catalog_hash": self.expected_catalog_hash,
        }
        if apply:
            if self.registry_path:
                base.write_json(self.registry_path, registry_data)
            if plan["catalog_add"] or plan["catalog_update"]:
                base.write_catalog(self.catalog_path, catalog_out)
            if plan["manifest_add"]:
                base.write_json(self.manifest_path, manifest)
            plan_out["applied"] = True
        else:
            plan_out["applied"] = False
        return plan_out

    def eval(self, queries_path: str | Path | None = None) -> dict[str, Any]:
        cards = self.load_cards(include_legacy=True)
        path = Path(queries_path).resolve() if queries_path else self.eval_path
        if not path or not path.is_file():
            raise base.ConfigError(f"eval file not found: {queries_path or self.eval_path}")
        report = run_eval(cards, load_eval_file(path))
        report["eval_path"] = str(path)
        return report

    def new_card_target(self, meta: dict[str, Any]) -> tuple[Path, Path | None]:
        skill = meta.get("skill") or self.config.get("skill")
        if not skill:
            raise base.ConfigError("ctf-exp new cards need --skill (or 'skill:' in adapter config)")
        ref = meta.get("reference") or f"references/{meta['id']}.md"
        card_path = self.root / "skills" / str(skill) / str(ref)
        sidecar_dir = self.config.resolve(self.config.get("sidecar_dir"), default=".capdist/cards")
        sidecar = sidecar_dir / f"{meta['id']}.yaml"
        meta["skill"] = skill
        meta["reference"] = ref
        return card_path, sidecar

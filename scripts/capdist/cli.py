"""Command line entry point for capability-distillation."""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Any

from . import __version__, model, yaml_subset
from .adapters import ConfigError, load_adapter, load_config
from .adapters import base as adapter_base
from .adapters.base import detect_profile, find_config
from .search import load_eval_file, run_eval


REPO_ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = REPO_ROOT / "templates"


def _print_json(value: Any) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def _adapter_from_args(args) -> tuple[Any, Any]:
    config = load_config(args.config)
    return config, load_adapter(config)


def _write_if(path: Path, text: str, apply: bool, force: bool = False) -> dict[str, Any]:
    if path.exists() and not force:
        raise ConfigError(f"refusing to overwrite existing file (use --force): {path}")
    if apply:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return {"path": str(path), "action": "write" if apply else "dry-run", "bytes": len(text.encode("utf-8"))}


def cmd_init(args) -> int:
    root = Path(args.root or ".").expanduser().resolve()
    if not root.is_dir():
        raise ConfigError(f"target root does not exist: {root}")
    profile = args.profile or detect_profile(root) or "plain-skill"
    if args.profile is None and (root / ".capdist" / "adapter.yaml").is_file() and not args.force:
        raise ConfigError(f"adapter config already exists: {root / '.capdist' / 'adapter.yaml'} (use --force)")
    if profile == "plain-skill":
        data = {
            "schema": model.ADAPTER_SCHEMA,
            "profile": "plain-skill",
            "root": "..",
            "cards_dirs": ["references"],
            "skill_entry": "SKILL.md",
            "sidecar_dir": ".capdist/cards",
            "eval": ".capdist/evals.yaml",
            "outputs": {"registry": ".capdist/registry.json"},
            "policy": {"max_injectable_bytes": 20480, "skill_description_max_chars": 500, "allow_case_private": True},
        }
    else:
        data = {
            "schema": model.ADAPTER_SCHEMA,
            "profile": "ctf-exp",
            "root": "..",
            "sidecar_dir": ".capdist/cards",
            "method_index": "method-library/method-index.json",
            "catalog": "plugins/analysis-memory/knowledge-catalog.json",
            "manifest": "tools/install-manifest.json",
            "eval": ".capdist/evals.yaml",
            "outputs": {"registry": ".capdist/registry.json"},
            "commands": {"build": ["python3", "tools/build_method_library.py"]},
            "policy": {"max_injectable_bytes": 20480, "allow_case_private": True},
        }
    target = root / ".capdist" / "adapter.yaml"
    if target.exists() and not args.force:
        raise ConfigError(f"adapter config already exists: {target} (use --force)")
    data["policy"].setdefault("review_interval_days", 180)
    text = yaml_subset.dumps(data) + "\n"
    result = _write_if(target, text, apply=not args.dry_run, force=args.force)
    if args.json:
        _print_json(result)
    else:
        print(f"profile: {profile}")
        print(f"config:  {result['path']} ({result['action']})")
        if not args.dry_run:
            print("next: add/edit cards, then run 'cdistill lint --config " + str(target) + "'")
    return 0


def _substitute(value: Any, mapping: dict[str, str]) -> Any:
    if isinstance(value, str):
        for key, replacement in mapping.items():
            value = value.replace("{{" + key + "}}", replacement)
        return value
    if isinstance(value, list):
        return [_substitute(v, mapping) for v in value]
    if isinstance(value, dict):
        return {k: _substitute(v, mapping) for k, v in value.items()}
    return value


def _load_template(card_type: str) -> tuple[dict[str, Any], str]:
    path = TEMPLATES / f"card-{card_type}.md"
    if not path.is_file():
        raise ConfigError(f"template not found: {path}")
    meta, body = yaml_subset.load_frontmatter(path.read_text(encoding="utf-8"))
    if not isinstance(meta, dict):
        raise ConfigError(f"template has no front matter: {path}")
    return meta, body


def cmd_new(args) -> int:
    config, adapter = _adapter_from_args(args)
    if args.type not in model.CARD_TYPES:
        raise ConfigError(f"type must be one of {model.CARD_TYPES}")
    if not args.id or not model.KEBAB.match(args.id):
        raise ConfigError("--id must be kebab-case")
    template_meta, body = _load_template(args.type)
    title = args.title or "TODO: card title"
    today = args.date or date.today().isoformat()
    mapping = {"id": args.id, "title": title, "date": today, "type": args.type}
    meta = _substitute(template_meta, mapping)
    body = _substitute(body, mapping)
    meta["schema"] = model.CARD_SCHEMA
    meta["id"] = args.id
    meta["type"] = args.type
    meta["title"] = title
    meta["last_reviewed"] = today
    if args.domain:
        meta["domain"] = [v.strip() for v in args.domain.split(",") if v.strip()]
    if args.delivery:
        meta["delivery"] = [v.strip() for v in args.delivery.split(",") if v.strip()]
    elif config.profile == "ctf-exp" and args.type == "method":
        meta["delivery"] = ["injectable"]
    if config.profile == "ctf-exp":
        if not args.skill and not config.get("skill"):
            raise ConfigError("ctf-exp new cards require --skill")
        if args.skill:
            meta["skill"] = args.skill
        if not args.reference:
            meta["reference"] = f"references/{args.id}.md"
        if not meta.get("skill"):
            meta["skill"] = config.get("skill")
    card_path, sidecar_path = adapter.new_card_target(meta)
    if sidecar_path is not None:
        meta["file"] = None
    target_text = model.render_sidecar(meta, card_path.relative_to(config.root).as_posix()) if sidecar_path is not None else model.render_card(meta, body)
    files = []
    if sidecar_path is not None:
        files.append({"path": str(card_path), "content": body.strip() + "\n"})
        files.append({"path": str(sidecar_path), "content": target_text})
    else:
        files.append({"path": str(card_path), "content": target_text})
    results = []
    for item in files:
        results.append(_write_if(Path(item["path"]), item["content"], apply=args.apply, force=args.force))
    if args.json:
        _print_json({"ok": True, "apply": args.apply, "files": results})
    else:
        print(f"profile: {config.profile}")
        for item in results:
            print(f"{item['action']}: {item['path']}")
        if not args.apply:
            print("dry-run only; re-run with --apply to write")
        else:
            print("next: fill TODO sections and run 'cdistill lint'")
    return 0


def cmd_lint(args) -> int:
    _, adapter = _adapter_from_args(args)
    report = adapter.lint(strict=args.strict, include_eval=not args.no_eval)
    if args.json:
        _print_json(report)
    else:
        counts = report["counts"]
        print(f"profile: {report['profile']}")
        print(f"root:    {report['root']}")
        print(f"cards:   {counts}")
        for err in report["errors"]:
            print(f"ERROR: {err}")
        for warn in report["warnings"]:
            print(f"WARN:  {warn}")
        if report.get("eval"):
            print(f"eval:    {report['eval']['summary']}")
        print("OK" if report["ok"] else "FAILED")
    return 0 if report["ok"] else 1


def cmd_build(args) -> int:
    config, adapter = _adapter_from_args(args)
    plan = adapter.build(apply=args.apply)
    command_results = []
    planned_commands = []
    if args.run_commands:
        commands = config.section("commands")
        steps = [step for step in ("build", "tests", "test") if commands.get(step)]
        for step in steps:
            cmd = commands[step]
            planned_commands.append({"step": step, "command": cmd})
            if not args.apply:
                continue
            use_shell = isinstance(cmd, str)
            argv = cmd if use_shell else [str(x) for x in cmd]
            try:
                proc = subprocess.run(
                    argv, cwd=config.root, shell=use_shell, capture_output=True, text=True, timeout=600,
                )
                command_results.append({
                    "step": step, "command": cmd, "returncode": proc.returncode,
                    "stdout_tail": proc.stdout[-2000:], "stderr_tail": proc.stderr[-2000:],
                })
            except Exception as exc:  # noqa: BLE001 - report command failure
                command_results.append({"step": step, "command": cmd, "returncode": None, "error": str(exc)})
        if hasattr(adapter, "catalog_hash"):
            plan["post_command_catalog_hash"] = adapter.catalog_hash()
        plan["command_results"] = command_results
        plan["planned_commands"] = planned_commands
    failed = [item for item in command_results if item.get("returncode") != 0]
    plan["ok"] = not failed
    if args.json:
        _print_json(plan)
    else:
        print(f"profile: {plan['profile']}")
        print(f"root:    {plan['root']}")
        print(f"apply:   {plan['applied']}")
        for out in plan.get("outputs", []):
            print(f"output:  {out['path']} ({out['action']})")
        if plan.get("plan"):
            for key in ("catalog_add", "catalog_update", "manifest_add", "index_missing", "aliases_missing"):
                value = plan["plan"].get(key) or []
                if value:
                    print(f"plan.{key}: {len(value) if isinstance(value, list) else value}")
        for action in plan.get("post_apply_actions", []):
            print(f"next:    {action}")
        if args.run_commands:
            for item in planned_commands:
                print(f"target-cmd: {item['step']} -> {item['command']}")
            if not args.apply:
                print("target commands not executed in dry-run; use --apply --run-commands")
            for item in command_results:
                print(f"target-cmd: {item['step']} rc={item.get('returncode')}")
                if item.get("stdout_tail"):
                    print(item["stdout_tail"].rstrip())
                if item.get("stderr_tail"):
                    print(item["stderr_tail"].rstrip())
        if plan.get("catalog_hash"):
            print(f"catalog_hash: {plan['catalog_hash']}")
        if plan.get("expected_catalog_hash"):
            print(f"expected_catalog_hash: {plan['expected_catalog_hash']}")
        if not plan["applied"]:
            print("dry-run only; re-run with --apply to write generated artifacts")
        print("OK" if not failed else "COMMAND_FAILED")
    return 0 if not failed else 1


def cmd_eval(args) -> int:
    _, adapter = _adapter_from_args(args)
    report = adapter.eval(args.queries)
    if args.out:
        Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.json:
        _print_json(report)
    else:
        summary = report["summary"]
        print(f"cards: {report['cards']}")
        print(f"summary: {summary}")
        for item in report["queries"]:
            if item["kind"] == "positive":
                print(f"  {'HIT' if item['hit'] else 'MISS'} {item['id']} rank={item['rank']} expect={item['expect']}")
            else:
                print(f"  {'FP' if item['false_positive'] else 'OK'} {item['id']} forbid={item['forbid']}")
        print("PASS" if summary["passed"] else "FAIL")
    return 0 if report["summary"]["passed"] else 1


def cmd_review(args) -> int:
    _, adapter = _adapter_from_args(args)
    lint = adapter.lint(strict=False, include_eval=True)
    build = adapter.build(apply=False)
    lines = [
        "# Capability distillation review",
        "",
        f"- profile: `{lint['profile']}`",
        f"- root: `{lint['root']}`",
        f"- cards: `{lint['counts'].get('cards')}` (legacy: `{lint['counts'].get('legacy', 0)}`)",
        f"- lint: **{'PASS' if lint['ok'] else 'FAIL'}** (errors={lint['counts'].get('errors')}, warnings={lint['counts'].get('warnings')})",
    ]
    if lint.get("eval"):
        summary = lint["eval"]["summary"]
        lines.append(f"- eval: **{'PASS' if summary['passed'] else 'FAIL'}** (positive rate={summary['positive_hit_rate']}, negative FP={summary['negative_false_positives']})")
    lines += ["", "## Errors", ""]
    lines += [f"- {e}" for e in lint["errors"]] or ["- none"]
    lines += ["", "## Warnings", ""]
    lines += [f"- {w}" for w in lint["warnings"][:40]] or ["- none"]
    if len(lint["warnings"]) > 40:
        lines.append(f"- ... {len(lint['warnings']) - 40} more")
    if build.get("plan"):
        lines += ["", "## Target reconciliation (dry-run)", ""]
        for key in ("catalog_add", "catalog_update", "manifest_add", "index_missing", "aliases_missing"):
            value = build["plan"].get(key) or []
            if value:
                lines.append(f"- {key}: {len(value)}")
        for action in build.get("post_apply_actions", []):
            lines.append(f"- next: {action}")
    lines += [
        "", "## Review checklist", "",
        "- [ ] Evidence/provenance separated from public card; private source ledger intact",
        "- [ ] Case vs capability separation; method passes strip/transfer/falsification tests",
        "- [ ] Signals and anti-signals are observable; retrieval eval passed (positive + negative)",
        "- [ ] No WP/flag/credential/instance-specific detail in public cards or injectable content",
        "- [ ] Links/schema/duplicates/context size clean; independent review recorded",
        "- [ ] Target repo build/tests and host catalog refresh handled explicitly",
        "",
    ]
    text = "\n".join(lines)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"review written: {args.out}")
    else:
        print(text)
    return 0


def cmd_inspect(args) -> int:
    config, adapter = _adapter_from_args(args)
    info: dict[str, Any] = {"profile": config.profile, "root": str(config.root), "config": str(config.path)}
    if config.profile == "plain-skill":
        info.update({"cards_dirs": [str(p) for p in adapter.cards_dirs], "skill_entry": str(adapter.skill_path), "eval": str(adapter.eval_path)})
        cards = adapter.load_cards(include_legacy=True)
        info["cards"] = len(adapter.card_files())
        info["statuses"] = {status: sum(1 for c in cards if c.metadata.get("status") == status) for status in model.STATUSES}
    else:
        state = adapter.target_state()
        info.update({
            "method_index": str(adapter.method_index_path),
            "catalog": str(adapter.catalog_path),
            "manifest": str(adapter.manifest_path),
            "methods": len(state["methods"]),
            "catalog_cards": len(state["catalog_cards"]),
            "manifest_entries": len(state["manifest"]),
            "sidecars": len([k for k in adapter.sidecars if not k.startswith(("file:", "id:", "stem:"))]),
            "catalog_hash": state.get("catalog_hash"),
            "expected_catalog_hash": adapter.expected_catalog_hash,
            "expected_catalog_hash_match": (adapter.expected_catalog_hash == state.get("catalog_hash")) if adapter.expected_catalog_hash else None,
        })
    if args.json:
        _print_json(info)
    else:
        for key, value in info.items():
            print(f"{key}: {value}")
    return 0


def cmd_status(args) -> int:
    config, adapter = _adapter_from_args(args)
    cards = adapter.load_cards(include_legacy=True)
    card = adapter_base.find_card(cards, args.id)
    if card is None:
        raise ConfigError(f"card not found: {args.id}")
    if card.legacy:
        raise ConfigError(f"card {card.id} is legacy and has no capdist metadata; run 'cdistill migrate --id {args.id} --apply' first")
    meta = dict(card.metadata)
    previous = meta.get("status")
    new_status = args.set
    if new_status in ("needs_recheck", "superseded", "retired") and not args.reason:
        raise ConfigError(f"--reason is required when setting status={new_status}")
    if args.replacement:
        replacement = adapter_base.find_card(cards, args.replacement)
        if replacement is None:
            raise ConfigError(f"replacement card not found: {args.replacement}")
        meta["superseded_by"] = args.replacement
    if args.review_after:
        meta["review_after"] = args.review_after
    meta["status"] = new_status
    meta["last_reviewed"] = args.review_date or date.today().isoformat()
    if args.reason:
        meta["lifecycle_note"] = args.reason
    if new_status == "active":
        temp = dataclasses.replace(card, metadata=meta)
        errors, warnings = model.validate_card(temp, getattr(adapter, "policy", {}), check_links=True)
        if errors:
            raise ConfigError("cannot activate card until errors are fixed:\n" + "\n".join(f"  - {e}" for e in errors))
    result = adapter_base.write_card_metadata(card, meta, config.root, apply=args.apply)
    payload = {
        "ok": True, "apply": args.apply, "id": card.id, "target_id": card.target_id,
        "previous_status": previous, "status": new_status, "review_date": meta["last_reviewed"],
        "file": result,
    }
    if args.json:
        _print_json(payload)
    else:
        print(f"card:    {card.id} ({card.target_id or card.relpath})")
        print(f"status:  {previous} -> {new_status}")
        print(f"reviewed: {meta['last_reviewed']}")
        print(f"{result['action']}: {result['path']}")
        if not args.apply:
            print("dry-run only; re-run with --apply to update metadata")
    return 0


def _migration_meta(card, card_id: str, today: str) -> dict[str, Any]:
    inferred = card.metadata
    delivery = list(inferred.get("delivery") or ["reference"])
    ctype = inferred.get("type") or ("method" if "injectable" in delivery else "reference")
    if ctype == "case":
        ctype = "reference"
    signals = [s for s in (inferred.get("signals") or []) if isinstance(s, str) and s.strip()]
    aliases = [s for s in (inferred.get("aliases") or []) if isinstance(s, str) and s.strip()]
    meta: dict[str, Any] = {
        "schema": model.CARD_SCHEMA,
        "id": card_id,
        "type": ctype,
        "title": card.title or card.path.stem.replace("-", " "),
        "domain": list(inferred.get("domain") or ([] if not card.skill else [card.skill])),
        "delivery": delivery,
        "maturity": "L2",
        "evidence_level": "E1",
        "scope": ["untested"],
        "signals": signals,
        "anti_signals": [],
        "aliases": aliases,
        "preconditions": [],
        "verification": [],
        "failure_boundaries": [],
        "counterexamples": [],
        "related": [],
        "source_refs": [],
        "status": "draft",
        "last_reviewed": today,
        "recheck_when": [],
        "lifecycle_note": "Migrated starter from legacy metadata; review evidence/boundaries and activate explicitly",
        "file": card.relpath,
    }
    if card.skill:
        meta["skill"] = card.skill
    if card.reference:
        meta["reference"] = card.reference
    if inferred.get("tags"):
        meta["tags"] = list(inferred["tags"])
    return meta


def cmd_migrate(args) -> int:
    config, adapter = _adapter_from_args(args)
    cards = adapter.load_cards(include_legacy=True)
    legacy = [c for c in cards if c.legacy]
    if args.id:
        wanted = set(args.id)
        legacy = [c for c in legacy if any(adapter_base.find_card([c], identifier) is not None for identifier in wanted)]
    if not legacy and not args.all_legacy and not args.id:
        raise ConfigError("pass --id <card> or --all-legacy")
    if not legacy:
        payload = {"ok": True, "apply": args.apply, "migrated": [], "skipped": [], "message": "no matching legacy cards"}
        if args.json:
            _print_json(payload)
        else:
            print("no matching legacy cards")
        return 0
    used_ids = {c.id for c in cards if not c.legacy}
    sidecar_dir = config.resolve(config.get("sidecar_dir"), default=".capdist/cards")
    today = args.date or date.today().isoformat()
    migrated: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for card in legacy:
        base = model.kebab(card.path.stem)
        candidate = base
        if candidate in used_ids:
            prefix = model.kebab(card.target_id.split("/")[0]) if card.target_id and "/" in card.target_id else ""
            if prefix:
                candidate = f"{prefix}-{base}"
            if candidate in used_ids:
                n = 2
                while f"{candidate}-{n}" in used_ids:
                    n += 1
                candidate = f"{candidate}-{n}"
        sidecar_path = sidecar_dir / f"{candidate}.yaml"
        if sidecar_path.exists() and not args.force:
            skipped.append({"id": card.id, "path": str(sidecar_path), "reason": "sidecar already exists (use --force)"})
            continue
        used_ids.add(candidate)
        meta = _migration_meta(card, candidate, today)
        text = model.render_sidecar(meta, card.relpath)
        if args.apply:
            sidecar_path.parent.mkdir(parents=True, exist_ok=True)
            sidecar_path.write_text(text, encoding="utf-8")
        migrated.append({
            "legacy_id": card.target_id or card.id, "id": candidate,
            "target_id": card.target_id, "path": str(sidecar_path),
            "action": "write" if args.apply else "dry-run",
            "bytes": len(text.encode("utf-8")),
        })
    payload = {"ok": True, "apply": args.apply, "migrated": migrated, "skipped": skipped}
    if args.json:
        _print_json(payload)
    else:
        print(f"migrated (draft starters): {len(migrated)}; skipped: {len(skipped)}")
        for item in migrated:
            print(f"  {item['action']}: {item['path']}  (legacy {item['legacy_id']})")
        for item in skipped:
            print(f"  skip: {item['id']} ({item['reason']})")
        if not args.apply:
            print("dry-run only; re-run with --apply to write sidecars; cards remain legacy until then")
        else:
            print("next: review each sidecar, fill evidence/boundaries, then cdistill status --id <id> --set active --apply")
    return 0


def cmd_install(args) -> int:
    source = REPO_ROOT
    if args.skills_root:
        skills_root = Path(args.skills_root).expanduser().resolve()
    elif args.scope == "project":
        skills_root = (Path(args.root or ".").expanduser().resolve() / ".dsh" / "skills").resolve()
    else:
        home = Path(os.environ.get("DSH_HOME", str(Path.home() / ".dsh"))).expanduser()
        skills_root = (home / "skills").resolve()
    dest = skills_root / "capability-distillation"
    state = "install"
    if dest.exists() or dest.is_symlink():
        try:
            same = dest.resolve() == source.resolve()
        except OSError:
            same = False
        if same:
            state = "already-installed"
        elif not args.force:
            raise ConfigError(f"destination already exists: {dest} (use --force to replace)")
        else:
            state = "replace"
    if not args.apply:
        payload = {"ok": True, "apply": False, "source": str(source), "destination": str(dest), "state": state, "action": "dry-run"}
        if args.json:
            _print_json(payload)
        else:
            print(f"source:      {source}")
            print(f"destination: {dest}")
            print(f"state:       {state} (dry-run; re-run with --apply)")
        return 0
    if state == "already-installed":
        payload = {"ok": True, "apply": True, "source": str(source), "destination": str(dest), "state": state, "mode": "symlink"}
        if args.json:
            _print_json(payload)
        else:
            print(f"already installed: {dest} -> {source}")
        return 0
    if dest.exists() or dest.is_symlink():
        try:
            same = dest.resolve() == source.resolve()
        except OSError:
            same = False
        if same:
            raise ConfigError("refusing to remove the repository itself")
        if dest.is_symlink() or dest.is_file():
            dest.unlink()
        else:
            shutil.rmtree(dest)
    mode = adapter_base.copy_or_link(source, dest)
    if not (dest / "SKILL.md").is_file():
        raise ConfigError(f"install verification failed: {dest / 'SKILL.md'} missing")
    payload = {"ok": True, "apply": True, "source": str(source), "destination": str(dest), "state": "installed", "mode": mode}
    if args.json:
        _print_json(payload)
    else:
        print(f"installed ({mode}): {dest}")
        print("DSH should discover it as skill 'capability-distillation' from this skills root")
    return 0


def _normalize_refs(values: list[str]) -> list[str]:
    refs: list[str] = []
    for value in values or []:
        for part in str(value).split(","):
            ref = part.strip()
            if ref and ref not in refs:
                refs.append(ref)
    return refs


def cmd_bundle(args) -> int:
    """Estimate host-required skill material bytes before requesting a skill bundle."""
    config, adapter = _adapter_from_args(args)
    env_raw = os.environ.get("DSH_SKILL_BUNDLE_LIMIT_BYTES", "").strip()
    env_limit = int(env_raw) if env_raw.isdigit() and int(env_raw) > 0 else 131072
    limit = int(args.limit or config.get("bundle_limit_bytes") or env_limit)
    if config.profile == "plain-skill":
        skill_dir = config.root
        entry = adapter.skill_path
        required: list[str] = []
        note = "plain-skill entry + selected references; wrapper overhead is a conservative estimate"
    else:
        skill = args.skill or config.get("skill")
        if not skill:
            raise ConfigError("ctf-exp bundle estimation requires --skill")
        skill_dir = (config.root / "skills" / skill).resolve()
        entry = (skill_dir / "SKILL.md").resolve()
        required = []
        materials = skill_dir / "skill-materials.json"
        if materials.is_file():
            try:
                data = json.loads(materials.read_text(encoding="utf-8"))
                if isinstance(data, dict) and isinstance(data.get("required_references"), list):
                    required = [str(x) for x in data["required_references"]]
            except Exception as exc:  # noqa: BLE001
                raise ConfigError(f"invalid skill-materials.json: {exc}") from exc
        note = "ctf-exp estimate includes SKILL.md, skill-materials.json required references and selected references"
    raw_refs = ([args.refs] if isinstance(args.refs, str) else (args.refs or [])) + (args.reference or [])
    selected = _normalize_refs(raw_refs)
    all_refs = []
    for ref in required + selected:
        if ref not in all_refs:
            all_refs.append(ref)
    if len(all_refs) > 8:
        raise ConfigError("host allows at most 8 required+selected references per skill; narrow the selection")
    if not entry.is_file():
        raise ConfigError(f"skill entry not found: {entry}")
    ref_rows = []
    for ref in all_refs:
        if not ref.startswith("references/") or not ref.endswith(".md") or ".." in ref.split("/"):
            raise ConfigError(f"invalid reference path: {ref!r}")
        path = (skill_dir / ref).resolve()
        try:
            path.relative_to(skill_dir.resolve())
        except ValueError as exc:
            raise ConfigError(f"reference escapes skill directory: {ref!r}") from exc
        if not path.is_file():
            raise ConfigError(f"reference not found: {ref}")
        data = path.read_bytes()
        ref_rows.append({
            "path": ref, "required": ref in required, "selected": ref in selected,
            "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
        })
    entry_bytes = entry.stat().st_size
    # Host rendering and wrapper text add a small amount beyond raw file bytes.
    rendered_overhead = 1024
    wrapper_overhead = 1024
    ref_overhead = 128 * len(ref_rows)
    estimate = entry_bytes + rendered_overhead + wrapper_overhead + ref_overhead + sum(r["bytes"] for r in ref_rows)
    result = {
        "ok": estimate <= limit,
        "profile": config.profile,
        "skill": args.skill or (skill_dir.name if config.profile == "ctf-exp" else config.section("skill").get("name")),
        "skill_dir": str(skill_dir),
        "entry": {"path": str(entry), "bytes": entry_bytes},
        "required_references": required,
        "selected_references": selected,
        "references": ref_rows,
        "estimated_bytes": estimate,
        "host_limit_bytes": limit,
        "headroom_estimate": limit - estimate,
        "estimated_ok": estimate <= limit,
        "assumptions": {"rendered_overhead": rendered_overhead, "wrapper_overhead": wrapper_overhead, "per_reference_overhead": 128},
        "note": note + "; limit check is an estimate, actual host assembly may vary slightly",
    }
    if args.json:
        _print_json(result)
    else:
        print(f"skill: {result['skill']} ({result['skill_dir']})")
        print(f"entry: {entry} ({entry_bytes} B)")
        for row in ref_rows:
            print(f"ref:   {row['path']} ({row['bytes']} B) required={row['required']} selected={row['selected']}")
        print(f"estimate: {estimate} / {limit} B (headroom {limit - estimate} B) -> {'OK' if result['estimated_ok'] else 'TOO LARGE'}")
        print("note: " + result["note"])
    return 0 if result["estimated_ok"] else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cdistill", description="Capability distillation lint/build/eval adapters")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", help="create .capdist/adapter.yaml in a target repo")
    p.add_argument("--profile", choices=("plain-skill", "ctf-exp"))
    p.add_argument("--root", default=".")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--force", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("new", help="create a draft card (dry-run unless --apply)")
    p.add_argument("--config")
    p.add_argument("--type", required=True)
    p.add_argument("--id", required=True)
    p.add_argument("--title", required=True)
    p.add_argument("--skill")
    p.add_argument("--reference")
    p.add_argument("--domain", default="")
    p.add_argument("--delivery", default="")
    p.add_argument("--date")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--force", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_new)

    p = sub.add_parser("lint", help="validate cards, links, policy, target metadata and eval")
    p.add_argument("--config")
    p.add_argument("--strict", action="store_true")
    p.add_argument("--no-eval", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_lint)

    p = sub.add_parser("build", help="generate registry and reconcile target metadata (dry-run unless --apply)")
    p.add_argument("--config")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--run-commands", action="store_true", help="run configured target build/tests commands after apply")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("eval", help="run retrieval evaluation")
    p.add_argument("--config")
    p.add_argument("--queries")
    p.add_argument("--out")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_eval)

    p = sub.add_parser("review", help="generate a review report (lint + eval + dry-run build)")
    p.add_argument("--config")
    p.add_argument("--out")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_review)

    p = sub.add_parser("inspect", help="show adapter/target facts")
    p.add_argument("--config")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_inspect)

    p = sub.add_parser("status", help="change card lifecycle status (dry-run unless --apply)")
    p.add_argument("--config")
    p.add_argument("--id", required=True, help="card id, target id or basename")
    p.add_argument("--set", required=True, choices=model.STATUSES)
    p.add_argument("--reason", help="lifecycle note (required for needs_recheck/superseded/retired)")
    p.add_argument("--replacement", help="replacement card id for superseded cards")
    p.add_argument("--review-date", help="YYYY-MM-DD (default: today)")
    p.add_argument("--review-after", help="next review date YYYY-MM-DD")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("migrate", help="generate draft metadata starters for legacy cards (dry-run unless --apply)")
    p.add_argument("--config")
    p.add_argument("--id", action="append", default=[], help="legacy card id/target id/basename (repeatable)")
    p.add_argument("--all-legacy", action="store_true")
    p.add_argument("--date", help="last_reviewed date for generated starters (default: today)")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--force", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_migrate)

    p = sub.add_parser("install", help="install this skill into a DSH skills root (dry-run unless --apply)")
    p.add_argument("--scope", choices=("user", "project"), default="user")
    p.add_argument("--root", help="project root when --scope project")
    p.add_argument("--skills-root", help="explicit skills root (overrides scope)")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--force", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_install)

    p = sub.add_parser("bundle", help="estimate host skill material bundle size before requesting method cards")
    p.add_argument("--config")
    p.add_argument("--skill", help="ctf-exp skill name (e.g. pwn-exploit)")
    p.add_argument("--refs", help="comma-separated references/*.md paths")
    p.add_argument("--reference", action="append", default=[], help="reference path (repeatable)")
    p.add_argument("--limit", type=int, help="host byte limit (default 131072; host DSH_SKILL_BUNDLE_LIMIT_BYTES overrides)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_bundle)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (ConfigError, yaml_subset.YamlError, ValueError, FileNotFoundError) as exc:
        print(f"cdistill: error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("cdistill: interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())

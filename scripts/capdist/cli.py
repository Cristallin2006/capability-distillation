"""Command line entry point for capability-distillation."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

from . import __version__, model, yaml_subset
from .adapters import ConfigError, load_adapter, load_config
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
    _, adapter = _adapter_from_args(args)
    plan = adapter.build(apply=args.apply)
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
        if not plan["applied"]:
            print("dry-run only; re-run with --apply to write generated artifacts")
        print("OK")
    return 0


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
        info["cards"] = len(adapter.card_files())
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
        })
    if args.json:
        _print_json(info)
    else:
        for key, value in info.items():
            print(f"{key}: {value}")
    return 0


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

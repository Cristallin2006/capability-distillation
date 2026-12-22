---
name: capability-distillation
description: Use when turning a session, writeup, incident, experiment or document into reusable capability cards, or when maintaining/updating an ordinary skill or a CTF experiment method library; covers source provenance, case-vs-capability separation, card authoring, retrieval evaluation, privacy review, lifecycle and plain-skill/ctf-exp adapters.
---

# Capability distillation

Turn one-off experience into reusable, retrievable capabilities without leaking private source material or binding the workflow to one repository. This skill is domain-neutral: **plain skill repositories** and the **CTF experiment method library** are two adapters over the same workflow.

Loading this skill grants no permission to publish, push or modify a target repository. Default to draft/dry-run; write only after the user asks or a review gate approves.

## 1. Pick the mode

Look at the target repository before choosing steps:

- **plain-skill**: ordinary `<skill>/SKILL.md` + `references/` (or arbitrary card dirs) layout; target is a reusable skill package.
- **ctf-exp**: `DSH-CTF-Mode-Exp` or compatible layout (`skills/<skill>/references`, `method-library/method-index.json`, `plugins/analysis-memory/knowledge-catalog.json`, `tools/install-manifest.json`, retrieval tests, supervisor rules); private session/WP/audit notes live outside the public library.
- Unknown: inspect with `cdistill inspect` or fall back to plain-skill and do not guess target paths.

Use a local adapter config (`.capdist/adapter.yaml`) to map cards, sidecars, evals, private ledger and generated targets. `root` is relative to the config file; other relative paths are relative to the target root.

## 2. Workflow (do not skip gates)

| Gate | Action | Output |
|---|---|---|
| G0 Intake | Identify sources, target repo/mode, visibility, merge/new/update/retire/no-go | source record + scope |
| G1 Evidence | Hash sources; separate observed/inferred/verified; record environment and limits; never copy WP/session text into public cards | private evidence + source ids |
| G2 Extract | Split **case** from **capability**; map to existing cards; dedupe/merge; apply the generalization tests | capability list + case/method decision |
| G3 Author | Write/refresh card(s); add signals, anti-signals, preconditions, verification, failure boundaries, counterexamples, related links | lint-clean card(s) |
| G4 Retrieval | Add positive + negative eval queries; check top-k and context size; avoid title/keyword overfit | eval report |
| G5 Review & Release | Independent review for evidence/generalization/privacy; run lint/build/eval/CI; apply only as explicitly authorized | review report + commit/patch |
| G6 Sustain | Recheck/retire/supersede; capture feedback; mark host catalog refresh when needed | status + recheck fields |

For **plain-skill**: also validate `SKILL.md` front matter (`name` kebab-case, `description` ≤500 chars), trigger description, progressive disclosure, and links from the entry to references.
For **ctf-exp**: also reconcile canonical cards with target catalog/manifest/method-index, keep injectable/root separation, check aliases and target build/tests, and never put session/WP/flag/instance offsets in public cards.

## 3. Core discipline

- **Case vs capability**: one-off events stay L1 cases (private/non-injectable). A method card (L2/L3) states which observable signals trigger it, preconditions, a mechanism-level procedure, how to verify, when it fails, and a counterexample.
- **Delivery states**: only `status: active` cards are delivered/evaluated. `draft` is for staged authoring; `needs_recheck`/`superseded`/`retired` are excluded until reactivated. Legacy cards can be migrated with draft sidecar starters and activated one at a time.
- **Evidence and scope**: label `verified-local`, `target-verified`, `host-only`, `version-bound`, `untested`; local success is not remote acceptance; local root is not privilege escalation.
- **Generalization tests**: strip test, transfer test, falsification test, retrieval test, economy test, freshness test. If it only works for one instance, keep it as a case.
- **Privacy**: no flag/WP URL/challenge name/token/credential/instance-specific address in public cards. Provenance lives in a private source ledger referenced by `source_refs`.
- **Not every insight is a card**: prefer updating/merging an existing card over adding a near-duplicate; record no-go decisions.

## 4. Tools and references

Run from this repository; `cdistill` is stdlib-only:

```sh
python3 scripts/cdistill.py inspect --config <adapter.yaml>
python3 scripts/cdistill.py lint    --config <adapter.yaml>
python3 scripts/cdistill.py eval    --config <adapter.yaml>
python3 scripts/cdistill.py build   --config <adapter.yaml> --apply
python3 scripts/cdistill.py build   --config <adapter.yaml> --apply --run-commands
python3 scripts/cdistill.py review  --config <adapter.yaml> --out review.md
python3 scripts/cdistill.py new --config <adapter.yaml> --type method --id <kebab-id> --title "..."
python3 scripts/cdistill.py bundle --config <adapter.yaml> --skill <skill> --refs references/a.md,references/b.md
python3 scripts/cdistill.py migrate --config <adapter.yaml> --id <legacy-id> --apply
python3 scripts/cdistill.py status  --config <adapter.yaml> --id <id> --set needs_recheck --reason "..." --apply
python3 scripts/cdistill.py install --scope user --apply
```

- `migrate` creates **draft** metadata starters for legacy cards (never auto-activates).
- `status` changes lifecycle state; activation validates the card; `needs_recheck`/`superseded`/`retired` require `--reason`.
- `build --run-commands` executes configured target `build`/`tests` commands only after `--apply` (dry-run only prints them).
- `install` links/copies this repo into a DSH skills root (`capability-distillation`); dry-run unless `--apply`.
- `bundle` preflights host skill-bundle size before a `skill_plan`/followup: it includes the skill entry, `skill-materials.json` required references and selected references, and flags combinations over the host limit (default 128 KiB, aligned with the DSH host `DSH_SKILL_BUNDLE_LIMIT_BYTES`; override with `--limit` or config `bundle_limit_bytes`).

Read only what the current gate needs:

| Need | Read |
|---|---|
| End-to-end gates, artifacts, roles | [workflow.md](references/workflow.md) |
| Card fields, tiers, body contract, metadata sidecars | [card-standard.md](references/card-standard.md) |
| Evidence levels, case→capability ladder, generalization rubric | [evidence-and-generalization.md](references/evidence-and-generalization.md) |
| Retrieval signals, anti-signals, eval schema and thresholds | [retrieval-and-eval.md](references/retrieval-and-eval.md) |
| Privacy, private ledger, independent review rubric | [privacy-and-review.md](references/privacy-and-review.md) |
| Status, recheck, supersede/retire, feedback | [lifecycle.md](references/lifecycle.md) |
| Adapter config and target mapping (plain/ctf-exp) | [adapters.md](references/adapters.md) |
| Common failure modes and anti-patterns | [anti-patterns.md](references/anti-patterns.md) |

Templates: `templates/card-*.md`, `source-record.yaml`, `review-report.md`, `adapter-*.yaml`, `evals.yaml`.
Schemas: `schemas/card.schema.json`, `adapter.schema.json`, `eval.schema.json`, `registry.schema.json`.

## 5. Installation

- **DSH**: clone/symlink this repository as `<skills-root>/capability-distillation/` (user `~/.dsh/skills`, project `.dsh/skills`, or a configured `customSkillDirs`); DSH local discovery accepts directory packages `<name>/SKILL.md` and does not recurse into nested `**/SKILL.md`.
- Or run `python3 scripts/cdistill.py install --scope user --apply` (add `--skills-root`/`--scope project` as needed).
- **Other agents**: use `SKILL.md` + `references/` directly; the CLI and cards are plain Markdown/YAML/JSON.
- **Plain skill target**: run `cdistill init --root <target> --profile plain-skill`; add/edit cards and `.capdist/evals.yaml`.
- **ctf-exp target**: keep the method library as the source of truth; add canonical metadata sidecars in a private/adapter sidecar dir, then `lint`, `build --apply` (dry-run first), and run the target repository's own build/tests. Do not maintain two card libraries.

## 6. Stop conditions

Stop and report when: source provenance is missing or cannot be separated from public content; the candidate is only a one-off case; negative queries cannot separate it from nearby cards; target build/tests are required but not authorized/available; or the host may still be serving a stale method catalog. Record unresolved questions and scope limits instead of overclaiming.

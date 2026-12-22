# capability-distillation

A standalone skill, standard and reference CLI for turning one-off experience (sessions, writeups, experiments, incidents, documents) into reusable capability cards — without leaking private source material or binding the workflow to one repository.

It targets two modes with one core model:

- **plain-skill** — ordinary skill repositories (`<skill>/SKILL.md` + `references/`);
- **ctf-exp** — the DSH-CTF-Mode-Exp method library (cards, method index, knowledge catalog, install manifest, retrieval tests, supervisor rules).

Business cards stay in their target repositories; this repo holds the distillation workflow, card contract, adapters and tooling. Design rationale: [DESIGN.md](DESIGN.md).

## Quick start

Requirements: Python 3.9+ (stdlib only). No third-party packages.

```sh
# inspect / lint / evaluate / build a target adapter (dry-run by default)
python3 scripts/cdistill.py inspect --config examples/plain-skill/target/.capdist/adapter.yaml
python3 scripts/cdistill.py lint    --config examples/plain-skill/target/.capdist/adapter.yaml
python3 scripts/cdistill.py eval    --config examples/plain-skill/target/.capdist/adapter.yaml
python3 scripts/cdistill.py build   --config examples/plain-skill/target/.capdist/adapter.yaml
python3 scripts/cdistill.py review  --config examples/plain-skill/target/.capdist/adapter.yaml

# ordinary skill target
python3 scripts/cdistill.py init --root /path/to/skill --profile plain-skill
python3 scripts/cdistill.py new --config /path/to/skill/.capdist/adapter.yaml \
  --type method --id my-card --title "My card"
python3 scripts/cdistill.py bundle --config <adapter.yaml> --skill <skill> --refs references/a.md
python3 scripts/cdistill.py status --config /path/to/skill/.capdist/adapter.yaml \
  --id my-card --set active --apply
python3 scripts/cdistill.py migrate --config <adapter.yaml> --id <legacy-id> --apply
python3 scripts/cdistill.py install --scope user --apply

# ctf-exp fixture and real-library read-only adaptation
python3 scripts/cdistill.py lint --config examples/ctf-exp/adapter.yaml
```

`lint` exits non-zero on errors; `build`/`new`/`migrate`/`status`/`install` default to dry-run and require `--apply`; `init` writes config unless `--dry-run`. Only `status: active` cards are delivered/evaluated; drafts, `needs_recheck`, `superseded` and `retired` are excluded. `build --apply --run-commands` runs configured target build/tests commands after apply.

## Repo layout

```text
capability-distillation/
├── SKILL.md                 # agent entry: modes, gates, references, commands
├── DESIGN.md                # design decision record
├── references/              # workflow, card standard, evidence/generalization,
│                            # retrieval/eval, privacy/review, lifecycle, adapters, anti-patterns
├── templates/               # card/source/review/adapter/eval templates
├── schemas/                 # JSON Schemas (card, adapter, eval, registry, source)
├── scripts/
│   ├── cdistill.py          # CLI entrypoint
│   └── capdist/             # yaml_subset, model, search, adapters
├── examples/
│   ├── plain-skill/         # ordinary skill target with cards, eval, private ledger
│   └── ctf-exp/             # method-library fixture + sidecar metadata + eval
├── tests/                   # unittest suite (stdlib)
└── .github/workflows/ci.yml
```

## Card contract (short)

Canonical metadata is YAML, either as Markdown front matter (`schema: capdist.card/v1`) or as a sidecar `.yaml` in the adapter's `sidecar_dir` (recommended for ctf-exp legacy cards). Public cards describe mechanism, observable signals, anti-signals, preconditions, verification, failure boundaries, counterexamples and `source_refs` (private ledger ids) — never WP names/URLs, flags, credentials, session ids, target tokens or instance-specific absolute offsets. `case` cards stay non-injectable/private.

Required fields are tiered by type; see [references/card-standard.md](references/card-standard.md). Minimal method metadata:

```yaml
schema: capdist.card/v1
id: my-capability
type: method
title: ...
delivery: [injectable]
maturity: L3
evidence_level: E2
scope: [verified-local]
signals: [...]
anti_signals: [...]
preconditions: [...]
verification: [...]
failure_boundaries: [...]
counterexamples: [...]
source_refs: [src-...]
status: active
last_reviewed: 2026-12-22
recheck_when: [...]
```

## Adapters

| Profile | Target | Implemented behavior |
|---|---|---|
| `plain-skill` | `<skill>/SKILL.md` + `references/` | card load (front matter/sidecar/legacy), SKILL.md + link/privacy/lifecycle/eval lint, registry build, eval, new/status/migrate |
| `ctf-exp` | DSH-CTF-Mode-Exp-like layout | method-index loading, external sidecar metadata, catalog/manifest reconciliation (dry-run/apply), legacy handling, alias/index checks, catalog_hash freshness check, lifecycle/migrate, eval; target build/tests remain target-owned (or `--run-commands`) |

Details: [references/adapters.md](references/adapters.md). A read-only integration check against a local DSH-CTF-Mode-Exp copy can attach one sidecar metadata file to an existing card: the adapter loads the method index (252 methods), validates the canonical card, reports legacy count, reconciles catalog/manifest (no drift), and runs eval without modifying the target unless `--apply` is given.

## Install as a DSH skill

DSH local discovery accepts `<name>/SKILL.md` or `<name>.md` under project/user skill roots or `customSkillDirs`; it does not recurse nested `**/SKILL.md`. Clone or symlink this repository into a skill root as `capability-distillation`:

```sh
git clone <repo-url> ~/.dsh/skills/capability-distillation
# or: ln -s /path/to/capability-distillation ~/.dsh/skills/capability-distillation
```

Other agent runtimes can read `SKILL.md` + `references/` directly; the CLI is plain Python.

## Testing

```sh
python3 -m unittest discover -s tests -v
```

CI runs the same suite on Python 3.10/3.12. The real-exp adapter integration test is opt-in (`CAPDIST_REAL_EXP=/path/to/DSH-CTF-Mode-Exp python3 -m unittest tests.test_real_exp -v`).

Lifecycle coverage includes: draft tolerance vs activation validation, active-only eval/delivery, `review_after`/review-interval warnings, `status` transitions, `migrate` draft sidecars for legacy cards, install/force conflict handling, target `--run-commands` success/failure, catalog_hash match/mismatch, bundle-size preflight (128 KiB host default; explicit 64 KiB regression check), compact catalog preservation and anti-signal/confusable-negative retrieval behavior.

## Scope and limits

- Implemented: card/registry/eval contracts, both adapters, draft/active lifecycle, migration starters, status transitions, install helper, catalog hash freshness checks, target command runner and `bundle` size preflight (SKILL.md + required + selected references). Remaining: full automatic target alias/test-count generation, lifecycle telemetry, live DSH `method_lookup`/`skill_delivery` validation, and optional DSH bundle packaging (target build/tests and host refresh are reported as post-apply actions).
- The CLI's lexical scorer is deterministic and portable, not a replacement for a production retriever; eval contract is designed to be reused with other scorers.
- Legacy cards are loaded with inferred metadata and reported; they are not silently treated as reviewed under this standard.
- No real writeups, flags, session exports or private incident data are included in this repository.

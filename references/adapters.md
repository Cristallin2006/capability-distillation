# Adapters

The core workflow is storage-agnostic. An adapter maps canonical cards and metadata to a target repository's layout, indexes, tests and delivery conventions. Two reference adapters are implemented: `plain-skill` and `ctf-exp`.

## 1. Configuration

Place `adapter.yaml` at `<target>/.capdist/adapter.yaml` (auto-discovered from cwd upward) or pass `--config`.

```yaml
schema: capdist.adapter/v1
profile: plain-skill        # plain-skill | ctf-exp
root: ..                    # relative to this config file; other relative paths are relative to root
cards_dirs: [references]
skill_entry: SKILL.md
sidecar_dir: .capdist/cards
eval: .capdist/evals.yaml
private_ledger: ../source-ledger.yaml
outputs:
  registry: .capdist/registry.json
policy:
  max_injectable_bytes: 20480
  skill_description_max_chars: 500
  allow_case_private: true
  allow_privacy_labels: []
  review_interval_days: 180
```

- `root` resolves relative to the config file directory.
- All other relative paths (`cards_dirs`, `sidecar_dir`, `eval`, `private_ledger`, `outputs.registry`, target files) resolve relative to the target `root`; absolute paths are allowed (useful for private metadata/configs outside the target repo).
- `metadata_format` can be set to `sidecar` for plain skills (default: front matter). For `ctf-exp`, sidecars are the recommended metadata source; the Markdown body stays target-native.
- `ctf-exp` accepts optional `expected_catalog_hash` (SHA-256 of `method-library/method-index.json`, matching the host `method_lookup` receipt). `lint`/`build` warn on mismatch; `inspect` shows current/expected/match state.
- Unknown fields are ignored by the reference CLI; adapter implementations may consume them.

## 2. `plain-skill` adapter

**Target layout**: ordinary skill package: `SKILL.md` + `references/*.md` (or custom `cards_dirs`). No DSH/CTF dependency.

**Loading**:
- Scans configured `cards_dirs` recursively for `*.md` (skips `SKILL.md` and hidden/node_modules dirs).
- For each file: sidecar metadata if present; else canonical YAML front matter (`schema: capdist.card/v1`); else legacy inferred metadata (`legacy: true` warning).
- `SKILL.md` is validated for: YAML front matter with kebab-case `name`, non-empty `description` ≤ `policy.skill_description_max_chars` (default 500), non-empty body, relative links resolve.

**Lint**: card schema/type rules, duplicates, alias collisions, privacy scan, links, source ledger refs, `SKILL.md`, optional eval, unreferenced-card warnings. Legacy cards are warnings; `--strict` treats warnings as errors.

Drafts are tolerated for content-completeness (warnings) but still fail structural/privacy/link checks; only `active` cards are delivered/evaluated and checked for `SKILL.md` link coverage. `review_after`/review-interval warnings are included.

**Build**: writes/prints a `capdist.registry/v1` JSON at `outputs.registry` (default `.capdist/registry.json`). Dry-run by default; `--apply` writes only the registry. It does not rewrite `SKILL.md` or card files.

**Eval**: loads eval file (`eval` or `--queries`) and runs positive/negative retrieval checks.

**New**: `cdistill new` creates a front-matter card (or body + sidecar if `metadata_format: sidecar`) under the first `cards_dirs` directory; dry-run unless `--apply`.

**Lifecycle**: `status` and `migrate` work on plain cards too (front matter or sidecar). `migrate` creates draft sidecars for legacy references; `status` updates metadata with dry-run/apply and validates activation.

## 3. `ctf-exp` adapter

**Target layout** (DSH-CTF-Mode-Exp or compatible):
- `skills/<skill>/references/*.md` (method cards / references)
- `method-library/method-index.json` (generated index: `methods[]` with `id`, `skill`, `reference`, `injectable`, `path`, `title`, `tags`, `summary`)
- `plugins/analysis-memory/knowledge-catalog.json` (`version`, `cards[]` with `id`, `skill`, `reference`, `title`, `signals`, `aliases`, `preconditions`, `failure_boundaries`, `counterexamples`, `tags`)
- `tools/install-manifest.json` (list of repo paths)
- target build/test commands, retrieval tests, supervisor rules; private WP/session/audit notes outside the public repo.

**Loading**:
- Reads `method-index.json` and loads each indexed body. Sidecar metadata (configured by `sidecar_dir`, possibly outside target repo) can be attached per card via `file:` target-relative path; otherwise legacy metadata is inferred from the index (`legacy: true`).
- Scans `skills/*/references/*.md` for files absent from the method index: canonical sidecar/front-matter cards are included and flagged `index_missing`; unindexed legacy files are listed as warnings.
- Target cards may use short catalog ids (`object-array-negative-index`) while `method-index` ids are full (`pwn-exploit/references/object-array-negative-index`). Matching uses target id, `skill+reference`, or canonical short id; new catalog entries use the canonical short id.

**Lint**:
- Full validation for canonical cards (sidecar/front matter); legacy cards are counted once as a warning (strict mode errors) and skipped from per-card checks unless `scan_legacy: true`.
- Target checks for **active** canonical cards: catalog entry existence/field drift, manifest path presence, method-index presence, alias coverage against index tags/catalog aliases. Draft/`needs_recheck`/`superseded`/`retired` canonical cards are reported as `non_active`, not delivered; if they are still present in catalog/manifest (e.g., after migrating an existing legacy card) a warning asks for explicit removal/reactivation.
- Target integrity: method-index paths exist; catalog/manifest non-empty; optional eval; private source refs.
- Warns when canonical cards are missing from catalog/manifest/index; these become dry-run plan entries in `build`.
- Optional `expected_catalog_hash` mismatch warns that the host/recipe catalog is stale relative to `method-index.json`.

**Build** (dry-run by default; `--apply`):
- Writes `outputs.registry` (canonical registry with target ids and counts).
- Reconciles catalog: adds missing entries; updates changed canonical fields on existing entries (preserving existing tags + merging new aliases).
- Reconciles manifest: adds missing `skills/<skill>/<reference>` paths (sorted/deduped).
- Does **not** edit the target's Python alias map (`tools/build_method_library.py`), generated method index, README, or hardcoded test counts. It reports `aliases_missing`, `index_missing`, and `post_apply_actions` (including configured `commands.build`) so the target build/tests run under the target repo's own rules. This is deliberate: those are target-owned generated artifacts.
- `--run-commands` executes configured `commands.build` and `commands.tests`/`test` after `--apply` (dry-run only prints planned commands); command failures make `build` exit non-zero. `post_command_catalog_hash` reports the index hash after target build.
- Catalog merges preserve the target's compact one-card-per-line JSON layout; only added/updated card lines change in git. Updates compare/replace title, signals, aliases, preconditions, failure boundaries, counterexamples and tags (so tightened tags do not leave stale entries). Manifests and private registry/evals remain conventional pretty JSON/plain text.
- After apply, rebuild the target method library, run target tests, and refresh/restart the host so the live `method_lookup` sees the new catalog. A dry-run plan is not "published".

**Known limits**:
- Existing legacy cards are not automatically migrated; add sidecars incrementally to the cards you review/touch.
- `migrate` can generate draft sidecar starters for selected legacy cards (`--id`) or all (`--all-legacy`); they are never auto-activated. Review/activate with `status`; inactive migrated cards remain in catalog until explicitly removed or reactivated.
- Target alias/test count updates remain target-repo responsibilities; the adapter surfaces them but does not rewrite Python/JS test files.
- Live host end-to-end retrieval (`method_lookup`/`skill_delivery`) is outside static CLI evaluation; verify after restart and record `catalog_hash`.
- Private session/WP/audit comparison notes should stay in a private ledger outside the public method repo; cards reference `src-*` ids only. Do not place WP names/flags/instance offsets in sidecars either.

## 4. Choosing/adding an adapter

If a new target layout appears (incident playbooks, internal wiki, RAG index, another skill format), implement an adapter with:

- config load/resolve (root + paths);
- `load_cards()` returning canonical `Card` objects;
- `lint()` with target-specific checks;
- `build(apply)` returning a dry-run plan and applying only declared outputs;
- optional `eval()`/`new_card_target()`.

Keep domain/target specifics in the adapter or profile, not in the core card model or `SKILL.md` flow. If target outputs require custom code generation, prefer a separate target-owned build command recorded in `post_apply_actions` over hardcoded rewrites in the adapter.

## 5. Bundle-size preflight

Before assigning method cards in `skill_plan`/followup, estimate the host material bundle:

```sh
python3 scripts/cdistill.py bundle --config <adapter.yaml> --skill <skill> --refs references/a.md,references/b.md
```

The estimate includes `SKILL.md`, `skill-materials.json` `required_references`, selected references, and conservative render/wrapper overhead; default limit is 131072 bytes (128 KiB, aligned with the DSH host `DSH_SKILL_BUNDLE_LIMIT_BYTES`; override with `--limit` or config `bundle_limit_bytes`) and at most 8 references. The CTF main-session total default is 256 KiB (`DSH_CTF_TOTAL_LIMIT_BYTES`), and per-file materials default to 128 KiB (`DSH_SKILL_MATERIAL_FILE_LIMIT_BYTES`); validate against the host if versions differ. It exits non-zero when over limit. The exact formula is an estimate, not a guarantee.

## 6. DSH installation

DSH local skill discovery accepts `<name>/SKILL.md` or `<name>.md` under project/user skill roots or `customSkillDirs`, and does not recurse into nested `**/SKILL.md`. Clone/symlink this repository as `<skills-root>/capability-distillation/` (or add its parent to `customSkillDirs`). The skill itself only needs `SKILL.md` and `references/`; `scripts/` and `examples/` are used by humans/agents running the CLI.

Or run `cdistill install --scope user --apply` (or `--scope project --root <dir>` / `--skills-root <dir>`), which symlinks the repository as `<skills-root>/capability-distillation` (copy fallback) after a dry-run.

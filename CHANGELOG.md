# Changelog

## 0.4.0 — 2026-12-22

- Align `cdistill bundle` default limit with the raised DSH host cap: 64 KiB → 128 KiB (131072 B). The preflight now honors host `DSH_SKILL_BUNDLE_LIMIT_BYTES` when no `--limit`/config override is set; explicit `--limit 65536` still reproduces the old 64 KiB check. A two-card kernel bundle that previously blocked now fits, while the single-card narrow bundle remains valid.
- Update bundle tests (default limit, old-cap regression, real-checkout two-card acceptance) and docs for the configurable host limits (`DSH_SKILL_BUNDLE_LIMIT_BYTES`, `DSH_CTF_TOTAL_LIMIT_BYTES`, `DSH_SKILL_MATERIAL_FILE_LIMIT_BYTES`).

## 0.3.1 — 2026-12-22

- Preserve the ctf-exp target knowledge catalog's compact one-card-per-line format during `build --apply` instead of pretty-printing the whole file; avoids a large formatting-only diff on real DSH-CTF-Mode-Exp reconciliation. Unknown catalog shapes fall back to pretty JSON.
- Add a regression test that removes a fixture catalog entry, rebuilds, and verifies compact catalog formatting plus the restored entry.
- Fix retrieval anti-signals: anti-signal tokens no longer contribute positive weight, and query terms that occur only in anti-signals penalize lookalike cards (so generic Dirty Pipe / generic stack-ROP queries do not outrank the DF/FMASK cards that list them as counterexamples). Add unit coverage and document confusable-negative eval practice.
- Fix ctf-exp catalog updates to replace `tags` exactly (and detect tag drift), preventing stale tags from lingering after metadata tightening; extend the compact-catalog regression test to cover tag replacement.

## 0.3.0 — 2026-12-22

- Add `cdistill bundle` size preflight for skill/method-card bundles: includes `SKILL.md`, `skill-materials.json` required references and selected references, applies host 64 KiB default limit, enforces ≤8 references/path safety and reports headroom/sha256. Directly mirrors the DSH `analysis-orchestration` host material limit that blocked a P006 followup when two large kernel cards were selected together.
- Add fixture/plain/real-exp tests for bundle estimation; real-checkout integration now verifies the >64 KiB combination is rejected and the narrowed single-card selection fits.

## 0.2.0 — 2026-12-22

- Lifecycle and delivery states: only `status: active` cards are delivered/evaluated; drafts, `needs_recheck`, `superseded` and `retired` are excluded. Draft content-completeness findings are warnings; activation validates strictly. Added `review_after`, `superseded_by`, `lifecycle_note`, review-interval/overdue warnings and `statuses` in eval config.
- New CLI commands: `status` (lifecycle transitions with validation/replacement checks), `migrate` (draft sidecar starters for legacy cards, never auto-activating), `install` (DSH skills-root symlink/copy with dry-run/force).
- `build --run-commands` executes configured target build/tests commands after apply and reports failures; `ctf-exp` now computes/compares `expected_catalog_hash` against `method-index.json` to detect stale host catalogs and exposes it in `inspect`/`build`/`lint`.
- Target reconciliation is active-only; non-active canonical cards are reported instead of added to catalog/manifest; existing non-active entries produce explicit warnings.
- Tests extended to 38 (lifecycle, migration, install, run-commands, catalog hash, draft/eval filtering); docs/templates/schemas updated.

## 0.1.0 — 2026-12-22

- Initial standalone skill/repository for capability distillation.
- `SKILL.md` + references for workflow, card standard, evidence/generalization, retrieval/eval, privacy/review, lifecycle, adapters and anti-patterns.
- Templates and JSON schemas for cards, sources, adapters, evals and registries.
- Dependency-free `cdistill` CLI: `init`, `new`, `lint`, `build` (dry-run/apply), `eval`, `review`, `inspect`.
- `plain-skill` adapter for ordinary `<skill>/SKILL.md` + `references/` repositories.
- `ctf-exp` adapter for DSH-CTF-Mode-Exp-like method libraries: method-index/catalog/manifest reconciliation, sidecar metadata, legacy handling, retrieval eval.
- Cross-domain examples: plain skill target and ctf-exp fixture; pytest-free unittest suite and GitHub Actions CI.
- Design notes in `DESIGN.md`.

# Changelog

## 0.1.0 — 2026-12-22

- Initial standalone skill/repository for capability distillation.
- `SKILL.md` + references for workflow, card standard, evidence/generalization, retrieval/eval, privacy/review, lifecycle, adapters and anti-patterns.
- Templates and JSON schemas for cards, sources, adapters, evals and registries.
- Dependency-free `cdistill` CLI: `init`, `new`, `lint`, `build` (dry-run/apply), `eval`, `review`, `inspect`.
- `plain-skill` adapter for ordinary `<skill>/SKILL.md` + `references/` repositories.
- `ctf-exp` adapter for DSH-CTF-Mode-Exp-like method libraries: method-index/catalog/manifest reconciliation, sidecar metadata, legacy handling, retrieval eval.
- Cross-domain examples: plain skill target and ctf-exp fixture; pytest-free unittest suite and GitHub Actions CI.
- Design notes in `DESIGN.md`.

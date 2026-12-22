# Workflow and gates

The workflow has six gates. Gates are cheap checks that prevent private material, one-off cases, or unretrievable cards from entering a skill or method library. They apply to both profiles; each profile adds target-specific checks.

## Roles

| Role | Responsibility |
|---|---|
| Distiller (author) | Intake, evidence capture, case/capability extraction, drafting, self-lint |
| Reviewer / critic | Independent evidence, generalization, privacy and link review |
| Integrator | Adapter config, build/apply, target tests, catalog/index refresh, release |
| Steward | Lifecycle: dedupe/merge, recheck, supersede/retire, feedback |

One agent may fill several roles, but a **new method card** needs at least one independent review before it is treated as released. For `ctf-exp`, the lead review + supervisor audit can provide that review; for plain skills, use a separate reviewer, critic subagent or human.

## G0 — Intake

**Inputs**: user request, session/WP/experiment/document/issue/postmortem, target repository or adapter.

**Decide**:

- target mode (`plain-skill` or `ctf-exp`) and target repository;
- source visibility (private/internal/public) and where the private source ledger lives;
- outcome: new card, update/merge existing card, case-only record, retire/supersede, or no-go;
- who reviews and what evidence is available.

**Output**: source record (use `templates/source-record.yaml`), scope note, chosen adapter. Do not start authoring before G0: unfocused distillation is how challenge-specific narratives end up in method cards.

## G1 — Evidence

**Inputs**: original sources (session export, WP, experiment logs, incident docs, repository commits).

**Actions**:

1. Hash and locate original artifacts; record environment/build/runtime facts needed to interpret them.
2. Extract claims, separating **observed** facts, **inferred** explanations and **verified** results. A verification needs commands, outputs or artifacts.
3. Record what was *not* verified (remote target, other libc/build, forced mitigations, permissions).
4. Keep private details in the private ledger/case; do not draft public card text from WP prose. Summarize mechanisms in your own words.

**Output**: evidence/source record with `src-*` ids; unresolved list.

## G2 — Extract

**Actions**:

1. Split the material into L0 facts, L1 case and candidate L2/L3 capabilities (see `evidence-and-generalization.md`).
2. Map each candidate to existing cards: search by mechanism, signal, aliases and related cards. Prefer merge/update over creating near-duplicates.
3. For each candidate, write down: observable signals, anti-signals, preconditions, mechanism, verification, failure boundaries, counterexamples, and the target id/skill.
4. Run the six generalization tests. If the candidate only applies to one instance, keep it as a case (or add a concrete transfer test before promoting).
5. Decide card type (`method`, `reference`, `checklist`, `anti-pattern`, `case`) and delivery (`injectable`, `reference`, `skill-entry`).

**Output**: capability list, merge plan, case/method decision, draft metadata.

## G3 — Author

**Actions**:

1. Use the matching template in `templates/` or `cdistill new`.
2. Write mechanism-first prose: when to use, preconditions, procedure with decision points, verification, failure boundaries, counterexamples, related links.
3. Choose metadata source for the target:
   - **front matter** in the Markdown file (plain skill / standalone canonical card), or
   - **sidecar** metadata in the adapter's `sidecar_dir` (recommended for `ctf-exp` legacy cards and for keeping unrelated target build tooling untouched).
4. Keep public content free of WP names/URLs, flags, credentials, session ids, target tokens and instance-specific absolute addresses. Put provenance only in `source_refs` pointing to the private ledger.
5. Run `cdistill lint --config ... --strict` once metadata is filled. New cards start as `draft`; draft content-completeness findings are warnings so a card can be staged, but `--strict` and activation still require complete method metadata. Do not mark `status: active` before it passes.

**Output**: card body + metadata (front matter or sidecar), cross-links, `source_refs`.

## G4 — Retrieval and evaluation

**Actions**:

1. Provide `signals` (observable symptoms), `anti_signals` (when not to use), `aliases` (multilingual/synonyms), `domain` and tags. Avoid title-only or challenge-name keywords.
2. Add at least one positive and one negative query to the eval file. Positive queries should describe a fresh situation, not copy the card title verbatim. Negative queries should include nearby/confusable cards or unrelated domains.
3. Run `cdistill eval --config ...`; tune signals/aliases/anti-signals until positive hits and negative non-matches meet thresholds. Keep `min_score` high enough that generic shared words do not count as a hit.
4. Check context size: injectable cards should stay readable in one load; split long material into a reference/checklist or link related cards.

**Output**: eval report, updated metadata/aliases, size check.

## G5 — Review and release

**Actions**:

1. Run `cdistill lint`, `cdistill eval`, and `cdistill build` (dry-run) against the target adapter.
2. Independent review using `templates/review-report.md`: evidence, generalization, privacy, retrieval, links, target integration.
3. For `ctf-exp`: apply only after reviewing the dry-run plan; run target build/tests (`build --apply --run-commands` or target commands) and refresh host catalog before a live session. Compare `inspect`/`build` `catalog_hash` with the latest host `method_lookup` receipt; a mismatch means the host is serving a stale index.
4. For plain skill: update `SKILL.md` links/description if needed, run repository tests, and confirm installed skill discovery works (`<name>/SKILL.md`).
5. Record scope limits and follow-ups; use `status: active` only for accepted cards.

**Output**: review report, committed card/patch, build/test evidence.

## G6 — Sustain

- Set `recheck_when` for version/build/environment dependencies; review `last_reviewed` periodically.
- Use `cdistill status --id ... --set ... --reason ... --apply` for `needs_recheck`/`active`/`superseded`/`retired`; optional `--replacement`/`--review-after`. `review_after` overdue and long-unreviewed active cards produce warnings.
- Use `cdistill migrate` to create **draft sidecar starters** for legacy cards; never auto-activate them.
- Only `active` cards are delivered/evaluated; drafts, `needs_recheck`, `superseded` and `retired` are excluded. Update eval expectations when intentionally deactivating a card, and remove retired/superseded cards from target catalog/manifest explicitly.
- Merge duplicate cards when signals/procedures converge; keep cases linked to the method they support.
- Track feedback (retrieval misses, failed transfers, reviewer corrections) and update eval queries.

## Stop conditions

Do not continue past a gate when: source provenance cannot be preserved; public/private separation fails; only one-off case material exists; eval cannot distinguish neighboring cards; target build/tests are unavailable and the claim depends on them; or the host catalog may be stale. Report the blocked gate and unresolved items.

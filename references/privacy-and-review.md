# Privacy, provenance and review

Capability distillation often starts from material that must not be published: session exports, writeups, flags, target addresses/tokens, customer incidents, credentials. Separate **provenance/evidence** from **public capability content** by construction, not by last-minute redaction.

## 1. Two-zone model

| Zone | Contents | Where it lives |
|---|---|---|
| Private source ledger | session/WP paths & hashes, private comparisons, supervisor audits, flags, target addresses/tokens, case narratives, exact instance offsets | A private directory outside the public target repo (recommended); referenced by `src-*` ids in `private_ledger` |
| Public capability card | mechanism, observable signals, generic procedure, verification method, failure boundaries, counterexamples, related ids | Target repo cards / skill references |

`source_refs` on a card are ids, not URLs or paths. The ledger maps ids to source metadata (path, hash, kind, visibility, captured_at). It is configured in the adapter (`private_ledger`) and is not committed to the public repo.

If a case record itself is valuable, store it as a `case` card (non-injectable, often private) with exact details; link it to public method cards. Never put `case` cards in `injectable` delivery.

## 2. Redaction rules for public cards

Do not include in public cards, `SKILL.md` or injectable metadata:

- flag literals (`flag{...}`, `ctf{...}`, `0ops{...}`, etc.) or the actual remote flag;
- WP/challenge names, WP URLs, writeup prose, platform submission tokens, or private instance endpoints;
- credentials, API keys, passwords, bearer tokens, private keys;
- session ids/task ids and host absolute paths that identify a run;
- instance-specific absolute addresses, offsets, heap/stack addresses, tokens or build-specific pointers — write the derivation/verification method and use placeholders instead;
- customer names/private incident data (sanitize to mechanism unless explicitly approved).

Generic mechanism terms, public vulnerability classes, ABI/architecture concepts, commands with placeholders and public tool names are fine. Where a numeric example is essential for understanding, keep it clearly generic or in a private case.

The CLI `lint` scans metadata and bodies for common patterns (`flag_literal`, `wp_domain`, `wp_url`, `writeup_word`, `session_id`, `credential_assignment`, `host_abs_path`, `bearer_token`) and supports `policy.allow_privacy_labels`/`extra_forbidden_patterns`. Automated scans are defensive only; they do not replace review.

## 3. Independent review

A new method card is reviewed by someone other than its author before release. Use `templates/review-report.md` and record the reviewer/date.

### Content and evidence

- Are observed/inferred/verified claims distinguished? Do key claims have reproducible commands/outputs/artifacts?
- Are lifecycle fields accurate (`status`, `last_reviewed`, `review_after`, `recheck_when`)? Draft/needs_recheck cards must not be treated as delivered.
- Is the reported verification scope accurate (local vs target, host-only, build/version, forced mitigations, root/privilege)? Are unverified remote/flag claims absent?
- Is the source ledger complete and private? Do `source_refs` resolve? Is anything copied verbatim from a WP that should be paraphrased?

### Generalization

- Case vs capability: is this L2/L3, or only one instance (L1)?
- Strip test, transfer test, falsification test, counterexamples: do they hold?
- Signals/anti-signals: are they observable and specific enough? Any title/challenge/tool-only keywords that overfit?
- Is the mechanism explanation accurate, and are failure boundaries/edge cases (zero length, invalid pointer, runtime exception, canary, library mismatch) covered?

### Retrieval and economy

- Positive eval uses fresh wording; negative queries isolate confusable cards; `min_score`/`top_k` sensible; no shared alias collisions left unexplained.
- Size within policy; progressive disclosure links valid; card understandable on its own.

### Target integration

- For plain skill: `SKILL.md` description ≤500 chars, name kebab-case, trigger/anti-trigger accurate, links resolve, install layout `<name>/SKILL.md`.
- For `ctf-exp`: dry-run build plan reviewed; catalog/manifest/method-index/aliases consistent; target build/tests run; private/WP material not in public cards; host catalog refresh/restart planned. Remember target build may be required after adding cards and before live retrieval.
- Compare `catalog_hash` from `cdistill inspect`/`build` with the live host lookup receipt; if they differ, the host is stale even when static files/tests pass.
- No automatic apply/push without authorization. Default dry-run; record what was changed and why.

## 4. Reviewer outcomes

- **Accept**: gates pass; unresolved items are tracked.
- **Accept with follow-ups**: minor metadata/link/eval issues and explicit follow-up owner/date; do not mark `active` if a claimed method lacks required evidence.
- **Needs more evidence**: keep `draft`/`needs_recheck`; list discriminating experiments or missing source refs.
- **Reject / case-only**: material is one-off or unsafe to generalize; keep a private case and do not publish.

### Failure reporting

Report failed review checks, unverified scope and conflicting evidence in the review report and card boundaries. A reviewer must not silently drop a failing check, and authors should not treat a previous review as valid after changing the procedure or scope.

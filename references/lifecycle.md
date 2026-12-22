# Lifecycle and maintenance

Capabilities decay: libraries change, mitigations are enforced, build layouts drift, retrieval vocabulary collides, and new cards supersede old ones. Treat each card as a versioned object with an owner and review conditions.

## 1. Status values

| Status | Meaning | Typical action |
|---|---|---|
| `draft` | being authored or under review; may have TODO placeholders | fill, lint, review; do not deliver as active |
| `active` | reviewed and believed applicable within stated scope | inject/link; monitor eval/feedback |
| `needs_recheck` | environment/version changed or feedback reported failures | re-run verification/eval; update or retire |
| `superseded` | replaced by another card (set `related`/replacement id) | redirect readers; keep for history |
| `retired` | no longer valid/needed; not delivered | remove from injection/catalog; keep provenance |

`last_reviewed` records the last substantive review, not every copy edit. `recheck_when` lists concrete triggers (target library/build change, new host version, changed ABI/mitigation, retrieval collisions). `owner` is optional but useful for larger libraries.

Optional `review_after: YYYY-MM-DD` sets an explicit next review date; `cdistill lint` warns when it is past (and when an active card's `last_reviewed` exceeds `policy.review_interval_days`, default 180). `superseded_by` names the replacement card; `lifecycle_note` records why the status changed.

### CLI lifecycle operations

```sh
# staged authoring: new cards start as draft; drafts are not delivered/evaluated
python3 scripts/cdistill.py new --config <cfg> --type method --id <id> --title "..."
python3 scripts/cdistill.py status --config <cfg> --id <id> --set active --apply
python3 scripts/cdistill.py status --config <cfg> --id <id> --set needs_recheck --reason "..." --apply
python3 scripts/cdistill.py status --config <cfg> --id <id> --set superseded --replacement <new-id> --reason "..." --apply
python3 scripts/cdistill.py status --config <cfg> --id <id> --set retired --reason "..." --apply
# legacy cards: create draft sidecar starters, then review/activate one by one
python3 scripts/cdistill.py migrate --config <cfg> --id <legacy-id> --apply
```

- Activation validates the card (required fields, privacy, links); incomplete cards fail activation.
- `needs_recheck`/`superseded`/`retired` require `--reason`; `--replacement` validates the replacement exists.
- Only `active` cards are delivered/evaluated. Eval expectations referring to deactivated cards fail intentionally until updated or reactivated.
- Legacy cards remain legacy until a sidecar/front matter is written; `migrate` never activates or publishes a card.

## 2. Recheck triggers

- runtime/library/build version or configuration changes (e.g., glibc version, parser runtime, mitigations enforced);
- target binary/application changes that invalidate offsets/layouts/behaviors;
- new counterexample, failure report, or reviewer uncertainty;
- eval drift: positive misses or negative false positives after card additions;
- shared alias collisions or duplicate procedures;
- stale host index/catalog even if files changed: a `ctf-exp` card is not "live" until the host catalog is rebuilt/refreshed.

When a trigger fires, set `status: needs_recheck` before rewriting or keeping the card; do not leave `active` with unverified assumptions.

## 3. Merge, supersede, retire

- **Merge** when two cards share trigger signals and procedure: choose one canonical id, carry over aliases/signals/boundaries/counterexamples, set the other `superseded` with a pointer. Update `related` and target index/catalog aliases.
- **Split** when one card has two distinct decision branches; split by trigger/decision boundary, keep cross-links, and avoid copying the same text.
- **Retire** when the capability is obsolete, platform removed, or behavior no longer holds. Remove from injectable delivery/catalog/aliases; keep the card with `status: retired` and a short reason/provenance.
- Never silently delete provenance or history; reviewers and future cards may need the negative result.

## 4. Feedback loop

Capture at least:

- retrieval feedback: query that should have found the card, or wrong card ranked above it — add a positive/negative eval case;
- application feedback: failure boundary encountered, missing precondition, new counterexample — update card and `recheck_when`;
- review rework: recurring reviewer findings — turn into lint/rule/checklist updates;
- lifecycle metrics: number of legacy cards, `needs_recheck` age, superseded/retired ratio, eval pass rate, card size, alias collisions.

Store feedback in a private ledger or repo issue; don't put sensitive observations in public cards. For `ctf-exp`, also record host catalog freshness/restart facts separately from card content.

## 5. Versioning

- Cards carry `schema: capdist.card/v1`; adapter configs `capdist.adapter/v1`; eval `capdist.eval/v1`; registries `capdist.registry/v1`.
- Changing a card's mechanism, scope or verification should update `last_reviewed` and require review again; editing aliases/signals should rerun eval.
- Adapter/repo conventions may evolve; record target build/test commands and any required host refresh in the review/commit message.

## 6. Periodic review

Set a cadence appropriate to the library (e.g., quarterly for broad skills, per-build/release for exploit/runtime-specific cards). A review should sample active cards, check eval regression, inspect stale cards, resolve alias collisions and verify target build/test status. Use `cdistill lint`/`eval`/`review` as mechanical inputs; human/agent judgment decides retire/merge/keep.

## 7. Ownership and escalation

Each skill/method domain should have an owner (human or role) responsible for accepting cards and resolving conflicts. If ownership is unclear, mark cards `needs_recheck` rather than silently editing scope, and report unresolved ownership in review notes.

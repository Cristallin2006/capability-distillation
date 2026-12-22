# Anti-patterns and failure modes

Use this list during authoring and review. Most failures are process failures, not missing tools.

## Content and evidence

- **WP/session summary as a card**: rewriting a writeup's narrative without observable signals, verification and boundaries. It will not transfer or retrieve for a fresh problem. → Extract L2/L3 mechanism; keep the narrative as a private case.
- **One-off promotion**: a technique that worked once on one binary/incident is published as a universal method without a transfer test. → Keep L1 case; require two scenarios or explicit transfer hypothesis + counterexample.
- **Evidence theater**: claiming "verified" without commands/output/artifacts, or conflating observed with inferred. → Use E0–E3 + observed/inferred/verified; reviewers check evidence.
- **Local-to-target leap**: local command execution/root container or one build is claimed as remote acceptance/privilege escalation. → Record `host-only`/`verified-local`/`untested`; separate local proof from target acceptance.
- **Boundary-free advice**: no failure boundaries or counterexamples; every nearby situation claimed. → Write anti-signals, preconditions, counterexamples, recheck triggers.
- **Exact instance data in public cards**: flags, WP URLs/names, tokens, session ids, target addresses, absolute offsets. → Move to private ledger/case; use derivations/placeholders; run privacy scan + review.
- **Copying wording/prose**: licensed or WP text copied verbatim instead of paraphrased mechanism and properly attributed (where public). → Check license/attribution and rewrite in original words.

## Retrieval and structure

- **Title/keyword overfit**: signals are challenge names or tool-only keywords, so a fresh scenario cannot find the card. → Observable symptoms; fresh-query evals; aliases/synonyms.
- **Positive-only eval**: cards pass because queries copy their titles; retrieval returns irrelevant confusable cards. → Negative queries with forbid lists, `min_score`, near-miss confusables.
- **Giant all-in-one card**: one method card carries background, multiple branches and case details; hard to inject/retrieve/maintain. → Split by trigger/decision boundary; move background to reference/checklist; related links.
- **Alias soup**: generic aliases (`linux`, `flag`, `v1`) shared across cards; retrieval picks the wrong card. → Specific aliases + anti-signals; resolve collisions; eval.
- **Unlinked cards**: card added but `SKILL.md`/catalog/index not updated; it is effectively invisible. → Adapter build/lint/bundle checks; target integration gate.
- **Ignoring context budget**: loading 30 KiB+ injectable cards by default; long references forced into context. → Policy size check; progressive disclosure; summaries vs references.

## Process and governance

- **No independent review**: author marks own draft active; privacy/overfit mistakes slip through. → Reviewer/critic with rubric; record report; `draft` until accepted.
- **Skip dry-run/apply boundary**: automatically rewriting target catalog/index/manifest/Python tests without review. → `--dry-run` plan first; explicit apply; target build/test commands recorded and run.
- **Two sources of truth**: cards edited in a new repo while target skill/method library also edited separately. → Target repo is system of record; adapter generates/reconciles; avoid duplicate card stores.
- **Hardcoded target edits in adapter**: generic adapter rewrites repo-specific Python/JS counts/aliases. → Declarative targets or target-owned build command; adapter reports `post_apply_actions`.
- **Stale host/catalog**: files updated, host process still serves old index; reviewer assumes live retrieval verified. → Check `catalog_hash`, restart/refresh, rerun live lookup; record it separately from static tests.
- **Legacy blind spot**: hundreds of unmigrated legacy cards treated as reviewed; new canonical card hides stale/inconsistent ones. → Report legacy count explicitly; migrate touched cards; avoid claiming whole-library compliance.
- **No lifecycle**: cards stay active forever; old build/library assumptions cause harmful advice. → `recheck_when`, `needs_recheck`, `superseded`/`retired`, periodic review.
- **Feedback lost**: retrieval misses or failed transfers are not turned into eval/card updates. → Capture feedback into evals/boundaries; update aliases/signals in same review.
- **Unbounded scope creep**: trying to migrate/rewrite an entire library before proving the workflow. → Start with 1–2 cards, verify eval/build/tests, then scale.

## Adapter/profile mistakes

- **Binding core to DSH/CTF**: core SKILL.md requires CTF plugins or DSH paths, so ordinary skills cannot use it. → Core stays plain Markdown/CLI; exp specifics in adapter/optional plugin.
- **Assuming target conventions**: catalog ids are not always `skill/reference[...]`; indexes may use full ids while catalogs use short ids; manifests list scripts too. → Discover/match by multiple keys; validate target state.
- **Rewriting entire target metadata on first apply**: catalog updates overwrite unrelated tags/fields; manifest sorted unpredictably. → Merge only declared fields; preserve unknown/existing data; review diff.
- **Wrong config path base**: relative paths resolved from cwd instead of config/target root. → Document and test path resolution; examples cover external sidecar/eval/ledger paths.
- **Skipping target build**: adapter adds catalog/manifest but target method-index/aliases/tests remain stale. → Post-apply target build + tests; host refresh.

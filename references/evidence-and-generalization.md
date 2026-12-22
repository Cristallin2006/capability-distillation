# Evidence and generalization

The difference between a writeup/session recap and a capability is whether another person or agent can decide **when** to use it, **why** it works, **how to verify** it and **when it fails**.

## 1. Evidence levels and status

| Level | Meaning | Public-card use |
|---|---|---|
| E0 | untested, inferred, or only a hypothesis | Only in drafts/hypotheses, never as a proven claim |
| E1 | observed in a session/log/experiment or reported by a source | Can be stated with conditions and explicit uncertainty |
| E2 | reproduced on the original artifact/environment with commands/outputs | Default bar for a `method` card in this repo's examples |
| E3 | reproduced across environments/ASLR/targets or accepted by a remote/platform target | Strongest; still state remaining scope |

Keep three labels separate: **observed** (what happened), **inferred** (why it happened), **verified** (how it was reproduced). Evidence strength is not confidence in generalization: a locally verified trick may still be instance-specific.

Scope labels (`scope:`) make limits machine-readable: `verified-local`, `target-verified`, `host-only`, `version-bound`, `build-bound`, `untested`. Example: local command execution on a root container is `verified-local` and `host-only`; it is neither privilege escalation nor remote acceptance.

## 2. From facts to capability

| Level | Content | Storage |
|---|---|---|
| L0 | raw session events, command outputs, log lines, WP narrative | private ledger / source artifacts |
| L1 | case: what happened in one challenge/incident/project, exact instance details | private case record or `case` card (non-injectable) |
| L2 | method/technique: observable signals, preconditions, mechanism, procedure, verification, failure boundary | `method` or `reference` card |
| L3 | capability/pattern: composable across tools/instances, clear transfer boundary and counterexamples | preferred `method` card |
| L4 | general principle: abstract, domain-neutral | `reference`/principle; do not force steps |

Promotion rule of thumb: **L2/L3 normally needs two independent scenarios** (same mechanism on different artifacts or a verified scenario plus an explicit transfer hypothesis/counterexample). A single event stays an L1 case; linking the case to an existing method is often more valuable than creating a new card.

## 3. Generalization tests

Run these before promoting a candidate; record the result in review notes.

1. **Strip test** — remove challenge/project name, dates, WP URL, flags, exact instance addresses/offsets, credentials. Does the card still tell someone what to do, how to derive values and how to verify? If no, it is a case.
2. **Transfer test** — describe how the same capability applies to a contrasting scenario (different binary/library/stack/domain) and where it does not. A card that only restates one instance is overfit.
3. **Falsification test** — list failure boundaries and at least one counterexample (looks similar but is not this capability, or breaks an assumption).
4. **Retrieval test** — write a fresh query using observable symptoms, not the card title; the card should rank and nearby/negative cards should not. See `retrieval-and-eval.md`.
5. **Economy test** — enough to act without dumping a transcript; put long background in references/checklists and link related cards.
6. **Freshness test** — name version/build/environment dependencies and `recheck_when`; if the claim only holds in one runtime, say so.

## 4. Writing the mechanism

- Start from the **invariant or failure mechanism** (e.g., "a signed count check lets a negative index move a row pointer before its base"), not from tool names or challenge labels.
- Make the procedure **decision-oriented**: preconditions → branching checks → actions → verification. Tool-specific commands should be examples/placeholders, not the definition of the capability.
- Include **negative controls**: a nearby input/scenario that should fail or take another path proves the mechanism is doing the work.
- Keep **evidence references private**: public card states what was verified and scope; source ids point to private ledger where artifacts/hashes/session ids live.
- Prefer **counterexamples** over vague warnings: "first overflow crash is not a controllable write; zero/negative length may throw before return" is more useful than "be careful".

## 5. Merge, split, and retire

- **Merge** when two candidates share the same observable signals and procedure; fold aliases/signals into one card rather than creating synonyms. Shared aliases across cards should be resolved or explained.
- **Split** by trigger/decision boundary, not by challenge: a long card with two different "when to use" branches should become two cards with a related link.
- **Keep a case** when details are private, single-instance or primarily narrative; link it to the method it supports.
- **Retire/supersede** when runtime/build changes invalidate the procedure, a better card replaces it, or repeated retrieval/tests show it causes false positives. Keep provenance for history; do not delete evidence.

## 6. Failure boundaries checklist

For each method, answer:

- Which assumptions, if violated, break it? (PIE/RELRO/canary/CET, parser/library version, host vs target libc, privileges, input/length limits)
- Which result is only local/one-run/one-ASLR? What was repeated (ASLR/env/runs)?
- Which neighboring cases are likely to be confused, and what distinguishes them (anti-signals/counterexamples)?
- What remains unverified (remote target, platform acceptance, different build, flag value)?

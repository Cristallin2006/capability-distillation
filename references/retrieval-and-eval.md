# Retrieval and evaluation

A card that cannot be found when relevant has the same value as no card. Retrieval quality is part of the card contract, not an afterthought for the indexer.

## 1. Metadata that drives retrieval

- **signals**: observable symptoms/structures, ideally 2–5 concise items in the language(s) of the target users. Include mechanism-level cues ("fixed-size pointer array overflow into an embedded structure", "signed count check allows negative index") rather than challenge names or a single tool.
- **anti_signals**: what should make a reader/retriever avoid this card (e.g., strict bounds checks, pure read-only replay, no controllable counter). These suppress false positives and belong in review.
- **aliases**: multilingual synonyms, abbreviations and spelling variants; avoid generic words shared across many cards (`linux`, `flag`, `v1`) unless paired with specific terms.
- **title**: concise and searchable; not a full sentence.
- **domain/tags**: optional classification for filtering; keep tags specific.
- **preconditions/failure_boundaries**: low-weight retrieval fields, also useful to an agent deciding whether to inject.

Body text is intentionally not the primary retrieval field in the reference CLI: prose similarity causes noisy matches. Put the retrieval-critical symptoms in metadata; link deeper prose from the card.

## 2. Why negative queries matter

Lexical retrieval over shared words frequently returns irrelevant top-k hits. Real examples from the CTF method library: an x86 C++ object-layout query surfaced a RISC-V enclave card and a bigint card; a query about a fixed pointer array returned implementation-specific cards. Positive-only evals do not catch this.

Every injectable card should have:

- at least one **positive** query written as a fresh scenario (not copied from the title), expected hit among top-k;
- at least one **negative** query targeting a confusable card or an unrelated domain, with that card forbidden from the top-k above `min_score`.

Use negative tests for cards that share vocabulary with your card (same architecture, same bug family, same tool) and for generic terms that should not dominate.

## 3. Eval schema

`examples/*/evals.yaml` and `templates/evals.yaml` use `capdist.eval/v1`:

```yaml
schema: capdist.eval/v1
top_k: 3
min_score: 1.0          # hits below this score are ignored by eval
thresholds:
  positive_hit_rate: 1.0
  max_negative_fp: 0
statuses: [active]       # only active cards are retrieved/evaluated
queries:
  - id: positive-fresh-wording
    kind: positive
    query: "fresh observable symptoms, not the card title"
    expect: [card-id]
  - id: negative-confusable
    kind: negative
    query: "unrelated or confusable domain"
    forbid: [card-id]
```

- A positive query succeeds if any `expect` card appears in top-k (id or target id). The report also records rank, so review can see near misses.
- A negative query fails if any `forbid` card appears in top-k above `min_score`.
- `min_score` prevents shared stopword-style tokens from creating low-score "hits"; choose it based on the scorer and the eval set.
- Thresholds are checked by `cdistill eval` and `cdistill lint`; a failed eval is a lint error.
- Only cards whose `status` is in `statuses` (default `[active]`) are searched. When you deactivate a card (`needs_recheck`/`superseded`/`retired`), update eval expectations or reactivate the card; otherwise positive queries fail rather than silently passing.
- **Anti-signals are negative cues, not positive metadata.** They should never contribute retrieval weight; cdistill penalizes query terms that appear only in anti-signals. Keep `anti_signals` concrete (the lookalike technique and why it is excluded) and add at least one **confusable negative** query during review (e.g., generic Dirty Pipe vs a DF+pipe card; generic kernel stack ROP vs a DF+stack card; a generic SMAP/AC query vs a SYSCALL-FMASK card). A negative set of only far-domain queries (Windows, RISC-V) is too weak to expose over-broad aliases.

## 4. Evaluating in this repository

The reference CLI (`scripts/capdist/search.py`) is a deterministic lexical scorer:

- tokenizes ASCII/multilingual text (splits compounds, adds CJK bigrams);
- weights `signals`/`aliases` (5), title (3), tags (2.5), domain (2), preconditions (1.5), summary (1.5), failure boundaries (1), anti-signals (0.5);
- rewards query-term coverage and exact phrase matches in high-signal metadata;
- filters by `min_score`, then returns top-k.

The scorer is intentionally simple and portable. An adapter can replace it with embeddings or a host `method_lookup`, but the eval contract (positive/negative/forbidden, top-k, min score, thresholds) should remain. For DSH/`ctf-exp`, also check the live host `method_lookup` and `catalog_hash` after rebuild/restart; static eval passing does not prove the running host loaded the new cards.

## 5. Test design checklist

- [ ] Positive queries describe symptoms/decisions, not title strings; each expected card is reachable without relying on a single unique keyword.
- [ ] Negative queries include at least one near-miss/confusable card and one unrelated domain card; forbiddens are meaningful (not just absent cards).
- [ ] `top_k` and `min_score` set so an empty/irrelevant result is preferred over a weak false match.
- [ ] Injectable card size is within `policy.max_injectable_bytes`; long material is split into linked references.
- [ ] Queries are stable across languages used by the target; aliases cover common synonyms.
- [ ] For `ctf-exp`: golden/negative queries for new cards run after target library build; note host restart/catalog freshness separately.

## 6. Context budget and progressive disclosure

- A card loaded as injectable should be self-contained enough to use immediately; avoid requiring three other mandatory cards. Link related cards for deeper detail.
- Keep `SKILL.md` short and route to references; keep method cards focused on one capability; move long background to `reference` or `checklist`.
- Measure size in bytes in `lint`/`build`; treat >20 KiB injectable as a warning sign unless justified.

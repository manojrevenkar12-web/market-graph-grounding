# SKILLS.md

Repeatable tasks, step by step.

## Add a verifier cue (end phrasing, denial, future tense)
1. Find the sentences behind the reported links or reviewer decisions (`study/stream.py: diagnose`, `reviewed_examples`).
2. Add the cue to `configs/verifier.yml`, or let the loop mine it.
3. Add a test in `tests/test_verify.py` with one sentence the cue must catch and one it must leave alone.
4. Run `mgg dev`; the fix must pass the gate (`stream.fix_gate.ship`) and must not lower `graph.verified.recall`.

## Gate a model or prompt change
1. Add the change under `candidates` in `configs/stream.yml` (`writer`, `extractor`, `prompt`, `checker`).
2. Run `mgg dev`; read `stream.changes.<name>`: `ship`, the per-class upper bounds, cost and latency.
3. Ship only if `ship` is true. If the change is blocked, the README gate table says which error class rose.

## Add an error class or product surface
1. Define it in `evals/score.py` (explanations) or `explain/preview.py` (previews) with a docstring that says exactly what counts.
2. Add it to the claim checker if code can detect it from the evidence.
3. Add it to the README template tables, a claim if you will defend it, and a test.

## Swap in a real model
1. Set `MGG_LLM_BASE_URL`, `MGG_LLM_API_KEY`, `MGG_LLM_MODEL` (Gemini's OpenAI-compatible endpoint works).
2. Use `mgg.llm.client.extract(endpoint, doc, resolve)` in place of `llm.sim.extract`; the verifier, graph, checker and evals are unchanged.
3. Label a few hundred real edges to refit the scorer (`study/common.py: label_and_fit`); do not reuse the simulated weights.

## Run the held-out universe
1. Write or update claims in `configs/claims.yml` from dev results only; commit `src/` and `configs/`.
2. `mgg heldout` (once). Then `mgg export && mgg readme`, and record the outcome in `docs/HELDOUT_LOG.md`.

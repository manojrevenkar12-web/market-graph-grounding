# AGENTS.md

How to work in this repository (people and coding agents alike).

## Fast feedback

```bash
pip install -e ".[dev]"
ruff check src tests && pytest -q        # seconds
mgg dev && mgg claims                     # about a minute: the whole dev study
cd graphd && go vet ./... && go test ./...
cd dashboard && npm test && npm run build
```

## Invariants

1. **Truth stays in `world/`.** Only `world/` and `evals/` (and the simulated reviewers/analysts in `graph/store.py` and `study/stream.py`, which stand in for people) may read truth. The verifier, scorer, driver ranking, writer and checker never do. A change that lets platform code read truth invalidates every number.
2. **The model reads, code decides.** The LLM proposes edges and writes sentences. Whether an edge enters the graph, which cause is the driver, and whether a sentence ships are decided in code, from config.
3. **Nothing uses tomorrow.** The graph for day *d* is built from documents dated on or before *d*. Explanations for day *d* use that graph.
4. **Same luck for every design.** All randomness is keyed by named inputs (`lib/rng.py`), never by call order. Comparing two designs compares the designs, not the dice.
5. **Numbers are checked in the text.** The checker and the evals parse the sentence the reader sees, not only the claims JSON.
6. **Settings live in `configs/`.** Rates, thresholds, prices, lexicons, budgets. No magic numbers in code paths that decide outcomes.
7. **Generated files are generated.** `README.md`, `docs/charts/*`, `results/*`, `graphd/testdata/*` and `dashboard/public/data/*` come from `mgg readme` / `mgg dev` / `mgg export`. Edit `docs/README.template.md` and the code instead.
8. **Held-out runs once.** `mgg heldout` needs a clean, committed `src/` and `configs/`, writes `results/heldout.lock`, and refuses a second run. Never delete the lock to rerun; record what you learned in `docs/HELDOUT_LOG.md` and change the dev study instead.

## Conventions

- Python 3.11+, numpy and pyyaml only at runtime; ruff (E, F, I, B).
- New error class or product surface: add it to `evals/score.py` (or `explain/preview.py`), to the designs in `study/run.py`, to the README template, and a test.
- New verifier rule: a test in `tests/test_verify.py` showing the sentence it accepts, rejects or repairs.
- Go: standard library only; `gofmt`; the exposure parity test must pass after any change to `explain/preview.py`.
- Commit messages say what changed and why; results commits say which command produced them.

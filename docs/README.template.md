# market-graph-grounding

**Explains why a stock moved, and who is exposed to an earnings report, from a financial knowledge graph that an LLM builds and code verifies.** Every relationship cites the sentence it came from; every sentence shipped to an investor is checked against the graph and the source data; regression evals track the four mistakes that cost an investment-research product its users' trust: hallucinations, wrong connections, omissions and financial-context errors.

Built as a portfolio project for the Reflexivity (formerly Toggle AI) *Applied ML Engineer, Knowledge Graph* role. Everything below runs on a **simulated** market with known truth (see [Limits](#limits)); no real company, filing or price appears in it.

## Results ({{split}} universe, run once)

| | Model alone | This repo |
|---|---:|---:|
| Outputs with none of the four error classes (explanations + previews) | {{alone_clean}} | **{{full_clean}}** |
| Explanations that invent a cause | {{alone_hall}} | **{{full_hall}}** |
| Large moves where the right driver is named (or "no single driver" correctly said) | {{alone_acc}} | **{{driver_acc}}** |
| Live supply links that are right (LLM-built graph: {{raw_precision}}) | – | **{{precision}}** (recall {{recall}}) |
| Writer cost per 1,000 outputs with a fast model behind the checker | – | **{{fast_cost}}** (vs {{bal_cost}}) |

{{claims_line}} (lock: `{{lock}}`). Dev: {{dev_full_clean}} clean.

![Clean outputs by design](docs/charts/designs.svg)

### What the numbers say

1. **The graph and the checker fix different mistakes.** Verifying the graph cuts wrong connections in impact previews from {{raw_wc}} (graph built by the LLM, taken at face value) to {{ver_wc}}; it barely changes explanations, where the writer's own mistakes dominate. The claim checker cuts invented causes in explanations from {{verified_hall}} to {{full_hall}}. You need both: {{full_wc}} wrong connections and {{full_hall}} invented causes with both in place.
2. **Put the money in checks, not in the biggest model.** A fast writer behind the claim checker ships {{fast_clean}} clean explanations at {{fast_cost}} per 1,000 outputs and {{fast_p95}} p95 latency; the frontier model without the checker ships {{frontier_clean}} at {{frontier_cost}}.
3. **A graph beats reading documents at question time.** Retrieving the reporter's latest documents misses suppliers that only *their* filings mention ({{rag_omit}} of previews omit an exposed supplier, against {{full_omit}}) and costs {{rag_cost}} per 1,000 explanations against {{full_cost}}.
4. **Expensive extraction is wasted once edges are verified.** Self-consistency (3×) and a reflection pass make the raw graph cleaner, but after verification every method lands within a point of single-pass precision at 1.7–3× the cost.
5. **The loop learns from reviewers and analysts.** Reviewer decisions and analyst link reports from the first half of the window taught the verifier new end-of-contract phrasings ({{end_cues}}) and a future-tense trap ({{hyp_cues}}); on the second half, live-link precision rose from {{b_prec_before}} to {{b_prec_after}} and preview wrong connections fell from {{b_wc_before}} to {{b_wc_after}} ({{b_wc_ci}}, 95% paired bootstrap).

### All designs, same moves and same luck

{{designs_table}}

*Explanations* answer "why did this stock move?" for every abnormal move of 3.5% or more. *Previews* answer "who is exposed?" for every earnings report: suppliers ranked by the share of their revenue the reporter represents, then rivals. "Clean" means none of the four classes; an output can carry several.

One move, two designs (truth: a customer's results drove it). Model alone (mistakes: {{example_alone_flags}}):

{{example_alone}}

This repo:

{{example_full}}

### Which model where

![Quality against cost](docs/charts/routing.svg)

{{routing_table}}

Prices are assumed per-million-token list-price-like figures for three tiers, not quotes. The checker makes the writer's tier almost irrelevant to quality, so the cheap tier wins; the extractor's tier sets the graph build cost, a one-off.

### Extraction methods (inspired by single-pass / multi-pass / reflection modes in [FinReflectKG](https://arxiv.org/abs/2508.17906))

{{methods_table}}

### What each graph safeguard is worth

{{ablations_table}}

### Production loop and regression gate

Over the first 30 trading days analysts opened {{views}} Knowledge Graph company pages and reported {{wrong_reported}} wrong links; reviewers had confirmed {{reviewed_ends}} contract ends the lexicon could not and rejected {{reviewed_rejected}} uncertain links. Fixes are mined from those labelled sentences (n-grams that never occur behind a live link nobody reported) and shipped only through the gate. Live links stale on the last day: {{stale_b}}.

Every change goes through the same gate: on the first-half regression set, no error class may rise by more than 1 point at the upper 95% bound of a paired bootstrap.

{{gate_table}}

### Scale

| | |
|---|---:|
| Initial graph build ({{docs}} documents, {{sentences}} sentences) | {{initial}} of model calls |
| Daily update (new filings, calls and notices only) | {{incr}} per day, against {{naive}} to re-read the corpus |
| Daily graph rebuild from cached verifications (code only) | {{rebuild_ms}} |
| Driver ranking + claim check per output (code only) | {{check_ms}} |
| Reviews used ({{companies}} companies, {{links}} true links) | {{reviews}} |

Claim checker on explanations: failures by reason {{checker_failed}}; across both products {{checker_redrafted}} sentences redrafted, {{checker_dropped}} dropped, {{checker_repaired}} omissions repaired from the evidence without a model call.

## How it works

```
filings, calls, notices ──► LLM extraction ──► edge verifier (code) ──► scorer + review queue ──► knowledge graph
 (cited sentences)          (candidates with     rejects denials, talks,     logistic regression        edges with sources,
                             sentence ids)       rivals; fixes direction,    on edge evidence;          start and end dates
                                                 namesakes, ended deals      uncertain band → reviewer        │
                                                                                                              ▼
 price move / earnings event ──► driver ranking (code: fitted sensitivities over graph paths) ──► evidence pack
                                                                                                              │
 investor ◄── claim checker (code: every cause in evidence, every link in graph, every number in the TEXT ◄── LLM writer
              matches the source; redraft once, else drop; omitted main driver added from evidence)
```

- **The model reads, code decides.** The LLM proposes relationships and writes sentences. Code decides which edges enter the graph, which candidate cause is the driver, and whether a sentence may ship.
- **Time is part of every edge.** An edge lives from the sentence that asserted it to the sentence that ended it; the graph is rebuilt as of each day from documents dated on or before that day, so nothing uses tomorrow's filing.
- **Numbers are checked in the text, not only the JSON.** 35% of simulated financial-context mistakes are in the sentence but not in the claims JSON.
- **Shares are printed only when a source stated them.** "Share of revenue not disclosed" beats a plausible made-up number.
- **graphd (Go)** serves the verified graph to a Go backend: company links with source sentences, exposure lists, supply-chain paths. A parity test checks it lists exactly what the Python study lists for every company.
- **Real models plug in** through `src/mgg/llm/client.py` (any OpenAI-compatible endpoint, including Gemini's; strict JSON schema). The study does not call it, so its numbers are reproducible without keys.

## The simulated world

{{companies}} fictional companies in ten sectors, {{links}} supply links (some ending or starting in the window), {{namesakes}} companies sharing a short name with another, nicknames the alias table does not know, {{docs}} documents ({{sentences}} sentences) with the traps analysts meet in real filings: denials ("is not a customer"), early talks, future tense ("we expect to begin shipments"), ended contracts in several phrasings, rival co-mentions, partnerships with no direction. Over {{days}} trading days each company reports once; abnormal returns are sums of named causes (own results, customers' results scaled by revenue share, theme shocks, unreported news, noise), so the true driver of each of the {{moves}} large moves is known. The data vendor's earnings records carry a 1.2% error rate (unit scaling, calendar-for-fiscal period). The simulated LLM makes keyed mistakes at configurable rates (60% systematic); stronger tiers make a subset of a weaker tier's mistakes.

## Pre-registered claims

Written after the dev run, committed, then checked once on a different universe. `mgg heldout` refuses a second run.

{{claims_table}}

## Run it

```bash
pip install -e ".[dev]"
pytest -q                 # Python tests
mgg dev                   # the whole study on the dev universe (~1 minute), writes results/dev.json
mgg claims                # check the claims against dev
mgg explain <TICKER> <DAY>  # one move: draft, shipped text, the sentences behind the link, checker verdicts
mgg export                # graph snapshot for graphd + dashboard data
mgg readme                # regenerate this README and the charts

cd graphd && go test ./... && go run . -snapshot testdata/snapshot.json   # GET /v1/companies/{ticker}/exposure
cd dashboard && npm ci && npm run dev
```

To try a real model: set `MGG_LLM_BASE_URL`, `MGG_LLM_API_KEY`, `MGG_LLM_MODEL` and call `mgg.llm.client.extract` / `write`.

![Dashboard](docs/charts/dashboard-overview.png)

## Repository

```
src/mgg/world      simulated universe, documents, market (truth lives here only)
src/mgg/llm        simulated model (keyed mistakes) and the real-model client
src/mgg/graph      edge verifier, scorer, review queue, temporal graph store
src/mgg/explain    driver ranking, writer, claim checker, impact previews
src/mgg/evals      scoring against truth, pre-registered claim evaluator
src/mgg/study      designs, routing, extraction methods, production loop, scale
graphd/            Go service over the verified graph (parity-tested against Python)
dashboard/         React + Motion dashboard of the results
configs/           every rate, threshold, price and lexicon
docs/adr           decisions and why
```

## Limits

- **Everything is simulated**: companies, documents, prices, the LLM and its mistakes, the reviewers and the analysts. The study shows how the parts behave relative to each other under stated assumptions; it does not measure any real model or vendor. Rates live in `configs/` and are easy to change.
- The documents come from templates. Real filings are messier; the verifier's lexicons would need the same mining loop at much larger scale, and the edge scorer would need more features than six.
- Model prices and latencies are assumed tiers, not quotes.
- The writer's prose quality is not measured, only its factual claims; a fast model may read worse.
- Relationships that end without any disclosure stay in the graph until the next filing; the graph shows "last confirmed" dates for that reason, but evaluation still counts them as wrong.

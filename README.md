# market-graph-grounding

**Explains why a stock moved, and who is exposed to an earnings report, from a financial knowledge graph that an LLM builds and code verifies.** Every relationship cites the sentence it came from; every sentence shipped to an investor is checked against the graph and the source data; regression evals track the four mistakes that cost an investment-research product its users' trust: hallucinations, wrong connections, omissions and financial-context errors.

Built as a portfolio project for the Reflexivity (formerly Toggle AI) *Applied ML Engineer, Knowledge Graph* role. Everything below runs on a **simulated** market with known truth (see [Limits](#limits)); no real company, filing or price appears in it.

## Results (dev universe, run once)

| | Model alone | This repo |
|---|---:|---:|
| Outputs with none of the four error classes (explanations + previews) | 39.2% | **93.6%** |
| Explanations that invent a cause | 48.1% | **0.6%** |
| Large moves where the right driver is named (or "no single driver" correctly said) | 47.2% | **89.5%** |
| Live supply links that are right (LLM-built graph: 44.2%) | – | **96.1%** (recall 97.5%) |
| Writer cost per 1,000 outputs with a fast model behind the checker | – | **$0.17** (vs $2.67) |

The 24 pre-registered claims have not been checked on the held-out universe yet (lock: `not run yet`). Dev: 93.6% clean.

![Clean outputs by design](docs/charts/designs.svg)

### What the numbers say

1. **The graph and the checker fix different mistakes.** Verifying the graph cuts wrong connections in impact previews from 58.7% (graph built by the LLM, taken at face value) to 16.7%; it barely changes explanations, where the writer's own mistakes dominate. The claim checker cuts invented causes in explanations from 19.2% to 0.6%. You need both: 2.7% wrong connections and 0.6% invented causes with both in place.
2. **Put the money in checks, not in the biggest model.** A fast writer behind the claim checker ships 91.0% clean explanations at $0.17 per 1,000 outputs and 1.7 s p95 latency; the frontier model without the checker ships 74.9% at $8.41.
3. **A graph beats reading documents at question time.** Retrieving the reporter's latest documents misses suppliers that only *their* filings mention (37.3% of previews omit an exposed supplier, against 0.7%) and costs $22.07 per 1,000 explanations against $2.78.
4. **Expensive extraction is wasted once edges are verified.** Self-consistency (3×) and a reflection pass make the raw graph cleaner, but after verification every method lands within a point of single-pass precision at 1.7–3× the cost.
5. **The loop learns from reviewers and analysts.** Reviewer decisions and analyst link reports from the first half of the window taught the verifier new end-of-contract phrasings (“alternative supplier”, “renew our agreement”, “down our contract”) and a future-tense trap (“expect to begin”); on the second half, live-link precision rose from 95.9% to 98.6% and preview wrong connections fell from 4.7% to 2.0% (-5.3 to -0.7 pts, 95% paired bootstrap).

### All designs, same moves and same luck

| Design | Clean (all) | Explanations clean | Hallucination | Wrong connection | Omission | Financial context | Previews clean | Preview wrong connection | Cost / 1k explanations |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Model alone (headlines + memory) | 39.2% | 42.3% | 48.1% | 15.4% | 26.5% | 3.8% | 35.7% | 11.7% | $2.67 |
| Retrieve documents at question time | 50.9% | 53.1% | 26.5% | 9.6% | 27.4% | 3.8% | 48.3% | 21.3% | $22.07 |
| Graph built by the LLM, unverified | 45.6% | 65.9% | 19.5% | 8.5% | 11.1% | 4.7% | 22.3% | 58.7% | $2.71 |
| Verified graph, no claim checker | 70.5% | 66.5% | 19.2% | 7.6% | 11.4% | 4.7% | 75.0% | 16.7% | $2.71 |
| **Verified graph + claim checker (this repo)** | **93.6%** | 91.0% | 0.6% | 0.0% | 8.5% | 0.0% | 96.7% | 2.7% | $2.78 |

*Explanations* answer "why did this stock move?" for every abnormal move of 3.5% or more. *Previews* answer "who is exposed?" for every earnings report: suppliers ranked by the share of their revenue the reporter represents, then rivals. "Clean" means none of the four classes; an output can carry several.

One move, two designs (truth: a customer's results drove it). Model alone (mistakes: hallucination, omission):

> Fuvane Engineering (FUVE) rose 3.6% on day 6.
> Fenwick Mobility (FENM), a customer of Fuvane Engineering (FUVE), reported results on the day.

This repo:

> Fuvane Engineering (FUVE) rose 3.6% on day 6.
> Fandara Mobility (FANM), a customer that accounts for about 26% of Fuvane Engineering (FUVE)'s revenue, reported Q1 FY2027 revenue of $792 million, up 0% year on year, and EPS beat consensus by 10%.

### Which model where

![Quality against cost](docs/charts/routing.svg)

| Route | Explanations clean | Previews clean | Writer cost / 1k | One-off graph build | p95 latency |
|---|---:|---:|---:|---:|---:|
| Frontier model everywhere, no checker | 74.9% | 84.0% | $8.41 | $14.36 | 5.1 s |
| Balanced extractor + balanced writer + checker | 91.0% | 96.7% | $2.67 | $4.72 | 4.6 s |
| Balanced extractor + fast writer + checker | 91.0% | 96.7% | $0.17 | $4.72 | 1.7 s |
| Fast extractor + fast writer + checker | 90.7% | 96.0% | $0.17 | $0.26 | 1.7 s |
| Frontier extractor + fast writer + checker | 91.0% | 97.7% | $0.17 | $14.36 | 1.7 s |

Prices are assumed per-million-token list-price-like figures for three tiers, not quotes. The checker makes the writer's tier almost irrelevant to quality, so the cheap tier wins; the extractor's tier sets the graph build cost, a one-off.

### Extraction methods (inspired by single-pass / multi-pass / reflection modes in [FinReflectKG](https://arxiv.org/abs/2508.17906))

| Extraction method | Calls | Cost (corpus) | Raw precision | Raw recall | Verified precision | Verified recall |
|---|---:|---:|---:|---:|---:|---:|
| Single pass | 1,876 | $4.72 | 44.2% | 97.2% | 95.9% | 97.5% |
| Self-consistency (3 samples, majority) | 5,628 | $14.15 | 50.4% | 97.5% | 95.6% | 97.5% |
| Single pass + reflection call | 3,752 | $8.24 | 61.5% | 96.6% | 96.1% | 96.9% |

### What each graph safeguard is worth

| Full system without… | Live-link precision | Previews clean | Preview wrong connection | Explanations clean |
|---|---:|---:|---:|---:|
| (nothing removed) | 96.1% | 96.7% | 2.7% | 91.0% |
| …end dates (a link, once seen, lives forever) | 91.6% | 91.3% | 8.0% | 91.0% |
| …the namesake rule (trust the model's pick) | 90.8% | 91.7% | 2.7% | 90.7% |
| …the review queue (uncertain links rejected, unconfirmed ends ignored) | 92.0% | 90.3% | 5.3% | 90.4% |

### Production loop and regression gate

Over the first 30 trading days analysts opened 1,200 Knowledge Graph company pages and reported 10 wrong links; reviewers had confirmed 20 contract ends the lexicon could not and rejected 10 uncertain links. Fixes are mined from those labelled sentences (n-grams that never occur behind a live link nobody reported) and shipped only through the gate. Live links stale on the last day: 15 → 5.

Every change goes through the same gate: on the first-half regression set, no error class may rise by more than 1 point at the upper 95% bound of a paired bootstrap.

| Proposed change | Decision | Worst error-class rise (upper 95% bound) | Clean explanations | Writer cost / 1k (before → after) |
|---|---|---:|---:|---:|
| Fast writer model | **ship** | hallucination +0.0 pts | 88.6% | $2.76 → $0.17 |
| Terser writer prompt | **ship** | hallucination +0.0 pts | 88.6% | $2.76 → $2.37 |
| Fast extractor model | **ship** | omission +0.9 pts | 88.6% | $2.76 → $2.76 |
| Frontier writer, claim checker removed | **block** | hallucination +10.5 pts | 73.0% | $2.76 → $9.00 |

### Scale

| | |
|---|---:|
| Initial graph build (1,876 documents, 11,520 sentences) | $3.47 of model calls |
| Daily update (new filings, calls and notices only) | $0.021 per day, against $4.72 to re-read the corpus |
| Daily graph rebuild from cached verifications (code only) | 10 ms |
| Driver ranking + claim check per output (code only) | 4.1 ms |
| Reviews used (300 companies, 422 true links) | 71 |

Claim checker on explanations: failures by reason cause not in evidence: 64, number: 16, relation not in graph: 25; across both products 83 sentences redrafted, 82 dropped, 33 omissions repaired from the evidence without a model call.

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

300 fictional companies in ten sectors, 422 supply links (some ending or starting in the window), 30 companies sharing a short name with another, nicknames the alias table does not know, 1,876 documents (11,520 sentences) with the traps analysts meet in real filings: denials ("is not a customer"), early talks, future tense ("we expect to begin shipments"), ended contracts in several phrasings, rival co-mentions, partnerships with no direction. Over 60 trading days each company reports once; abnormal returns are sums of named causes (own results, customers' results scaled by revenue share, theme shocks, unreported news, noise), so the true driver of each of the 343 large moves is known. The data vendor's earnings records carry a 1.2% error rate (unit scaling, calendar-for-fiscal period). The simulated LLM makes keyed mistakes at configurable rates (60% systematic); stronger tiers make a subset of a weaker tier's mistakes.

## Pre-registered claims

Written after the dev run, committed, then checked once on a different universe. `mgg heldout` refuses a second run.

| Claim | Check | Dev | Held-out |
|---|---|---:|---:|
| The full system ships far more clean outputs (explanations and previews pooled) than the model alone. | `designs.full.clean_share - designs.llm_only.clean_share >= 0.40` | 0.5443 | not run |
| At least 88% of everything the full system ships has none of the four error classes. | `designs.full.clean_share >= 0.88` | 0.9362 | not run |
| Hallucinated causes in shipped explanations stay at or below 2%. | `designs.full.explanations.hallucination <= 0.02` | 0.0058 | not run |
| The claim checker, not the graph, is what removes invented causes from explanations. | `designs.graph_verified.explanations.hallucination - designs.full.explanations.hallucination >= 0.12` | 0.1866 | not run |
| Verifying edges cuts wrong connections in impact previews by at least 30 points against a raw LLM-built graph. | `designs.graph_raw.previews.wrong_connection - designs.graph_verified.previews.wrong_connection >= 0.30` | 0.42 | not run |
| Shipped impact previews have a wrong connection in at most 6% of cases. | `designs.full.previews.wrong_connection <= 0.06` | 0.0267 | not run |
| Live supply links in the verified graph are at least 93% correct on the last day. | `graph.verified.precision >= 0.93` | 0.9612 | not run |
| Verification does not buy precision by dropping true links. | `graph.verified.recall >= graph.raw.recall - 0.02` | 0.9747 | not run |
| Previews built from the graph omit far fewer exposed suppliers than retrieving the reporter's own documents. | `designs.doc_rag.previews.omission - designs.full.previews.omission >= 0.25` | 0.3666 | not run |
| Reading documents at question time costs at least 4x more per explanation than reading them once into a graph. | `designs.doc_rag.explanations.cost_per_1k >= 4 * designs.full.explanations.cost_per_1k` | 22.07 | not run |
| The full system names the true driver (or correctly says there is none) for at least 85% of large moves. | `designs.full.explanations.driver_accuracy >= 0.85` | 0.895 | not run |
| Behind the checker, a fast writer model matches the balanced one on clean explanations within 2 points. | `routing.balanced_extract_fast_write.explanations.clean_share >= routing.balanced_checked.explanations.clean_share - 0.02` | 0.9096 | not run |
| The fast writer costs at most 10% of the balanced writer per output. | `routing.balanced_extract_fast_write.cost_per_1k <= 0.1 * routing.balanced_checked.cost_per_1k` | 0.166 | not run |
| A fast checked writer beats the frontier model without the checker by at least 10 points of clean explanations. | `routing.balanced_extract_fast_write.explanations.clean_share - routing.frontier_no_checker.explanations.clean_share >= 0.10` | 0.1603 | not run |
| The regression gate refuses to ship the frontier model without the claim checker. | `stream.changes.no_checker_frontier.ship == 0` | 0 | not run |
| The regression gate ships the cheaper writer because no error class rises. | `stream.changes.writer_fast.ship == 1` | 1 | not run |
| Fixes mined from reviewer decisions and analyst reports pass the gate on the days they were mined from. | `stream.fix_gate.ship == 1` | 1 | not run |
| On the second half of the window (not used for mining) the shipped fixes raise live-link precision by at least 1 point. | `stream.graph_end_of_b.shipped.precision - stream.graph_end_of_b.v1.precision >= 0.01` | 0.0272 | not run |
| Reflection improves raw extraction precision by 10+ points but adds at most 1 point once edges are verified. | `extraction_methods.reflect.verified.precision - extraction_methods.single.verified.precision <= 0.01` | 0.0024 | not run |
| The reflection pass does help an unverified graph (so the previous claim is not a broken method). | `extraction_methods.reflect.raw.precision - extraction_methods.single.raw.precision >= 0.10` | 0.1735 | not run |
| Ignoring when relationships ended adds at least 3 points of wrong connections to previews. | `ablations.no_temporal.previews.wrong_connection - designs.full.previews.wrong_connection >= 0.03` | 0.0533 | not run |
| Without the review queue for uncertain edges, previews get at least 1 point more wrong connections. | `ablations.no_review.previews.wrong_connection - designs.full.previews.wrong_connection >= 0.01` | 0.0266 | not run |
| Updating the graph from new documents only costs at least 100x less per day than re-reading the corpus daily. | `scale.naive_reextract_usd_per_day >= 100 * scale.incremental_usd_per_day` | 4.719 | not run |
| With the fast writer, 95% of explanations are ready within 2.5 seconds (simulated model latency plus code). | `routing.balanced_extract_fast_write.explanations.latency_p95_s <= 2.5` | 1.72 | not run |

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

# market-graph-grounding

**Explains why a stock moved, and who is exposed to an earnings report, from a financial knowledge graph that an LLM builds and code verifies.** Every relationship cites the sentence it came from; every sentence shipped to an investor is checked against the graph and the source data; regression evals track the four mistakes that cost an investment-research product its users' trust: hallucinations, wrong connections, omissions and financial-context errors.

Built as a portfolio project for the Reflexivity (formerly Toggle AI) *Applied ML Engineer, Knowledge Graph* role. Everything below runs on a **simulated** market with known truth (see [Limits](#limits)); no real company, filing or price appears in it.

## Results (held-out universe, run once)

| | Model alone | This repo |
|---|---:|---:|
| Outputs with none of the four error classes (explanations + previews) | 40.5% | **94.3%** |
| Explanations that invent a cause | 47.7% | **0.0%** |
| Large moves where the right driver is named (or "no single driver" correctly said) | 47.3% | **91.1%** |
| Live supply links that are right (LLM-built graph: 44.4%) | – | **96.8%** (recall 98.2%) |
| Writer cost per 1,000 outputs with a fast model behind the checker | – | **$0.17** (vs $2.64) |

24 of 24 pre-registered claims held on the held-out universe (lock: `claims_commit: 31934a0f1fb79d3895d56d8d1cb84d74fc6aaf4d; results_sha256_16: d30f2f8cb464bbc6`). Dev: 93.6% clean.

![Clean outputs by design](docs/charts/designs.svg)

### What the numbers say

1. **The graph and the checker fix different mistakes.** Verifying the graph cuts wrong connections in impact previews from 59.3% (graph built by the LLM, taken at face value) to 16.0%; it barely changes explanations, where the writer's own mistakes dominate. The claim checker cuts invented causes in explanations from 17.2% to 0.0%. You need both: 1.0% wrong connections and 0.0% invented causes with both in place.
2. **Put the money in checks, not in the biggest model.** A fast writer behind the claim checker ships 91.4% clean explanations at $0.17 per 1,000 outputs and 1.7 s p95 latency; the frontier model without the checker ships 78.8% at $8.34.
3. **A graph beats reading documents at question time.** Retrieving the reporter's latest documents misses suppliers that only *their* filings mention (36.3% of previews omit an exposed supplier, against 1.7%) and costs $22.79 per 1,000 explanations against $2.78.
4. **Expensive extraction is wasted once edges are verified.** Self-consistency (3×) and a reflection pass make the raw graph cleaner, but after verification every method lands within a point of single-pass precision at 1.7–3× the cost.
5. **The loop learns from reviewers and analysts.** Reviewer decisions and analyst link reports from the first half of the window taught the verifier new end-of-contract phrasings (“down our contract”, “renew our agreement”, “alternative supplier”) and a future-tense trap (“expect to begin”) and learned a customer's nickname (“Jadeite”); on the second half, live-link precision rose from 96.5% to 98.0% and preview wrong connections fell from 2.0% to 1.3% (-2.0 to +0.0 pts, 95% paired bootstrap; on its own that interval includes no change).

### All designs, same moves and same luck

| Design | Clean (all) | Explanations clean | Hallucination | Wrong connection | Omission | Financial context | Previews clean | Preview wrong connection | Cost / 1k explanations |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Model alone (headlines + memory) | 40.5% | 40.4% | 47.7% | 16.9% | 27.5% | 4.6% | 40.7% | 12.7% | $2.66 |
| Retrieve documents at question time | 56.3% | 60.6% | 19.5% | 7.6% | 22.5% | 4.3% | 52.0% | 17.7% | $22.79 |
| Graph built by the LLM, unverified | 46.4% | 69.2% | 17.5% | 8.6% | 11.3% | 6.3% | 23.3% | 59.3% | $2.71 |
| Verified graph, no claim checker | 71.6% | 69.5% | 17.2% | 8.3% | 10.9% | 6.0% | 73.7% | 16.0% | $2.71 |
| **Verified graph + claim checker (this repo)** | **94.3%** | 91.4% | 0.0% | 0.0% | 8.0% | 0.7% | 97.3% | 1.0% | $2.78 |

*Explanations* answer "why did this stock move?" for every abnormal move of 3.5% or more. *Previews* answer "who is exposed?" for every earnings report: suppliers ranked by the share of their revenue the reporter represents, then rivals. "Clean" means none of the four classes; an output can carry several.

One move, two designs (truth: a customer's results drove it). Model alone (mistakes: hallucination, wrong connection, omission):

> Gevik Power (GEVP) rose 5.1% on day 2.
> Chalmers Freight (CHAF), a customer of Gevik Power (GEVP), reported results on the day.

This repo:

> Gevik Power (GEVP) rose 5.1% on day 2.
> Tamarind Engineering (TAME), a customer that accounts for about 22% of Gevik Power (GEVP)'s revenue, reported Q3 FY2026 revenue of $17.4 billion, up 10% year on year, and EPS beat consensus by 10%.

### Which model where

![Quality against cost](docs/charts/routing.svg)

| Route | Explanations clean | Previews clean | Writer cost / 1k | One-off graph build | p95 latency |
|---|---:|---:|---:|---:|---:|
| Frontier model everywhere, no checker | 78.8% | 81.7% | $8.34 | $14.07 | 5.1 s |
| Balanced extractor + balanced writer + checker | 91.4% | 97.3% | $2.64 | $4.61 | 4.6 s |
| Balanced extractor + fast writer + checker | 91.4% | 97.3% | $0.17 | $4.61 | 1.7 s |
| Fast extractor + fast writer + checker | 91.1% | 96.3% | $0.17 | $0.26 | 1.7 s |
| Frontier extractor + fast writer + checker | 91.4% | 98.0% | $0.17 | $14.07 | 1.7 s |

Prices are assumed per-million-token list-price-like figures for three tiers, not quotes. The checker makes the writer's tier almost irrelevant to quality, so the cheap tier wins; the extractor's tier sets the graph build cost, a one-off.

### Extraction methods (inspired by single-pass / multi-pass / reflection modes in [FinReflectKG](https://arxiv.org/abs/2508.17906))

| Extraction method | Calls | Cost (corpus) | Raw precision | Raw recall | Verified precision | Verified recall |
|---|---:|---:|---:|---:|---:|---:|
| Single pass | 1,873 | $4.61 | 44.4% | 99.4% | 96.5% | 98.2% |
| Self-consistency (3 samples, majority) | 5,619 | $13.84 | 51.7% | 100.0% | 96.6% | 98.8% |
| Single pass + reflection call | 3,746 | $8.12 | 61.2% | 99.4% | 96.5% | 98.2% |

### What each graph safeguard is worth

| Full system without… | Live-link precision | Previews clean | Preview wrong connection | Explanations clean |
|---|---:|---:|---:|---:|
| (nothing removed) | 96.8% | 97.3% | 1.0% | 91.4% |
| …end dates (a link, once seen, lives forever) | 92.0% | 92.7% | 5.7% | 91.4% |
| …the namesake rule (trust the model's pick) | 93.6% | 95.0% | 1.0% | 91.4% |
| …the review queue (uncertain links rejected, unconfirmed ends ignored) | 91.1% | 91.3% | 5.0% | 91.1% |

### Production loop and regression gate

Over the first 30 trading days analysts opened 1,200 Knowledge Graph company pages and reported 7 wrong links; reviewers had confirmed 14 contract ends the lexicon could not and rejected 18 uncertain links. Fixes are mined from those labelled sentences (n-grams that never occur behind a live link nobody reported) and shipped only through the gate. Live links stale on the last day: 12 → 7.

Every change goes through the same gate: on the first-half regression set, no error class may rise by more than 1 point at the upper 95% bound of a paired bootstrap.

| Proposed change | Decision | Worst error-class rise (upper 95% bound) | Clean explanations | Writer cost / 1k (before → after) |
|---|---|---:|---:|---:|
| Fast writer model | **ship** | hallucination +0.0 pts | 92.5% | $2.77 → $0.17 |
| Terser writer prompt | **ship** | hallucination +0.0 pts | 92.5% | $2.77 → $2.38 |
| Fast extractor model | **block** | omission +1.1 pts | 92.5% | $2.77 → $2.77 |
| Frontier writer, claim checker removed | **block** | wrong connection +11.4 pts | 79.8% | $2.77 → $9.03 |

### Scale

| | |
|---|---:|
| Initial graph build (1,873 documents, 11,338 sentences) | $3.39 of model calls |
| Daily update (new filings, calls and notices only) | $0.020 per day, against $4.61 to re-read the corpus |
| Daily graph rebuild from cached verifications (code only) | 14 ms |
| Driver ranking + claim check per output (code only) | 3.2 ms |
| Reviews used (300 companies, 403 true links) | 73 |

Claim checker on explanations: failures by reason cause not in evidence: 52, number: 16, relation not in graph: 25; across both products 83 sentences redrafted, 79 dropped, 45 omissions repaired from the evidence without a model call.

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

300 fictional companies in ten sectors, 403 supply links (some ending or starting in the window), 30 companies sharing a short name with another, nicknames the alias table does not know, 1,873 documents (11,338 sentences) with the traps analysts meet in real filings: denials ("is not a customer"), early talks, future tense ("we expect to begin shipments"), ended contracts in several phrasings, rival co-mentions, partnerships with no direction. Over 60 trading days each company reports once; abnormal returns are sums of named causes (own results, customers' results scaled by revenue share, theme shocks, unreported news, noise), so the true driver of each of the 302 large moves is known. The data vendor's earnings records carry a 1.2% error rate (unit scaling, calendar-for-fiscal period). The simulated LLM makes keyed mistakes at configurable rates (60% systematic); stronger tiers make a subset of a weaker tier's mistakes.

## Pre-registered claims

Written after the dev run, committed, then checked once on a different universe. `mgg heldout` refuses a second run.

| Claim | Check | Dev | Held-out |
|---|---|---:|---:|
| The full system ships far more clean outputs (explanations and previews pooled) than the model alone. | `designs.full.clean_share - designs.llm_only.clean_share >= 0.40` | 0.5443 | ✅ 0.5382 |
| At least 88% of everything the full system ships has none of the four error classes. | `designs.full.clean_share >= 0.88` | 0.9362 | ✅ 0.9435 |
| Hallucinated causes in shipped explanations stay at or below 2%. | `designs.full.explanations.hallucination <= 0.02` | 0.0058 | ✅ 0 |
| The claim checker, not the graph, is what removes invented causes from explanations. | `designs.graph_verified.explanations.hallucination - designs.full.explanations.hallucination >= 0.12` | 0.1866 | ✅ 0.1722 |
| Verifying edges cuts wrong connections in impact previews by at least 30 points against a raw LLM-built graph. | `designs.graph_raw.previews.wrong_connection - designs.graph_verified.previews.wrong_connection >= 0.30` | 0.42 | ✅ 0.4333 |
| Shipped impact previews have a wrong connection in at most 6% of cases. | `designs.full.previews.wrong_connection <= 0.06` | 0.0267 | ✅ 0.01 |
| Live supply links in the verified graph are at least 93% correct on the last day. | `graph.verified.precision >= 0.93` | 0.9612 | ✅ 0.9682 |
| Verification does not buy precision by dropping true links. | `graph.verified.recall >= graph.raw.recall - 0.02` | 0.9747 | ✅ 0.9824 |
| Previews built from the graph omit far fewer exposed suppliers than retrieving the reporter's own documents. | `designs.doc_rag.previews.omission - designs.full.previews.omission >= 0.25` | 0.3666 | ✅ 0.3466 |
| Reading documents at question time costs at least 4x more per explanation than reading them once into a graph. | `designs.doc_rag.explanations.cost_per_1k >= 4 * designs.full.explanations.cost_per_1k` | 22.07 | ✅ 22.79 |
| The full system names the true driver (or correctly says there is none) for at least 85% of large moves. | `designs.full.explanations.driver_accuracy >= 0.85` | 0.895 | ✅ 0.9106 |
| Behind the checker, a fast writer model matches the balanced one on clean explanations within 2 points. | `routing.balanced_extract_fast_write.explanations.clean_share >= routing.balanced_checked.explanations.clean_share - 0.02` | 0.9096 | ✅ 0.9139 |
| The fast writer costs at most 10% of the balanced writer per output. | `routing.balanced_extract_fast_write.cost_per_1k <= 0.1 * routing.balanced_checked.cost_per_1k` | 0.166 | ✅ 0.165 |
| A fast checked writer beats the frontier model without the checker by at least 10 points of clean explanations. | `routing.balanced_extract_fast_write.explanations.clean_share - routing.frontier_no_checker.explanations.clean_share >= 0.10` | 0.1603 | ✅ 0.1258 |
| The regression gate refuses to ship the frontier model without the claim checker. | `stream.changes.no_checker_frontier.ship == 0` | 0 | ✅ 0 |
| The regression gate ships the cheaper writer because no error class rises. | `stream.changes.writer_fast.ship == 1` | 1 | ✅ 1 |
| Fixes mined from reviewer decisions and analyst reports pass the gate on the days they were mined from. | `stream.fix_gate.ship == 1` | 1 | ✅ 1 |
| On the second half of the window (not used for mining) the shipped fixes raise live-link precision by at least 1 point. | `stream.graph_end_of_b.shipped.precision - stream.graph_end_of_b.v1.precision >= 0.01` | 0.0272 | ✅ 0.0141 |
| Reflection improves raw extraction precision by 10+ points but adds at most 1 point once edges are verified. | `extraction_methods.reflect.verified.precision - extraction_methods.single.verified.precision <= 0.01` | 0.0024 | ✅ 0 |
| The reflection pass does help an unverified graph (so the previous claim is not a broken method). | `extraction_methods.reflect.raw.precision - extraction_methods.single.raw.precision >= 0.10` | 0.1735 | ✅ 0.1676 |
| Ignoring when relationships ended adds at least 3 points of wrong connections to previews. | `ablations.no_temporal.previews.wrong_connection - designs.full.previews.wrong_connection >= 0.03` | 0.0533 | ✅ 0.0467 |
| Without the review queue for uncertain edges, previews get at least 1 point more wrong connections. | `ablations.no_review.previews.wrong_connection - designs.full.previews.wrong_connection >= 0.01` | 0.0266 | ✅ 0.04 |
| Updating the graph from new documents only costs at least 100x less per day than re-reading the corpus daily. | `scale.naive_reextract_usd_per_day >= 100 * scale.incremental_usd_per_day` | 4.719 | ✅ 4.609 |
| With the fast writer, 95% of explanations are ready within 2.5 seconds (simulated model latency plus code). | `routing.balanced_extract_fast_write.explanations.latency_p95_s <= 2.5` | 1.72 | ✅ 1.72 |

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

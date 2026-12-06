# Foreman: vertical procurement agents for Amber

Kaya AI Grand Challenge, **Track 03: Vertical Agents**. A suite of eight procurement specialists,
six of which hand work to each other, plus a conductor that runs them as one workflow and stops for
a person before the one step that cannot be undone (the award).

Every specialist is callable by another agent (MCP server or HTTP API), takes structured input,
returns the same structured envelope, cites a document and line for every claim, gives a confidence
score, and hands the decision to a person when it is not sure. Nothing is invented: a vendor,
product, price or source that is not in the supplied files cannot appear in an answer.

> All sample data in this repo is **synthetic** (see "Data" below). Vendor and product names are fictional.

## Run it (Python 3.10+, no packages to install)

```bash
python -m foreman serve            # dashboard at http://127.0.0.1:8765
python -m foreman run alpha --fresh && python -m foreman show alpha
python -m foreman mcp              # MCP server on stdio, for Amber or any MCP client
python -m unittest discover -s tests -v    # all tests, no network needed
python examples/agent_calls_foreman.py     # another agent calling the suite over MCP
```

It works fully offline. No network, no API key, no GPU, no model download.

MCP client config:

```json
{"mcpServers": {"foreman": {"command": "python", "args": ["-m", "foreman", "mcp"], "cwd": "/path/to/foreman"}}}
```

## The eight specialists

Six run as one workflow (below). Two more, `schedule_risk` and `vendor_discovery`, are callable on
their own through the same envelope, MCP and HTTP surfaces.

| Specialist | Job | Cites |
|---|---|---|
| `spec_compliance` | Checks a submittal against the spec line by line: comply / deviate / missing / unclear. Converts units (kA to A, weeks to months). Surfaces supplier-declared exceptions. | spec line + submittal line, quoted |
| `bid_leveling` | Maps every bid onto one scope list, finds excluded and silently missing scope, prices each gap **only** from other bids' own prices, flags escalation, freight, short validity, down payment, no liquidated damages, lead time that starts after approval. Recommends an award. | bid line, quoted |
| `lead_time` | p10 / p50 / p90 range for a category from purchase history, recent orders weighted more, drivers (vendor, trend). Refuses with fewer than 6 records. | history rows |
| `delivery_risk` | Probability each open PO lands after its need-on-site date, from the vendor's own past slip. Falls back to all-vendor history and says so. Includes the pending award as a hypothetical PO. | PO row + schedule row + history rows |
| `vendor_prequal` | Pass / flag / fail scorecard (licence, EMR, insurance, tenure, financials, litigation) with an editable policy. No evidence means `unknown`, never `pass`. | each criterion's evidence source |
| `product_discovery` | Finds equivalents for a spec in a supplied catalogue, explains each shortfall. Only catalogue rows can be returned. | catalogue row + spec line |
| `schedule_risk` | Which late POs actually move the project end date: critical path over the task network, p50/p90 scenarios plus a seeded Monte Carlo over each vendor's own slip history. | task, PO and history rows |
| `vendor_discovery` | Finds real companies on the public web, with evidence: only pages actually fetched, verbatim quotes checked against the page text, URL + status + fetch time + SHA-256 carried. A lead list, not a verified supplier list; always asks a person to verify. | fetched page, quoted |

### Shared envelope (`foreman.v1`)

```json
{
  "schema": "foreman.v1", "agent": "bid_leveling",
  "status": "ok | needs_human", "confidence": 0.75,
  "result": { "...agent specific..." },
  "findings": [{"id": "GAP-VOL-S4", "claim": "...", "status": "gap", "confidence": 0.9,
                "sources": [{"doc": "bids/Voltara.txt", "locator": "line 6", "quote": "Delivery: 38 weeks FOB factory"}]}],
  "handoff": {"required": true, "reasons": ["..."]},
  "run": {"latency_ms": 3, "models": [], "cost_usd": 0.0}
}
```

A finding with no source is **withheld** by the schema layer and forces `needs_human`. A test checks this.
Because the envelope is the same everywhere, the output of one specialist is the input of the next:
`vendor_prequal` and `spec_compliance` results feed `bid_leveling`; its recommendation feeds `lead_time`
and `delivery_risk`; a not-clean recommendation triggers `product_discovery`.

## The conductor

`python -m foreman run alpha` runs: prequal, compliance, leveling, lead time, delivery risk, discovery
(only when needed), memo. Then it opens the **award gate** and waits.

* **Logs every action**: `runs/<dataset>/actions.jsonl` (each step, each specialist call, each gate event).
* **Restart safe**: each step stores a hash of its inputs. A re-run skips finished steps with the same inputs, so nothing is done twice. `python -m foreman run alpha --fresh --crash-after leveling`, then `python -m foreman run alpha`, shows it.
* **Asks before the irreversible**: approving the award only drafts a notice. Foreman never sends anything itself.

## What the sample run shows (Alpha, 480 V switchboard)

* The cheapest bid (Northgrid, 477,500) is out: its submittal has 50 kA against a 65 kA spec, aluminum bus against tin-plated copper, 12 months warranty against 24, and its price validity ended 2026-12-02.
* Voltara looks like 468,500 but excludes freight and commissioning and never mentions training. Priced from the other two bids' numbers, it levels to 515,000 and still wins against Calder (544,500).
* Calder is not hidden: it carries escalation, no liquidated damages, and a lead time that starts after submittal approval.
* History says Voltara runs 38.7 weeks typically and 44.7 at p90, so p90 arrival (2027-10-16) is after the 2027-09-15 need-by date, although the quote says 38 weeks. The award itself shows a 75% chance of being late.
* Voltara's pre-qualification has no financial evidence, so the agent says `unknown` and asks a person. Its submittal has no warranty line, so it is `missing`, not assumed.
* Existing transformer POs are flagged high risk. Backup products come from the catalogue, with shortfalls spelled out.

The **Bravo** dataset (generator set, different spec labels, different units such as dBA) runs on the same code to show the specialists are not tuned to one example.

## Input formats (plain text, so any tool can produce them)

* Spec and submittal: one `label: value` per line. Prefixes like `2.1.B.` are ignored. `minimum`, `not more than`, `up to`, `or greater` set the comparison.
* Bid: `Vendor:`, `Date:`, `Validity:`, `Delivery:`, `Payment:`, then `SCOPE INCLUDED` (`description | qty | amount`), `EXCLUSIONS`, `QUALIFICATIONS`.
* History, schedule, POs, catalogue: CSV (columns documented in each module's docstring).
* Vendor dossier: JSON, each field carrying its own `source`.

Examples are in `data/alpha/` and `data/bravo/`.

## Models, cost and speed

* **Models used: none by default.** Every judgement is deterministic and source-cited, so it runs on a laptop with no cloud and no GPU. That also covers the *private deployment* idea: nothing leaves the machine.
* **Cost per run: $0.** **Speed:** the full 6-specialist Alpha workflow takes about 40 ms on a laptop CPU (measured), each specialist between 0 and 8 ms.
* **Optional:** set `FOREMAN_LLM_URL` (any OpenAI-compatible endpoint, for example a local Ollama) and the memo gets a short plain-English narrative. The model only rewrites the finished memo, is stored in a separate `narrative` field, and cannot change numbers, vendors or findings. Tested against a mock OpenAI-style server (the narrative changes nothing else, and an unreachable model falls back silently). **Not** tested against a real model yet.

## Calling the suite from another agent (MCP)

`python -m foreman mcp` is an MCP server over stdio. It was checked against the **official MCP Python SDK** client (mcp 1.30.0 and 2.3.0): initialize with version negotiation, `tools/list` (every tool has a JSON schema and read-only/open-world annotations), `tools/call` with structured results, missing arguments returned as `isError: true` results, and an unknown tool returned as a JSON-RPC `-32602` error. It was not run inside a particular host application (Claude Desktop, an IDE); only the SDK client and a raw stdio client were used. Tests: `tests/test_extensions.py` (`McpWireTests`) drives the real process.

Two runnable examples, both calling the suite as an outside agent would:

* `python examples/agent_calls_foreman.py` uses only the standard library (raw JSON-RPC over stdio).
* `python examples/mcp_sdk_client.py` uses the official SDK (`pip install mcp`).

Sample output of the first (real run, Alpha data):

```
server: foreman-procurement-specialists | protocol: 2025-06-18
spec_compliance -> verdict reject_or_resubmit, status ok, confidence 0.95
  DEVIATES: Short-circuit withstand rating: deviate, submittal 50 kA is below minimum 65 kA | source: spec line 9
schedule_risk -> chance of missing 2027-12-15: 25%; top PO: PO-NEW
bad call -> missing required argument(s): spec_text, submittal_text | isError: True
```

Minimal call from any client: `tools/call` with `{"name": "spec_compliance", "arguments": {"spec_text": "...", "submittal_text": "..."}}` returns the `foreman.v1` envelope in `structuredContent`.

## Web vendor discovery (`vendor_discovery`, web-sourced)

Finds real companies on the public web for a spec's key terms, for example `["switchboard", "UL 891", "NEMA 3R"]`. It is the only specialist that touches the internet, and its output is a **lead list, not a verified supplier list**.

* A company appears only if a page was fetched in that call. The record has the URL, HTTP status, fetch time and a SHA-256 of the text read.
* Every claim is a quote taken from that text, and the code checks the quote is a verbatim substring before returning it. Footer boilerplate (copyright lines) is not used as evidence.
* The company name is whatever the page calls itself (`name_as_shown_on_page`). Nothing is added from model memory.
* Ranking is a printed formula over evidence found (`score_formula` in the result), not an opinion.
* Marketplaces, directories, certifiers and social sites are listed under `excluded`; unfetchable pages and pages without the terms under `skipped`. robots.txt is respected. PDFs are skipped (HTML only).
* It always hands off to a person: a web page shows what a company says, not that it is licensed or can deliver. The same company can appear under two domains (the live run has one such pair); a person merges them.
* Search is best effort: DuckDuckGo HTML, then Bing HTML, no API key. Both rate-limit automated use. In the build sandbox both were blocked or returned junk, so the committed live run passes URLs (`urls`) that came from two public web searches made by the operator; the specialist then fetched every page itself. If search fails and no URLs are given, it returns no vendors and says so.

Committed real run (2026-12-06): `docs/runs/discovery_live/switchboard_2026-12-06.json`, 18 URLs in, 12 candidate companies out with quotes, 5 PDFs skipped. Re-running later gives different pages. Tests use fake search and fetch functions, so they do not need the network.

## Schedule-driven delivery risk (`schedule_risk`)

`delivery_risk` asks whether one PO misses its own date. `schedule_risk` reads the task network (`tasks.csv`: duration, predecessors, which PO a task waits for) and asks which POs actually move the project finish. It runs a critical-path pass, three fixed scenarios (promised, p50 slip, p90 slip), and a seeded Monte Carlo (2000 runs) that draws each PO's slip from that vendor's own history. Output: finish p10/p50/p90, chance of missing the deadline, the critical chain, each PO's criticality (share of runs on the chain) and the project delay if that PO alone slips to p90. Every finding cites task rows, PO rows and history rows.

Alpha example (`data/alpha/tasks.csv`, synthetic): with the pending Voltara award as a PO, the switchboard is on the critical chain in 100% of runs, a p90 slip on it alone moves the end date 37 days, and the chance of missing 2027-12-15 is 25%. Assumptions stated in the output: fixed task durations, independent slips, small history.

## Optional local open-weight extraction (`doc_extract`)

`foreman/extract_llm.py` turns a messy document (an email, call notes) into the `label: value` lines the deterministic specialists read, using a local model behind any OpenAI-compatible endpoint (llama.cpp `llama-server`, Ollama). The model is not trusted: each extracted item must carry a quote that appears **verbatim** in the source, and every word and number in its value must appear in that quote. Items that fail are returned as `rejected` with the reason and are never used. So a weak model costs recall, not correctness. Comply/deviate, leveling and risk stay deterministic. No model configured or a failed call means an empty extraction and a human handoff.

Measured here on 4 hand-written messy documents (`evals/extract_docs/`, 26 expected facts, plus one trap fact, ground truth written by hand, very small sample), on a 2 vCPU / 2 GB CPU-only sandbox with llama.cpp and 4-bit GGUF models. Raw results: `evals/extract_eval_*.json`, script `evals/extract_eval.py`.

| Model | Facts found | Accepted / rejected items | Latency per document | Tokens (4 docs) | Cost |
|---|---|---|---|---|---|
| Qwen2.5-0.5B-Instruct Q4_K_M | 0 of 26 | 2 / 14 | 6.8 s | 855 in, 572 out | $0 (local) |
| Qwen2.5-1.5B-Instruct Q4_K_M | 16 of 26 (62%) | 21 / 3 | 17.6 s | 1099 in, 900 out | $0 (local) |

Reading it: the 0.5B model is too weak, and the quote check rejected nearly everything it produced instead of letting it through. The 1.5B model finds about 6 in 10 facts. One trap: in the switchboard email the 1.5B model returned a correct quote for "can extend it to 24 months for a fee" but labelled it `Warranty extension`, which is accurate, yet a downstream label matcher could confuse it with the Warranty requirement, so a person should spot-check extracted facts (the envelope says so). Larger models (7B and up, for example via Ollama) were **not** run here: the sandbox could not hold them. The cost of a local model is the machine time shown, not a fee. The memo narrative feature (above) was not run against these real models.

## A non-electrical example: 250 clinical laptops (`data/charlie`)

Synthetic spec, three bids, submittals, dossiers, history, schedule and catalogue for a laptop fleet (`python -m foreman run charlie --fresh`; run log in `docs/runs/charlie`). Units here are GB, TB, hours, inches and kg. Result on the unchanged workflow: Brisa recommended at 367,750 leveled; Aster fails on 8 GB memory (spec minimum 16) and a 12 month warranty; Corvid fails on weight (1.6 kg vs 1.5 maximum); Brisa excludes freight and never mentions imaging, which leveling prices from the other bids.

What it took, honestly: the first run, with no changes, handed 5 of 10 spec lines to a person as `unclear` or `missing` because the vocabulary did not know "RAM" means memory or "SSD" means storage, and GB and hours were not units. We added those words to `foreman/common.py` and then the run matched all lines. The example also exposed a real bug: a threshold with no unit (`Processor cores: minimum 8` against `10`) was reported as a deviation. It now compares bare numbers numerically (test added). So the engine is not electrical-only, but a new family does need its vocabulary added, and this one is synthetic, not a real tender.

## Honest limits

* Parsing expects `label: value` text and the bid layout above. PDFs are converted by `foreman/ingest.py` (see the eval section for how well); scanned PDFs are not read. A messy layout becomes `unclear` or `missing` and goes to a person, it is not guessed.
* Label matching uses a small domain vocabulary (short-circuit rating, ampacity, enclosure, and so on) plus token overlap. A new product family may need more vocabulary in `foreman/common.py`.
* Lead-time and delay ranges are empirical quantiles of the supplied history, not a forecasting model.
* `product_discovery` searches a catalogue you supply. `vendor_discovery` reads the open web but only produces leads for a person to verify; it skips PDFs and depends on a search engine that may block automated use.
* No live ERP, email or project-software connectors. The award notice is a draft.

## Data

`data/generate_sample_data.py` writes the CSV and JSON files with a fixed random seed. Vendors, products,
licence numbers, dates and prices are invented for testing and are **not** market data. The text files
(specs, bids, submittals) were written by hand for this demo and are marked synthetic. Real deployments
replace them with the buyer's own purchase history, schedule and vendor records.

## Layout

```
foreman/            specialists, shared schema, workflow, MCP server, HTTP server, CLI
dashboard/          single-file web UI (no build step, no CDN)
data/               synthetic sample projects (alpha, bravo)
tests/              units, no built-in answers, sources, restart, gate, MCP wire protocol, discovery, schedule risk, extraction check
examples/           another agent calling the suite over MCP (stdlib and official SDK)
docs/               pitch deck and screenshots
```

## Confidence and calibration
See [docs/CONFIDENCE.md](docs/CONFIDENCE.md): every rule that sets a confidence number, and a walk-forward calibration check for lead time (`evals/lead_time_backtest.py`). Result is mixed and reported as is: about right on one sample dataset, too narrow on the one with lengthening lead times.

## Sample run logs
`docs/runs/alpha` and `docs/runs/bravo` hold the real action log (`actions.jsonl`) and final state from running `python -m foreman run <dataset> --fresh` on the synthetic data.

## Real documents: PDF ingestion and measured accuracy

`python -m foreman ingest FILE.pdf --kind spec|datasheet|bid` turns a PDF into the plain text the specialists read, and `python -m foreman check-docs SPEC.pdf DATASHEET.pdf` runs spec compliance on two PDFs. It uses `pdftotext -layout` when present, with a pure-Python fallback that only handles Flate-compressed text streams. Scanned PDFs return a warning and go to a person. Ingestion handles dot leaders, column tables, wrapped lines, repeated headers and footers, and prose requirements. `foreman/spec_compliance.py` got small optional parameters so the ingested labels are only compared with datasheet lines of the same label.

**Eval set.** 15 public documents, listed by URL and SHA-256 in `evals/data/manifest.json` (not committed; `python evals/fetch.py` downloads and verifies them). 10 spec/datasheet pairs (70 requirement items) and 6 bid cases (9 scope items each, 54 items). Gold labels are in `evals/data/gold.json`. Run `python evals/run_eval.py`.

* Dev split: switchboard specs (Northwestern, Texas State) with Siemens RapidSBx, Noark MxS and Modular UL891 sheets; bids Myers/Banning, Quinn/Banning, Polarity/Holland. Rules were adjusted using these.
* Held-out split: generator specs (Northwestern, Texas State) with Generac SD175 and MD1000 sheets; bids WPI/Webb County, Cummins/Holland, Cummins/Ecorse. No rule was adjusted after looking at held-out results. Disclosure: held-out was run once before tuning (`evals/results_v0_before_tuning.json`) and again after tuning on dev.
* Gold labels come from one annotator (AI-assisted), written before the held-out run. N is small. Treat the numbers as a rough guide, not a benchmark.
* "raw" feeds `pdftotext` output straight to the specialist with no ingestion, to show what the ingestion layer adds.

| Specialist | Mode | Split | Gold items | Finding class | Precision | Recall | TP / FP / FN | Status accuracy |
|---|---|---|---|---|---|---|---|---|
| spec_compliance | pipeline | dev | 48 | deviate | 1.00 | 0.60 | 3 / 0 / 2 | 32 / 42 |
|  |  |  |  | missing | 0.84 | 0.70 | 16 / 3 / 7 |  |
| spec_compliance | pipeline | heldout | 22 | deviate | 0.00 | 0.00 | 0 / 3 / 4 | 0 / 19 |
|  |  |  |  | missing | 0.00 | 0.00 | 0 / 5 / 4 |  |
| spec_compliance | pipeline | all | 70 | deviate | 0.50 | 0.33 | 3 / 3 / 6 | 32 / 61 |
|  |  |  |  | missing | 0.67 | 0.59 | 16 / 8 / 11 |  |
| spec_compliance | raw | dev | 48 | deviate | 0.00 | 0.00 | 0 / 2 / 5 | 3 / 42 |
|  |  |  |  | missing | 0.01 | 0.13 | 3 / 422 / 20 |  |
| spec_compliance | raw | heldout | 22 | deviate | n/a | 0.00 | 0 / 0 / 4 | 0 / 19 |
|  |  |  |  | missing | 0.00 | 0.00 | 0 / 388 / 4 |  |
| spec_compliance | raw | all | 70 | deviate | 0.00 | 0.00 | 0 / 2 / 9 | 3 / 61 |
|  |  |  |  | missing | 0.00 | 0.11 | 3 / 810 / 24 |  |
| bid_leveling | pipeline | dev | 27 | excluded | 0.50 | 0.88 | 7 / 7 / 1 | 17 / 27 |
|  |  |  |  | not_addressed | 0.75 | 1.00 | 9 / 3 / 0 |  |
| bid_leveling | pipeline | heldout | 27 | excluded | 0.75 | 1.00 | 15 / 5 / 0 | 20 / 27 |
|  |  |  |  | not_addressed | 0.71 | 1.00 | 5 / 2 / 0 |  |
| bid_leveling | pipeline | all | 54 | excluded | 0.65 | 0.96 | 22 / 12 / 1 | 37 / 54 |
|  |  |  |  | not_addressed | 0.74 | 1.00 | 14 / 5 / 0 |  |
| bid_leveling | raw | dev | 27 | excluded | n/a | 0.00 | 0 / 0 / 8 | 9 / 27 |
|  |  |  |  | not_addressed | 0.33 | 1.00 | 9 / 18 / 0 |  |
| bid_leveling | raw | heldout | 27 | excluded | 0.71 | 0.33 | 5 / 2 / 10 | 10 / 27 |
|  |  |  |  | not_addressed | 0.25 | 1.00 | 5 / 15 / 0 |  |
| bid_leveling | raw | all | 54 | excluded | 0.71 | 0.22 | 5 / 2 / 18 | 19 / 54 |
|  |  |  |  | not_addressed | 0.30 | 1.00 | 14 / 33 / 0 |  |

Reading the table: the dev numbers are partly tuned, so they are optimistic. The held-out spec numbers are poor: the attribute vocabulary was built for switchboards and does not cover generator terms (table rows with a unit column, frequency regulation, manufacturer lists, THD, NFPA wording), and the specialist hands most of those items to a person as `missing` or `unclear` rather than guessing. Bid exclusion recall is high but precision is mid (about 0.5 to 0.75): merged text blocks from multi-column proposals make some included scope look excluded. Both are known limits.

## Vocabulary, not answers
The specialists use domain vocabulary (scope items, spec clauses, lead-time categories). That vocabulary is how they read documents. It is not a table of answers: results come from the files you give it, and with no evidence they hand off instead of guessing. Shown on a synthetic laptop spec (see above), where new vocabulary had to be added; not yet on a real non-electrical tender.

## Not done yet
Better held-out accuracy on non-switchboard documents and a larger, multi-annotator eval set; running the MCP server inside a real host application; extraction with a model larger than 1.5B; PDF support in vendor discovery.

CI: the workflow is in `docs/ci.yml.example` (copy to `.github/workflows/ci.yml`); it was not pushed as a workflow because the push token has no `workflow` scope. Locally: `python -W error::ResourceWarning -m unittest discover -s tests` passes.

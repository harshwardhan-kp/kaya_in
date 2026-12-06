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
  "findings": [{"id": "GAP-VOL-S5", "claim": "Voltara excludes site commissioning (S5)", "status": "gap", "confidence": 0.9,
                "sources": [{"doc": "bids/Voltara.txt", "locator": "line 16", "quote": "- Field testing and commissioning by others"}]}],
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
* History says Voltara runs 38.7 weeks typically and 46.2 at p90, so p90 arrival (2027-10-26) is after the 2027-09-15 need-by date, although the quote says 38 weeks. The award itself shows a 75% chance of being late.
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

`python -m foreman mcp` is an MCP server over stdio. It was checked against the **official MCP Python SDK** client (mcp 1.30.0 and 2.3.0) and the **official MCP Inspector** (`@modelcontextprotocol/inspector`, CLI mode): initialize with version negotiation, `tools/list` (every tool has a JSON schema and read-only/open-world annotations), `tools/call` with structured results (the Inspector call to `spec_compliance` returns the full `foreman.v1` envelope in `structuredContent`), missing arguments returned as `isError: true` results, and an unknown tool returned as a JSON-RPC `-32602` error. It was not run inside a particular host application (Claude Desktop, an IDE); the SDK client, a raw stdio client and the Inspector were used. Tests: `tests/test_extensions.py` (`McpWireTests`) drives the real process.

Two runnable examples, both calling the suite as an outside agent would:

* `python examples/agent_calls_foreman.py` uses only the standard library (raw JSON-RPC over stdio).
* `python examples/mcp_sdk_client.py` uses the official SDK (`pip install mcp`).

Sample output of the first (real run, Alpha data):

```
server: foreman-procurement-specialists | protocol: 2025-06-18
tools: ['spec_compliance', 'bid_leveling', 'delivery_risk', 'lead_time', 'vendor_prequal', 'product_discovery', 'vendor_discovery', 'document_ingest', 'document_check', 'schedule_risk', 'run_procurement_workflow']

spec_compliance -> verdict reject_or_resubmit, status ok, confidence 0.95
  DEVIATES: Short-circuit withstand rating: deviate, submittal 50 kA is below minimum 65 kA | source: spec line 9
  DEVIATES: Bus material: deviate, submittal states 'Aluminum', spec requires 'tin-plated copper' | source: spec line 13
  DEVIATES: Revenue metering: deviate, submittal states 'ANSI C12.20 Class 0.5', which conflicts with required 'ANSI C12.20 Class 0.2' | source: spec line 15
  DEVIATES: Warranty: deviate, submittal 12 months is below minimum 24 months | source: spec line 19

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
| Qwen2.5-1.5B-Instruct Q4_K_M (current prompt, two identical runs) | 18 and 21 of 26 (69% and 81%) | 22 / 7 (run 2) | 21.8 and 23.9 s | 1675 in, 1244 out (run 2) | $0 (local) |

Reading it: the 0.5B model is too weak, and the quote check rejected nearly everything it produced instead of letting it through. The 1.5B model finds 7 to 8 in 10 facts; two identical runs gave 69% and 81%, so local llama.cpp output is not reproducible run to run. The prompt was tuned on these same 4 documents, so the numbers are optimistic. No trap value was accepted in the runs. Facts that are conditional (extension, upgrade, for a fee) are kept but never used as the offered value. One trap: in the switchboard email the 1.5B model returned a correct quote for "can extend it to 24 months for a fee" but labelled it `Warranty extension`, which is accurate, yet a downstream label matcher could confuse it with the Warranty requirement, so a person should spot-check extracted facts (the envelope says so). Larger models (7B and up, for example via Ollama) were **not** run here: the sandbox could not hold them. The cost of a local model is the machine time shown, not a fee. The memo narrative feature (above) was not run against these real models.

## A non-electrical example: 250 clinical laptops (`data/charlie`)

Synthetic spec, three bids, submittals, dossiers, history, schedule and catalogue for a laptop fleet (`python -m foreman run charlie --fresh`; run log in `docs/runs/charlie`). Units here are GB, TB, hours, inches and kg. Result on the unchanged workflow: Brisa recommended at 367,750 leveled; Aster fails on 8 GB memory (spec minimum 16) and a 12 month warranty; Corvid fails on weight (1.6 kg vs 1.5 maximum); Brisa excludes freight and never mentions imaging, which leveling prices from the other bids.

**Measured on real public documents** (details and caveats in the last section; table in `evals/results.md`): the vocabulary-free spec check got 7 of 23 status-correct on the first true held-out set and 11 of 23 on a second, and found no deviations; bid scope extraction got 15 of 27 on second-set held-out quotes (41 of 54 on dev, before/after disclosed below). These are weak. Everything the numbers do not cover is handed to a person.

What it took, honestly: the first run, with no changes, handed 5 of 10 spec lines to a person as `unclear` or `missing` because the vocabulary did not know "RAM" means memory or "SSD" means storage, and GB and hours were not units. We added those words to `foreman/common.py` and then the run matched all lines. The example also exposed a real bug: a threshold with no unit (`Processor cores: minimum 8` against `10`) was reported as a deviation. It now compares bare numbers numerically (test added). So the engine is not electrical-only, but a new family does need its vocabulary added, and this one is synthetic, not a real tender.

## Honest limits

* Parsing expects `label: value` text and the bid layout above. PDFs are converted by `foreman/ingest.py` (see the eval section for how well); scanned PDFs are not read. A messy layout becomes `unclear` or `missing` and goes to a person, it is not guessed.
* Label matching uses a small domain vocabulary (short-circuit rating, ampacity, enclosure, and so on) plus token overlap. A new product family may need more vocabulary in `foreman/common.py`.
* Real-document accuracy ceiling, measured (see the eval section): the vocabulary-free spec check is status-correct on about 25 to 50% of labelled items depending on the split, finds almost no deviations and makes false deviate calls on new documents; bid scope reading is correct on about 55% of items on documents it was not tuned on. Treat every document result as a lead for a person to check. The optional `llm_compare` step is not measured.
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
  ingest.py         PDF to text, switchgear-vocabulary document path (round 1)
  align.py          vocabulary-free spec/datasheet matcher, PDF confidence cap
  llm_compare.py    opt-in model check for unclear rows (verbatim-quote guard)
  doc_tools.py      document_ingest / document_check tools (MCP and HTTP)
dashboard/          single-file web UI (no build step, no CDN)
data/               synthetic sample projects (alpha, bravo, charlie)
evals/              real-document eval: fetch.py (URL + SHA-256), run_eval.py, data/ (manifest, gold), results*.md/json
tests/              units, no built-in answers, sources, restart, gate, MCP wire protocol, discovery, schedule risk, extraction check, ingest/align
examples/           another agent calling the suite over MCP (stdlib and official SDK)
docs/               CONFIDENCE.md, pitch deck (deck/, pdf, pptx), screens/, runs/ (action logs), video/
site/               landing page source (React + Vite, build notes in site/README.md)
```

## Confidence and calibration
See [docs/CONFIDENCE.md](docs/CONFIDENCE.md): every rule that sets a confidence number, and a walk-forward calibration check for lead time (`evals/lead_time_backtest.py`). Result is mixed and reported as is: about right on one sample dataset, too narrow on the one with lengthening lead times.

## Sample run logs
`docs/runs/alpha` and `docs/runs/bravo` hold the real action log (`actions.jsonl`) and final state from running `python -m foreman run <dataset> --fresh` on the synthetic data.

## Real documents: PDF ingestion and measured accuracy

`python -m foreman ingest FILE.pdf --kind spec|datasheet|bid` turns a PDF into plain text. `python -m foreman check-docs SPEC.pdf DATASHEET.pdf` runs spec compliance on two PDFs in either of two modes:

* `generic` (default): `foreman/align.py`. No product vocabulary. It cuts each spec sentence into standard codes (UL 891, ASHRAE 15), numeric limits with units (minimum, maximum, exact; unit conversion), and content words, aligns it to the datasheet line that covers those words (IDF weighted), compares numbers, and looks codes up anywhere in the datasheet. If alignment confidence is low it says `unclear` (a person checks); it says `missing` only when nothing on the datasheet talks about the requirement. Each finding cites both documents.
* `switchgear`: the round-1 path in `foreman/ingest.py`, which maps lines onto a fixed switchboard attribute vocabulary. Good on switchboards, useless elsewhere.

PDF text comes from `pdftotext -layout` when present, with a pure-Python fallback for Flate-compressed text streams. Scanned PDFs return a warning and go to a person.
From MCP or HTTP, `foreman/doc_tools.py` takes inline text or base64 PDF bytes (`document_ingest`, `document_check`); wiring into the tool registry is owned by the MCP batch.

**Worked real-input example:** [docs/real_docs_demo.md](docs/real_docs_demo.md) runs three public PDF pairs (Northwestern switchboard spec against Siemens, Noark and Modular sheets) through the switchgear pipeline and prints each labelled item next to the hand label (`python evals/demo_real.py`). 19 of 27 labelled items agree. These are dev pairs, so this shows the path works on real PDFs, not that it generalises. Unmatched requirements come back as one grouped handoff to a person, not one finding per line.

**Eval set.** 39 public documents listed by URL and SHA-256 in `evals/data/manifest.json` (not committed; `python evals/fetch.py` downloads and verifies). Gold labels are in `evals/data/gold.json`; `python evals/run_eval.py` writes `evals/results.md` and `evals/results.json`, and the table below is copied from `results.md`. Four splits:

* **dev** (70 spec items, 6 bid cases, 54 bid items): switchboard specs (Northwestern, Texas State) against Siemens, Noark and Modular sheets; generator specs against Generac sheets; bids Myers/Banning, Quinn/Banning, Polarity/Holland, WPI/Webb, Cummins/Holland, Cummins/Ecorse. The code and rules were written and tuned against these. **The old "held-out" set (generator specs, last three bids) was contaminated** (seen in round 1, then used while tuning), so it was relabelled dev. Any older claim of a held-out score on it is withdrawn.
* **seen** (22 spec items): UH chiller spec with the Trane CenTraVac catalog; Texas State pump spec with Grundfos CR; Texas State transformer spec with the ERMCO brochure. I read these documents while labelling and fixed two matcher bugs after the first run (4 of 22 became 6 of 22; first run kept in `evals/results_round2_first_run.json`). Not a clean held-out set.
* **heldout** (23 spec items; the 2 bids with 18 items moved to `seen` below): chosen and labelled after the rules were frozen, run once, no change afterwards. UH boiler spec with the Lochinvar KHB110N sheet; UMB rooftop unit spec with the Carrier 48/50FE product data; UMB variable frequency drive spec with the ABB ACH580 catalog; two Energy Systems Southeast generator quotes (Stonecrest and Stone Mountain, Georgia, public agenda attachments). The two bids come from the same vendor and format, so they are not independent. Full output of the single run: `evals/results_round2_true_heldout.json`. After it I changed one thing in `align.py` (a finished sentence followed by a new capitalised line now starts a new statement; found by a tool user on tiny inline text, not by looking at held-out errors). The table below is from the re-run after that change; headline held-out numbers are the same (7 of 23, 5 of 18), unlabelled generic findings went from 78 to 77. I looked at the system output only after the run. The gold labels were written from grep checks of the documents, one annotator (AI-assisted), and are small in number: treat the numbers as a rough guide.

* **heldout2** (23 spec items in 3 new categories, 3 bids with 27 items): added later, labelled before any run, run once with the rules frozen (after the `heldout` fixes above). UH panelboards spec with the Square D NQ/NF/I-Line brochure; Northwestern air-handling-unit spec with the Trane Performance Climate Changer catalog; UH static UPS spec with the Vertiv Liebert APM brochure; bids from Total Energy Systems (Kohler, Dodgeville WI), IPS Power Systems (Kohler, Madeira Beach FL) and FM Power Systems (Westford MA), three different vendors and layouts. Output of the single run: `evals/results_round3_heldout2.json`. Scores: generic spec check 11 of 23 status-correct with 0 deviations found and 5 false deviate calls (gold has none), so **`deviate` is unreliable on new documents**; bid pipeline 13 of 27 scope items correct, excluded precision 0.60, recall 0.50.

**What the first held-out run (`heldout`) scored (generic mode, no vocabulary):** 7 of 23 spec items status-correct, 0 deviations found (0 of 0 gold deviations in this set, 3 wrong deviate calls), missing recall 6 of 14, 78 unlabelled findings in that first run. Bids (switchgear-vocabulary pipeline), first run: 5 of 18 scope items correct; excluded precision 0.20 and recall 0.33 (1 of 3). On dev the same bid pipeline got 37 of 54, so **the bid rules did not transfer to a different quote format** (see the bid change below). The vocabulary pipeline gets 0 of 23 on the new spec categories (it only knows switchboards). These are the real numbers; they are weak.

* "Precision (all findings)" counts every system finding with no gold label as a false positive. "Gold items only" counts only labelled items. Generic mode reads every requirement sentence, so most of its findings are unlabelled.
* `raw` feeds `pdftotext` output to the line-based specialist with no ingestion.

| Specialist | Mode | Split | Gold items | Finding class | Precision (all findings) | Precision (gold items only) | Recall | TP / FP / FN | Status accuracy |
|---|---|---|---|---|---|---|---|---|---|
| spec_compliance | pipeline | dev | 70 | deviate | 0.50 | 0.60 | 0.33 | 3 / 3 / 6 | 32 / 61 |
|  |  |  |  | missing | 0.67 | 0.80 | 0.59 | 16 / 8 / 11 |  |
| spec_compliance | pipeline | seen | 22 | deviate | n/a | n/a | 0.00 | 0 / 0 / 3 | 0 / 22 |
|  |  |  |  | missing | 0.00 | n/a | 0.00 | 0 / 2 / 9 |  |
| spec_compliance | pipeline | heldout | 23 | deviate | n/a | n/a | n/a | 0 / 0 / 0 | 0 / 23 |
|  |  |  |  | missing | 0.00 | n/a | 0.00 | 0 / 1 / 14 |  |
| spec_compliance | pipeline | heldout2 | 23 | deviate | n/a | n/a | n/a | 0 / 0 / 0 | 0 / 23 |
|  |  |  |  | missing | 0.00 | n/a | 0.00 | 0 / 3 / 12 |  |
| spec_compliance | pipeline | all | 138 | deviate | 0.50 | 0.60 | 0.25 | 3 / 3 / 9 | 32 / 129 |
|  |  |  |  | missing | 0.53 | 0.80 | 0.26 | 16 / 14 / 46 |  |
| spec_compliance | generic | dev | 70 | deviate | 0.00 | 0.00 | 0.00 | 0 / 3 / 9 | 12 / 61 |
|  |  |  |  | missing | 0.03 | 0.54 | 0.26 | 7 / 269 / 20 |  |
| spec_compliance | generic | seen | 22 | deviate | 0.00 | n/a | 0.00 | 0 / 2 / 3 | 6 / 22 |
|  |  |  |  | missing | 0.05 | 0.60 | 0.33 | 3 / 61 / 6 |  |
| spec_compliance | generic | heldout | 23 | deviate | 0.00 | n/a | n/a | 0 / 3 / 0 | 7 / 23 |
|  |  |  |  | missing | 0.07 | 0.60 | 0.43 | 6 / 79 / 8 |  |
| spec_compliance | generic | heldout2 | 23 | deviate | 0.00 | n/a | n/a | 0 / 5 / 0 | 11 / 23 |
|  |  |  |  | missing | 0.08 | 0.89 | 0.67 | 8 / 98 / 4 |  |
| spec_compliance | generic | all | 138 | deviate | 0.00 | 0.00 | 0.00 | 0 / 13 / 12 | 36 / 129 |
|  |  |  |  | missing | 0.05 | 0.65 | 0.39 | 24 / 507 / 38 |  |
| spec_compliance | raw | dev | 70 | deviate | 0.00 | n/a | 0.00 | 0 / 2 / 9 | 3 / 61 |
|  |  |  |  | missing | 0.00 | 0.19 | 0.11 | 3 / 810 / 24 |  |
| spec_compliance | raw | seen | 22 | deviate | 0.00 | n/a | 0.00 | 0 / 3 / 3 | 0 / 22 |
|  |  |  |  | missing | 0.00 | n/a | 0.00 | 0 / 167 / 9 |  |
| spec_compliance | raw | heldout | 23 | deviate | 0.00 | n/a | n/a | 0 / 15 / 0 | 0 / 23 |
|  |  |  |  | missing | 0.00 | n/a | 0.00 | 0 / 298 / 14 |  |
| spec_compliance | raw | heldout2 | 23 | deviate | 0.00 | n/a | n/a | 0 / 4 / 0 | 0 / 23 |
|  |  |  |  | missing | 0.00 | n/a | 0.00 | 0 / 274 / 12 |  |
| spec_compliance | raw | all | 138 | deviate | 0.00 | n/a | 0.00 | 0 / 24 / 12 | 3 / 129 |
|  |  |  |  | missing | 0.00 | 0.19 | 0.05 | 3 / 1549 / 59 |  |
| bid_leveling | pipeline | dev | 54 | excluded | 0.70 | 0.70 | 0.91 | 21 / 9 / 2 | 41 / 54 |
|  |  |  |  | not_addressed | 0.82 | 0.82 | 1.00 | 14 / 3 / 0 |  |
| bid_leveling | pipeline | seen | 18 | excluded | 0.25 | 0.25 | 0.33 | 1 / 3 / 2 | 11 / 18 |
|  |  |  |  | not_addressed | 0.50 | 0.50 | 1.00 | 4 / 4 / 0 |  |
| bid_leveling | pipeline | heldout | 0 | excluded | n/a | n/a | n/a | 0 / 0 / 0 | 0 / 0 |
|  |  |  |  | not_addressed | n/a | n/a | n/a | 0 / 0 / 0 |  |
| bid_leveling | pipeline | heldout2 | 27 | excluded | 0.60 | 0.60 | 0.50 | 3 / 2 / 3 | 15 / 27 |
|  |  |  |  | not_addressed | 0.50 | 0.50 | 1.00 | 10 / 10 / 0 |  |
| bid_leveling | pipeline | all | 99 | excluded | 0.64 | 0.64 | 0.78 | 25 / 14 / 7 | 67 / 99 |
|  |  |  |  | not_addressed | 0.62 | 0.62 | 1.00 | 28 / 17 / 0 |  |
| bid_leveling | raw | dev | 54 | excluded | 0.71 | 0.71 | 0.22 | 5 / 2 / 18 | 19 / 54 |
|  |  |  |  | not_addressed | 0.30 | 0.30 | 1.00 | 14 / 33 / 0 |  |
| bid_leveling | raw | seen | 18 | excluded | n/a | n/a | 0.00 | 0 / 0 / 3 | 4 / 18 |
|  |  |  |  | not_addressed | 0.22 | 0.22 | 1.00 | 4 / 14 / 0 |  |
| bid_leveling | raw | heldout | 0 | excluded | n/a | n/a | n/a | 0 / 0 / 0 | 0 / 0 |
|  |  |  |  | not_addressed | n/a | n/a | n/a | 0 / 0 / 0 |  |
| bid_leveling | raw | heldout2 | 27 | excluded | 0.00 | 0.00 | 0.00 | 0 / 1 / 6 | 10 / 27 |
|  |  |  |  | not_addressed | 0.38 | 0.38 | 1.00 | 10 / 16 / 0 |  |
| bid_leveling | raw | all | 99 | excluded | 0.62 | 0.62 | 0.16 | 5 / 3 / 27 | 33 / 99 |
|  |  |  |  | not_addressed | 0.31 | 0.31 | 1.00 | 28 / 63 / 0 |  |

**Bid change made after the held-out runs (disclosed).** A priced line used to be the only thing the bid reader counted as "included". Real quotes list unpriced scope ("Startup by factory technician", "Freight to job site"). `to_bid` now turns such lines into unpriced included items when they have no negation (no price is invented). I designed it on dev and on the two Stonecrest and Stone Mountain quotes, which are therefore **seen** now (bids in the `seen` split). Before and after, bid scope items correct: dev 37 to 41 of 54; seen quotes 5 to 11 of 18; heldout2 bids 13 to 15 of 27 (not tuned on, but my attention was on this failure type, so treat the gain as small). Excluded recall on dev dropped from 0.96 to 0.91. Still not solved: a quote that says "NETA ... by others" is not mapped to "third-party acceptance testing" because the words differ, and bid exclusion precision stays around 0.6.

**Confidence cap.** Text read from a PDF layout is never trusted fully, so `align.PDF_CONF_CAP = 0.55` caps every confidence on a PDF-based spec check. Why: uncapped, 12 matched gold items scored 0.7 or higher, and only 9 of them were right (table below). With the cap, none do. The cap makes the number less informative, not the answers better.

Generic mode confidence calibration (uncapped confidence of matched gold items, rows correct / rows):

| Split | conf 0.0-0.5 | 0.5-0.7 | 0.7-1.0 |
|---|---|---|---|
| dev | 13 / 54 | 1 / 5 | 5 / 8 |
| seen | 0 / 11 | 3 / 3 | 3 / 3 |
| heldout | 2 / 13 | 4 / 7 | 1 / 1 |
| heldout2 | 3 / 13 | 6 / 7 | 2 / 2 |

Findings surfaced (generic mode). Before, every requirement row was a finding; now only comply and deviate rows are, and unclear and missing rows are one grouped handoff per pair:

| Split | Pairs | Requirement rows (old findings) | Findings now |
|---|---|---|---|
| dev | 10 | 1213 | 48 |
| seen | 3 | 296 | 28 |
| heldout | 3 | 309 | 16 |
| heldout2 | 3 | 509 | 30 |

Cap effect: with the PDF cap (0.55), rows at confidence >= 0.7 go from 14 to 0.

**Optional `llm_compare` (off by default).** `--llm` or `FOREMAN_LLM_URL` (any OpenAI-compatible endpoint) sends only `unclear` rows to a model to judge comply or deviate. A verdict is used only if it quotes a line that appears verbatim in both the datasheet and the lines sent; otherwise it is reported as rejected and ignored. It cannot create `missing`. Accepted rows are capped at confidence 0.5. It is **not measured**: it is tested with a fake model only, because no model endpoint was available to this eval run.

Reading the table: the generic matcher does not reach useful accuracy on `deviate`. It found 0 of 12 gold deviations on dev and seen, because most real deviations are qualitative (copper vs aluminium, single-stage vs multistage), and a word-overlap matcher cannot tell that two lines disagree. It marks most items `unclear` or `missing`, which sends them to a person but is not an answer. It is more useful for standard codes and numeric limits. Bid exclusion precision is 0.65 on dev and 0.20 on the held-out quotes. Merged multi-column text makes some included scope look excluded; two attempted fixes did not help on dev and were reverted. These are known limits, not solved problems.

## Vocabulary, not answers
The specialists use domain vocabulary (scope items, spec clauses, lead-time categories). That vocabulary is how they read documents. It is not a table of answers: results come from the files you give it, and with no evidence they hand off instead of guessing. Shown on a synthetic laptop spec (see above), where new vocabulary had to be added; not yet on a real non-electrical tender.

## Not done yet
Better held-out accuracy on non-switchboard documents and a larger, multi-annotator eval set; running the MCP server inside a real host application; extraction with a model larger than 1.5B; PDF support in vendor discovery.

CI: the workflow is in `docs/ci.yml.example` (copy to `.github/workflows/ci.yml`); it was not pushed as a workflow because the push token has no `workflow` scope. Locally: `python -W error::ResourceWarning -m unittest discover -s tests` passes.

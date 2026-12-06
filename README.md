# Foreman: vertical procurement agents for Amber

Kaya AI Grand Challenge, **Track 03: Vertical Agents**. A suite of six procurement specialists that
hand work to each other, plus a conductor that runs them as one workflow and stops for a person
before the one step that cannot be undone (the award).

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
python -m unittest discover -s tests -v    # 30 tests
```

It works fully offline. No network, no API key, no GPU, no model download.

MCP client config:

```json
{"mcpServers": {"foreman": {"command": "python", "args": ["-m", "foreman", "mcp"], "cwd": "/path/to/foreman"}}}
```

## The six specialists

| Specialist | Job | Cites |
|---|---|---|
| `spec_compliance` | Checks a submittal against the spec line by line: comply / deviate / missing / unclear. Converts units (kA to A, weeks to months). Surfaces supplier-declared exceptions. | spec line + submittal line, quoted |
| `bid_leveling` | Maps every bid onto one scope list, finds excluded and silently missing scope, prices each gap **only** from other bids' own prices, flags escalation, freight, short validity, down payment, no liquidated damages, lead time that starts after approval. Recommends an award. | bid line, quoted |
| `lead_time` | p10 / p50 / p90 range for a category from purchase history, recent orders weighted more, drivers (vendor, trend). Refuses with fewer than 6 records. | history rows |
| `delivery_risk` | Probability each open PO lands after its need-on-site date, from the vendor's own past slip. Falls back to all-vendor history and says so. Includes the pending award as a hypothetical PO. | PO row + schedule row + history rows |
| `vendor_prequal` | Pass / flag / fail scorecard (licence, EMR, insurance, tenure, financials, litigation) with an editable policy. No evidence means `unknown`, never `pass`. | each criterion's evidence source |
| `product_discovery` | Finds equivalents for a spec in a supplied catalogue, explains each shortfall. Only catalogue rows can be returned. | catalogue row + spec line |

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

* **Models used: none.** Every judgement is deterministic and source-cited, so it runs on a laptop with no cloud and no GPU. That also covers the *private deployment* idea: nothing leaves the machine.
* **Cost per run: $0.** **Speed:** the full 6-specialist Alpha workflow takes about 40 ms on a laptop CPU (measured), each specialist between 0 and 8 ms.
* **Optional:** set `FOREMAN_LLM_URL` (any OpenAI-compatible endpoint, for example a local Ollama) and the memo gets a short plain-English narrative. The model only rewrites the finished memo, is stored in a separate `narrative` field, and cannot change numbers, vendors or findings. Tested against a mock OpenAI-style server (the narrative changes nothing else, and an unreachable model falls back silently). **Not** tested against a real model yet.

## Honest limits

* Parsing expects `label: value` text and the bid layout above. PDFs and scans must be converted to text first. A messy layout becomes `unclear` or `missing` and goes to a person, it is not guessed.
* Label matching uses a small domain vocabulary (short-circuit rating, ampacity, enclosure, and so on) plus token overlap. A new product family may need more vocabulary in `foreman/common.py`.
* Lead-time and delay ranges are empirical quantiles of the supplied history, not a forecasting model.
* Vendor discovery from the open web is not built: `product_discovery` searches a catalogue you supply.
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
tests/              30 tests: units, no built-in answers, sources, restart, gate, MCP
docs/               pitch deck and screenshots
```

## Confidence and calibration
See [docs/CONFIDENCE.md](docs/CONFIDENCE.md): every rule that sets a confidence number, and a walk-forward calibration check for lead time (`evals/lead_time_backtest.py`). Result is mixed and reported as is: about right on one sample dataset, too narrow on the one with lengthening lead times.

## Sample run logs
`docs/runs/alpha` and `docs/runs/bravo` hold the real action log (`actions.jsonl`) and final state from running `python -m foreman run <dataset> --fresh` on the synthetic data.

## Vocabulary, not answers
The specialists use domain vocabulary (scope items, spec clauses, lead-time categories). That vocabulary is how they read documents. It is not a table of answers: results come from the files you give it, and with no evidence they hand off instead of guessing. Not yet shown on a real, non-electrical spec; that is on the list below.

## Not done yet
Real-document (PDF) ingestion and an evaluation table on real documents; discovery from live public sources; an open-weight extraction model; testing the MCP server against an official client SDK.

CI: the workflow is in `docs/ci.yml.example` (copy to `.github/workflows/ci.yml`); it was not pushed as a workflow because the push token has no `workflow` scope. Locally: `python -W error::ResourceWarning -m unittest discover -s tests` passes.

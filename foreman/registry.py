"""Tool registry: one place that describes every specialist as a callable tool.

The same table feeds the MCP server (for Amber or any MCP client), the HTTP API used by
the dashboard, and the CLI. Inputs are inline text / JSON so another agent can call a
specialist without sharing a filesystem.
"""
from __future__ import annotations

from typing import Any, Callable, Dict

from . import bid_leveling, delivery_risk, discovery, lead_time, prequal, schedule_risk, spec_compliance, vendor_discovery

STR = {"type": "string"}


def _spec_compliance(a):
    return spec_compliance.run(a["spec_text"], a["submittal_text"], a.get("spec_name", "spec"),
                               a.get("submittal_name", "submittal"), a.get("vendor"))


def _bid_leveling(a):
    return bid_leveling.run(a["scope"], a["bids"], a["decision_date"], a.get("need_by"), a.get("budget"),
                            a.get("compliance"), a.get("prequal"), a.get("close_call_pct", 3.0))


def _delivery_risk(a):
    return delivery_risk.run(a["schedule_csv"], a["pos_csv"], a["history_csv"], a["as_of"],
                             extra_pos=a.get("extra_pos"))


def _lead_time(a):
    return lead_time.run(a["history_csv"], a["category"], a["as_of"], a.get("order_date"), a.get("vendor"))


def _prequal(a):
    return prequal.run(a["dossier"], a["as_of"], a.get("policy"))


def _discovery(a):
    return discovery.run(a["spec_text"], a["catalog_csv"], a.get("exclude_manufacturers"))


def _vendor_discovery(a):
    return vendor_discovery.run(a.get("query", ""), a["terms"], int(a.get("max_results", 8)), a.get("urls"))


def _schedule_risk(a):
    return schedule_risk.run(a["tasks_csv"], a["pos_csv"], a["history_csv"], a["as_of"], a["deadline"],
                             extra_pos=a.get("extra_pos"), n_sims=int(a.get("runs", 2000)), seed=int(a.get("seed", 7)))


def _document_ingest(a):
    from . import doc_tools
    out = doc_tools.document_ingest(a)
    if "error" in out:
        raise ValueError(out["error"])
    return out


def _document_check(a):
    from . import doc_tools
    out = doc_tools.document_check(a)
    if "error" in out and "schema" not in out:
        raise ValueError(out["error"])
    return out


TOOLS: Dict[str, Dict[str, Any]] = {
    "spec_compliance": {
        "description": "Check a supplier submittal against a spec line by line. Returns comply/deviate/missing/unclear per requirement, citing both documents.",
        "schema": {"type": "object", "required": ["spec_text", "submittal_text"], "properties": {
            "spec_text": {**STR, "description": "Spec requirement lines, 'label: value' per line"},
            "submittal_text": {**STR, "description": "Submittal / data sheet lines, 'label: value' per line"},
            "vendor": STR, "spec_name": STR, "submittal_name": STR}},
        "fn": _spec_compliance},
    "bid_leveling": {
        "description": "Level competing bids onto a common scope, find hidden exclusions, price gaps from other bids, flag risky conditions and recommend an award.",
        "schema": {"type": "object", "required": ["scope", "bids", "decision_date"], "properties": {
            "scope": {"type": "array", "items": {"type": "object"}, "description": "[{id, description, keywords?}]"},
            "bids": {"type": "array", "items": {"type": "object"}, "description": "[{vendor?, doc?, text}] proposal text"},
            "decision_date": {**STR, "description": "YYYY-MM-DD"}, "need_by": STR, "budget": {"type": "number"},
            "compliance": {"type": "object", "description": "spec_compliance envelopes keyed by vendor"},
            "prequal": {"type": "object", "description": "vendor_prequal envelopes keyed by vendor"},
            "close_call_pct": {"type": "number"}}},
        "fn": _bid_leveling},
    "delivery_risk": {
        "description": "Rank open purchase orders by probability of arriving after the need-on-site date, from each vendor's own delivery history.",
        "schema": {"type": "object", "required": ["schedule_csv", "pos_csv", "history_csv", "as_of"], "properties": {
            "schedule_csv": STR, "pos_csv": STR, "history_csv": STR, "as_of": STR,
            "extra_pos": {"type": "array", "items": {"type": "object"}}}},
        "fn": _delivery_risk},
    "lead_time": {
        "description": "Predict a lead-time range (p10/p50/p90) for an equipment category from purchase history, with drivers. Refuses with too little history.",
        "schema": {"type": "object", "required": ["history_csv", "category", "as_of"], "properties": {
            "history_csv": STR, "category": STR, "as_of": STR, "order_date": STR, "vendor": STR}},
        "fn": _lead_time},
    "vendor_prequal": {
        "description": "Build an evidence-backed pre-qualification scorecard (pass/flag/fail) from a vendor dossier. Missing evidence is 'unknown', never assumed.",
        "schema": {"type": "object", "required": ["dossier", "as_of"], "properties": {
            "dossier": {"type": "object"}, "as_of": STR, "policy": {"type": "object"}}},
        "fn": _prequal},
    "product_discovery": {
        "description": "Find true equivalents for a spec in a supplied catalogue. Only returns catalogue products, with shortfalls explained.",
        "schema": {"type": "object", "required": ["spec_text", "catalog_csv"], "properties": {
            "spec_text": STR, "catalog_csv": STR,
            "exclude_manufacturers": {"type": "array", "items": STR}}},
        "fn": _discovery},
    "vendor_discovery": {
        "network": True,
        "description": "WEB-SOURCED. Find real companies on the public web that evidence the required terms. Every candidate carries a fetched URL, fetch time and verbatim quotes; nothing is invented; always hands off for human verification. Pass 'urls' to skip search.",
        "schema": {"type": "object", "required": ["terms"], "properties": {
            "query": {**STR, "description": "web search query (ignored when urls is given)"},
            "terms": {"type": "array", "items": STR, "description": "words a supplier page must evidence, e.g. [\"switchboard\", \"UL 891\"]"},
            "urls": {"type": "array", "items": STR, "description": "pages to evaluate instead of searching"},
            "max_results": {"type": "integer"}}},
        "fn": _vendor_discovery},
    "document_ingest": {
        "description": "Turn a spec, datasheet or bid (inline text or base64 PDF, 12 MB max) into the plain 'label: value' text the specialists read, with an ingestion report. Never opens caller paths.",
        "schema": {"type": "object", "required": ["kind"], "properties": {
            "kind": {"type": "string", "enum": ["spec", "datasheet", "bid"]}, "text": STR,
            "pdf_base64": {**STR, "description": "base64 of a PDF, up to 12 MB"}, "vendor": STR}},
        "fn": _document_ingest},
    "document_check": {
        "description": "Check a datasheet against a spec, each given as inline text or base64 PDF. Returns the foreman.v1 spec_compliance envelope. mode generic needs no vocabulary; switchgear uses the electrical vocabulary.",
        "schema": {"type": "object", "properties": {
            "spec_text": STR, "spec_pdf_base64": STR, "datasheet_text": STR, "datasheet_pdf_base64": STR, "vendor": STR,
            "mode": {"type": "string", "enum": ["generic", "switchgear"]}}},
        "fn": _document_check},
    "schedule_risk": {
        "description": "Schedule-driven delivery risk: from the task dependency network and vendor slip history, which POs drive the project finish, and the chance of missing the deadline (seeded Monte Carlo).",
        "schema": {"type": "object", "required": ["tasks_csv", "pos_csv", "history_csv", "as_of", "deadline"], "properties": {
            "tasks_csv": {**STR, "description": "task_id,name,duration_days,predecessors(;),po_id,start_no_earlier"},
            "pos_csv": STR, "history_csv": STR, "as_of": STR, "deadline": STR,
            "extra_pos": {"type": "array", "items": {"type": "object"}}, "runs": {"type": "integer"}, "seed": {"type": "integer"}}},
        "fn": _schedule_risk},
}


def call(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    if name not in TOOLS:
        raise KeyError(f"unknown tool: {name}")
    schema = TOOLS[name]["schema"]
    missing = [k for k in schema.get("required", []) if k not in args]
    if missing:
        raise ValueError(f"missing required argument(s): {', '.join(missing)}")
    return TOOLS[name]["fn"](args)

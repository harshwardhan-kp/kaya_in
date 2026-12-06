"""Document tools for MCP / HTTP callers that cannot share a filesystem.

Each function takes one dict (the tool arguments) and returns a JSON-safe dict. A document is passed either as
inline text (`*_text`) or as base64 PDF bytes (`*_pdf_base64`, up to 12 MB). Files are written to a private
temp dir and removed afterwards. No paths from the caller are ever opened.

  document_ingest(args)         {kind: spec|datasheet|bid, text | pdf_base64, vendor?}   -> {text, method, report}
  document_check(args)          {spec_text|spec_pdf_base64, datasheet_text|datasheet_pdf_base64, vendor?, mode?}
                                -> the normal spec_compliance envelope (foreman.v1)
"""
from __future__ import annotations

import base64
import binascii
import os
import shutil
import tempfile
from typing import Any, Dict, Optional, Tuple

MAX_PDF_BYTES = 12 * 1024 * 1024


def _materialise(args: Dict[str, Any], prefix: str, tmp: str) -> Tuple[Optional[str], Optional[str]]:
    b64, text = args.get(prefix + "pdf_base64"), args.get(prefix + "text")
    if b64:
        try:
            raw = base64.b64decode(b64, validate=True)
        except (binascii.Error, ValueError):
            return None, f"{prefix}pdf_base64 is not valid base64"
        if len(raw) > MAX_PDF_BYTES:
            return None, f"{prefix}pdf_base64 is larger than {MAX_PDF_BYTES // (1024 * 1024)} MB"
        if not raw.startswith(b"%PDF"):
            return None, f"{prefix}pdf_base64 does not look like a PDF"
        path = os.path.join(tmp, prefix + "doc.pdf")
        with open(path, "wb") as fh:
            fh.write(raw)
        return path, None
    if text:
        path = os.path.join(tmp, prefix + "doc.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(str(text))
        return path, None
    return None, f"give {prefix}text or {prefix}pdf_base64"


def document_ingest(args: Dict[str, Any]) -> Dict[str, Any]:
    from .ingest import ingest_file
    kind = args.get("kind", "datasheet")
    if kind not in ("spec", "datasheet", "bid"):
        return {"error": "kind must be spec, datasheet or bid"}
    tmp = tempfile.mkdtemp(prefix="foreman-doc-")
    try:
        path, err = _materialise(args, "", tmp)
        if err:
            return {"error": err.replace("give text", "give text").replace("pdf_base64 is", "pdf_base64 is")}
        res = ingest_file(path, kind, args.get("vendor"))
        return {"text": res.get("text", ""), "raw_text": res.get("raw", ""), "method": res.get("method"), "kind": kind, "report": res.get("report", {})}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def document_check(args: Dict[str, Any]) -> Dict[str, Any]:
    from .ingest import check_documents, check_documents_generic
    mode = args.get("mode", "generic")
    if mode not in ("generic", "switchgear"):
        return {"error": "mode must be generic or switchgear"}
    tmp = tempfile.mkdtemp(prefix="foreman-doc-")
    try:
        sp, err = _materialise(args, "spec_", tmp)
        if err:
            return {"error": err}
        ds, err = _materialise(args, "datasheet_", tmp)
        if err:
            return {"error": err}
        fn = check_documents if mode == "switchgear" else check_documents_generic
        return fn(sp, ds, args.get("vendor"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

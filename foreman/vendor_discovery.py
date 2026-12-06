"""Vendor discovery specialist: find real companies on the public web, with evidence.

WEB-SOURCED. Unlike every other specialist this one reads the open internet, so its output is a
lead list, not a verified supplier list. The rules that keep it honest:

* A company can only appear if a page about it was actually fetched in this call. The result
  carries the URL, the HTTP status, the fetch time and a SHA-256 of the text that was read.
* Every claim is a quote copied out of that fetched text. Before a quote is returned the code
  checks that it is a verbatim substring of the page text. A quote that fails the check is dropped.
* The company name is the name the page gives itself (og:site_name, else the page title), so it
  is labelled "as shown on page". It is not looked up or corrected from memory.
* Ranking is a stated formula over evidence found (see `score_formula` in the result), not an
  opinion. Search-engine order breaks ties. Nothing is added from model knowledge.
* Marketplaces, encyclopaedias and social sites are listed under `excluded`, not ranked.
* The output always asks a person to verify: a web page proves a company says it sells something,
  not that it is licensed, solvent, or able to deliver. Feed a real dossier to `vendor_prequal`.
* robots.txt is respected. Pages that cannot be fetched are reported under `skipped`.

Input: a search query (or explicit URLs) plus the terms the supplier must evidence, for example
["switchboard", "UL 891"]. Search uses DuckDuckGo's HTML endpoint, then Bing's (no key; both may rate-limit bots, in which case the call fails loudly and returns no vendors, or you pass `urls`). For tests, `search_fn`
and `fetch_fn` can be injected, so the unit tests never touch the network.
"""
from __future__ import annotations

import base64
import hashlib
import html
import re
import urllib.parse
import urllib.request
import urllib.robotparser
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from .schema import Timer, finding, make_envelope, source

AGENT = "vendor_discovery"
UA = "Foreman-vendor-discovery/1.0 (research prototype; Kaya AI Grand Challenge)"
MAX_BYTES = 1_500_000
SCORE_FORMULA = ("score = 0.7 * (required terms evidenced / required terms) + 0.2 * (page uses manufacturing/'we build' wording, "
                 "with the quote shown) + 0.1 * (min(evidence quotes, 5) / 5). Ties: engine order (or the order of the URLs you passed), then domain.")

EXCLUDED_DOMAINS = {
    "wikipedia.org": "encyclopaedia", "linkedin.com": "social network", "facebook.com": "social network",
    "youtube.com": "video site", "instagram.com": "social network", "x.com": "social network",
    "twitter.com": "social network", "reddit.com": "forum", "amazon.com": "marketplace", "ebay.com": "marketplace",
    "alibaba.com": "marketplace", "indiamart.com": "marketplace", "made-in-china.com": "marketplace",
    "thomasnet.com": "directory", "globalspec.com": "directory", "yelp.com": "directory", "pinterest.com": "social network",
    "ul.com": "certifier", "ulprospector.com": "certifier", "ul.org": "certifier", "underwriterslaboratories.org": "certifier",
    "quora.com": "forum", "medium.com": "blog platform", "scribd.com": "document host", "pdfcoffee.com": "document host",
}
_MFR = re.compile(r"[^.\n]{0,100}\b(?:manufacturers? of|manufactures|manufactured (?:in|by|at)|(?:we|our team) (?:design|build|make|produce|manufacture)\w*|designs?,? (?:and )?(?:builds?|manufactures?)|builds? (?:and|or) (?:designs?|manufactures?))\b[^.\n]{0,100}", re.I)
_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE = re.compile(r"(?<!\d)(?:\+\d{1,3}[ .-]?)?(?:\(\d{3}\)|\d{3})[ .-]\d{3}[ .-]\d{4}(?!\d)")


# ---------------------------------------------------------------- network (replaceable)
def _ddg(query: str, limit: int, timeout: int) -> List[Dict[str, Any]]:
    data = urllib.parse.urlencode({"q": query}).encode()
    req = urllib.request.Request("https://html.duckduckgo.com/html/", data=data, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        page = r.read().decode("utf-8", "replace")
    out: List[Dict[str, Any]] = []
    for m in re.finditer(r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', page, re.S):
        href = html.unescape(m.group(1))
        if "uddg=" in href:
            href = urllib.parse.unquote(urllib.parse.parse_qs(urllib.parse.urlparse(href).query).get("uddg", [href])[0])
        if href.startswith("//"):
            href = "https:" + href
        if href.startswith("http"):
            out.append({"url": href, "title": _clean(re.sub(r"<[^>]+>", "", m.group(2))), "rank": len(out) + 1, "engine": "DuckDuckGo HTML"})
        if len(out) >= limit:
            break
    return out


def _bing(query: str, limit: int, timeout: int) -> List[Dict[str, Any]]:
    url = "https://www.bing.com/search?" + urllib.parse.urlencode({"q": query, "setlang": "en"})
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        page = r.read().decode("utf-8", "replace")
    out: List[Dict[str, Any]] = []
    for m in re.finditer(r'<li class="b_algo".*?</li>', page, re.S):
        a = re.search(r'<h2[^>]*><a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', m.group(0), re.S)
        if not a:
            continue
        href = html.unescape(a.group(1))
        u = urllib.parse.parse_qs(urllib.parse.urlparse(href).query).get("u", [""])[0]
        if u.startswith("a1"):  # Bing wraps the target as base64url after "a1"
            try:
                u = u[2:] + "=" * (-len(u[2:]) % 4)
                href = base64.urlsafe_b64decode(u).decode()
            except Exception:
                continue
        if href.startswith("http") and "bing.com/" not in href:
            out.append({"url": href, "title": _clean(html.unescape(re.sub(r"<[^>]+>", "", a.group(2)))), "rank": len(out) + 1, "engine": "Bing HTML"})
        if len(out) >= limit:
            break
    return out


def web_search(query: str, limit: int = 10, timeout: int = 20) -> List[Dict[str, Any]]:
    """Public-web search without an API key: DuckDuckGo HTML, then Bing HTML if the first returns nothing
    (both rate-limit automated use). Returns [{url, title, rank, engine}] in engine order. Raises if both fail."""
    errs = []
    for fn in (_ddg, _bing):
        try:
            res = fn(query, limit, timeout)
            if res:
                return res
            errs.append(f"{fn.__name__.strip('_')}: no results (possibly rate limited)")
        except Exception as e:
            errs.append(f"{fn.__name__.strip('_')}: {type(e).__name__}")
    raise RuntimeError("; ".join(errs))


def html_to_text(raw: str) -> Dict[str, str]:
    title = re.search(r"<title[^>]*>(.*?)</title>", raw, re.S | re.I)
    site = re.search(r'<meta[^>]+property=["\']og:site_name["\'][^>]+content=["\']([^"\']+)["\']', raw, re.I) or \
        re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:site_name["\']', raw, re.I)
    body = re.sub(r"(?is)<(script|style|noscript|svg|head)[^>]*>.*?</\1>", " ", raw)
    body = re.sub(r"(?i)</?(p|div|li|ul|ol|br|h[1-6]|tr|td|section|article|header|footer|nav|table)[^>]*>", "\n", body)
    body = re.sub(r"<[^>]+>", " ", body)
    body = html.unescape(body)
    body = re.sub(r"[ \t\r\f\v\u00a0]+", " ", body)
    body = re.sub(r"\n\s*", "\n", body).strip()
    return {"title": _clean(html.unescape(title.group(1))) if title else "", "site_name": _clean(html.unescape(site.group(1))) if site else "", "text": body}


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def fetch_page(url: str, timeout: int = 15) -> Dict[str, Any]:
    """Fetch one page politely. Returns {url, status, fetched_at, text, title, site_name, sha256} or {url, error}."""
    p = urllib.parse.urlparse(url)
    try:
        rp = urllib.robotparser.RobotFileParser()
        rreq = urllib.request.Request(f"{p.scheme}://{p.netloc}/robots.txt", headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(rreq, timeout=8) as r:
                rp.parse(r.read().decode("utf-8", "replace").splitlines())
            if not rp.can_fetch(UA, url):
                return {"url": url, "error": "blocked by robots.txt"}
        except Exception:
            pass  # no readable robots.txt: allowed
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            ctype = r.headers.get("Content-Type", "")
            if "html" not in ctype.lower() and "text" not in ctype.lower():
                return {"url": url, "error": f"not an HTML page ({ctype or 'unknown type'})"}
            raw = r.read(MAX_BYTES).decode(r.headers.get_content_charset() or "utf-8", "replace")
            status, final = r.status, r.geturl()
    except Exception as e:
        return {"url": url, "error": f"{type(e).__name__}: {e}"}
    t = html_to_text(raw)
    return {"url": url, "final_url": final, "status": status, "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "text": t["text"], "title": t["title"], "site_name": t["site_name"], "sha256": hashlib.sha256(t["text"].encode()).hexdigest()}


# ---------------------------------------------------------------- evidence
def _domain(url: str) -> str:
    h = urllib.parse.urlparse(url).netloc.lower().split(":")[0]
    return h[4:] if h.startswith("www.") else h


def _excluded(domain: str) -> Optional[str]:
    for d, why in EXCLUDED_DOMAINS.items():
        if domain == d or domain.endswith("." + d):
            return why
    return None


def _term_re(term: str) -> "re.Pattern[str]":
    parts = [re.escape(w) for w in term.split()]
    return re.compile(r"(?<![A-Za-z0-9])" + r"\s+".join(parts) + r"(?![A-Za-z0-9])", re.I)


def quote_around(text: str, start: int, end: int, width: int = 110) -> str:
    """A verbatim snippet of `text` around [start, end), cut at line breaks."""
    a = max(text.rfind("\n", 0, start) + 1, start - width)
    b = text.find("\n", end)
    b = len(text) if b == -1 else b
    b = min(b, end + width)
    return text[a:b].strip()


def collect_evidence(text: str, terms: List[str], per_term: int = 2) -> List[Dict[str, Any]]:
    ev: List[Dict[str, Any]] = []
    for term in terms:
        rx = _term_re(term)
        seen = 0
        last = -1000
        for m in rx.finditer(text):
            if m.start() - last < 200:
                continue
            q = quote_around(text, m.start(), m.end())
            if re.search(r"©|copyright|all rights reserved", q, re.I):
                continue  # footer boilerplate is not evidence
            if q and q in text:  # verbatim check
                ev.append({"term": term, "quote": q, "char": text.find(q)})
                seen += 1
                last = m.start()
            if seen >= per_term:
                break
    return ev


def assess(page: Dict[str, Any], terms: List[str], engine_rank: Optional[int] = None) -> Optional[Dict[str, Any]]:
    text = page["text"]
    ev = collect_evidence(text, terms)
    matched = sorted({e["term"] for e in ev}, key=terms.index)
    if not matched:
        return None
    mm = _MFR.search(text)
    mfr_quote = mm.group(0).strip() if mm and mm.group(0).strip() in text else None
    score = 0.7 * len(matched) / len(terms) + (0.2 if mfr_quote else 0) + 0.1 * min(len(ev), 5) / 5
    return {
        "name_as_shown_on_page": page.get("site_name") or page.get("title") or _domain(page["url"]),
        "domain": _domain(page["url"]), "url": page["url"], "fetched_at": page["fetched_at"], "http_status": page["status"],
        "text_sha256": page["sha256"], "engine_rank": engine_rank,
        "terms_evidenced": matched, "terms_not_evidenced": [t for t in terms if t not in matched],
        "mentions_manufacturing": bool(mfr_quote), "manufacturer_quote": mfr_quote,
        "evidence": ev,
        "contacts_on_page": {"emails": sorted(set(_EMAIL.findall(text)))[:3], "phones": sorted(set(_PHONE.findall(text)))[:3]},
        "score": round(score, 3),
    }


def run(query: str, terms: List[str], max_results: int = 8, urls: Optional[List[str]] = None,
        search_fn: Optional[Callable[..., List[Dict[str, Any]]]] = None,
        fetch_fn: Optional[Callable[[str], Dict[str, Any]]] = None) -> Dict[str, Any]:
    t = Timer()
    search_fn, fetch_fn = search_fn or web_search, fetch_fn or fetch_page
    terms = [x.strip() for x in terms if x and x.strip()]
    reasons: List[str] = ["WEB-SOURCED leads. A page shows what a company says about itself, not that it is licensed, solvent or able to deliver. "
                          "A person must verify each candidate (run vendor_prequal on a real dossier) before inviting it to bid"]
    if not terms:
        return make_envelope(AGENT, {"error": "terms is required: the words a supplier page must evidence"}, [], 0.0,
                             reasons + ["no required terms given"], t)
    hits: List[Dict[str, Any]] = []
    searched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if urls:
        hits = [{"url": u, "title": "", "rank": i} for i, u in enumerate(urls, start=1)]
    else:
        try:
            hits = search_fn(query, limit=max_results * 2)
        except Exception as e:
            return make_envelope(AGENT, {"query": query, "candidates": [], "error": f"search failed: {type(e).__name__}: {e}"}, [], 0.0,
                                 reasons + ["web search failed: no vendors were found, none were invented"], t)
    excluded: List[Dict[str, str]] = []
    skipped: List[Dict[str, str]] = []
    cands: List[Dict[str, Any]] = []
    seen_domains = set()
    for h in hits:
        d = _domain(h["url"])
        why = _excluded(d)
        if why:
            excluded.append({"url": h["url"], "reason": why})
            continue
        if d in seen_domains:
            continue
        seen_domains.add(d)
        page = fetch_fn(h["url"])
        if page.get("error"):
            skipped.append({"url": h["url"], "reason": page["error"]})
            continue
        c = assess(page, terms, h.get("rank"))
        if c:
            cands.append(c)
        else:
            skipped.append({"url": h["url"], "reason": "fetched, but none of the required terms appear on the page"})
        if len(cands) >= max_results:
            break
    cands.sort(key=lambda c: (-c["score"], c["engine_rank"] if c["engine_rank"] is not None else 999, c["domain"]))
    findings: List[Dict[str, Any]] = []
    for i, c in enumerate(cands, start=1):
        srcs = [source(c["domain"], f"char {e['char']}", e["quote"], url=c["url"]) for e in c["evidence"][:4]]
        findings.append(finding(
            f"VEND-{i}",
            f"{c['name_as_shown_on_page']} ({c['domain']}): page evidences {', '.join(c['terms_evidenced'])}"
            + (f"; not found: {', '.join(c['terms_not_evidenced'])}" if c["terms_not_evidenced"] else "")
            + ". Web-sourced, unverified.",
            srcs, min(0.6, 0.25 + 0.1 * len(c["terms_evidenced"]) + (0.1 if c["mentions_manufacturing"] else 0)),
            "web_sourced", {"url": c["url"], "score": c["score"], "rank": i}))
    if not cands:
        reasons.append("no fetched page evidenced the required terms")
    partial = [c for c in cands if c["terms_not_evidenced"]]
    if partial:
        reasons.append(f"{len(partial)} candidate page(s) do not mention every required term: the missing term may be on another page of the site")
    result = {"label": "web_sourced", "query": query, "required_terms": terms, "searched_at": searched_at,
              "url_source": "caller-supplied URLs (the caller ran the search)" if urls else "search engine results", "search_engine": "none (explicit URLs)" if urls else (hits[0].get("engine", "injected") if hits else "none"), "score_formula": SCORE_FORMULA,
              "pages_fetched": len(seen_domains), "candidates": cands, "skipped": skipped, "excluded": excluded}
    conf = max((f["confidence"] for f in findings), default=0.0)
    return make_envelope(AGENT, result, findings, conf, reasons, t)

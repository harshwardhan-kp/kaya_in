"""Optional narration through any OpenAI-compatible endpoint (for example a local Ollama).

Foreman works with NO model: every judgement in the specialists is deterministic and
source-cited. If FOREMAN_LLM_URL is set, the workflow asks the model to write a short
plain-English summary of the already-computed memo. The model never changes numbers,
vendors or findings, and its text is stored separately as "narrative".

  FOREMAN_LLM_URL=http://localhost:11434/v1   FOREMAN_LLM_MODEL=qwen2.5:7b
"""
from __future__ import annotations

import json
import os
import urllib.request
from typing import Optional, Tuple


def configured() -> bool:
    return bool(os.environ.get("FOREMAN_LLM_URL"))


def narrate(memo_json: str, timeout: int = 60) -> Tuple[Optional[str], Optional[str]]:
    """-> (text, model) or (None, None) when not configured or the call fails."""
    url = os.environ.get("FOREMAN_LLM_URL")
    if not url:
        return None, None
    model = os.environ.get("FOREMAN_LLM_MODEL", "qwen2.5:7b")
    body = {"model": model, "temperature": 0,
            "messages": [
                {"role": "system", "content": "You summarise a procurement award memo for a project manager in 4 sentences. Use only the facts in the JSON. Do not add numbers, vendors or claims."},
                {"role": "user", "content": memo_json}]}
    req = urllib.request.Request(url.rstrip("/") + "/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer " + os.environ.get("FOREMAN_LLM_KEY", "none")})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.load(r)
        return data["choices"][0]["message"]["content"].strip(), model
    except Exception:
        return None, None

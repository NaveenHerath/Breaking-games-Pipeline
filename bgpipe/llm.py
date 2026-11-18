"""One small wrapper around the Claude API shared by every AI tool.

* Key comes from .env (ANTHROPIC_API_KEY) - never from code.
* Answers are forced into a JSON schema (structured outputs), parsed, and checked by a
  validator you pass in. A bad answer is retried once, then the call fails loudly.
* Every call's token usage is added to COST so tools can print what they spent.
"""
import json

import anthropic
from dotenv import load_dotenv

from .config import ROOT

load_dotenv(ROOT / ".env")

HAIKU = "claude-haiku-5-5"    # cheap + fast: labelling, yes/no matching
SONNET = "claude-sonnet-5-5"  # stronger: text-to-SQL in the Copilot

# USD per million tokens (input, output) - from Anthropic's published price list.
PRICES = {HAIKU: (0.10, 0.50), SONNET: (2.00, 10.00)}


class CostTracker:
    def __init__(self):
        self.calls = 0
        self.usd = 0.0

    def add(self, model, usage):
        price_in, price_out = PRICES[model]
        self.calls += 1
        self.usd += (usage.input_tokens * price_in + usage.output_tokens * price_out) / 1_000_000

    def __str__(self):
        return f"{self.calls} API calls, about ${self.usd:.4f}"


COST = CostTracker()
_client = None


def client():
    global _client
    if _client is None:
        _client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY loaded from .env
    return _client


def ask_json(model, system, prompt, schema, validate=None, max_tokens=8000):
    """Ask Claude for JSON matching `schema`. Returns the parsed object.

    validate(obj) may raise ValueError to reject an answer (e.g. a missing id); we retry once.
    """
    last_error = None
    for _attempt in range(2):
        kwargs = dict(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
        )
        if model == SONNET:
            # If a safety classifier declines, re-run on Anthropic's recommended fallback model.
            response = client().beta.messages.create(
                betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
        else:
            response = client().messages.create(**kwargs)
        COST.add(model, response.usage)

        if response.stop_reason == "refusal":
            raise RuntimeError("Claude declined this request.")
        if response.stop_reason == "max_tokens":
            last_error = "answer was cut off (max_tokens)"
            continue
        try:
            text = next(b.text for b in response.content if b.type == "text")
            obj = json.loads(text)
            if validate:
                validate(obj)
            return obj
        except (StopIteration, json.JSONDecodeError, ValueError, KeyError) as e:
            last_error = f"bad answer: {e}"
    raise RuntimeError(f"Claude gave no valid answer after a retry ({last_error}).")

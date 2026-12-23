"""Asks a language model one question and gets a filled-in form back. Works with Groq (free plan) and with Ollama on this laptop.

    MODEL_PROVIDER=groq      the default. Needs GROQ_API_KEY. 100 questions a day for each model, so a second one stands by
    MODEL_PROVIDER=ollama    no internet and no key. First: ollama pull qwen3:4b

The model never gets tools, keys or a way to act. It reads a text and fills in a form with fixed fields. Our own code decides
what happens next.
"""
import json
import logging
import os
import time

import httpx
from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

from services.shared import telemetry

log = logging.getLogger("agents")
# For each job the model that did best in our tests, then the one that stands by (docs/decisions.md, D33)
PROVIDERS = {
    "groq": {"url": "https://api.groq.com/openai/v1", "incident": ["openai/gpt-oss-120b", "openai/gpt-oss-20b"],
             "assistant": ["qwen/qwen3.8-27b", "openai/gpt-oss-20b"]},
    "ollama": {"url": "http://127.0.0.1:11434/v1", "incident": ["qwen3:4b"], "assistant": ["qwen3:4b"]},
}


class Busy(Exception):
    """No model can answer now. Try again after this many seconds."""
    def __init__(self, seconds):
        super().__init__(f"try again after {seconds:.0f} s")
        self.seconds = seconds


class Unusable(Exception):
    """The model answered, but not with a form we can read."""


class Form(BaseModel):
    """What the model fills in. Every field is required, and no others are allowed."""
    model_config = {"extra": "forbid"}


class Model:
    def __init__(self, job, patience=30, stand_by=True):
        """job: "incident" or "assistant". They use different models, so that one can't use up the other's 100 questions.
        stand_by: ask the second model when the first one can't answer. Off when we measure how good one model is."""
        load_dotenv()
        provider = os.environ.get("MODEL_PROVIDER") or "groq"
        if provider not in PROVIDERS:
            raise SystemExit(f"MODEL_PROVIDER must be one of {', '.join(PROVIDERS)}")
        known = PROVIDERS[provider]
        chosen = os.environ.get(f"{job.upper()}_MODEL")
        self.names = [chosen] if chosen else known[job][:None if stand_by else 1]
        self.name = self.names[0]
        self.back = {}                                          # model -> when we may ask it again
        key = (os.environ.get("GROQ_API_KEY") or "").strip() if provider == "groq" else "none"
        self.ready = bool(key)
        self.web = httpx.Client(base_url=os.environ.get("MODEL_URL") or known["url"], timeout=patience, headers={"Authorization": f"Bearer {key}"})

    def fill_in(self, form, rules, text):
        """-> a filled-in `form`, from the first model that can answer. Raises Busy or Unusable."""
        if not self.ready:
            raise Busy(600)                                     # no key yet. Somebody may add one
        for name in self.names:
            if self.back.get(name, 0) > time.monotonic():
                continue                                        # it told us when to come back, so don't waste a try
            try:
                return self.ask(name, form, rules, text)
            except Busy as busy:
                log.warning("%s is busy for %.0f seconds", name, busy.seconds)
                self.back[name] = time.monotonic() + busy.seconds
        raise Busy(max(min(self.back[name] for name in self.names) - time.monotonic(), 1))

    def ask(self, name, form, rules, text):
        body = {"model": name, "temperature": 0, "max_completion_tokens": 1500,
                "messages": [{"role": "system", "content": rules}, {"role": "user", "content": text}],
                "response_format": {"type": "json_schema", "json_schema": {"name": form.__name__.lower(), "strict": True, "schema": form.model_json_schema()}}}
        if "gpt-oss" in name:
            body["reasoning_effort"] = "low"                    # it thinks before it answers, and that counts against the daily limit
        try:
            with telemetry.step("ask the model", telemetry.SpanKind.CLIENT):        # the time it took, never the text
                reply = self.web.post("/chat/completions", json=body)
        except httpx.HTTPError as problem:
            raise Busy(30) from problem
        if reply.status_code == 429 or reply.status_code >= 500:
            raise Busy(seconds(reply.headers.get("retry-after")))
        if reply.status_code == 400 and "json" in reply.text.lower():       # Groq says this if the model didn't keep to the form
            raise Unusable("the model didn't keep to the form")
        if reply.status_code != 200:
            log.error("the model service refuses our questions: status %s", reply.status_code)      # a wrong key, for example
            raise Busy(600)
        try:
            return form.model_validate(json.loads(reply.json()["choices"][0]["message"]["content"]))
        except (KeyError, IndexError, TypeError, ValueError, ValidationError) as problem:
            raise Unusable(type(problem).__name__) from None

    def close(self):
        self.web.close()


def seconds(text):
    try:
        return min(max(float(text), 1), 3600)
    except (TypeError, ValueError):
        return 30

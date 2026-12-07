"""Single LLM provider with structured output, retries, and token accounting."""
import os
import time

import httpx2
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

load_dotenv()
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
# Gemini 3.8 Flash paid tier, USD per token. Input price checked 2026-12-02, output price 2026-10-22.
PRICE_IN, PRICE_OUT = 0.75e-6, 3.75e-6
meter = None  # the web application sets one that records every call and enforces its budget

THINKING = types.ThinkingConfig(thinking_level="low")


class ModelUnavailable(Exception):
    """The model API kept failing after several retries, or the account has no credit."""


def price(usage: dict) -> float:
    return usage["input_tokens"] * PRICE_IN + usage["output_tokens"] * PRICE_OUT


def _request(contents, config):
    if meter:
        meter.allow()
    client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"], http_options=types.HttpOptions(timeout=180_000))
    for attempt in range(4):
        started = time.time()
        try:
            resp = client.models.generate_content(model=MODEL, contents=contents, config=config)
        except (errors.APIError, httpx2.TransportError) as exc:
            if getattr(exc, "code", 503) == 402:
                raise ModelUnavailable("The model account has no credit left. Add credit, then send the patch back to the agent.") from exc
            if getattr(exc, "code", 503) not in (429, 500, 502, 503, 504):
                raise
            if attempt == 3:
                raise ModelUnavailable(str(exc)[:300]) from exc
            time.sleep(5 * 2**attempt)
            continue
        u = resp.usage_metadata
        usage = {
            "model": resp.model_version,
            "input_tokens": u.prompt_token_count or 0,
            "output_tokens": (u.candidates_token_count or 0) + (u.thoughts_token_count or 0),
            "seconds": round(time.time() - started, 1),
        }
        if meter:
            meter.record(usage)
        return resp, usage


def generate(system: str, prompt: str, schema):
    """Return (parsed schema instance, usage dict)."""
    resp, usage = _request(prompt, types.GenerateContentConfig(
        system_instruction=system, response_mime_type="application/json", response_schema=schema, thinking_config=THINKING))
    if resp.parsed is None:
        raise RuntimeError("model returned no valid structured output")
    return resp.parsed, usage


def use_tools(system: str, prompt: str, declarations: list[dict], handler, max_calls: int) -> list[dict]:
    """Let the model call typed tools until it stops or runs out of calls. Returns usage per request."""
    contents = [types.Content(role="user", parts=[types.Part(text=prompt)])]
    config = types.GenerateContentConfig(
        system_instruction=system, thinking_config=THINKING,
        tools=[types.Tool(function_declarations=declarations)],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )
    usages, calls = [], 0
    while calls < max_calls:
        resp, usage = _request(contents, config)
        usages.append(usage)
        if not resp.function_calls:
            break
        contents.append(resp.candidates[0].content)
        results = []
        for call in resp.function_calls:
            calls += 1
            results.append(types.Part.from_function_response(name=call.name, response=handler(call.name, dict(call.args or {}))))
        contents.append(types.Content(role="user", parts=results))
    return usages

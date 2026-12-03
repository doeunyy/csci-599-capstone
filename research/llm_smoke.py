"""Smoke test for the LLM provider: auth, structured output, token usage, latency."""
import os
import time

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel

load_dotenv()
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")


class Fix(BaseModel):
    explanation: str
    code: str


client = genai.Client(
    api_key=os.environ["GOOGLE_API_KEY"],
    http_options=types.HttpOptions(timeout=90_000),
)
start = time.time()
resp = client.models.generate_content(
    model=MODEL,
    contents=(
        "Migrate this Pydantic v1 model to v2 so that User(name='x') still works and "
        "nick is None. Return the full code.\n\n"
        "from typing import Optional\nfrom pydantic import BaseModel\n\n"
        "class User(BaseModel):\n    name: str\n    nick: Optional[str]\n"
    ),
    config=types.GenerateContentConfig(
        response_mime_type="application/json", response_schema=Fix
    ),
)
fix = resp.parsed
print("model:", resp.model_version, "| seconds:", round(time.time() - start, 1))
print("usage:", resp.usage_metadata.prompt_token_count, "in /",
      resp.usage_metadata.candidates_token_count, "out /",
      resp.usage_metadata.thoughts_token_count, "thinking")
print(fix.code)

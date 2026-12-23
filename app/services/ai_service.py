import os

from flask import current_app
from openai import OpenAI, OpenAIError


class AIUnavailable(Exception):
    pass


def generate(instructions, source, max_output_tokens=3500):
    provider = current_app.config["AI_PROVIDER"]
    if provider == "openrouter-free":
        key_name = "OPENROUTER_API_KEY"
        model = "openrouter/free"
        client_options = {"base_url": "https://openrouter.ai/api/v1"}
    elif provider == "openai":
        key_name = "OPENAI_API_KEY"
        model = os.environ.get("OPENAI_MODEL") or "gpt-4.1-mini"
        client_options = {}
    else:
        raise AIUnavailable("AI is unavailable. Check the AI_PROVIDER setting.")
    key = os.environ.get(key_name, "").strip()
    if not key:
        raise AIUnavailable(f"AI is unavailable. Configure {key_name} to enable it.")
    try:
        with OpenAI(api_key=key, timeout=50, max_retries=1, **client_options) as client:
            response = client.responses.create(
                model=model,
                instructions=instructions,
                input=source,
                max_output_tokens=max_output_tokens,
                store=False,
            )
    except OpenAIError as exc:
        current_app.logger.warning("AI request via %s failed (%s)", provider, type(exc).__name__)
        raise AIUnavailable("AI generation failed. Try again shortly.") from exc
    if response.status != "completed" or not response.output_text.strip():
        raise AIUnavailable("AI did not return a complete response. Try again.")
    return response.output_text.strip()

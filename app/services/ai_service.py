import asyncio
import os

from flask import current_app
from openai import AsyncOpenAI, OpenAI, OpenAIError


class AIUnavailable(Exception):
    pass


async def request_with_deadline(client_options, request_options, deadline):
    async with AsyncOpenAI(**client_options, timeout=deadline, max_retries=0) as client:
        return await asyncio.wait_for(client.responses.create(**request_options), timeout=deadline)


def generate(instructions, source, max_output_tokens=3500, *, deadline=None, reasoning_effort=None):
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
    client_options["api_key"] = key
    request_options = dict(model=model, instructions=instructions, input=source,
                           max_output_tokens=max_output_tokens, store=False)
    if reasoning_effort is not None:
        request_options["reasoning"] = {"effort": reasoning_effort}
    try:
        if deadline is None:
            with OpenAI(**client_options, timeout=50, max_retries=1) as client:
                response = client.responses.create(**request_options)
        else:
            response = asyncio.run(request_with_deadline(client_options, request_options, deadline))
    except (OpenAIError, TimeoutError) as exc:
        current_app.logger.warning("AI request via %s failed (%s)", provider, type(exc).__name__)
        raise AIUnavailable("AI generation failed. Try again shortly.") from exc
    if response.status != "completed" or not response.output_text.strip():
        raise AIUnavailable("AI did not return a complete response. Try again.")
    return response.output_text.strip()

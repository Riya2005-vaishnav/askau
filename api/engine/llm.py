"""Calls the AI model. One function, generate(), whatever the provider.

LLM_PROVIDER=bedrock  -> Amazon Bedrock Converse API (BEDROCK_MODEL_ID)
LLM_PROVIDER=openai   -> OpenAI chat completions (OPENAI_MODEL), the sandbox's fallback
LLM_PROVIDER=none     -> no model: generate() returns None and the engine uses extract-only answers
"""
import time

from . import config

_bedrock = None
_openai = None


def enabled() -> bool:
    return config.LLM_PROVIDER in ("bedrock", "openai", "ollama")


def model_name() -> str:
    return {"bedrock": config.BEDROCK_MODEL_ID, "openai": config.OPENAI_MODEL,
            "ollama": config.OLLAMA_MODEL}.get(config.LLM_PROVIDER, "none")


def generate(system: str, user: str, max_tokens: int = 700) -> dict | None:
    """Returns {"text", "input_tokens", "output_tokens"} or None when no model is configured."""
    if not enabled():
        return None
    last_exc = None
    for attempt in range(3):  # retries with backoff for throttling / timeouts
        try:
            if config.LLM_PROVIDER == "bedrock":
                return _bedrock_call(system, user, max_tokens)
            if config.LLM_PROVIDER == "ollama":
                return _ollama_call(system, user, max_tokens)
            return _openai_call(system, user, max_tokens)
        except Exception as exc:
            last_exc = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"model call failed: {last_exc}")


def _bedrock_call(system, user, max_tokens):
    global _bedrock
    if _bedrock is None:
        import boto3
        from botocore.config import Config
        _bedrock = boto3.client("bedrock-runtime", region_name=config.AWS_REGION,
                                config=Config(read_timeout=30, retries={"max_attempts": 2}))
    resp = _bedrock.converse(
        modelId=config.BEDROCK_MODEL_ID,
        system=[{"text": system}],
        messages=[{"role": "user", "content": [{"text": user}]}],
        inferenceConfig={"maxTokens": max_tokens, "temperature": 0.0},
    )
    text = "".join(part.get("text", "") for part in resp["output"]["message"]["content"])
    usage = resp.get("usage", {})
    return {"text": text, "input_tokens": usage.get("inputTokens", 0), "output_tokens": usage.get("outputTokens", 0)}


def _ollama_call(system, user, max_tokens):
    """Free local model for development (https://ollama.com). Nothing leaves the laptop."""
    import requests
    resp = requests.post(f"{config.OLLAMA_URL}/api/chat", timeout=180, json={
        "model": config.OLLAMA_MODEL,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "format": "json",            # forces valid JSON output
        "stream": False,
        "keep_alive": "30m",         # keep the model loaded between questions
        "options": {"temperature": 0, "num_predict": max_tokens, "num_ctx": 8192},
    })
    resp.raise_for_status()
    data = resp.json()
    return {"text": data["message"]["content"], "input_tokens": data.get("prompt_eval_count", 0),
            "output_tokens": data.get("eval_count", 0)}


def _openai_call(system, user, max_tokens):
    global _openai
    if _openai is None:
        from openai import OpenAI
        _openai = OpenAI(timeout=30)
    resp = _openai.chat.completions.create(
        model=config.OPENAI_MODEL, temperature=0, max_tokens=max_tokens,
        response_format={"type": "json_object"},
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
    )
    return {"text": resp.choices[0].message.content or "",
            "input_tokens": resp.usage.prompt_tokens, "output_tokens": resp.usage.completion_tokens}

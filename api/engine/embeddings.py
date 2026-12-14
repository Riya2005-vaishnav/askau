"""Turn text into vectors. Same code is used by the indexer (passages) and by search (questions).

Providers:
  local   - sentence-transformers model on this machine (default: intfloat/multilingual-e5-small,
            understands English and Hindi, 384 numbers per text)
  bedrock - Amazon Bedrock: cohere.embed-multilingual-v3 or amazon.titan-embed-text-v2:0
"""
import json
import threading

from . import config

_model = None
_client = None
_lock = threading.Lock()


def embed_passages(texts: list[str]) -> list[list[float]]:
    return _embed(texts, kind="passage")


def embed_query(text: str) -> list[float]:
    return _embed([text], kind="query")[0]


def _embed(texts: list[str], kind: str) -> list[list[float]]:
    if config.EMBED_PROVIDER == "bedrock":
        return _embed_bedrock(texts, kind)
    return _embed_local(texts, kind)


# ---------- local ----------
def _offline_if_cached() -> None:
    """Once the model is downloaded, load it without contacting Hugging Face: faster start,
    works offline, and no 'unauthenticated requests' warning."""
    import os
    from pathlib import Path
    hub = Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface")) / "hub"
    if (hub / ("models--" + config.EMBED_MODEL.replace("/", "--"))).exists():
        os.environ.setdefault("HF_HUB_OFFLINE", "1")



def _local_model():
    global _model
    if _model is None:
        with _lock:
            if _model is None:
                _offline_if_cached()
                from sentence_transformers import SentenceTransformer
                _model = SentenceTransformer(config.EMBED_MODEL)
    return _model


def _embed_local(texts, kind):
    model = _local_model()
    if "e5" in config.EMBED_MODEL.lower():
        # E5 models are trained with these prefixes; they matter for quality.
        prefix = "query: " if kind == "query" else "passage: "
        texts = [prefix + t for t in texts]
    vectors = model.encode(texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False)
    return [v.tolist() for v in vectors]


# ---------- bedrock ----------
def _bedrock():
    global _client
    if _client is None:
        import boto3
        _client = boto3.client("bedrock-runtime", region_name=config.AWS_REGION)
    return _client


def _embed_bedrock(texts, kind):
    model_id = config.EMBED_MODEL
    out: list[list[float]] = []
    if model_id.startswith("cohere."):
        input_type = "search_query" if kind == "query" else "search_document"
        for i in range(0, len(texts), 90):  # Cohere accepts up to 96 texts per call
            body = {"texts": [t[:2000] for t in texts[i:i + 90]],
                    "input_type": input_type, "truncate": "END"}
            resp = _bedrock().invoke_model(modelId=model_id, body=json.dumps(body))
            out.extend(json.loads(resp["body"].read())["embeddings"])
        return out
    # Titan text embeddings v2: one text per call
    for t in texts:
        body = {"inputText": t[:8000], "dimensions": config.EMBED_DIM, "normalize": True}
        resp = _bedrock().invoke_model(modelId=model_id, body=json.dumps(body))
        out.append(json.loads(resp["body"].read())["embedding"])
    return out

"""AskAU answer engine (Person A). Person B calls only answer_question()."""


def answer_question(session_id: str, message: str) -> dict:
    from .pipeline import answer_question as _answer
    return _answer(session_id, message)


def warmup() -> None:
    """Call once when the API server starts: loads the embedding model (~1 min the first time)
    and the AI model, so the first customer doesn't wait."""
    from . import answer, embeddings, llm
    embeddings.embed_query("warm up")
    # Load the AI model into memory and let it read the fixed instructions once: the model keeps
    # them cached, so every later question skips that part.
    if llm.enabled():
        try:
            llm.generate(answer.SYSTEM_PROMPT, "Reply with {}", max_tokens=1)
        except Exception:
            pass   # the first real question will simply be slower

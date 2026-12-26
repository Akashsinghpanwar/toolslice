"""Optional local BPE measurement using a named tiktoken encoding."""
from __future__ import annotations

from .core import ContractError


def count_tokens(before: bytes, after: bytes, encoding: str) -> tuple[int, int]:
    """Count literal compact JSON text, not provider message framing.

    The optional tokenizer can download its public vocabulary on first use.
    Payload text is passed only to the local tokenizer, never to a model/API.
    """
    try:
        import tiktoken
    except ImportError as exc:
        raise ContractError("token counting requires the optional tiktoken dependency") from exc
    try:
        codec = tiktoken.get_encoding(encoding)
        # Treat any special token-looking substring as literal JSON text.
        return (len(codec.encode_ordinary(before.decode("utf-8"))),
                len(codec.encode_ordinary(after.decode("utf-8"))))
    except Exception as exc:
        # Upstream errors may include raw text, URLs or parse excerpts.
        raise ContractError("could not initialize or use the requested tokenizer") from exc

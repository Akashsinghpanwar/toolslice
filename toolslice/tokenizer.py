"""Optional local BPE measurement using a named tiktoken encoding."""
from __future__ import annotations

from .core import ContractError


def _counts(payloads: tuple[bytes, ...], encoding: str) -> tuple[int, ...]:
    """Count literal compact JSON text, not provider message framing.

    The optional tokenizer can download its public vocabulary on first use.
    Payload text is passed only to the local tokenizer, never to a model/API.
    """
    try:
        import tiktoken
    except ImportError:
        raise ContractError("token counting requires the optional tiktoken dependency") from None
    try:
        codec = tiktoken.get_encoding(encoding)
        # Treat any special token-looking substring as literal JSON text.
        return tuple(len(codec.encode_ordinary(payload.decode("utf-8"))) for payload in payloads)
    except Exception:
        # Upstream errors may include raw text, URLs or parse excerpts.
        # Hide the cause in ordinary formatted/logged tracebacks as well.
        raise ContractError("could not initialize or use the requested tokenizer") from None

def count_tokens(before: bytes, after: bytes, encoding: str) -> tuple[int, int]:
    source, projected = _counts((before, after), encoding)
    return source, projected


def count_output_tokens(payload: bytes, encoding: str) -> int:
    return _counts((payload,), encoding)[0]

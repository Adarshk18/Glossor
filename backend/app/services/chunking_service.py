"""
Splits raw extracted document text into smaller , overlapping  "chunks" before embedding
"""

import tiktoken

_encoding = tiktoken.get_encoding("cl100k_base")

CHUNK_SIZE_TOKENS = 500

CHUNK_OVERLAP_TOKENS = 50


def count_tokens(text: str) -> int:
    return len(_encoding.encode(text))


def chunk_text(text: str) -> list[str]:
    if not text or not text.strip():
        return []

    token_ids = _encoding.encode(text)
    total_tokens = len(token_ids)

    if total_tokens <= CHUNK_SIZE_TOKENS:
        return [text.strip()]

    chunks: list[str] = []
    start = 0
    step = CHUNK_SIZE_TOKENS - CHUNK_OVERLAP_TOKENS

    while start < total_tokens:
        end = min(start + CHUNK_SIZE_TOKENS, total_tokens)
        chunk_token_ids = token_ids[start:end]
        chunk_str = _encoding.decode(chunk_token_ids).strip()

        if chunk_str:
            chunks.append(chunk_str)

        if end == total_tokens:
            break

        start += step

    return chunks

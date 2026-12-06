from __future__ import annotations

import unicodedata


def _tokens(name: str) -> frozenset[str]:
    text = unicodedata.normalize("NFKC", name).casefold()
    cleaned = "".join(" " if unicodedata.category(c)[0] in {"P", "S", "Z"} else c for c in text)
    return frozenset(cleaned.split())


def names_match(claimed: str, registered: str) -> bool:
    """Same words in any order, ignoring case and punctuation.

    Deliberately strict. Transliteration variants such as "Mohammed" and "Mohd" are
    not handled here; a later slice routes those cases to a fuzzy matcher and, if
    still unsure, to a human.
    """
    claimed_tokens, registered_tokens = _tokens(claimed), _tokens(registered)
    return bool(claimed_tokens) and claimed_tokens == registered_tokens

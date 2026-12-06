"""Constrained consent classifier: yes, no or unclear. Nothing else.

This is a deterministic, rule-based baseline. It never interprets free-form text
as consent; it grants only an unambiguous short "yes". Anything uncertain is
``UNCLEAR`` and the applicant is asked again. A statistical or LLM-backed
classifier can replace it by implementing the same protocol, and the evaluation
harness will compare the two on the same labelled utterances.
"""

from __future__ import annotations

import unicodedata
from typing import Protocol

from loan_wizard.schemas import ConsentStatus, Language

CLASSIFIER_VERSION = "consent-rules-1.0.0"

# A consent answer is short. A long monologue containing "yes" is not an answer to
# the scripted question.
MAX_WORDS = 12

# Phrases that make the answer unclear even if a yes/no word appears.
_HEDGES: tuple[tuple[str, ...], ...] = tuple(
    tuple(p.split())
    for p in (
        "maybe",
        "but",
        "if",
        "only",
        "unless",
        "not sure",
        "unsure",
        "dont know",
        "do not know",
        "depends",
        "what",
        "why",
        "repeat",
        "again",
        "pardon",
        "pata nahi",
        "pata nahin",
        "pata nhi",
        "shayad",
        "शायद",
        "पता नहीं",
        "पता नही",
        "ಗೊತ್ತಿಲ್ಲ",
    )
)

_NO: frozenset[str] = frozenset(
    {
        "no", "nope", "not", "dont", "never", "decline", "refuse", "disagree", "reject",
        "nahi", "nahin", "nhi", "नहीं", "नही", "illa", "ಇಲ್ಲ", "beda", "ಬೇಡ",
    }
)  # fmt: skip

_YES: frozenset[str] = frozenset(
    {
        "yes", "yeah", "yep", "yup", "sure", "ok", "okay", "agree", "agreed", "consent",
        "haan", "han", "haa", "ha", "ji", "jee", "theek", "thik", "sahi", "sahmat",
        "हाँ", "हां", "हा", "जी", "ठीक", "सही", "सहमत",
        "haudu", "houdu", "sari", "ಹೌದು", "ಸರಿ", "ಒಪ್ಪುತ್ತೇನೆ", "ಒಪ್ಪಿಗೆ",
    }
)  # fmt: skip

# Contain a "no" word but mean yes.
_POSITIVE_NO_PHRASES: tuple[tuple[str, ...], ...] = (("no", "problem"), ("no", "worries"))

# English negators this close before a "yes" word negate it ("do not agree"). A plain
# "no" does not: "no wait yes" is contradictory, so it stays unclear rather than
# being read as a refusal the applicant cannot take back.
_NEGATORS: frozenset[str] = frozenset({"not", "dont", "never"})
_NEGATION_WINDOW = 3


def _tokens(text: str) -> list[str]:
    text = unicodedata.normalize("NFKC", text).casefold()
    cleaned = []
    for char in text:
        if char in "'\u2019":  # "don't" -> "dont"
            continue
        category = unicodedata.category(char)[0]
        cleaned.append(" " if category in {"P", "S", "Z", "C"} else char)
    return "".join(cleaned).split()


def _find(tokens: list[str], phrase: tuple[str, ...]) -> int | None:
    width = len(phrase)
    for start in range(len(tokens) - width + 1):
        if tuple(tokens[start : start + width]) == phrase:
            return start
    return None


class ConsentClassifier(Protocol):
    version: str

    def classify(self, transcript: str, language: Language) -> ConsentStatus: ...


class RuleBasedConsentClassifier:
    """Baseline classifier. Pools the markers of every supported language, because
    people code-switch (Hinglish) regardless of the language they were prompted in.
    """

    version = CLASSIFIER_VERSION

    def classify(self, transcript: str, language: Language) -> ConsentStatus:
        tokens = _tokens(transcript)
        if not tokens or len(tokens) > MAX_WORDS:
            return ConsentStatus.UNCLEAR
        if any(_find(tokens, hedge) is not None for hedge in _HEDGES):
            return ConsentStatus.UNCLEAR

        positive_phrase = False
        for phrase in _POSITIVE_NO_PHRASES:
            start = _find(tokens, phrase)
            if start is not None:
                positive_phrase = True
                del tokens[start : start + len(phrase)]

        yes_positions = [i for i, t in enumerate(tokens) if t in _YES]
        negators = [i for i, t in enumerate(tokens) if t in _NEGATORS]
        affirmative = [
            i for i in yes_positions if not any(0 < i - n <= _NEGATION_WINDOW for n in negators)
        ]

        says_yes = bool(affirmative) or positive_phrase
        says_no = any(t in _NO for t in tokens)
        if says_yes and says_no:
            return ConsentStatus.UNCLEAR
        if says_yes:
            return ConsentStatus.GRANTED
        if says_no:
            return ConsentStatus.DENIED
        return ConsentStatus.UNCLEAR

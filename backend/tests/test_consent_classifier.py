from __future__ import annotations

import pytest

from loan_wizard.schemas import ConsentStatus, Language
from loan_wizard.verification import CLASSIFIER_VERSION, RuleBasedConsentClassifier

GRANTED = ConsentStatus.GRANTED
DENIED = ConsentStatus.DENIED
UNCLEAR = ConsentStatus.UNCLEAR

# A small labelled set. The evaluation harness will grow this and compare classifiers
# on it; today it doubles as a regression suite.
LABELLED: list[tuple[str, ConsentStatus]] = [
    # English
    ("yes", GRANTED),
    ("Yes!", GRANTED),
    ("Yes, I agree.", GRANTED),
    ("yeah sure", GRANTED),
    ("okay", GRANTED),
    ("I consent", GRANTED),
    ("no problem", GRANTED),
    ("no", DENIED),
    ("No.", DENIED),
    ("nope", DENIED),
    ("I do not agree", DENIED),
    ("I don't consent", DENIED),
    ("no I don't consent", DENIED),
    ("never", DENIED),
    # Hindi, Devanagari
    ("हाँ", GRANTED),
    ("हां जी", GRANTED),
    ("ठीक है", GRANTED),
    ("नहीं", DENIED),
    ("पता नहीं", UNCLEAR),
    ("शायद", UNCLEAR),
    # Hinglish
    ("haan", GRANTED),
    ("haan theek hai", GRANTED),
    ("sahmat hoon", GRANTED),
    ("nahi", DENIED),
    ("nahin chahiye", DENIED),
    ("pata nahi", UNCLEAR),
    ("haan nahi", UNCLEAR),
    # Kannada
    ("ಹೌದು", GRANTED),
    ("ಸರಿ", GRANTED),
    ("haudu", GRANTED),
    ("ಇಲ್ಲ", DENIED),
    ("beda", DENIED),
    ("ಗೊತ್ತಿಲ್ಲ", UNCLEAR),
    # Ambiguity must never become consent
    ("", UNCLEAR),
    ("   ", UNCLEAR),
    ("hello", UNCLEAR),
    ("I do", UNCLEAR),
    ("maybe", UNCLEAR),
    ("I am not sure", UNCLEAR),
    ("what?", UNCLEAR),
    ("why do you need it", UNCLEAR),
    ("yes no", UNCLEAR),
    ("no wait yes", UNCLEAR),
    ("ok but only if you delete it later", UNCLEAR),
    ("yes " + "blah " * 12, UNCLEAR),  # too long to be an answer
]


@pytest.mark.parametrize(("utterance", "expected"), LABELLED)
def test_labelled_utterances(utterance, expected):
    assert RuleBasedConsentClassifier().classify(utterance, Language.ENGLISH) is expected


def test_language_hint_does_not_change_the_result_because_people_code_switch():
    classifier = RuleBasedConsentClassifier()
    for language in Language:
        assert classifier.classify("haan", language) is GRANTED


def test_only_unambiguous_yes_grants_consent():
    """Property: anything that is not a clear short yes must not be GRANTED."""
    classifier = RuleBasedConsentClassifier()
    for utterance, expected in LABELLED:
        if expected is not GRANTED:
            assert classifier.classify(utterance, Language.ENGLISH) is not GRANTED


def test_is_deterministic_and_versioned():
    classifier = RuleBasedConsentClassifier()
    results = {classifier.classify("yes I agree", Language.ENGLISH) for _ in range(20)}
    assert results == {GRANTED}
    assert classifier.version == CLASSIFIER_VERSION

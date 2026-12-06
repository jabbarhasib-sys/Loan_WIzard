from __future__ import annotations

from enum import StrEnum


class ApplicationStatus(StrEnum):
    IN_PROGRESS = "in_progress"
    RECOLLECTING = "recollecting"
    MANUAL_REVIEW = "manual_review"
    OFFER_READY = "offer_ready"
    OFFER_ACCEPTED = "offer_accepted"
    REJECTED = "rejected"
    APPROVED_FOR_OFFER = "approved_for_offer"
    NO_OFFER = "no_offer"
    WITHDRAWN = "withdrawn"


class Language(StrEnum):
    ENGLISH = "en"
    HINDI = "hi"
    KANNADA = "kn"
    HINGLISH = "hi-en"


class ConsentStatus(StrEnum):
    GRANTED = "granted"
    DENIED = "denied"
    UNCLEAR = "unclear"
    NOT_CAPTURED = "not_captured"


class KycStatus(StrEnum):
    VERIFIED = "verified"
    FAILED = "failed"
    PENDING = "pending"


class LivenessStatus(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    PENDING = "pending"


class EmploymentType(StrEnum):
    SALARIED = "salaried"
    SELF_EMPLOYED = "self_employed"
    RETIRED = "retired"
    UNEMPLOYED = "unemployed"
    STUDENT = "student"


class RiskBand(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    VERY_HIGH = "very_high"


class FieldSource(StrEnum):
    TRANSCRIPT = "transcript"
    OCR = "ocr"
    BANK_STATEMENT = "bank_statement"
    USER_INPUT = "user_input"


class InputMode(StrEnum):
    VOICE = "voice"
    TEXT = "text"


class LivenessStep(StrEnum):
    TURN_HEAD_LEFT = "turn_head_left"
    TURN_HEAD_RIGHT = "turn_head_right"
    BLINK_TWICE = "blink_twice"
    SMILE = "smile"

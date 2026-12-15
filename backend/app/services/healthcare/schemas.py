"""Healthcare schemas — enums and constants.

No LLM / medical-diagnosis logic. Pure validation.
"""
from enum import Enum


class ProviderType(str, Enum):
    CLINIC = "CLINIC"
    DIAGNOSTIC = "DIAGNOSTIC"
    PHARMACY = "PHARMACY"
    HOSPITAL = "HOSPITAL"


class VerificationStatus(str, Enum):
    VERIFIED = "VERIFIED"
    PENDING = "PENDING"
    REVOKED = "REVOKED"


class QuoteStatus(str, Enum):
    DRAFT = "DRAFT"
    ISSUED = "ISSUED"
    ACCEPTED = "ACCEPTED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


class ConsentScope(str, Enum):
    RECIPIENT_ONLY = "RECIPIENT_ONLY"
    SENDER_SUMMARY = "SENDER_SUMMARY"
    SENDER_FULL = "SENDER_FULL"


QUOTE_TTL_HOURS = 24
SERVICE_DESCRIPTION_MAX_LEN = 200
CURRENCY_DEFAULT = "BDT"

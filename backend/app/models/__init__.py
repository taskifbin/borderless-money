"""Models package — re-exports for Alembic env.py."""

from app.db.database import Base
from app.models.docs import DocsConfig, TeamMember
from app.models.fraud import (
    Appeal,
    FlagCosign,
    FlagEvidence,
    FraudFlag,
    ProviderReport,
    ReportAudit,
    ReviewAction,
)
from app.models.healthcare import (
    HealthcareConsentAudit,
    HealthcareEmergencyAlert,
    HealthcareEmergencyOptIn,
    HealthcareInvoice,
    HealthcareProvider,
    HealthcareQuote,
)
from app.models.insurance import ClaimReferral, InsurancePartner, InsurancePolicy, InsuranceProduct
from app.models.protection import HealthVoucher, ProtectionPointsLedger, UserProtectionStatus, XpayBenefitPolicy
from app.models.savings import SavingsPlan
from app.models.savings_payment import DpsInstallmentPayment
from app.models.user import User

# Import other models here so Alembic sees them
# from app.models.transaction import Transaction  # future
# from app.models.quote import Quote  # future

__all__ = [
    "Base",
    "User",
    "DocsConfig",
    "TeamMember",
    "SavingsPlan",
    "DpsInstallmentPayment",
    "InsurancePartner",
    "InsuranceProduct",
    "InsurancePolicy",
    "ClaimReferral",
    "FraudFlag",
    "FlagEvidence",
    "ReviewAction",
    "FlagCosign",
    "Appeal",
    "ProviderReport",
    "ReportAudit",
    "HealthcareProvider",
    "HealthcareQuote",
    "HealthcareInvoice",
    "HealthcareEmergencyOptIn",
    "HealthcareEmergencyAlert",
    "HealthcareConsentAudit",
    "HealthVoucher",
    "ProtectionPointsLedger",
    "UserProtectionStatus",
    "XpayBenefitPolicy",
]

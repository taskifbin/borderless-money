import asyncio
import sys
from logging.config import fileConfig
from pathlib import Path

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context

# Ensure app is importable when alembic runs from backend/
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings
from app.db.database import Base
# Import all models so Alembic sees them for autogenerate
from app.models.docs import DocsConfig, TeamMember  # noqa: F401
from app.models.planning import (  # noqa: F401
    BudgetCategory,
    ExpenseRecord,
    FinancialPlan,
    PlanConsent,
    PlanNotification,
    RecurringExpense,
)
from app.models.savings import SavingsPlan  # noqa: F401
from app.models.savings_payment import DpsInstallmentPayment  # noqa: F401
from app.models.user import User  # noqa: F401
from app.models.fraud import (  # noqa: F401
    Appeal,
    FlagCosign,
    FlagEvidence,
    FraudFlag,
    ProviderReport,
    ReportAudit,
    ReviewAction,
)
from app.models.insurance import (  # noqa: F401
    ClaimReferral,
    InsurancePartner,
    InsurancePolicy,
    InsuranceProduct,
)
from app.models.healthcare import (  # noqa: F401
    HealthcareConsentAudit,
    HealthcareEmergencyAlert,
    HealthcareEmergencyOptIn,
    HealthcareInvoice,
    HealthcareProvider,
    HealthcareQuote,
)
from app.models.protection import (  # noqa: F401
    HealthVoucher,
    ProtectionPointsLedger,
    UserProtectionStatus,
    XpayBenefitPolicy,
)


# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Always override sqlalchemy.url from settings (env var DATABASE_URL)
# This ensures Docker (postgres) vs local (sqlite) is correctly picked up
# Use async URL for online migrations; offline will use sync_url
config.set_main_option("sqlalchemy.url", settings.DATABASE_URL)

# Interpret the config file for Python logging.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url = settings.sync_url
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Create async engine and run migrations online."""
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

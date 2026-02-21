"""Seed the database with default tenant and users."""
import logging
from .engine import async_session_factory
from .models import Tenant, User


SEED_TENANT_A_ID = "tenant-a-0001"
SEED_TENANT_B_ID = "tenant-b-0002"
SEED_USER_A_ID = "user-a-0001"
SEED_USER_B_ID = "user-b-0002"


async def seed_defaults():
    """Create default tenants and users if they don't exist."""
    async with async_session_factory() as session:
        # Tenant A
        existing = await session.get(Tenant, SEED_TENANT_A_ID)
        if not existing:
            session.add(Tenant(id=SEED_TENANT_A_ID, name="Tenant A"))
            session.add(User(id=SEED_USER_A_ID, tenant_id=SEED_TENANT_A_ID, name="Alice"))

        # Tenant B
        existing = await session.get(Tenant, SEED_TENANT_B_ID)
        if not existing:
            session.add(Tenant(id=SEED_TENANT_B_ID, name="Tenant B"))
            session.add(User(id=SEED_USER_B_ID, tenant_id=SEED_TENANT_B_ID, name="Bob"))

        await session.commit()
        logging.getLogger(__name__).info("Seed data ready")

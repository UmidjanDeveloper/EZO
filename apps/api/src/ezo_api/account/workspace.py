"""The hokimiyat's shared workspace.

The administrator keeps the hokimiyat's working data: the staff contact list and the
district projects (connected platforms such as Bandlik and Kelajak egasi). The hokim
works on the same data, not on an empty copy of their own. Everyone else keeps their own.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ezo_api.db.models import User


async def owner_id(db: AsyncSession, user_id: uuid.UUID) -> uuid.UUID:
    """Whose rows a user works on: for the hokim, the first active administrator's."""
    user = await db.get(User, user_id)
    if user is None or user.role != "hokim":
        return user_id
    admin = await db.scalar(
        select(User.id)
        .where(User.role == "super_admin", User.status == "active")
        .order_by(User.created_at)
        .limit(1)
    )
    return admin or user_id


def reads_shared(user: User) -> bool:
    """The hokim reads the administrator's projects but does not configure them."""
    return user.role == "hokim"

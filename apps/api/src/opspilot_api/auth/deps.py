"""Request authentication, CSRF protection, RBAC checks and tenant-scoped DB sessions."""

import hmac
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from opspilot_api.auth.permissions import Permission, permissions_for
from opspilot_api.auth.sessions import SessionStore, get_session_store
from opspilot_api.core.config import get_settings
from opspilot_api.core.db import system_session, tenant_session
from opspilot_api.tenancy.models import Membership, Role, Tenant, User

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@dataclass(frozen=True, slots=True)
class Principal:
    user_id: uuid.UUID
    tenant_id: uuid.UUID
    tenant_name: str
    email: str
    display_name: str
    role: Role
    permissions: frozenset[Permission]
    csrf_token: str

    def can(self, permission: Permission) -> bool:
        return permission in self.permissions


async def current_principal(
    request: Request, store: Annotated[SessionStore, Depends(get_session_store)]
) -> Principal:
    settings = get_settings()
    sid = request.cookies.get(settings.session_cookie_name)
    if not sid:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    data = await store.get(sid)
    if data is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired")

    if request.method not in SAFE_METHODS:
        sent = request.headers.get("x-csrf-token", "")
        if not hmac.compare_digest(sent, data.csrf_token):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "CSRF token missing or invalid")

    # Re-check membership on every request so revoked access takes effect at once.
    async with system_session() as db:
        row = (
            await db.execute(
                select(Membership, User, Tenant)
                .join(User, User.id == Membership.user_id)
                .join(Tenant, Tenant.id == Membership.tenant_id)
                .where(Membership.user_id == data.user_id, Membership.tenant_id == data.tenant_id)
            )
        ).first()
    if row is None:
        await store.delete(sid)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Membership revoked")
    membership, user, tenant = row
    return Principal(
        user_id=user.id,
        tenant_id=tenant.id,
        tenant_name=tenant.name,
        email=user.email,
        display_name=user.display_name,
        role=membership.role,
        permissions=permissions_for(membership.role),
        csrf_token=data.csrf_token,
    )


CurrentPrincipal = Annotated[Principal, Depends(current_principal)]


def require(permission: Permission) -> Callable[[Principal], Awaitable[Principal]]:
    async def checker(principal: CurrentPrincipal) -> Principal:
        if not principal.can(permission):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Missing permission {permission}")
        return principal

    return checker


async def tenant_db(principal: CurrentPrincipal) -> AsyncIterator[AsyncSession]:
    """One transaction per request, scoped to the caller's tenant (RLS)."""
    async with tenant_session(principal.tenant_id) as session:
        yield session


# scope="function": commit BEFORE the response is sent, so a failed commit can never
# be reported to the client as success.
TenantDB = Annotated[AsyncSession, Depends(tenant_db, scope="function")]

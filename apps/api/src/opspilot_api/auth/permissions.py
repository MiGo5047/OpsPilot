"""RBAC: each role maps to an explicit permission set. Deny by default."""

import enum

from opspilot_api.tenancy.models import Role


class Permission(enum.StrEnum):
    INVENTORY_READ = "inventory:read"
    INVENTORY_WRITE = "inventory:write"
    IMPORTS_RUN = "imports:run"
    AI_USE = "ai:use"
    PROPOSALS_READ = "proposals:read"
    PROPOSALS_DECIDE = "proposals:decide"
    AUDIT_READ = "audit:read"


_VIEWER = {Permission.INVENTORY_READ, Permission.PROPOSALS_READ}
_OPERATOR = _VIEWER | {Permission.INVENTORY_WRITE, Permission.IMPORTS_RUN, Permission.AI_USE}
_MANAGER = _OPERATOR | {Permission.PROPOSALS_DECIDE, Permission.AUDIT_READ}
_OWNER = set(_MANAGER)

ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.VIEWER: frozenset(_VIEWER),
    Role.OPERATOR: frozenset(_OPERATOR),
    Role.MANAGER: frozenset(_MANAGER),
    Role.OWNER: frozenset(_OWNER),
}


def permissions_for(role: Role) -> frozenset[Permission]:
    return ROLE_PERMISSIONS.get(role, frozenset())

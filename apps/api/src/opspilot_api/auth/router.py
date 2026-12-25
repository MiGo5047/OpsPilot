"""Authentication: OIDC authorization code + PKCE, server-side sessions, dev login (local only)."""

import time
import uuid
from functools import lru_cache
from typing import Annotated, Any

import httpx
from authlib.common.security import generate_token
from authlib.integrations.httpx_client import AsyncOAuth2Client
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from joserfc import jwt
from joserfc.jwk import KeySet
from pydantic import BaseModel, Field
from sqlalchemy import select

from opspilot_api.auth.deps import CurrentPrincipal
from opspilot_api.auth.sessions import SessionStore, get_session_store
from opspilot_api.core.config import Settings, get_settings
from opspilot_api.core.db import system_session
from opspilot_api.tenancy.models import Membership, Tenant, User

router = APIRouter(prefix="/auth", tags=["auth"])

Store = Annotated[SessionStore, Depends(get_session_store)]
LOGIN_STATE_TTL = 600


class MeOut(BaseModel):
    user_id: uuid.UUID
    email: str
    display_name: str
    tenant_id: uuid.UUID
    tenant_name: str
    role: str
    permissions: list[str]
    csrf_token: str


class AuthConfig(BaseModel):
    oidc_enabled: bool
    dev_login_enabled: bool
    dev_users: list[dict[str, str]]


class DevLogin(BaseModel):
    email: str = Field(min_length=3, max_length=320)


def _set_cookie(response: Response, sid: str, settings: Settings) -> None:
    response.set_cookie(
        settings.session_cookie_name,
        sid,
        max_age=settings.session_ttl_seconds,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


async def _start_session(store: SessionStore, response: Response, user_id: uuid.UUID) -> None:
    async with system_session() as db:
        membership = await db.scalar(
            select(Membership).where(Membership.user_id == user_id).order_by(Membership.created_at)
        )
    if membership is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Your account has no access to any workspace"
        )
    sid, _ = await store.create(user_id, membership.tenant_id)
    _set_cookie(response, sid, get_settings())


@router.get("/config", response_model=AuthConfig)
async def auth_config() -> AuthConfig:
    s = get_settings()
    dev_enabled = s.dev_login_enabled and s.environment in ("local", "test")
    users: list[dict[str, str]] = []
    if dev_enabled:
        async with system_session() as db:
            rows = (
                await db.execute(
                    select(User.email, User.display_name, Membership.role, Tenant.name)
                    .join(Membership, Membership.user_id == User.id)
                    .join(Tenant, Tenant.id == Membership.tenant_id)
                    .order_by(Tenant.name, User.email)
                )
            ).all()
        users = [{"email": e, "name": n, "role": r.value, "tenant": t} for e, n, r, t in rows]
    return AuthConfig(oidc_enabled=s.oidc_enabled, dev_login_enabled=dev_enabled, dev_users=users)


@router.post("/dev-login", status_code=status.HTTP_204_NO_CONTENT)
async def dev_login(body: DevLogin, store: Store) -> Response:
    s = get_settings()
    if not (s.dev_login_enabled and s.environment in ("local", "test")):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    async with system_session() as db:
        user = await db.scalar(select(User).where(User.email == body.email))
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unknown user")
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    await _start_session(store, response, user.id)
    return response


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request, store: Store) -> Response:
    s = get_settings()
    sid = request.cookies.get(s.session_cookie_name)
    if sid:
        await store.delete(sid)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(s.session_cookie_name, path="/")
    return response


@router.get("/me", response_model=MeOut)
async def me(principal: CurrentPrincipal) -> MeOut:
    return MeOut(
        user_id=principal.user_id,
        email=principal.email,
        display_name=principal.display_name,
        tenant_id=principal.tenant_id,
        tenant_name=principal.tenant_name,
        role=principal.role.value,
        permissions=sorted(p.value for p in principal.permissions),
        csrf_token=principal.csrf_token,
    )


# ---------------------------------------------------------------- OIDC


@lru_cache
def _metadata_cache() -> dict[str, tuple[float, dict[str, Any]]]:
    return {}


async def _fetch_json(url: str) -> dict[str, Any]:
    cache = _metadata_cache()
    hit = cache.get(url)
    if hit and hit[0] > time.time():
        return hit[1]
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        data: dict[str, Any] = resp.json()
    cache[url] = (time.time() + 3600, data)
    return data


def _client(s: Settings) -> AsyncOAuth2Client:
    return AsyncOAuth2Client(
        client_id=s.oidc_client_id,
        client_secret=s.oidc_client_secret.get_secret_value() if s.oidc_client_secret else None,
        redirect_uri=s.oidc_redirect_uri,
        scope="openid email profile",
        code_challenge_method="S256",
    )


def _require_oidc() -> Settings:
    s = get_settings()
    if not s.oidc_enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "OIDC is not configured")
    return s


@router.get("/login")
async def login(store: Store) -> RedirectResponse:
    s = _require_oidc()
    meta = await _fetch_json(f"{s.oidc_issuer.rstrip('/')}/.well-known/openid-configuration")  # type: ignore[union-attr]
    verifier, nonce = generate_token(64), generate_token(32)
    async with _client(s) as client:
        url, state = client.create_authorization_url(
            meta["authorization_endpoint"], code_verifier=verifier, nonce=nonce
        )
    await store.put_login_state(state, {"verifier": verifier, "nonce": nonce}, LOGIN_STATE_TTL)
    return RedirectResponse(url, status_code=status.HTTP_302_FOUND)


@router.get("/callback")
async def callback(request: Request, store: Store, code: str, state: str) -> RedirectResponse:
    s = _require_oidc()
    saved = await store.pop_login_state(state)
    if saved is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Login expired or invalid state; try again"
        )
    issuer = s.oidc_issuer.rstrip("/")  # type: ignore[union-attr]
    meta = await _fetch_json(f"{issuer}/.well-known/openid-configuration")
    async with _client(s) as client:
        token = await client.fetch_token(
            meta["token_endpoint"], code=code, code_verifier=saved["verifier"]
        )
    jwks = KeySet.import_key_set(await _fetch_json(meta["jwks_uri"]))  # type: ignore[arg-type]
    id_token = jwt.decode(token["id_token"], jwks, algorithms=["RS256", "ES256", "PS256"])
    jwt.JWTClaimsRegistry(
        leeway=60,
        iss={"essential": True, "value": meta.get("issuer", issuer)},
        aud={"essential": True, "value": s.oidc_client_id or ""},
        nonce={"essential": True, "value": saved["nonce"]},
        sub={"essential": True},
        exp={"essential": True},
    ).validate(id_token.claims)
    claims = id_token.claims

    async with system_session() as db:
        user = await db.scalar(
            select(User).where(
                User.oidc_issuer == claims["iss"], User.oidc_subject == claims["sub"]
            )
        )
        if user is None:
            # Accounts are provisioned by invitation: match a pre-created user by verified email.
            email = claims.get("email") if claims.get("email_verified") else None
            user = await db.scalar(select(User).where(User.email == email)) if email else None
            if user is None or not user.oidc_subject.startswith("invited:"):
                raise HTTPException(status.HTTP_403_FORBIDDEN, "No OpsPilot account for this login")
            user.oidc_issuer, user.oidc_subject = claims["iss"], claims["sub"]
        user.display_name = str(claims.get("name") or user.display_name)
        user_id = user.id

    response = RedirectResponse(f"{s.frontend_url}/dashboard", status_code=status.HTTP_302_FOUND)
    await _start_session(store, response, user_id)
    return response

import os
import secrets
import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

SUPABASE_JWT_SECRET = os.getenv("SUPABASE_JWT_SECRET", "")
# A project made since Supabase moved to signing keys signs tokens with a key pair (ES256 or RS256) and publishes the
# public keys here; an older one signs with SUPABASE_JWT_SECRET (HS256). Either, or both, may be set.
SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
_jwks: jwt.PyJWKClient | None = None
# Local development only: requests without a token act as an ownerless local user
ALLOW_ANONYMOUS = os.getenv("ALLOW_ANONYMOUS", "").lower() == "true"
# ponytail: private beta gate. Loops run shell commands inside the backend pod, so a
# Supabase signup can't be enough on its own. Replace once runs are sandboxed.
ALLOWED_USER_IDS = {u.strip() for u in os.getenv("ALLOWED_USER_IDS", "").split(",") if u.strip()}
# Anyone who signs up may run sessions (in a sandbox, on their own key, within routes/sessions.py's limits)
OPEN_SIGNUPS = os.getenv("OPEN_SIGNUPS", "").lower() == "true"

# The Loop Runner for Jira server's own credential. It never names a user: it says which Jira site a request is for
# (X-Loop-Runner-Installation), and the site's link to an account (routes/integrations.py) decides whose it is.
SERVICE_TOKEN = os.getenv("LOOP_RUNNER_SERVICE_TOKEN", "")
SERVICE_USER = "service:jira"  # a site no one has linked: its sessions belong to the service

security = HTTPBearer(auto_error=False)


def is_service(token: str | None) -> bool:
    return bool(SERVICE_TOKEN and token and secrets.compare_digest(token, SERVICE_TOKEN))


def service_user(installation: str | None) -> dict:
    """Whose request the Jira server is making: the account linked to that Jira site, or the service itself."""
    from routes.integrations import linked_account
    linked = linked_account(installation) if installation else None
    user = {"sub": linked[0] if linked else SERVICE_USER, "service": True, "installation": installation}
    return {**user, "email": linked[1]} if linked and linked[1] else user  # for their company's shared pipelines


def _signing_keys() -> jwt.PyJWKClient:
    global _jwks
    if _jwks is None:
        # Fetched once and cached; a key Supabase rotates in is fetched when a token names it
        _jwks = jwt.PyJWKClient(f"{SUPABASE_URL}/auth/v1/.well-known/jwks.json", cache_keys=True)
    return _jwks


def _decode(token: str) -> dict:
    algorithm = jwt.get_unverified_header(token).get("alg")
    if algorithm in ("ES256", "RS256"):
        if not SUPABASE_URL:
            raise jwt.InvalidTokenError("Auth is not configured: set SUPABASE_URL to check this token")
        try:
            key = _signing_keys().get_signing_key_from_jwt(token).key
        except jwt.PyJWKClientError as e:
            raise jwt.InvalidTokenError(f"Couldn't get Supabase's signing key: {e}")
    elif algorithm == "HS256":
        if not SUPABASE_JWT_SECRET:
            raise jwt.InvalidTokenError("Auth is not configured: set SUPABASE_JWT_SECRET to check this token")
        key = SUPABASE_JWT_SECRET
    else:
        raise jwt.InvalidTokenError(f"Unsupported token algorithm {algorithm!r}")
    # The algorithm is pinned to the key's kind, so a token can't pick a weaker one
    return jwt.decode(token, key, algorithms=[algorithm], audience="authenticated", options={"require": ["sub"]})


def resolve_user(token: str | None) -> dict | None:
    """Return the verified user. None only means anonymous local use (ALLOW_ANONYMOUS)."""
    if not token:
        if ALLOW_ANONYMOUS:
            return None
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        user = _decode(token)
    except jwt.InvalidTokenError as e:
        raise HTTPException(status_code=401, detail=str(e))
    if not ALLOW_ANONYMOUS and not OPEN_SIGNUPS and user["sub"] not in ALLOWED_USER_IDS:
        raise HTTPException(status_code=403, detail="Account not enabled for this beta")
    return user


async def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(security),
) -> dict:
    if not creds:
        raise HTTPException(status_code=401, detail="Not authenticated")
    if is_service(creds.credentials):
        return service_user(request.headers.get("x-loop-runner-installation"))
    user = resolve_user(creds.credentials)
    if user is None:  # only anonymous local use resolves to no one, and these routes need someone
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user


async def get_optional_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(security),
) -> dict | None:
    token = creds.credentials if creds else None
    if is_service(token):
        return service_user(request.headers.get("x-loop-runner-installation"))
    return resolve_user(token)


def user_id(user: dict) -> str:
    return user["sub"]

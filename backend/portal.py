"""Lets the Stamp'd admin portal drive this Loop Runner from the browser, and nothing else.

The portal (https://admin.getstampd.org by default, LOOP_RUNNER_PORTAL_ORIGINS to change) sends a token that only this
machine knows: it's made on first start (~/.loop-runner/portal-token) and handed over through the one-time link printed
at startup. Any other website is refused, for websockets too, which browsers don't protect on their own. Requests with
no Origin (the desktop app, curl on this machine) work as before."""
import os
import secrets
from pathlib import Path

PORTAL_ORIGINS = {o.strip().rstrip("/") for o in os.getenv("LOOP_RUNNER_PORTAL_ORIGINS", "https://admin.getstampd.org").split(",") if o.strip()}
TOKEN_FILE = Path(os.getenv("LOOP_RUNNER_PORTAL_TOKEN_FILE", str(Path.home() / ".loop-runner" / "portal-token")))
HEADER = b"x-loop-runner-token"


def portal_token() -> str:
    if not TOKEN_FILE.exists():
        TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
        TOKEN_FILE.write_text(secrets.token_urlsafe(32))
        TOKEN_FILE.chmod(0o600)
    return TOKEN_FILE.read_text().strip()


def pairing_links() -> list[str]:
    return [f"{origin}/admin/coding#pair={portal_token()}" for origin in sorted(PORTAL_ORIGINS)]


class PortalGuard:
    """ASGI middleware, outermost, so it sees websockets and CORS preflights before anything else."""

    def __init__(self, app, other_origins: set[str]):
        self.app = app
        self.other = {o.rstrip("/") for o in other_origins}  # this machine's own website, which logs in its own way

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers") or [])
        origin = headers.get(b"origin", b"").decode().rstrip("/")
        if not origin or origin in self.other:
            return await self.app(scope, receive, send)
        if origin not in PORTAL_ORIGINS:
            return await _refuse(scope, send, 403, "This Loop Runner only accepts the Stamp'd admin portal.")
        preflight = scope["type"] == "http" and scope["method"] == "OPTIONS"
        if not preflight:
            query = dict(p.split("=", 1) for p in scope.get("query_string", b"").decode().split("&") if "=" in p)
            sent = headers.get(HEADER, b"").decode() or query.get("token", "")
            if not secrets.compare_digest(sent, portal_token()):
                return await _refuse(scope, send, 401, "Not paired: open the pairing link this Loop Runner printed when it started.", origin)

        async def send_with_pna(message):
            # Chrome asks before an https page talks to localhost (Private Network Access)
            if preflight and message["type"] == "http.response.start":
                message["headers"] = [*message.get("headers", []), (b"access-control-allow-private-network", b"true")]
            await send(message)
        await self.app(scope, receive, send_with_pna)


async def _refuse(scope, send, status: int, text: str, portal_origin: str | None = None):
    if scope["type"] == "websocket":
        await send({"type": "websocket.close", "code": 4403 if status == 403 else 4401})
        return
    headers = [(b"content-type", b"text/plain")]
    if portal_origin:  # so the portal can read "not paired" instead of seeing a failed request
        headers += [(b"access-control-allow-origin", portal_origin.encode()), (b"vary", b"Origin")]
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": text.encode()})

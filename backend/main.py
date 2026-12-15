from dotenv import load_dotenv
load_dotenv()

import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from database import init_db
from ratelimit import rate_limit
from routes.sessions import router as sessions_router
from routes.analytics import router as analytics_router
from routes.ws import router as ws_router
from routes.chat import router as chat_router
from routes.keys import router as keys_router
from routes.test_gen import router as test_gen_router
from routes.pipelines import router as pipelines_router
from routes.integrations import router as integrations_router
from routes.devices import router as devices_router
from core.workspace import HOSTED
from portal import PORTAL_ORIGINS, PortalGuard, pairing_links

app = FastAPI(title="Loop Runner")

# Added before CORS so CORS wraps it: browsers can't read a 429 without CORS headers
app.add_middleware(BaseHTTPMiddleware, dispatch=rate_limit)
# The website's addresses, comma-separated (a hosted site can have its own domain and a vercel.app one)
SITES = [o.strip() for o in os.getenv("CORS_ORIGIN", "http://localhost:3000").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    # The admin portal too, on this machine only: a hosted server runs on API keys and has its own login
    allow_origins=[*SITES, *([] if HOSTED else sorted(PORTAL_ORIGINS))],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if not HOSTED:
    app.add_middleware(PortalGuard, other_origins=set(SITES))  # added last, so it runs first

app.include_router(sessions_router)
app.include_router(analytics_router)
app.include_router(ws_router)
app.include_router(keys_router)
app.include_router(pipelines_router)
app.include_router(integrations_router)
app.include_router(devices_router)
# Chat and test generation work on a folder on this machine, so a server other people use leaves them out
if not HOSTED:
    app.include_router(chat_router)
    app.include_router(test_gen_router)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.on_event("startup")
async def on_startup():
    init_db()
    # Runs waiting for a person's approval when the server stopped carry on; the answer may come any time
    from core.workspace import resume_waiting
    from routes.ws import broadcast

    def broadcast_for(session_id: str):
        async def send(msg: dict):
            await broadcast(session_id, msg)
        return send
    carried = resume_waiting(broadcast_for)
    if carried:
        print(f"Carried on {len(carried)} run(s) waiting for approval: {', '.join(carried)}", flush=True)
    if not HOSTED:
        print("To use this Loop Runner from the admin portal, open this link once:\n  " + "\n  ".join(pairing_links()), flush=True)

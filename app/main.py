import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

from .api import admin, auth, channels, media, messages, polls, webhooks, ws_router
from .database import DB_PATH, UPLOAD_DIR, init_db
from .icons import ensure_pwa_icons
from .push import ensure_vapid_keys
from .services.common import _RATE_BUCKETS, run_retention_and_maintenance  # noqa: F401


async def _periodic_maintenance_loop():
    try:
        await asyncio.sleep(30)
        while True:
            try:
                await run_retention_and_maintenance(vacuum=False)
            except Exception:
                pass
            await asyncio.sleep(86400)
    except asyncio.CancelledError:
        pass


@asynccontextmanager
async def lifespan(_: FastAPI):
    await init_db()
    ensure_vapid_keys()
    ensure_pwa_icons()
    maint_task = asyncio.create_task(_periodic_maintenance_loop())
    try:
        yield
    finally:
        maint_task.cancel()
        try:
            await maint_task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="Conversations", version="0.6.3", lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=1024)
app.mount("/static", StaticFiles(directory="app/static"), name="static")


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/static/"):
        response.headers.setdefault("Cache-Control", "public, max-age=86400")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; manifest-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; "
        "connect-src 'self' ws: wss:; style-src 'self' 'unsafe-inline'; script-src 'self'",
    )
    return response


app.include_router(media.router)
app.include_router(auth.router)
app.include_router(channels.router)
app.include_router(messages.router)
app.include_router(polls.router)
app.include_router(webhooks.router)
app.include_router(admin.router)
app.include_router(ws_router.router)

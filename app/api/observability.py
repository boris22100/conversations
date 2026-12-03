import os
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from .. import database as db_mod
from ..auth import COOKIE_NAME, decode_token
from ..services.common import is_admin_2fa_required, require_admin
from ..services.metrics import render_prometheus_metrics

router = APIRouter()


@router.get("/healthz")
async def healthcheck():
    db = await db_mod.get_db()
    try:
        cur = await db.execute("SELECT 1;")
        await cur.fetchone()
        jm_cur = await db.execute("PRAGMA journal_mode;")
        jm = str((await jm_cur.fetchone())[0]).lower()
        return {
            "status": "ok",
            "version": "0.6.5",
            "db": "ok",
            "journal_mode": jm,
        }
    except Exception as exc:
        return JSONResponse(
            status_code=503,
            content={"status": "degraded", "version": "0.6.5", "db": str(exc)},
        )
    finally:
        await db.close()


@router.get("/metrics")
async def prometheus_metrics(request: Request):
    configured_token = os.getenv("METRICS_TOKEN", "").strip()
    authorized = False

    if configured_token:
        auth_header = request.headers.get("authorization", "")
        bearer = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
        query_tok = request.query_params.get("token", "").strip()
        candidate = bearer or query_tok
        if candidate and secrets.compare_digest(candidate, configured_token):
            authorized = True

    if not authorized:
        cookie_tok = request.cookies.get(COOKIE_NAME)
        token_data = decode_token(cookie_tok) if cookie_tok else None
        if token_data:
            db = await db_mod.get_db()
            try:
                cur = await db.execute("SELECT role, totp_enabled FROM users WHERE id = ?", (token_data["id"],))
                row = await cur.fetchone()
            finally:
                await db.close()
            if row and row["role"] == "admin":
                if not is_admin_2fa_required() or bool(row["totp_enabled"]):
                    authorized = True

    if not authorized:
        raise HTTPException(401, "Accès aux métriques refusé (jeton METRICS_TOKEN ou session administrateur requis).")

    body = await render_prometheus_metrics("0.6.5")
    return Response(content=body, media_type="text/plain; version=0.0.4; charset=utf-8")


@router.get("/api/admin/audit-logs")
async def list_audit_logs(
    limit: int = 50,
    offset: int = 0,
    user: dict = Depends(require_admin),
):
    clamped_limit = max(1, min(limit, 200))
    clamped_offset = max(0, offset)
    db = await db_mod.get_db()
    try:
        cur = await db.execute(
            """
            SELECT id, actor_id, actor_username, action, target_type, target_id, details, ip_address, created_at
            FROM audit_logs
            ORDER BY id DESC
            LIMIT ? OFFSET ?
            """,
            (clamped_limit, clamped_offset),
        )
        return [dict(r) for r in await cur.fetchall()]
    finally:
        await db.close()

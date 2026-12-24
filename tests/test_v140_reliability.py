"""Régressions fiabilité & observabilité v1.4.0 (A3, A4, B6, B7, C12)."""

import asyncio

import pytest
from fastapi.testclient import TestClient

import app.database as db_mod
import app.main as main_mod
from app.main import app
from app.ws import manager, SEND_QUEUE_MAX


# ---------------------------------------------------------------------------
# Fixtures isolées (même modèle que test_v110/test_v132)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module", autouse=True)
def isolated_v140_db(tmp_path_factory):
    tmp_dir = tmp_path_factory.mktemp("conv_v140")
    orig = (db_mod.DATA_DIR, db_mod.DB_PATH, db_mod.UPLOAD_DIR, main_mod.DB_PATH, main_mod.UPLOAD_DIR)
    db_mod.DATA_DIR = str(tmp_dir)
    db_mod.DB_PATH = str(tmp_dir / "conversations.db")
    db_mod.UPLOAD_DIR = str(tmp_dir / "uploads")
    main_mod.DB_PATH = db_mod.DB_PATH
    main_mod.UPLOAD_DIR = db_mod.UPLOAD_DIR
    yield
    db_mod.DATA_DIR, db_mod.DB_PATH, db_mod.UPLOAD_DIR, main_mod.DB_PATH, main_mod.UPLOAD_DIR = orig


@pytest.fixture(scope="module")
def admin_client():
    try:
        from app.services.metrics import _COUNTERS

        _COUNTERS.clear()
    except Exception:
        pass
    with TestClient(app) as client:
        client.post("/api/auth/register", json={"username": "admin140", "password": "password123"})
        yield client


def _chan_id(client: TestClient) -> int:
    return client.get("/api/channels").json()[0]["id"]


class _StubWebSocket:
    """WebSocket factice : send_json bloquant pour simuler un client lent."""

    def __init__(self, block: bool = False):
        self.block = block
        self.sent: list = []
        self.closed_code: int | None = None
        self._release = asyncio.Event()

    def unblock(self):
        self._release.set()

    async def send_json(self, payload):
        if self.block:
            await self._release.wait()
        self.sent.append(payload)

    async def close(self, code: int = 1000):
        self.closed_code = code


# ---------------------------------------------------------------------------
# A3 : backpressure — un client lent est déconnecté (1013), le serveur n'accumule pas
# ---------------------------------------------------------------------------

def test_a3_slow_client_disconnected_when_queue_full():
    async def scenario():
        stub = _StubWebSocket(block=True)
        uid = 98_001
        # Injection directe d'une connexion bloquée (comme après ws.accept()).
        manager.active.setdefault(uid, set()).add(stub)
        from app.ws import _ClientConnection

        conn = _ClientConnection(uid, stub)
        manager._conns[stub] = conn

        try:
            # On remplit la file : le sender est bloqué sur le premier send_json,
            # donc la file monte jusqu'à la limite puis refuse.
            payload = {"type": "message", "content": "x"}
            flooded = False
            for _ in range(SEND_QUEUE_MAX + 10):
                await manager.send_to_users([uid], payload)
                if stub.closed_code is not None:
                    flooded = True
                    break
            assert flooded, "Le client lent aurait dû être déconnecté (1013)"
            assert stub.closed_code == 1013
            assert uid not in manager.active, "La connexion lente doit être retirée du registre"
        finally:
            stub.unblock()
            await manager.disconnect(uid, stub)

    asyncio.run(scenario())


def test_a3_fast_client_receives_all_messages():
    async def scenario():
        stub = _StubWebSocket(block=False)
        uid = 98_002
        manager.active.setdefault(uid, set()).add(stub)
        from app.ws import _ClientConnection

        conn = _ClientConnection(uid, stub)
        manager._conns[stub] = conn
        try:
            payload = {"type": "message", "content": "flux"}
            for _ in range(SEND_QUEUE_MAX + 5):
                await manager.send_to_users([uid], payload)
            # Laisser la tâche d'envoi vider la file.
            for _ in range(100):
                await asyncio.sleep(0.01)
                if len(stub.sent) >= SEND_QUEUE_MAX + 5:
                    break
            assert len(stub.sent) == SEND_QUEUE_MAX + 5, "Un client rapide doit tout recevoir, sans perte"
            assert stub.closed_code is None
        finally:
            await manager.disconnect(uid, stub)

    asyncio.run(scenario())


# ---------------------------------------------------------------------------
# A4 : arrêt gracieux — annonce + fermeture propre de toutes les connexions
# ---------------------------------------------------------------------------

def test_a4_shutdown_notifies_and_closes_all():
    async def scenario():
        stub = _StubWebSocket(block=False)
        uid = 98_003
        manager.active.setdefault(uid, set()).add(stub)
        from app.ws import _ClientConnection

        conn = _ClientConnection(uid, stub)
        manager._conns[stub] = conn
        try:
            await asyncio.wait_for(manager.shutdown(), timeout=5.0)
            assert {"type": "server_shutdown", "reason": "restart"} in stub.sent
            assert stub.closed_code == 1001
            assert manager.active == {}
            assert manager._conns == {}
        finally:
            await manager.disconnect(uid, stub)

    asyncio.run(scenario())


# ---------------------------------------------------------------------------
# B7 : X-Request-ID — généré, réutilisé s'il est sûr, renvoyé au client
# ---------------------------------------------------------------------------

def test_b7_request_id_header(admin_client):
    r = admin_client.get("/api/setup-status")
    rid = r.headers.get("X-Request-ID")
    assert rid and len(rid) == 16

    # Un identifiant sûr fourni par le client est conservé
    r = admin_client.get("/api/setup-status", headers={"X-Request-ID": "mon-id-de-trace-1234"})
    assert r.headers["X-Request-ID"] == "mon-id-de-trace-1234"

    # Un identifiant dangereux (injection) est remplacé
    r = admin_client.get("/api/setup-status", headers={"X-Request-ID": "bad id\nwith newline!!"})
    rid = r.headers["X-Request-ID"]
    assert "\n" not in rid and " " not in rid and len(rid) == 16


# ---------------------------------------------------------------------------
# B6 : métriques enrichies (compteurs WS, histogramme HTTP, version de schéma)
# ---------------------------------------------------------------------------

def test_b6_metrics_include_new_series(admin_client):
    from app.services.metrics import render_prometheus_metrics

    body = asyncio.run(render_prometheus_metrics("1.4.0"))
    for expected in [
        "conversations_db_schema_version",
        "conversations_ws_messages_sent_total",
        "conversations_ws_slow_client_disconnects_total",
        "conversations_rate_limit_hits_total",
        "conversations_http_request_duration_seconds_bucket",
        "conversations_http_request_duration_seconds_bucket{le=\"+Inf\"}",
    ]:
        assert expected in body, f"Série {expected} absente des métriques"


def test_b6_rate_limit_hits_counter_increments(admin_client):
    from app.services.common import check_rate_limit, _RATE_BUCKETS
    from app.services.metrics import _COUNTERS

    key = "test:counter:b6"
    _RATE_BUCKETS.pop(key, None)
    for _ in range(3):
        assert check_rate_limit(key, 3, 60) is True
    before = _COUNTERS.get("rate_limit_hits_total", 0)
    assert check_rate_limit(key, 3, 60) is False
    assert _COUNTERS["rate_limit_hits_total"] == before + 1
    _RATE_BUCKETS.pop(key, None)


# ---------------------------------------------------------------------------
# C12 : signature binaire des uploads (anti-usurpation du Content-Type)
# ---------------------------------------------------------------------------

PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
    b"\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00"
    b"\x00\x00IEND\xaeB`\x82"
)


def test_c12_upload_signature_mismatch_rejected(admin_client):
    cid = _chan_id(admin_client)

    # Du texte déguisé en PNG -> refusé
    r = admin_client.post(
        f"/api/channels/{cid}/upload",
        files={"file": ("fake.png", b"<html><script>alert(1)</script></html>", "image/png")},
        data={"content": "", "is_voice": "false"},
    )
    assert r.status_code == 400, r.text
    assert "incompatible" in r.json()["detail"]

    # Du HTML déguisé en PDF -> refusé
    r = admin_client.post(
        f"/api/channels/{cid}/upload",
        files={"file": ("fake.pdf", b"<html>payload</html>", "application/pdf")},
        data={"content": "", "is_voice": "false"},
    )
    assert r.status_code == 400, r.text


def test_c12_upload_signature_match_accepted(admin_client):
    cid = _chan_id(admin_client)

    # Vrai PNG déclaré en image/png -> accepté
    r = admin_client.post(
        f"/api/channels/{cid}/upload",
        files={"file": ("real.png", PNG_BYTES, "image/png")},
        data={"content": "", "is_voice": "false"},
    )
    assert r.status_code == 200, r.text

    # Texte déclaré en text/plain -> accepté
    r = admin_client.post(
        f"/api/channels/{cid}/upload",
        files={"file": ("note.txt", b"hello conversations", "text/plain")},
        data={"content": "", "is_voice": "false"},
    )
    assert r.status_code == 200, r.text

    # Binaire NUL déclaré en text/plain -> refusé
    r = admin_client.post(
        f"/api/channels/{cid}/upload",
        files={"file": ("bin.txt", b"abc\x00def", "text/plain")},
        data={"content": "", "is_voice": "false"},
    )
    assert r.status_code == 400, r.text


# ---------------------------------------------------------------------------
# A1 (rappel) : le curseur /api/sync reste correct après les évolutions WS
# ---------------------------------------------------------------------------

def test_a1_sync_cursor_bootstrap(admin_client):
    r = admin_client.get("/api/sync", params={"after_id": 0})
    assert r.status_code == 200
    data = r.json()
    assert data["messages"] == []
    assert isinstance(data["latest_id"], int)
    assert data["latest_id"] >= 0

from collections import defaultdict
import os

from .. import database as db_mod
from .common import get_dir_size
from ..ws import manager

_HTTP_REQUESTS: dict[tuple[str, str], int] = defaultdict(int)
_HTTP_DURATION_SUM: float = 0.0
_HTTP_DURATION_COUNT: int = 0

# B6 : histogramme à bornes fixes (Prometheus) pour la latence HTTP.
_HTTP_DURATION_BUCKETS = (0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)
_HTTP_DURATION_BUCKET_COUNTS: dict[float, int] = defaultdict(int)

# B6 : compteurs applicatifs génériques (WS, rate limiting, etc.).
_COUNTERS: dict[str, int] = defaultdict(int)


def record_http_request(method: str, status_code: int, duration_sec: float) -> None:
    global _HTTP_DURATION_SUM, _HTTP_DURATION_COUNT
    status_class = f"{int(status_code) // 100}xx"
    _HTTP_REQUESTS[(method.upper(), status_class)] += 1
    duration_sec = max(0.0, float(duration_sec))
    _HTTP_DURATION_SUM += duration_sec
    _HTTP_DURATION_COUNT += 1
    for bound in _HTTP_DURATION_BUCKETS:
        if duration_sec <= bound:
            _HTTP_DURATION_BUCKET_COUNTS[bound] += 1


def incr_metric(key: str, n: int = 1) -> None:
    """Incrémente un compteur applicatif exposé sous conversations_<key>."""
    _COUNTERS[key] += n


_COUNTER_HELP = {
    "ws_messages_sent_total": "Messages et événements poussés avec succès via WebSocket.",
    "ws_slow_client_disconnects_total": "Connexions WebSocket fermées pour client trop lent (file d'envoi pleine).",
    "ws_dead_connection_cleanups_total": "Nettoyages de sockets WebSocket morts détectés par les tâches d'envoi.",
    "rate_limit_hits_total": "Requêtes refusées (429) par la limitation de débit en mémoire.",
    "uploads_rejected_signature_total": "Pièces jointes refusées : signature binaire incompatible avec le MIME déclaré.",
}


async def render_prometheus_metrics(version: str) -> str:
    ws_sockets = sum(len(conns) for conns in manager.active.values())
    ws_online = len(manager.online_user_ids())

    users_total = 0
    channels_total = 0
    messages_total = 0
    polls_total = 0
    schema_version = 0

    db = await db_mod.get_db()
    try:
        for table, key in (
            ("users", "users"),
            ("channels", "channels"),
            ("messages", "messages"),
            ("polls", "polls"),
        ):
            cur = await db.execute(f"SELECT COUNT(*) AS c FROM {table}")
            val = int((await cur.fetchone())["c"])
            if key == "users":
                users_total = val
            elif key == "channels":
                channels_total = val
            elif key == "messages":
                messages_total = val
            elif key == "polls":
                polls_total = val
        ver_cur = await db.execute("PRAGMA user_version;")
        schema_version = int((await ver_cur.fetchone())[0])
    finally:
        await db.close()

    db_bytes = 0
    for suffix in ("", "-wal", "-shm"):
        p = f"{db_mod.DB_PATH}{suffix}"
        if os.path.isfile(p):
            db_bytes += os.path.getsize(p)

    uploads_bytes = get_dir_size(db_mod.UPLOAD_DIR)

    lines = [
        "# HELP conversations_info Informations de build de l'instance Conversations.",
        "# TYPE conversations_info gauge",
        f'conversations_info{{version="{version}"}} 1',
        "# HELP conversations_ws_active_connections Nombre de sockets WebSocket actifs.",
        "# TYPE conversations_ws_active_connections gauge",
        f"conversations_ws_active_connections {ws_sockets}",
        "# HELP conversations_ws_online_users Nombre d'utilisateurs actuellement en ligne.",
        "# TYPE conversations_ws_online_users gauge",
        f"conversations_ws_online_users {ws_online}",
        "# HELP conversations_users_total Nombre total de comptes utilisateurs.",
        "# TYPE conversations_users_total gauge",
        f"conversations_users_total {users_total}",
        "# HELP conversations_channels_total Nombre total de canaux et discussions directes.",
        "# TYPE conversations_channels_total gauge",
        f"conversations_channels_total {channels_total}",
        "# HELP conversations_messages_total Nombre total de messages enregistrés.",
        "# TYPE conversations_messages_total gauge",
        f"conversations_messages_total {messages_total}",
        "# HELP conversations_polls_total Nombre total de sondages créés.",
        "# TYPE conversations_polls_total gauge",
        f"conversations_polls_total {polls_total}",
        "# HELP conversations_db_schema_version Version de schéma SQLite (PRAGMA user_version).",
        "# TYPE conversations_db_schema_version gauge",
        f"conversations_db_schema_version {schema_version}",
        "# HELP conversations_db_size_bytes Taille totale de la base SQLite et de son journal WAL en octets.",
        "# TYPE conversations_db_size_bytes gauge",
        f"conversations_db_size_bytes {db_bytes}",
        "# HELP conversations_uploads_size_bytes Espace disque occupé par les pièces jointes en octets.",
        "# TYPE conversations_uploads_size_bytes gauge",
        f"conversations_uploads_size_bytes {uploads_bytes}",
        "# HELP conversations_http_requests_total Total des requêtes HTTP traitées par méthode et classe de statut.",
        "# TYPE conversations_http_requests_total counter",
    ]
    for (method, status_class), count in sorted(_HTTP_REQUESTS.items()):
        lines.append(f'conversations_http_requests_total{{method="{method}",status="{status_class}"}} {count}')

    lines.extend([
        "# HELP conversations_http_request_duration_seconds Durée des requêtes HTTP en secondes (histogramme).",
        "# TYPE conversations_http_request_duration_seconds histogram",
    ])
    cumulative = 0
    for bound in _HTTP_DURATION_BUCKETS:
        cumulative = _HTTP_DURATION_BUCKET_COUNTS[bound]
        lines.append(
            f'conversations_http_request_duration_seconds_bucket{{le="{bound}"}} {cumulative}'
        )
    lines.append('conversations_http_request_duration_seconds_bucket{le="+Inf"} ' f"{_HTTP_DURATION_COUNT}")
    lines.extend([
        f"conversations_http_request_duration_seconds_sum {_HTTP_DURATION_SUM:.6f}",
        f"conversations_http_request_duration_seconds_count {_HTTP_DURATION_COUNT}",
    ])

    # Compteurs déclarés toujours exposés (y compris à 0) + compteurs ad hoc.
    for key in sorted(set(_COUNTER_HELP) | set(_COUNTERS)):
        count = _COUNTERS.get(key, 0)
        help_text = _COUNTER_HELP.get(key, f"Compteur applicatif {key}.")
        lines.extend([
            f"# HELP conversations_{key} {help_text}",
            f"# TYPE conversations_{key} counter",
            f"conversations_{key} {count}",
        ])
    return "\n".join(lines) + "\n"

"""Buckets de rate-limit en mémoire (mono-instance) — extrait de services/common.py (1.5 R3).

Les clés sont des chaînes (ex. "login:fail:{ip}:{user}") ; purge des entrées expirées
au-delà de 256 clés. État mémoire : réinitialisé au redémarrage, non partagé entre workers.
"""

import time
from collections import defaultdict

_RATE_BUCKETS: dict[str, list[float]] = defaultdict(list)
_RATE_BUCKET_EXPIRY: dict[str, float] = {}


def check_rate_limit(key: str, max_calls: int, window_sec: float) -> bool:
    now = time.monotonic()
    if len(_RATE_BUCKETS) > 256:
        expired = [k for k, exp in _RATE_BUCKET_EXPIRY.items() if exp <= now]
        for k in expired:
            _RATE_BUCKETS.pop(k, None)
            _RATE_BUCKET_EXPIRY.pop(k, None)

    bucket = [t for t in _RATE_BUCKETS.get(key, ()) if now - t < window_sec]
    if len(bucket) >= max_calls:
        _RATE_BUCKETS[key] = bucket
        _RATE_BUCKET_EXPIRY[key] = now + window_sec
        # B6 : compteur de refus, exposé sous conversations_rate_limit_hits_total.
        try:
            from .metrics import incr_metric

            incr_metric("rate_limit_hits_total")
        except Exception:
            pass
        return False
    bucket.append(now)
    _RATE_BUCKETS[key] = bucket
    _RATE_BUCKET_EXPIRY[key] = now + window_sec
    return True


def record_rate_event(key: str, window_sec: float) -> int:
    """Enregistre un événement (ex. échec de connexion) et renvoie le total courant."""
    now = time.monotonic()
    bucket = [t for t in _RATE_BUCKETS.get(key, ()) if now - t < window_sec]
    bucket.append(now)
    _RATE_BUCKETS[key] = bucket
    _RATE_BUCKET_EXPIRY[key] = now + window_sec
    return len(bucket)


def clear_rate_key(key: str) -> None:
    _RATE_BUCKETS.pop(key, None)
    _RATE_BUCKET_EXPIRY.pop(key, None)

# <img src="app/static/icon.svg" alt="Conversations" width="32" align="absmiddle" /> Conversations

[![CI](https://github.com/boris22100/conversations/actions/workflows/docker.yml/badge.svg)](https://github.com/boris22100/conversations/actions/workflows/docker.yml)
[![Android](https://github.com/boris22100/conversations/actions/workflows/android.yml/badge.svg)](https://github.com/boris22100/conversations/actions/workflows/android.yml)
[![Docker Image](https://img.shields.io/badge/ghcr.io-boris22100%2Fconversations-2496ED)](https://ghcr.io/boris22100/conversations)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB)](pyproject.toml)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**Conversations** est une application de messagerie d'équipe auto-hébergée, légère et souveraine, conçue pour tenir dans **un seul conteneur Docker** sans dépendance externe (ni Redis, ni PostgreSQL, ni service tiers).

## Présentation

- **Espaces isolés** : plusieurs Espaces cloisonnés sur une même instance (canaux, messages directs, annuaire, recherche et webhooks isolés), avec icône personnalisable, invitations dédiées, gestion des membres/rôles (`owner`, `admin`, `member`) et suppression d'Espace (hors `Principal`).
- **Temps réel & hors-ligne** : WebSockets avec heartbeat, rattrapage automatique (`GET /api/sync`), file d'attente locale (*Outbox*) et accusés de lecture persistants.
- **Canaux, médias & recherche** : canaux publics/privés, messages directs, sourdine par canal, badge PWA, messages épinglés, citations, réactions, éditions, pièces jointes, notes vocales (`1x`, `1.5x`, `2x`), galerie média et recherche SQLite FTS5.
- **Sondages & visio** : sondages natifs en direct et lancement de salle Jitsi Meet.
- **Interface sobre** : thèmes **Sombre** et **Clair**, icônes SVG monochromes et mise en page responsive bureau/mobile.
- **Sécurité & souveraineté** : exécution non-root (`UID 1000`), `bcrypt`, 2FA TOTP (RFC 6238) avec codes de secours, SSO OpenID Connect (PKCE `S256`), export RGPD, suppression de compte, rétention configurable et journal d'audit.
- **Intégrations & suivi** : webhooks entrants (natif, *Maintenant*, Discord/Slack), webhooks sortants HMAC-SHA256, sondes `/livez` + `/readyz` + `/healthz` et métriques Prometheus (`/metrics`).
- **Sessions par appareil** : liste et révocation des appareils connectés (`GET /api/profile/sessions`, `DELETE /api/profile/sessions/{sid}`, `POST /api/profile/sessions/revoke-others`) — voir `OPERATIONS.md` pour l'exploitation (sauvegardes, rotation de `SECRET_KEY`, VAPID, incidents).

## Installation

### Déploiement Docker Compose

```yaml
services:
  conversations:
    image: ghcr.io/boris22100/conversations:latest
    container_name: conversations
    restart: unless-stopped
    ports:
      - "127.0.0.1:8005:8000"
    volumes:
      - ./data:/data
    environment:
      - DATA_DIR=/data
      # SECRET_KEY : ne pas la définir (générée automatiquement dans /data/.secret_key)
      - COOKIE_SECURE=true
      # IP du reverse proxy pour des rate-limits par client réel :
      # - FORWARDED_ALLOW_IPS=172.18.0.5
      - PIN_ROLE=member
      - ALLOW_SPACE_CREATION=false
      - REQUIRE_ADMIN_2FA=false
      - MAX_UPLOAD_MB=25
      - MAX_STORAGE_MB=2048
      - RETENTION_DAYS=0
```

Déployer :

```bash
mkdir -p data && chown -R 1000:1000 data
docker compose up -d
curl -s [http://127.0.0.1:8005/healthz](http://127.0.0.1:8005/healthz)
```

### Mise à jour

L'application fonctionne en **mono-conteneur** avec volume persistant `/data`. Les migrations SQLite s'exécutent automatiquement au démarrage.

```bash
mkdir -p backups
docker compose stop && cp -a data/conversations.db "backups/conversations-$(date +%F-%H%M).db"
docker compose pull && docker compose up -d && curl -s [http://127.0.0.1:8005/healthz](http://127.0.0.1:8005/healthz)
```

### Test de charge (objectifs de fiabilité)

La stabilité temps réel est vérifiable à chaque release avec [k6](https://k6.io) :

```bash
# Jeton Bearer (API mobile) :
TOKEN=$(curl -s -X POST http://127.0.0.1:8005/api/auth/login \
  -H "X-Client-Type: mobile" -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"password123"}' | sed -n 's/.*"access_token":"\([^"]*\)".*/\1/p')

BASE_URL=http://127.0.0.1:8005 TOKEN="$TOKEN" CHANNEL_ID=1 VUS=200 DURATION=2m \
  k6 run tools/loadtest/ws_load.js
```

Objectifs : **0 message perdu** (`ws_messages_missing == 0`) et **p95 latence d'écho < 250 ms**. Chaque connexion dispose d'une file d'envoi bornée (256 messages) : un client trop lent est déconnecté (1013) au lieu de saturer le serveur, et un `docker compose restart` annonce `server_shutdown` aux clients avant fermeture propre (1001) — aucun message perdu lors des mises à jour.

### Corrélation des logs

Chaque requête porte un identifiant de corrélation : l'en-tête `X-Request-ID` entrant est réutilisé s'il est sûr, sinon généré ; il est renvoyé au client et disponible dans toute ligne de log applicative via `%(request_id)s`. En cas d'incident, un utilisateur peut fournir l'identifiant affiché par son client pour une recherche immédiate dans les logs.

## Configuration

| Variable | Défaut | Description |
| :--- | :--- | :--- |
| `DATA_DIR` | `/data` | Répertoire persistant (`conversations.db`, `uploads/`, `avatars/`, clés). |
| `SECRET_KEY` | *(auto)* | Clé JWT HS256 (min. 32 caractères). Générée dans `/data/.secret_key` au premier démarrage si absente ; les valeurs d'exemple sont refusées. Rotation sans déconnexion générale : voir `OPERATIONS.md` § 2. |
| `SECRET_KEY_PREVIOUS` | *(vide)* | Ancienne(s) clé(s) JWT (séparées par des virgules), utilisées uniquement au décodage pendant une rotation (7 jours max, durée de vie des jetons). |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1` | IP(s) de confiance pour `X-Forwarded-For` derrière un reverse proxy. |
| `COOKIE_SECURE` | `true` | Attribut `Secure` sur les cookies (`false` uniquement en HTTP local). |
| `PIN_ROLE` | `member` | Rôle autorisé à épingler (`member` ou `admin`). |
| `ALLOW_SPACE_CREATION` | `false` | Autorise les non-admins à créer de nouveaux Espaces. |
| `REQUIRE_ADMIN_2FA` | `false` | Bloque `/api/admin/*` tant que l'admin n'a pas activé le 2FA. |
| `MAX_UPLOAD_MB` | `25` | Taille maximale par fichier envoyé (Mo). |
| `MAX_STORAGE_MB` | `2048` | Quota maximal cumulé de `uploads/` (Mo). |
| `RETENTION_DAYS` | `0` | Rétention des messages et logs d'audit en jours (`0` = illimitée). |
| `VAPID_SUBJECT` | `mailto:admin@conversations.local` | Contact administrateur Web Push VAPID. |
| `METRICS_TOKEN` | *(vide)* | Jeton Bearer requis sur `/metrics` hors session admin. |
| `OIDC_ISSUER_URL` | *(vide)* | URL de l'émetteur OpenID Connect. |
| `OIDC_CLIENT_ID` | *(vide)* | Identifiant client OIDC. |
| `OIDC_CLIENT_SECRET` | *(vide)* | Secret client OIDC (optionnel en PKCE pur). |
| `OIDC_REDIRECT_URI` | *(auto)* | URI de callback explicite si nécessaire derrière proxy. |
| `OIDC_PROVIDER_NAME` | `SSO / OIDC` | Libellé du bouton SSO. |
| `OIDC_SCOPES` | `openid profile email` | Scopes OIDC demandés. |
| `OIDC_AUTO_PROVISION` | `true` | Création automatique d'un compte local au premier login OIDC. |
| `OIDC_AUTO_LINK` | `false` | Liaison automatique par e-mail **complet stocké et vérifié** (colonne `users.email`, renseignée uniquement par le provisionnement OIDC avec `email_verified=true`) — les comptes locaux sans e-mail vérifié ne sont jamais liés (désactivée par défaut). |
| `OIDC_AUTO_LINK_DOMAINS` | *(vide)* | Domaine(s) autorisés pour la liaison automatique OIDC, séparés par des virgules. |

## Documentation

Historique des versions : [`CHANGELOG.md`](CHANGELOG.md) — Sécurité : [`SECURITY.md`](SECURITY.md) — Accessibilité : [`ACCESSIBILITY.md`](ACCESSIBILITY.md).

Conçu en binôme avec **Gemini** — Licence **MIT**.

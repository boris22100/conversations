# <img src="app/static/icon.svg" alt="Conversations" width="32" align="absmiddle" /> Conversations

[![Release](https://img.shields.io/github/v/release/boris22100/conversations?include_prereleases&style=flat-square&color=48B17F)](https://github.com/boris22100/conversations/releases) [![Docker](https://img.shields.io/badge/docker-ghcr.io-0D3A4D?style=flat-square)](https://github.com/boris22100/conversations/pkgs/container/conversations) [![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square)](requirements.txt) [![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?style=flat-square)](requirements.txt) [![SQLite](https://img.shields.io/badge/SQLite-WAL%20%2B%20FTS5-003B57?style=flat-square)](app/database.py) [![License](https://img.shields.io/badge/license-MIT-0D3A4D?style=flat-square)](LICENSE)

Messagerie temps réel auto-hébergée, légère et souveraine. Conçue dans un **seul conteneur Docker non-root** (**Python 3.12 / FastAPI + SQLite WAL + WebSockets natifs**), sans base de données externe ni dépendance CDN.

> 📖 **Documentation associée** : consultez le **[CHANGELOG](CHANGELOG.md)**, la politique de sécurité **[SECURITY.md](SECURITY.md)** et la déclaration d'accessibilité **[ACCESSIBILITY.md](ACCESSIBILITY.md)**.

---

## 🎯 Périmètre de la série `v0.6`

- **Interface 100 % française & autonome** : aucun appel à un CDN tiers (police système, Tailwind CSS compilé en statique au build Docker, icônes et QR codes générés localement en SVG).
- **Monoconteneur souverain** : exécution sous utilisateur non-root (`conv`, `UID 1000`), base SQLite embarquée en mode WAL avec migrations versionnées (`PRAGMA user_version = 3`), aucune dépendance externe obligatoire.

---

## ✨ Fonctionnalités

- **Canaux, Messages directs & Temps réel résilient** : canaux publics, privés, discussions directes (DM) et espace de notes personnelles `(moi)`, statuts de présence (*En ligne*, *Absent*, *Occupé*, *Hors ligne*) avec anti-rebond et absence automatique configurable, indicateur de frappe, pagination de l'historique, persistance des non-lus, heartbeat WebSocket (`ping`/`pong`) et rattrapage automatique des messages manqués (`GET /api/sync`) après coupure réseau.
- **Sondages natifs temps réel** : création depuis la barre de saisie (question, 2 à 8 options, choix unique ou multiple), vote, changement d'avis et clôture diffusés en direct via WebSocket (`poll_update`).
- **Médias, Vocaux & Lightbox** : envoi de fichiers (glisser-déposer, `Ctrl+V`, trombone), aperçu plein écran des images via une visionneuse **Lightbox** pilotable au clavier avec téléchargement direct, et notes vocales (`MediaRecorder` Opus/WebM) avec contrôle de vitesse de lecture (`1x`, `1.5x`, `2x`).
- **Expression, Citations & Brouillons** : formatage Markdown local sécurisé, coloration des blocs de code avec bouton *Copier*, réactions emoji validées, réponses/citations vérifiées par canal, messages épinglés (jusqu'à 25 par canal), autocomplétion `@pseudo` avec notifications prioritaires (y compris en mode *Occupé* pour les mentions et contacts **VIP**), et brouillons persistés par canal (`localStorage`).
- **Authentification, SSO OIDC & 2FA** : comptes locaux hachés avec `bcrypt`, liens d'invitation à durée et usages bornés, **2FA TOTP (RFC 6238)** avec QR code SVG local et 8 codes de secours HMAC-SHA256, politique `REQUIRE_ADMIN_2FA` pour les administrateurs, et connexion **OpenID Connect (OIDC / SSO)** optionnelle (**PKCE `S256` + vérification JWKS**) compatible Stalwart, Authentik, Keycloak ou Pocket ID.
- **Visioconférence & Webhooks** : lancement d'un salon Jitsi en un clic (URL configurable), webhooks entrants multi-formats (natif Conversations/Slack/Mattermost, Discord, Maintenant, Alertmanager/Grafana, JSON/texte générique) avec icône personnalisable, et webhooks sortants signés en **HMAC-SHA256**.
- **Recherche, Souveraineté RGPD & Observabilité** : recherche plein texte instantanée via SQLite `FTS5`, export complet des données personnelles en archive `.zip`, suppression de compte en libre-service, rétention automatique (`RETENTION_DAYS`) et maintenance SQLite (`VACUUM` + optimisation FTS5), journal d'audit administrateur, sauvegarde à chaud `.db`, sonde `/healthz` et métriques **Prometheus** (`/metrics`).
- **Expérience PWA & Mobile-first** : tiroir latéral coulissant sur smartphone (`< 768px`), installable sur bureau et mobile, notifications Web Push (VAPID) navigateur fermé, et **3 thèmes accessibles** (*BoWiz*, *Sombre*, *Clair*).

---

## 📋 Matrice de support

| Composant | Version / Cible supportée | Notes |
| :--- | :--- | :--- |
| **Backend & API** | **Python 3.12**, **FastAPI**, **Uvicorn** | Architecture modulaire (`app/api/`, `app/services/`), compression Gzip native |
| **Base de données** | **SQLite 3** (mode `WAL`, `FTS5`, `foreign_keys=ON`) | Migrations versionnées (`PRAGMA user_version`), sauvegarde à chaud via `sqlite3.backup()` |
| **Frontend & PWA** | HTML5, **Tailwind CSS v3** (compilé), JS Vanilla, Service Worker | Zéro dépendance CDN, CSP stricte `script-src 'self'` sans script inline |
| **SSO / OIDC** | Fournisseurs **OpenID Connect** standards (optionnel) | Testé avec Stalwart Mail Server, compatible Authentik, Keycloak, Pocket ID |
| **Navigateurs cibles** | Chrome / Chromium / Edge, Firefox, Safari (Desktop & Mobile) | HTTPS requis pour cookies `Secure`, Web Push VAPID, micro et installation PWA |

---

## 🌱 Sobriété & Green-IT

- **Image Docker compacte** : construite en multi-stage sur `python:3.12-alpine` (`linux/amd64` & `linux/arm64`), sans compilateur ni cache `pip` dans l'image finale.
- **Zéro service annexe** : pas de Redis, pas de PostgreSQL, pas de broker externe — un seul processus Python + SQLite suffit pour une équipe ou un collectif.
- **Réseau & navigateur allégés** : assets statiques versionnés (`?v=0.6.8`), compression Gzip, et absence totale de frameworks lourds ou trackers externes.

---

## 🏗️ Architecture & Persistance

Conversations est organisé autour d'une API REST et WebSocket FastAPI découpée par domaine (`auth`, `oidc`, `channels`, `messages`, `polls`, `media`, `webhooks`, `admin`, `observability`, `ws_router`).

- **Un seul volume persistant (`/data`)** contenant :
  - `conversations.db` *(+ `-wal` / `-shm`)* : base SQLite principale ;
  - `uploads/` : pièces jointes et notes vocales ;
  - `avatars/` : photos de profil et icônes de webhooks (converties localement en WebP `256×256`) ;
  - `.secret_key`, `.vapid_private.pem`, `.vapid_public.txt` : clés générées automatiquement au premier démarrage si non fournies par l'environnement.

---

## 🚀 Déploiement rapide (Docker Compose)

### 1. Préparer le répertoire et `docker-compose.yml`

```bash
mkdir -p conversations/data && cd conversations
sudo chown -R 1000:1000 data
docker network create proxy-net 2>/dev/null || true
```

Créez le fichier `docker-compose.yml` :

```yaml
services:
  conversations:
    image: ghcr.io/boris22100/conversations:latest
    container_name: conversations
    restart: unless-stopped
    pull_policy: always
    ports:
      - "127.0.0.1:8005:8000"
    environment:
      - DATA_DIR=/data
      # Recommandé derrière un reverse proxy HTTPS (passer à "false" en HTTP local)
      - COOKIE_SECURE=true
      # Taille max par fichier (Mo) et quota global de stockage (Mo)
      - MAX_UPLOAD_MB=25
      - MAX_STORAGE_MB=1024
      # Optionnel : généré automatiquement dans /data/.secret_key si omis (32 car. min si défini)
      # - SECRET_KEY=remplace-moi-par-une-cle-aleatoire-de-plus-de-32-caracteres
      # Optionnel : politique de rétention et sécurité admin
      # - RETENTION_DAYS=0
      # - REQUIRE_ADMIN_2FA=false
      # Optionnel : authentification OpenID Connect (SSO)
      # - OIDC_ISSUER_URL=https://auth.mondomaine.fr
      # - OIDC_CLIENT_ID=conversations
      # - OIDC_CLIENT_SECRET=votre-secret-oidc
      # - OIDC_PROVIDER_NAME=SSO
      # - OIDC_AUTO_PROVISION=true
      # Optionnel : jeton Bearer pour le scraping Prometheus sur /metrics
      # - METRICS_TOKEN=un-jeton-secret-prometheus
    volumes:
      - ./data:/data
    networks:
      - proxy-net

networks:
  proxy-net:
    external: true
```

### 2. Démarrer l'instance

```bash
docker compose pull && docker compose up -d
```

Au premier accès, le premier compte créé devient automatiquement **administrateur** et le canal `#général` est initialisé.

> **Note :** exposez l'application derrière un reverse proxy **HTTPS** (Traefik, Pangolin, Caddy, Nginx) avec `COOKIE_SECURE=true`. HTTPS est également exigé par les navigateurs pour l'accès au microphone (vocaux), les notifications Web Push et l'installation PWA.

### Variables d'environnement

| Variable | Description | Défaut |
| :--- | :--- | :--- |
| `DATA_DIR` | Répertoire de stockage persistant (SQLite, uploads, avatars, clés) | `/data` |
| `COOKIE_SECURE` | Active l'attribut `Secure` sur les cookies de session et d'état OIDC | `false` *(mettre `true` en HTTPS)* |
| `SECRET_KEY` | Clé de signature JWT (≥ 32 caractères aléatoires, placeholders refusés) | *(auto-générée dans `/data/.secret_key`)* |
| `MAX_UPLOAD_MB` | Taille maximale autorisée par pièce jointe (en Mo) | `25` |
| `MAX_STORAGE_MB` | Quota disque maximal cumulé pour les fichiers envoyés (en Mo) | `1024` |
| `RETENTION_DAYS` | Suppression automatique des messages plus anciens que *N* jours (`0` = désactivé) | `0` |
| `REQUIRE_ADMIN_2FA` | Impose l'activation du TOTP 2FA aux administrateurs pour accéder à l'administration | `false` |
| `OIDC_ISSUER_URL` | URL de l'émetteur OpenID Connect (active le bouton SSO si couplé à `OIDC_CLIENT_ID`) | *(vide)* |
| `OIDC_CLIENT_ID` | Identifiant du client OAuth2/OIDC | *(vide)* |
| `OIDC_CLIENT_SECRET` | Secret du client OIDC (laisser vide pour un client public PKCE pur) | *(vide)* |
| `OIDC_PROVIDER_NAME` | Libellé affiché sur le bouton de connexion SSO | `SSO / OIDC` |
| `OIDC_REDIRECT_URI` | URL de callback OIDC explicite (déduite automatiquement des en-têtes proxy si vide) | *(auto)* |
| `OIDC_SCOPES` | Scopes OIDC demandés lors de l'authentification | `openid profile email` |
| `OIDC_AUTO_PROVISION` | Crée automatiquement un compte local lors de la première connexion SSO | `true` |
| `OIDC_AUTO_LINK` | Autorise la liaison automatique à un compte existant via `email_verified=true` | `false` |
| `METRICS_TOKEN` | Jeton `Bearer` autorisant la collecte Prometheus sur `GET /metrics` | *(vide — accès session admin)* |

### Mise à jour

```bash
docker compose pull && docker compose up -d --force-recreate
```

---

## 🔌 Webhooks & Observabilité

### Webhook entrant (`POST /api/webhooks/in/{token}`)

Accepte le format natif (`{"text": "..."}`), ainsi que les payloads Discord (`content`), Maintenant (`alert`), Alertmanager/Grafana (`alerts`), Gotify/Uptime Kuma/n8n (`title`/`message`) ou texte brut :

```bash
curl -X POST https://votre-domaine/api/webhooks/in/VOTRE_TOKEN \
  -H "Content-Type: application/json" \
  -d '{"text": "Sauvegarde terminée avec succès", "username": "Backup"}'
```

### Sonde de santé & Métriques Prometheus

- **Healthcheck (`GET /healthz`)** : vérifie la disponibilité de SQLite et le mode WAL (`{"status":"ok","version":"0.6.8","db":"ok","journal_mode":"wal"}`).
- **Métriques (`GET /metrics`)** : expose au format OpenMetrics/Prometheus les connexions WebSocket actives, utilisateurs en ligne, compteurs de messages/canaux/sondages, taille de la base + WAL, espace des pièces jointes et latences HTTP :

```yaml
scrape_configs:
  - job_name: "conversations"
    scheme: https
    authorization:
      credentials: "un-jeton-secret-prometheus"
    static_configs:
      - targets: ["votre-domaine"]
```

---

## 🛡️ Sécurité, CI/CD & Limites connues

### Mesures intégrées
- **Politique de sécurité complète** : voir [SECURITY.md](SECURITY.md) (JWT `HttpOnly`, 2FA TOTP RFC 6238 anti-rejeu, OIDC PKCE + JWKS, CSP stricte `script-src 'self'`, cloisonnement inter-canaux, journal d'audit).
- **Accessibilité vérifiée** : voir [ACCESSIBILITY.md](ACCESSIBILITY.md) (navigation clavier, focus traps, 3 thèmes contrastés WCAG AA, audit `axe-core` desktop et mobile).
- **Chaîne CI/CD automatisée** : linting `ruff`, **33 tests automatisés `pytest`** (API, sécurité, migrations, OIDC, sondages, RGPD), audit de dépendances `pip-audit`, **tests E2E Playwright + `axe-core`** (3 thèmes, modales, clavier et viewport mobile `390×844`) et scan d'image Docker **Trivy**.

### Limites connues & compromis assumés (`v0.6.8`)
- **Déploiement mono-nœud (SQLite)** : l'état des connexions WebSocket, la présence et les compteurs de limitation de débit (*rate limiting*) résident en mémoire du processus Uvicorn ; l'application est dimensionnée pour une instance unique (`replicas: 1`).
- **WebSockets derrière proxy inverse** : le proxy doit relayer les en-têtes `Upgrade` et `Connection` sur `/ws` avec un timeout d'inactivité supérieur à 75 secondes (le client envoie un heartbeat toutes les 25 s).
- **Interface uniquement en français** : aucune bascule multilingue intégrée à ce stade.

---

## 🧪 Développement & Tests locaux

```bash
pip install -r requirements-dev.txt
ruff check app tests --select E9,F63,F7,F82
pytest -v
```

---

## 📦 Image officielle

```text
ghcr.io/boris22100/conversations:latest
```

## Transparence & démarche (IA)

**Conversations** est un projet conçu avec soin, exigence et transparence. L'architecture, les choix fonctionnels et le développement ont été menés en binôme avec **Gemini**, puis relus, testés et audités de bout en bout.

L'IA n'est jamais utilisée en pilote automatique : chaque décision d'architecture, chaque règle de cloisonnement ou de sécurité et chaque compromis de sobriété sont pensés, éprouvés en conditions réelles en production et validés par un humain. Les garde-fous automatisés (33 tests `pytest`, `ruff`, `pip-audit`, tests E2E Playwright + `axe-core` sur desktop et mobile, et scan Trivy) verrouillent la qualité à chaque version.

## 📄 Licence

Distribué sous licence **MIT**. Voir [LICENSE](LICENSE) pour plus d'informations.

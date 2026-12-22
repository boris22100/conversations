# <img src="app/static/icon.svg" alt="Conversations" width="32" align="absmiddle" /> Conversations

**Conversations** (`v1.2.3`) est une application de messagerie d'équipe auto-hébergée, légère et souveraine, conçue pour tenir dans **un seul conteneur Docker** sans dépendance externe (ni Redis, ni PostgreSQL, ni serveur tiers).

## Aperçu de l'interface

| Bureau (`1280×800`) | Mobile (`390×844`) |
| :---: | :---: |
| ![Interface bureau Conversations](docs/screenshots/desktop-chat.png) | ![Interface mobile Conversations](docs/screenshots/mobile-chat.png) |

## Périmètre & Contrat technique (`v1.0.0` -> `1.0.0`)

- **Topologie supportée** : **mono-conteneur (`1 instance`)** avec volume persistant `/data` (`ConnectionManager` en mémoire, pas de scale-out horizontal).
- **Compatibilité ascendante des données** : migrations SQLite automatiques via `PRAGMA user_version` (`v4`), validées en CI depuis les archives `v0.5.x` et `v0.6.x`.
- **Exécution officielle** : image Docker multi-architecture (`linux/amd64`, `linux/arm64`) sous l'utilisateur non-root `conv` (`UID 1000`).

## Fonctionnalités

- **Espaces isolés (multi-tenant)** : hébergement de plusieurs Espaces cloisonnés sur une même instance (canaux, messages directs, annuaire, recherche FTS5 et webhooks isolés par Espace), invitations dédiées et bascule instantanée depuis le rail latéral.
- **Temps réel & résilience** : WebSockets avec heartbeat, rattrapage (`GET /api/sync`), **file d'attente hors-ligne (*Outbox*)** locale et accusés de lecture persistants.
- **Organisation & notifications** : canaux publics/privés, messages directs (dont notes personnelles), **sourdine par canal**, **badge PWA natif** (`setAppBadge`), messages épinglés (`PIN_ROLE`), citations, réactions emoji et éditions.
- **Médias & recherche** : glisser-déposer/collage de fichiers, visionneuse plein écran, notes vocales (`1x`, `1.5x`, `2x`), **galerie média par canal** (*Tout*, *Images*, *Fichiers*, *Vocaux*) et recherche **SQLite FTS5** avec filtres par canal/auteur et surlignage.
- **Sondages & visio** : sondages natifs à choix unique/multiple en direct et lancement de salle **Jitsi Meet**.
- **Sécurité & souveraineté** : `bcrypt` + **2FA TOTP (RFC 6238)** avec QR code SVG local et codes de secours, **SSO OpenID Connect (PKCE `S256`)** avec `OIDC_AUTO_LINK=false`, export **RGPD** JSON, suppression de compte self-service, rétention (`RETENTION_DAYS`) et journal d'audit.
- **Intégrations & observabilité** : webhooks entrants (natif, *Maintenant*, Discord/Slack), webhooks sortants HMAC-SHA256, `/healthz` et métriques **Prometheus** (`/metrics`).

## Déploiement rapide (Docker Compose)

```yaml
services:
  conversations:
    image: ghcr.io/boris22100/conversations:1.2.3
    container_name: conversations
    restart: unless-stopped
    ports:
      - "127.0.0.1:8005:8000"
    volumes:
      - ./data:/data
    environment:
      - DATA_DIR=/data
      # SECRET_KEY : ne pas la définir. Elle est générée automatiquement dans
      # /data/.secret_key au premier démarrage ; une valeur d'exemple est refusée.
      - COOKIE_SECURE=true
      # IP du reverse proxy (K7) : à ajuster à ton réseau pour des rate-limits par client réel
      # - FORWARDED_ALLOW_IPS=172.18.0.5
      - PIN_ROLE=member
      - REQUIRE_ADMIN_2FA=false
      - MAX_UPLOAD_MB=25
      - MAX_STORAGE_MB=2048
      - RETENTION_DAYS=0
```

## Variables d'environnement

| Variable | Défaut | Description |
| :--- | :--- | :--- |
| `DATA_DIR` | `/data` | Répertoire persistant (`conversations.db`, `uploads/`, `avatars/`, clés). |
| `SECRET_KEY` | *(auto)* | Clé JWT HS256 (min. 32 caractères). **Ne pas la définir** : générée dans `/data/.secret_key` au premier démarrage. Les valeurs d'exemple sont refusées au démarrage. |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1` | IPs de confiance pour `X-Forwarded-For` (uvicorn). Derrière un reverse proxy, mettre l'IP du proxy pour des rate-limits par client réel. |
| `COOKIE_SECURE` | `true` | Attribut `Secure` sur les cookies (`false` uniquement en HTTP local). |
| `PIN_ROLE` | `member` | Rôle autorisé à épingler (`member` ou `admin`). |
| `ALLOW_SPACE_CREATION` | `false` | Autorise les membres non-admin à créer de nouveaux Espaces (`false` = admin uniquement). |
| `REQUIRE_ADMIN_2FA` | `false` | Bloque `/api/admin/*` tant que l'admin n'a pas activé son 2FA. |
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
| `OIDC_AUTO_LINK` | `false` | Liaison automatique par e-mail vérifié, sur l'e-mail complet stocké localement uniquement (désactivée par défaut). |
| `OIDC_AUTO_LINK_DOMAINS` | *(vide)* | Si défini (séparé par virgules) : domaine(s) autorisés pour la liaison automatique OIDC (ex. `entreprise.fr,partenaire.fr`). |

## Mise à jour (`0.6.x -> 1.0.0`)

```bash
cd /opt/conversations && mkdir -p backups
docker compose stop && cp -a data/conversations.db "backups/conversations-$(date +%F-%H%M).db"
docker compose pull && docker compose up -d && curl -s http://127.0.0.1:8005/healthz
```

## Dépannage (Troubleshooting)

| Symptôme | Cause probable | Solution |
| :--- | :--- | :--- |
| **`sqlite3.OperationalError: unable to open database file`** | Le volume `./data` appartient à `root` et non à `UID 1000` (`conv`). | Exécuter `chown -R 1000:1000 /opt/conversations/data` puis redémarrer. |
| **Retour immédiat au login après connexion** | `COOKIE_SECURE=true` sur un accès HTTP direct sans TLS. | Passer derrière un reverse proxy HTTPS ou définir `COOKIE_SECURE=false` en local. |
| **Erreur OIDC `redirect_uri_mismatch`** | L'URL reconstituée derrière le proxy diffère de celle déclarée chez l'IdP. | Fixer explicitement `OIDC_REDIRECT_URI=https://votre-domaine/api/auth/oidc/callback`. |
| **Déconnexion WebSocket toutes les 60 s** | Timeout du reverse proxy trop court ou en-têtes `Upgrade` absents. | Porter `proxy_read_timeout` (Nginx) ou le timeout de transport (Traefik/Pangolin) à `300s` minimum. |

## Sécurité, Accessibilité & CI

- **Sécurité (`SECURITY.md`)** : non-root `UID 1000`, CSP stricte, 2FA TOTP anti-rejeu, OIDC durci et matrice de **120 assertions d'autorisation**.
- **Accessibilité (`ACCESSIBILITY.md`)** : conformité **WCAG 2.1 AA / RGAA 4.1**, audit **Playwright + `axe-core`**.
- **Tests** : `ruff`, **81 tests `pytest`**, `pip-audit`, `Trivy` et `Gitleaks`.

Conçu en binôme avec **Gemini** — Licence **MIT**.

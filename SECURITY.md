# Politique de sécurité — Conversations

## Versions maintenues

| Version | Statut |
| --- | --- |
| `0.6.x` | Maintenue (correctifs de sécurité actifs) |
| `< 0.6.0` | Non maintenue |

## Signaler une vulnérabilité

Ne publiez pas de vulnérabilité dans une issue publique GitHub.

- Utilisez l'onglet **Security → Advisories → Report a vulnerability** du dépôt GitHub (`boris22100/conversations`).
- Précisez la version concernée, les étapes de reproduction et l'impact estimé.
- Un accusé de réception est visé sous 72 heures, avec correctif prioritaire et mention de crédit si souhaité.

## Mesures de sécurité implémentées

### Authentification, SSO OIDC, sessions & 2FA
- **Mots de passe** : hachage `bcrypt` avec salage aléatoire (validation stricte de la longueur minimale et de `SECRET_KEY` ≥ 32 caractères si définie).
- **Sessions** : jetons JWT (`HS256`) stockés dans un cookie `HttpOnly`, `SameSite=Lax` et `Secure` (configurable via `COOKIE_SECURE`).
- **Révocation immédiate** : vérification de l'existence du compte, du rôle et de l'état 2FA en base à chaque requête privilégiée, avec fermeture immédiate des sockets WebSocket actifs en cas de suppression de compte.
- **Inscriptions contrôlées** : premier compte administrateur uniquement, puis liens d'invitation à nombre d'utilisations et durée d'expiration bornés (ou provisionnement OIDC contrôlé par `OIDC_AUTO_PROVISION`).
- **OpenID Connect (OIDC / SSO)** : flux Authorization Code avec **PKCE (`S256`)**, vérification `state` signée en cookie `HttpOnly`, validation du `nonce` et vérification cryptographique de la signature du `id_token` via les clés publiques **JWKS** du fournisseur, liaison automatique désactivée par défaut (`OIDC_AUTO_LINK=false`, contrôlée par `email_verified=true` si activée, ou liaison explicite par l'administrateur).
- **2FA TOTP (RFC 6238)** : secret 20 octets, HMAC-SHA1, comparaison à temps constant (`hmac.compare_digest`), fenêtre ±1 avec **anti-rejeu atomique** (`totp_last_step`), rendu du QR code en SVG 100 % local (aucune fuite du secret vers un tiers), et 8 codes de secours à usage unique de 64 bits d'entropie stockés sous forme d'empreintes **HMAC-SHA256 clés**.
- **Politique 2FA administrateur (`REQUIRE_ADMIN_2FA`)** : option permettant de bloquer l'accès aux routes d'administration tant que l'administrateur n'a pas activé son 2FA.

### Protection applicative, CSP & cloisonnement
- **CSP stricte sans script inline** : `default-src 'self'; manifest-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; connect-src 'self' ws: wss:; style-src 'self' 'unsafe-inline'; script-src 'self'`, complétée par une délégation d'événements DOM (`data-action`) sans aucun attribut `onclick` inline et par `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` et `Referrer-Policy: strict-origin-when-cross-origin`.
- **Requêtes SQL paramétrées** sur l'ensemble des accès SQLite (mode WAL, `PRAGMA foreign_keys=ON` et migrations schema versionnées via `PRAGMA user_version`).
- **Anti-XSS** : échappement HTML strict appliqué avant le formatage Markdown local, la détection de liens et les `@mentions` ; validation stricte des réactions emoji.
- **Cloisonnement inter-canaux & RGPD** : contrôle d'appartenance systématique (`require_channel_access`) sur l'historique, les pièces jointes, l'épinglage, les sondages, les citations (`reply_to_id`), la recherche `FTS5`, les webhooks sortants globaux (limités aux canaux publics) et les exports personnels RGPD.
- **Traçabilité & observabilité protégée** : journal d'audit administrateur (`audit_logs`) enregistrant les connexions, créations/suppressions de comptes, changements de rôles, réinitialisations 2FA, canaux, invitations et webhooks ; accès à `/metrics` protégé par comparaison à temps constant sur l'en-tête `Authorization: Bearer <METRICS_TOKEN>` (jamais en query string) ou session administrateur.
- **Anti-abus & quotas** : limitation de débit sur la connexion (IP + identifiant), l'inscription, l'initiation OIDC, l'envoi d'avatar, la vérification 2FA, l'export RGPD, la suppression de compte, la création de sondages, l'envoi WebSocket et l'épinglage (`5/min/utilisateur`, plafond de `25` messages épinglés/canal) ; quotas de taille par fichier (`MAX_UPLOAD_MB`) et de stockage global (`MAX_STORAGE_MB`).

### Conteneurisation & chaîne CI/CD
- **Exécution non-root** : le conteneur tourne sous l'utilisateur dédié `conv` (`UID 1000`) avec `HEALTHCHECK` intégré.
- **Contrôles automatisés** à chaque commit et tag : `ruff`, **33 tests `pytest`** (API + tests de sécurité dédiés), `pip-audit` sur les dépendances Python, tests E2E Playwright + `axe-core` et scan d'image Docker **Trivy** (`CRITICAL,HIGH`).

## Recommandations de déploiement en production

1. Déployer derrière un reverse proxy HTTPS (Traefik, Pangolin, Caddy, Nginx) et conserver `COOKIE_SECURE=true`.
2. Définir une variable `SECRET_KEY` aléatoire robuste (≥ 32 octets) et activer `REQUIRE_ADMIN_2FA=true` pour les instances exposées.
3. Protéger `/metrics` par un `METRICS_TOKEN` dédié (ou restreindre son exposition au réseau interne/VPN) et restreindre les permissions du volume monté sur `/data`.

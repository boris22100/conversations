# Politique de sécurité — Conversations

## Versions maintenues

| Version | Statut |
| --- | --- |
| `0.5.x` | Maintenue (correctifs de sécurité actifs) |
| `< 0.5.0` | Non maintenue |

## Signaler une vulnérabilité

Ne publiez pas de vulnérabilité dans une issue publique GitHub.

- Utilisez l'onglet **Security → Advisories → Report a vulnerability** du dépôt GitHub (`boris22100/conversations`).
- Précisez la version concernée, les étapes de reproduction et l'impact estimé.
- Un accusé de réception est visé sous 72 heures, avec correctif prioritaire et mention de crédit si souhaité.

## Mesures de sécurité implémentées

### Authentification, sessions & 2FA
- **Mots de passe** : hachage `bcrypt` avec salage aléatoire.
- **Sessions** : jetons JWT stockés dans un cookie `HttpOnly`, `SameSite=Lax` et `Secure` (configurable via `COOKIE_SECURE`).
- **Révocation immédiate** : vérification du compte et du rôle en base à chaque requête privilégiée (révocation instantanée en cas de rétrogradation ou suppression).
- **Inscriptions contrôlées** : premier compte administrateur uniquement, puis liens d'invitation à nombre d'utilisations et durée d'expiration bornés.
- **2FA TOTP (RFC 6238)** : secret 20 octets, HMAC-SHA1, comparaison à temps constant (`hmac.compare_digest`), fenêtre ±1 avec **anti-rejeu atomique** (`totp_last_step`), rendu du QR code en SVG 100 % local (aucune fuite du secret vers un tiers), et 8 codes de secours à usage unique de 64 bits d'entropie stockés sous forme d'empreintes **HMAC-SHA256 clés**.

### Protection applicative & cloisonnement
- **Requêtes SQL paramétrées** sur l'ensemble des accès SQLite (mode WAL + `PRAGMA foreign_keys=ON`).
- **Anti-XSS** : échappement HTML strict appliqué avant le formatage Markdown local, la détection de liens et les `@mentions` ; validation stricte des réactions emoji ; en-têtes HTTP de sécurité (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Content-Security-Policy`).
- **Cloisonnement inter-canaux** : contrôle d'appartenance systématique sur l'historique, l'épinglage, les citations (`reply_to_id` vérifié à l'insertion et au rendu), la recherche FTS5 et les webhooks sortants globaux (limités aux canaux publics).
- **Anti-abus & quotas** : limitation de débit sur la connexion (IP + identifiant), l'inscription, l'envoi d'avatar, la vérification 2FA, l'envoi WebSocket et l'épinglage (`5/min/utilisateur`, plafond de `25` messages épinglés/canal) ; quotas de taille par fichier (`MAX_UPLOAD_MB`) et de stockage global (`MAX_STORAGE_MB`).

### Conteneurisation & chaîne CI/CD
- **Exécution non-root** : le conteneur tourne sous l'utilisateur dédié `conv` avec `HEALTHCHECK` intégré.
- **Contrôles automatisés** à chaque commit et tag : `ruff`, suite `pytest` (API + tests de sécurité dédiés), `pip-audit` sur les dépendances Python et scan d'image Docker **Trivy** (`CRITICAL,HIGH`).

## Recommandations de déploiement en production

1. Déployer derrière un reverse proxy HTTPS (Traefik, Pangolin, Nginx) et conserver `COOKIE_SECURE=true`.
2. Définir une variable `SECRET_KEY` aléatoire robuste (≥ 32 octets) dans l'environnement du conteneur.
3. Restreindre les permissions du répertoire de données monté sur `/data` et planifier des sauvegardes régulières de la base SQLite.

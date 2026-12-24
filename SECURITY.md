# Politique de sécurité — Conversations

## Versions maintenues

| Version | Statut |
| --- | --- |
| `1.0.x` | **Supportée** — reçoit les correctifs de sécurité et de stabilité |
| `0.x` (`< 1.0.0`) | **EOL (Fin de vie)** — non maintenue, migrer vers `1.0.0` |

## Signaler une vulnérabilité

Ne publiez pas de vulnérabilité dans une issue publique GitHub.
- Utilisez l'onglet **Security -> Advisories -> Report a vulnerability** sur `boris22100/conversations`.
- Précisez la version concernée, les étapes de reproduction et l'impact estimé (accusé de réception sous 72 h).

## Périmètre architectural & Topologie supportée

- **Déploiement mono-nœud (`1 conteneur`)** : l'état des connexions temps réel (`ConnectionManager`), les indicateurs de frappe et les compteurs de limitation de débit sont maintenus en mémoire dans le processus unique. **Le déploiement multi-réplicas (scale-out horizontal) n'est pas supporté.**
- **SQLite en mode WAL** : conçu pour un volume local monté sur disque rapide (`SSD/NVMe`) et non sur un partage réseau (`NFS`/`SMB`).

## Mesures de sécurité implémentées

### Authentification, SSO OIDC, sessions & 2FA
- **Mots de passe & sessions** : hachage `bcrypt` ; jetons JWT (`HS256`) en cookie `HttpOnly`, `SameSite=Lax` et `Secure` (`COOKIE_SECURE`). Révocation immédiate du compte, du rôle et des sockets WebSocket actifs.
- **OpenID Connect (OIDC / SSO)** : Authorization Code + **PKCE (`S256`)**, `state` signé en cookie `HttpOnly`, `nonce` et vérification cryptographique **JWKS** du `id_token`. Liaison automatique désactivée par défaut (`OIDC_AUTO_LINK=false`) ; quand elle est activée, elle ne s'opère que sur un **e-mail complet stocké et vérifié** (colonne `users.email`, renseignée uniquement par le provisionnement OIDC avec `email_verified=true`) et jamais sur la partie locale du nom d'utilisateur — les comptes locaux sans e-mail vérifié ne peuvent jamais être liés.
- **Activation du 2FA protégée** : `/api/profile/2fa/setup` et `/api/profile/2fa/verify` exigent le mot de passe courant (une session volée ne peut ni activer le 2FA ni verrouiller la victime) ; la ré-activation sur un compte déjà protégé est refusée.
- **2FA TOTP (RFC 6238)** : secret 20 octets, HMAC-SHA1, comparaison à temps constant (`hmac.compare_digest`), **anti-rejeu atomique** (`totp_last_step`), QR code SVG 100 % local, 8 codes de secours à usage unique (empreintes **HMAC-SHA256**) et politique `REQUIRE_ADMIN_2FA`.

### Protection applicative, CSP & CI/CD
- **CSP stricte sans script inline** (`script-src 'self'`, délégation `data-action`), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`.
- **Requêtes SQL paramétrées**, échappement anti-XSS avant Markdown, cloisonnement inter-canaux (`require_channel_access`), politique `PIN_ROLE`, export **RGPD**, rétention `RETENTION_DAYS`, journal d'audit (`audit_logs`) et `/metrics` protégé par `Authorization: Bearer <METRICS_TOKEN>`.
- **Limitation de débit (rate limiting)** : compteurs en mémoire (`check_rate_limit`/`record_rate_event`), par clé (`login:fail:*`, `pwd:verify:*`, join d'invitation, webhooks, etc.). **Limites connues et acceptées** : mono-processus (le multi-réplicas n'est pas supporté), comptes remis à zéro au redémarrage du conteneur et purge paresseuse des buckets. Derrière un reverse proxy, régler `FORWARDED_ALLOW_IPS`/`--forwarded-allow-ips` sur l'IP du proxy pour des limites par client réel ; sinon toutes les requêtes partagent l'IP du proxy.
- **Conteneur non-root (`UID 1000`) & CI/CD** : `ruff`, tests `pytest` (matrice de **120 assertions d'autorisation par rôle** + test de migration depuis sauvegarde SQLite `v0.5.0`), `pip-audit`, Playwright + `axe-core` et scan **Trivy**.

## Exceptions temporaires d'audit CI (`pip-audit`)

| CVE | Paquet | Statut upstream | Date d'ajout | Mesures d'atténuation en place |
| :--- | :--- | :--- | :--- | :--- |
| `CVE-2026-137940` | `pillow==13.0.0` | Aucun correctif publié sur PyPI (`13.0.0` = dernière version) | 2026-12-22 | Traitement Pillow limité aux avatars sur routes authentifiées, taille plafonnée à 5 Mo (`MAX_AVATAR_BYTES`), limite anti-bombe `Image.MAX_IMAGE_PIXELS = 12_000_000` (au-delà, l'image est rejetée : `DecompressionBombWarning` converti en erreur) et ré-encodage systématique en WebP 256×256. |

> **Suivi** : l'option `--ignore-vuln CVE-2026-137940` dans `.github/workflows/docker.yml` sera retirée dès la publication d'une version corrigée de Pillow sur PyPI.

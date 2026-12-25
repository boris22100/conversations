# Changelog

Toutes les modifications notables de **Conversations** sont documentées ici.

## [1.5.3] - 2026-12-25

### Android — rafraîchissement esthétique « verre & profondeur » (aucun changement serveur)

- **Nouvelle boîte à outils visuelle (`ui/theme/Glass.kt`)** : modificateurs `glassSurface` / `glassCard` (fond translucide en dégradé vertical avec reflet, liseré lumineux 1 dp, ombre douce) et `conversationsScreenBackground` (dégradé de fond d'écran). Choix délibéré : pas de vrai flou GPU — l'effet verre est obtenu par translucidité + liseré + dégradé, sans coût de performance dans les listes.
- **Palette étendue** : nouveaux tokens `glassSurface`, `glassSheen`, `glassBorder`, `scrimTop` / `scrimBottom` dans les deux thèmes — les couleurs de la charte (accents indigo sombre / vert clair, fonds zinc) sont inchangées.
- **Surfaces retravaillées** : top bar du chat, barre d'épinglés, barre de saisie et tiroir latéral en verre translucide ; popup de mentions en carte de verre ; tous les dialogues (profil, espaces, notifications, sondage, galerie) en cartes flottantes translucides avec coins 24 dp ; écrans d'authentification et de verrouillage biométrique sur dégradé avec carte de verre centrale.
- **Coins élargis** : shapes Compose portés à 12/14/20/28 dp pour une silhouette plus douce.
- Android : `versionCode` 10501 → **10503**.

## [1.5.1] - 2026-12-24

### Android — durcissement & fiabilité (aucun changement serveur)

- **Téléchargements en streaming (A1)** : les pièces jointes sont copiées par blocs de 64 Ko vers le fichier de cache (écriture atomique via `.part` + renommage), avec plafond de 100 Mo — plus jamais un corps HTTP complet en mémoire (risque OOM supprimé). Notes vocales et images (bornées par le quota d'upload serveur) restent sur le chemin en mémoire.
- **Verrouillage biométrique optionnel (A5)** : réglage dans le profil — demande une authentification (empreinte/visage/code de l'appareil) à chaque retour sur l'app, `FLAG_SECURE` forcé tant que l'app est verrouillée, re-verrouillage à chaque mise en arrière-plan. Interrupteur désactivé si aucun verrou n'est configuré sur l'appareil.
- **Clé Keystore en StrongBox (A4)** sur les appareils compatibles (enclave matérielle dédiée), repli silencieux sinon.
- **Épinglage de certificat optionnel (A6)** : à la construction (`-PCONVERSATIONS_PIN_SPKI="sha256/..."`), épingles SPKI OkHttp appliquées à l'hôte de l'instance — pour les déploiements mono-instance avec CA privée ; désactivé par défaut.
- **Analyse statique en CI (A3)** : Android Lint (`lintDebug`) et detekt rejoignent le job Android.
- **Catalogue de versions (A7)** : `gradle/libs.versions.toml` centralise dépendances et plugins.
- **Predictive back (A8)** : `enableOnBackInvokedCallback` activé (préparation Android 15+).
- **Tests (A2)** : 32 → **44 tests JVM** — streaming (écriture, abort sur dépassement, nettoyage `.part`, mapping 404), matrice MIME d'ouverture (types actifs refusés), sanitisation des noms de fichiers (contrôle, troncature).
- Android : `versionCode` 10400 → **10501**.

## [1.5.0] - 2026-12-24

### Refactorisation (aucun changement fonctionnel, aucun changement d'URL)

- **Découpage du frontend (R1)** : `app/static/app.js` (2 593 lignes, 63 fonctions globales) est remplacé par **9 modules classiques ordonnés** dans `app/static/app/` (`00-base` → `80-features`), chargés séquentiellement par `index.html`. Aucun bundler, aucun module ES, aucun `onclick` inline : la CSP `script-src 'self'` sans `unsafe-inline` est inchangée. Seul ajustement d'exécution : `boot()` est appelée en toute fin du dernier module (tous les globals sont définis au démarrage). `sw.js` inchangé (il ne met pas l'app en cache).
- **Éclatement du routeur d'authentification (R2)** : `app/api/auth.py` (850 lignes) → 376 lignes ; les routes profil/2FA/avatar/sessions et l'export RGPD migrent vers `app/api/profile.py` et `app/api/export.py`. Contrats URL, payloads et comportements identiques.
- **Éclatement du module fourre-tout (R3)** : `app/services/common.py` (829 lignes) → 555 lignes ; le rate-limit, les avatars, la suppression de compte, l'export RGPD et la maintenance migrent vers `app/services/ratelimit.py`, `avatars.py`, `account.py`, `gdpr.py`, `maintenance.py` (ré-exportés par `common.py` — aucun site d'import modifié).
- **Couverture de tests (R4)** : 82 % → **89 %** (155 tests) — `icons` 35→100 %, `webhooks` 76→97 %, `ws_router` 70→86 %, `oidc` 75→88 % (`tests/test_v150_coverage.py`, 30 nouveaux tests).
- **Fixtures centralisées (R5)** : la fixture `isolated_db` (isolation `DATA_DIR`/`DB_PATH`/`UPLOAD_DIR` + reset des buckets de rate-limit) est partagée dans `conftest.py` — les 6 copies identiques des modules de tests délèguent en une ligne. Corrige au passage une fragilité : les buckets de rate-limit en mémoire ne fuisent plus entre modules de tests.
- **Android** : `versionCode` 10302 → **10400**.

## [1.4.2] - 2026-12-24

### Qualité & process (aucun changement fonctionnel)

- **C16 — Purge des sessions expirées** : la maintenance journalière supprime désormais les lignes de `sessions` dont le JWT ne peut plus être valide (créées il y a plus de `TOKEN_TTL_DAYS` + 1 jour) ; le champ `deleted_expired_sessions` figure dans le rapport de maintenance. Purge indépendante de `RETENTION_DAYS`, qui ne concerne que messages et journal d'audit.
- **D17 — Couverture CI** : `pytest-cov` ajouté (`requirements-dev.txt`) ; le job backend exécute `pytest --cov=app --cov-fail-under=82` et publie le rapport HTML en artefact CI (rétention 14 jours). Couverture actuelle : **86,3 %**.
- **D18 — Contribution & templates** : nouveau `CONTRIBUTING.md` (environnement dev, conventions code/branches/migrations, process PR, cycle de release) ; templates GitHub : PR (Summary/Changes/Verification/Checklist), issues « Bug report » et « Feature request », `config.yml` renvoyant les vulnérabilités vers la divulgation privée de `SECURITY.md` (issues vides désactivées).
- **D19 — Lisibilité du dépôt** : badges CI (workflows docker + android), image ghcr.io, Python 3.12 et licence en tête du README ; ajout du fichier `LICENSE` (MIT, déjà déclaré dans `pyproject.toml` mais absent).

### Tests

- 3 nouveaux tests (`tests/test_v142_quality.py`) : purge C16 des sessions expirées (ancienne supprimée, récente conservée), indépendance de la purge vis-à-vis de `RETENTION_DAYS=0`, présence des fichiers D18. Suite complète : **125 tests**.

## [1.4.1] - 2026-12-24

### Sécurité

- **Sessions par appareil (C11)** : nouvelle table `sessions` (migration v11) — chaque connexion (register, login, SSO OIDC, échange mobile) crée une session identifiée (`sid`) portée dans le JWT. La déconnexion ne révoque plus que l'appareil courant (les autres restent connectées) ; les jetons legacy sans `sid` restent acceptés (grace de migration, aucun débranchement au déploiement).
  - `GET /api/profile/sessions` : liste des appareils connectés (IP, user-agent, dates, session courante marquée).
  - `DELETE /api/profile/sessions/{sid}` : révoque un appareil distant (la session courante passe par `/api/auth/logout`).
  - `POST /api/profile/sessions/revoke-others` : déconnecte tous les autres appareils.
  - Le changement de mot de passe et l'activation/désactivation du 2FA conservent la révocation globale (tous les appareils) et émettent un nouveau jeton avec le même `sid`. La WebSocket vérifie la session à la connexion et met à jour `last_seen_at`.
- **Rotation de `SECRET_KEY` sans déconnexion générale (C13)** : nouvelle variable `SECRET_KEY_PREVIOUS` (clé(s) précédente(s), séparées par des virgules) utilisée **uniquement au décodage** des JWT — changez la clé principale, gardez l'ancienne 7 jours, retirez-la ensuite. Validation au démarrage (≥ 32 caractères, placeholders refusés) incluse dans `validate_env_secrets`.
- **Rate-limit du handshake WebSocket (C15)** : 30 connexions / 60 s par IP avant accept — borne le coût des reconnexions en rafale et des tentatives de DoS (refus code 1013).

### Exploitation

- **Sondes de santé (B8)** : `GET /livez` (process vivant, sans dépendance) et `GET /readyz` (BDD répond + schéma à la version attendue, 503 sinon) — `/healthz` inchangé pour compatibilité.
- **Intégrité SQLite (B9)** : `PRAGMA quick_check` au démarrage et `PRAGMA integrity_check` complet dans la boucle de maintenance journalière (anomalies loggées en ERROR) ; test CI de roundtrip sauvegarde (`_run_sqlite_backup`) → restauration → `init_db` → requêtes.
- **Guide d'exploitation (B10)** : nouveau `OPERATIONS.md` — sauvegarde/restauration (WAL-safe), rotation `SECRET_KEY` sans déconnexion, rotation VAPID, sondes, corrélation d'incidents via `X-Request-ID`, tableau des incidents courants.
- **SBOM + signature d'image (C14)** : la release GitHub embarque le SBOM de l'image Docker (CycloneDX + SPDX via syft, avec SHA256SUMS) et l'image publiée est **signée cosign keyless** (Fulcio/Rekor) ; nouveau `.github/dependabot.yml` (pip, github-actions, docker, gradle, hebdomadaire).

### Tests

- 12 nouveaux tests (`tests/test_v141_hardening.py`) : migration v11 (table + cascade FK), sessions par appareil (logout mono-appareil, révocation ciblée, revoke-others), jeton legacy sans `sid` accepté, rotation `SECRET_KEY_PREVIOUS` (sous-processus, y compris refus des placeholders), sondes B8 (200 + 503 schéma), roundtrip backup/restauration, rate-limit handshake WS. Suite complète : **122 tests**.

## [1.4.0] - 2026-12-24

### Fiabilité de la livraison temps réel (Phase A — aucune nouvelle feature visible)
- **Backpressure WebSocket (A3)** : file d'envoi **bornée à 256 messages par connexion** avec tâche d'écriture dédiée — les broadcasts ne bloquent plus jamais sur un socket lent, et un client trop lent est déconnecté (code 1013) au lieu de saturer la mémoire du processus. Une rafale dans un même pas de boucle event-loop bénéficie d'un drain de grâce avant toute déconnexion.
- **Arrêt gracieux (A4)** : au `SIGTERM` (`docker stop`), le serveur annonce `server_shutdown` à tous les clients WebSocket (bascule immédiate en reconnexion à couper), vide les files d'envoi et ferme proprement (code 1001) — plus aucune déconnexion brutale lors des mises à jour.
- **Curseur `/api/sync` consolidé (A1)** : tests de régression sur le bootstrap `after_id=0` (récupération du `latest_id` sans message) et le rattrapage par curseur, socle de livraison existant.
- **Test de charge reproductible (A5)** : `tools/loadtest/ws_load.js` (k6) — N utilisateurs virtuels, trafic réaliste (typing + messages + ping), objectifs en seuils : **0 message perdu** et **p95 latence d'écho < 250 ms**.

### Observabilité (Phase B)
- **Métriques enrichies (B6)** : nouvelle série `conversations_db_schema_version` (PRAGMA user_version), histogramme HTTP (bornes 50 ms → 10 s + `+Inf`) en complément du summary, et compteurs applicatifs : `conversations_ws_messages_sent_total`, `conversations_ws_slow_client_disconnects_total`, `conversations_ws_dead_connection_cleanups_total`, `conversations_rate_limit_hits_total` (refus 429), `conversations_uploads_rejected_signature_total`.
- **Corrélation de logs (B7)** : middleware `X-Request-ID` — identifiant entrant réutilisé s'il est sûr (`[A-Za-z0-9_-]{8,64}`), sinon généré (16 hex) ; renvoyé au client et injecté dans **tous** les enregistrements de log applicatifs (accessible via `%(request_id)s` dans tout format de log).

### Sécurité (Phase C)
- **Signature binaire des uploads (C12)** : les octets des pièces jointes sont vérifiés contre des signatures connues (PNG/JPEG/GIF/WebP, PDF, ZIP/7z/RAR/tar, OLE2, MP4/WebM/OGG/WAV/MP3, texte UTF-8 sans NUL) — un contenu qui ne correspond pas au MIME déclaré (contrôlé par le client) est refusé (400), compteur dédié.

### Tests
- +9 régressions (`tests/test_v140_reliability.py`) : client lent déconnecté / client rapide sans perte (A3), arrêt gracieux (A4), X-Request-ID (B7), séries de métriques + compteur rate-limit (B6), signatures rejetées/acceptées (C12), curseur sync (A1).

## [1.3.2] - 2026-12-24

### Sécurité critique (cloisonnement inter-espaces)
- **Fuite inter-espaces via WebSocket (C1)** : pour les canaux publics, `broadcast_all()` (toute l'instance) est remplacé partout par `broadcast_channel_event()` — diffusion restreinte aux **membres de l'espace** (messages, typing, édition, épinglage, suppression, réactions, uploads, webhooks entrants, sondages, Jitsi). Les événements `channels_refresh` restent globaux mais ne transportent aucun contenu (refetch scopé côté client).
- **Présence cloisonnée (C1)** : `presence_map` et `broadcast_presence` ne révèlent plus les utilisateurs connectés de toute l'instance — chaque utilisateur ne voit que les membres des espaces auxquels il appartient (`presence_scope_fn` injectée au lifespan, diffusion per-user).
- **Web Push inter-espaces (C2)** : la requête des subscriptions Web Push des canaux publics joint désormais `space_members` (comme UnifiedPush) — plus d'extrait de message d'un espace étranger dans les notifications.
- **Deep link OIDC Android (C3)** : App Links HTTPS avec `android:autoVerify="true"` (`https://<APP_LINK_HOST>/auth/callback`) en plus du scheme custom conservé en repli ; `MainActivity` accepte les deux chemins.

### Durcissement backend
- **SSRF webhooks sortants (M1)** : validation stricte des URL (`validate_outgoing_webhook_url`) — http(s) sans identifiants, résolution DNS, refus des IP privées/boucle/link-local et des domaines `.local`/`.internal`/`.arpa` (optimable via `WEBHOOKS_ALLOW_PRIVATE=true`) ; invalidation à la création (400).
- **Allowlist MIME des uploads (M2)** : seuls les types image/audio/video et une liste de documents sûrs (PDF, archives, Office/OpenDocument, texte/CSV/Markdown, JSON) sont acceptés — `text/html`, SVG, XML, scripts et autres types actifs sont refusés (400).
- **Pillow DecompressionBomb (M3)** : `Image.MAX_IMAGE_PIXELS = 12_000_000` avec `DecompressionBombWarning` converti en erreur — une image de 20 à 40 MP est désormais rejetée au lieu d'être seulement « avertie ».
- **`/api/settings` réservé aux admins (M5)** : `require_admin` au lieu de `get_current_user`.
- **`/healthz` sans fuite (M6)** : la BDD indisponible renvoie `"db": "unavailable"` au lieu du texte de l'exception.
- **Invite `max_uses=0` (M8)** : les invitations illimitées sont acceptées sur `/api/invites/{code}/join` (garde `max_uses > 0` aligné sur register) et l'incrément `uses` est protégé en concurrence (UPDATE atomique).
- **2FA protégé par mot de passe (M9)** : `/api/profile/2fa/verify` exige le mot de passe courant (rate-limit dédié 5/60 s) et `/api/profile/2fa/setup` refuse (400) si le 2FA est déjà actif — une session volée ne peut plus ni activer le 2FA ni verrouiller la victime. Web (`app.js`) et Android mis à jour.
- **bcrypt > 72 octets (M4)** : validation de longueur (400) sur register/login/2FA/profil/suppression au lieu d'un `ValueError` → 500.
- **Avatar `Cache-Control: private` (M13)** : réponse d'endpoint authentifié non mise en cache par les intermédiaires.
- **Race « premier admin » (M12)** : `BEGIN IMMEDIATE` avant le `COUNT(*)` dans register et le provisionnement OIDC — deux inscriptions simultanées sur instance vierge ne peuvent plus créer deux admins.
- **Liaison OIDC fonctionnelle et fail-closed (M11)** : nouvelle colonne `users.email` (migration `user_version` 9 → 10, e-mails vérifiés uniquement) ; `OIDC_AUTO_LINK` matche désormais sur l'e-mail complet **stocké et vérifié** (`_find_autolink_candidate` : compte non lié, candidat unique, casse insensible) et jamais sur le nom d'utilisateur — auparavant code mort ; complétion de l'e-mail lors des connexions suivantes des comptes déjà liés.

### Android
- **Clés UnifiedPush chiffrées (M14)** : `endpoint`, `p256dh` et `auth` sont chiffrés Keystore AES-256-GCM (`SecureTokenStore`), avec migration transparente depuis l'ancien stockage en clair.
- **Ouverture de pièces jointes restreinte (M14)** : allowlist stricte des MIME ouvrables via `ACTION_VIEW` (`isSafeToView`) — HTML/XML/scripts et types inconnus ne sont plus confiés à une application externe.
- **Champ mot de passe pour l'activation 2FA** (M9) dans la modale profil.

### CI / Docker
- **Actions GitHub pinnées par SHA (M15)** : `android.yml` harmonisé avec `docker.yml` (checkout, setup-java, setup-gradle, upload-artifact).
- **Tailwind CSS vérifié par SHA256 (M15)** : checksums officiels des binaires linux-x64/linux-arm64 dans le stage CSS du Dockerfile.
- **Rate limiting documenté (M7)** : compteurs mémoire mono-processus (remis à zéro au redémarrage), `FORWARDED_ALLOW_IPS` requis derrière proxy — cf. `SECURITY.md`.

### Correctifs repris du durcissement post-audit v1.3.1 (mergé en cours de release)
- **Anti-TOCTOU sur UnifiedPush (DNS rebinding)** : `_send_single_unifiedpush` se connecte sur l'IP **validée** lors de la résolution (`https://IP:port`) avec conservation du SNI et de l'en-tête `Host` — un rebinding DNS entre validation et connexion ne peut plus rediriger la requête vers une adresse interne.
- **Protection du dernier propriétaire d'Espace** : `PATCH /api/spaces/{id}/members/{uid}` refuse la rétrogradation du dernier `owner` (400).
- **Suppression d'Espace : purge des fichiers** : `DELETE /api/spaces/{id}` supprime du disque les pièces jointes des canaux de l'espace (la cascade SQLite ne nettoie que la BDD).

### Tests
- Régressions ajoutées : cloisonnement WS + présence (C1), Web Push scopé (C2), anti-TOCTOU UnifiedPush épinglé-IP (IPv4/IPv6), dernier owner + purge fichiers, auto-link OIDC fail-closed (M11), allowlist MIME (M2), mot de passe 2FA (M9), bcrypt > 72 octets (M4), invite illimitée (M8), `/api/settings` admin-only (M5), webhook SSRF (M1) — **101 tests**.

## [1.3.1] - 2026-12-24

### Arrière-plan, Réseau & Résilience hors-ligne (Lot A)
- **Gestion du cycle de vie via `ProcessLifecycleOwner`** : passage en statut `away` à la mise en arrière-plan, fermeture propre du WebSocket après 15 s de grâce (laisse UnifiedPush prendre le relais sous Doze), puis reconnexion immédiate, `away: false` et `/api/sync` au retour au premier plan.
- **Bascule réseau instantanée** : écoute `ConnectivityManager.NetworkCallback` (`NET_CAPABILITY_VALIDATED`) pour relancer le flux temps réel et vider l'outbox dès le retour Wi-Fi / 5G.
- **File hors-ligne fiable via WorkManager + endpoint REST idempotent** : ajout de `POST /api/channels/{id}/messages` avec clé `client_msg_id` (`message_idempotency`) et worker `OutboxFlushWorker` garantissant l'envoi en arrière-plan sans doublon.
- **Démarrage hors-ligne résilient** : mise en cache chiffrée du profil utilisateur évitant tout retour forcé sur l'écran de connexion en l'absence de réseau (seul un `401` révoque la session).

### Notifications UnifiedPush chiffrées & Natives (Lot B)
- **Chiffrement WebPush RFC 8291 (`aes128gcm`)** : colonnes `p256dh`, `auth` et `discreet` dans `unifiedpush_subscriptions` (SQLite), transmission de `endpoint.pubKeySet` côté Android et chiffrement bout-en-bout côté FastAPI.
- **Mode Notifications discrètes** : masquage côté serveur et sur l'écran verrouillé de l'expéditeur, du canal et de l'aperçu du message.
- **Notifications `MessagingStyle` empilées & interactives** : regroupement par canal + résumé et actions directes **Répondre** (`RemoteInput` avec repli Outbox/WorkManager) et **Marquer lu**.

### Médias, Partage & Ergonomie Android (Lot C)
- **Ouverture authentifiée via `FileProvider`** : téléchargement Bearer en cache local avant ouverture (corrige les erreurs `401` sur PDF/fichiers et visionneuse) + enregistrement galerie `MediaStore`.
- **Suppression des métadonnées EXIF & compression photo** : ré-encodage respectant l'orientation EXIF (sans GPS ni infos appareil) et redimensionnement max `2048 px` avant upload.
- **Partage système & Ergonomie** : réception `ACTION_SEND` / `ACTION_SEND_MULTIPLE`, `AudioFocusRequest` pour les notes vocales, `BackHandler` sur le tiroir/recherche et remontée explicite des erreurs de sélection.

### Durcissement Sécurité & Vie privée (Lot D)
- **Chiffrement AES-256-GCM de l'outbox** dans `SecureTokenStore` (migration automatique depuis l'ancien stockage v1.3.0).
- **Purge complète des caches au logout / changement de serveur / `401`** : `outbox`, `voice_cache/`, `shared_attachments/`, caches mémoire/disque Coil et pile de notifications.
- **Garde anti-CSRF sur le callback OIDC** (TTL 5 min), **validation stricte `https://`** avant tout `Intent(ACTION_VIEW)`, **option `FLAG_SECURE`** (anti-capture / aperçu multitâche) et trust-anchors système explicites dans `network_security_config.xml`.

## [1.3.0] - 2026-12-23

### Nouveautés — Application native Android (`android/`)
- **Client 100 % natif Kotlin + Jetpack Compose (`targetSdk = 36`, Edge-to-Edge, conformité 16 Ko)** aligné sur le design system Web (thèmes Sombre/Clair issus de `input.css` et icônes vectorielles monochromes).
- **Multi-serveurs & Authentification sécurisée** : sélection d'instance HTTPS, stockage chiffré Android Keystore (`AES-256-GCM`), connexion/inscription par invitation, 2FA TOTP (et codes de secours) et SSO OIDC via Android Custom Tabs (`conversations://auth/callback`).
- **Messagerie temps réel** : rail d'Espaces (image WebP / emoji / initiales + compteurs), tiroir canaux publics/privés/DM avec présence, WebSocket `/ws` avec reconnexion exponentielle + `/api/sync`, file d'attente hors-ligne (*Outbox* persistante), Markdown/`@mentions`, réponses, épingles, réactions, recherche plein texte FTS5 et visioconférence Jitsi.
- **Médias, Vocaux & Sondages** : Photo Picker Android, envoi de fichiers, galerie médias du canal, visionneuse plein écran zoomable, enregistrement de notes vocales (AAC/M4A) avec lecteur intégré (`1x` / `1.5x` / `2x`), création/vote/clôture de sondages natifs.
- **Gestion Profil & Espaces** : modale Profil (avatar, statut, bio, mot de passe, configuration 2FA TOTP avec rotation transparente du jeton Bearer) et modale Espace (création, invitation, upload image WebP, gestion des membres).
- **Notifications souveraines UnifiedPush** : connecteur `org.unifiedpush.android:connector:3.3.6`, canaux Android dédiés (*Messages* / *Mentions & DM*), permission `POST_NOTIFICATIONS` et ouverture directe du canal ciblé.
- **CI/CD Android** : workflow `.github/workflows/android.yml` construisant et signant automatiquement un **APK** (installation directe / Obtainium) et un **AAB** (Google Play Console) vérifiés par `apksigner` avec empreintes `SHA256SUMS` attachées aux releases GitHub.

### Nouveautés — API Backend Mobile (FastAPI & SQLite `v9`)
- **Authentification `Authorization: Bearer <jwt>`** sur REST et WebSocket `/ws` (compatible `token_version`, rotation Bearer sur changement de mot de passe et 2FA pour les clients `X-Client-Type: mobile`).
- **OIDC mobile à usage unique** : `GET /api/auth/oidc/login?client=mobile` + `POST /api/auth/oidc/exchange` (TTL 60 s).
- **Transport UnifiedPush durci SSRF** : migration SQLite `v9` (`unifiedpush_subscriptions`), endpoints `GET/POST /api/push/unifiedpush` et `POST /api/push/unifiedpush/unsubscribe`, filtrage HTTPS + blocage des IP privées/locales, dispatch unifié avec règles de sourdine / mode occupé / VIP / `@mentions` et purge auto sur `404`/`410`.

## [1.2.6] - 2026-12-23

### Correctifs — Base de données
- **Migration `spaces.avatar` (`v7` → `v8`)** : correction de la définition SQL de la colonne `avatar` sur `spaces` et ajout de la migration `v8` auto-réparatrice (ajoute `spaces.avatar` et supprime l'éventuelle colonne parasite `"TEXT"` créée lors du passage en `v1.2.5`).
- **Garde-fou `_ensure_column()`** : validation explicite que chaque définition de colonne commence bien par le nom de colonne attendu, avec test de régression `v6 → v8` et `v7 → v8` dans `tests/test_migrations.py`.

## [1.2.5] - 2026-12-23

### Évolutions — Espaces & Interface
- **Image personnalisée pour les Espaces** : migration SQLite `v7` (`spaces.avatar`), routes `POST` et `DELETE /api/spaces/{space_id}/avatar` (réservées aux administrateurs/owners de l'espace, conversion WebP 5 Mo max et nettoyage automatique à la suppression), rendu de l'image dans le rail latéral et prévisualisation + boutons d'upload/retrait dans `#space-settings-modal`.
- **Harmonisation complète des icônes SVG monochromes** : remplacement des derniers emojis/symboles UI dans `index.html` et `app.js` (cadenas des canaux privés, cloche de sourdine, déconnexion, engrenage, menu mobile, bouton thème, barre d'actions des messages, épingles, citations, médias/vocaux, sondages, file hors-ligne et lien Visio).
- **Correctif d'alignement** : passage du bouton `Visio` (`#btn-jitsi`) en `inline-flex items-center gap-1.5` pour garder l'icône caméra et le libellé sur la même ligne.

### Tests
- **Image d'Espace (`tests/test_spaces.py`)** : ajout de `test_space_avatar_upload_and_delete` (upload WebP, contrôle d'accès `403`, validation format `400`, suppression d'image et nettoyage disque lors de la suppression d'un Espace).

## [1.2.4] - 2026-12-22

### Évolutions — Interface & Thèmes
- **Thèmes simplifiés (Sombre / Clair)** : retrait du thème `BoWiz` (`input.css`, `app.js`, `index.html`). Le thème `Sombre` devient le thème par défaut, avec repli automatique pour les navigateurs ayant encore `bowiz` en `localStorage`.
- **Icônes UI monochromes** : remplacement des emojis colorés dans les boutons et barres d'outils (`index.html`) par des icônes SVG monochromes (`stroke="currentColor"`), avec recompilation de `styles.css`.

### Tests
- **Gestion des Espaces (`tests/test_spaces.py`)** : ajout de `test_space_member_management_icon_and_delete` couvrant `POST /api/spaces/{id}/members` (incl. `409` et `404`), changement de rôle (`member` ↔ `admin`), édition d'icône/nom, retrait de membre, protection de `Principal` (`id=1`) et suppression d'Espace.
- **E2E Playwright (`tests/e2e_playwright.py`)** : adaptation aux 2 thèmes (`Sombre` / `Clair`) et ajout du scénario d'édition d'icône et de suppression d'Espace via `#space-settings-modal`.

## [1.2.3] - 2026-12-22

### Nouveautés — Personnalisation & Administration des Espaces
- **Icônes d'Espaces personnalisables** : choix d'un emoji (ou texte court) à la création et en édition d'un Espace, avec boutons du rail agrandis (`h-11 min-w-11`, `text-xl`) pour une meilleure lisibilité.
- **Paramètres de l'Espace (modale ⚙)** : accessible aux `owner` et `admin` de l'Espace (ainsi qu'aux admins globaux) pour modifier nom, icône et description.
- **Gestion des membres par Espace** : ajout direct d'un utilisateur existant (`POST /api/spaces/{space_id}/members`), changement de rôle (`member` ↔ `admin`) et retrait d'un membre sans supprimer son compte global.
- **Suppression d'un Espace** : bouton de suppression avec confirmation explicite (protégé sur l'Espace `Principal`).

## [1.2.2] - 2026-12-22

### Correctifs — Cache HTTP & Sessions
- **En-têtes `Cache-Control`** : ajout de `Cache-Control: no-store` sur `/api/*` et `Cache-Control: no-cache` sur `/` dans `security_headers_middleware` afin d'empêcher la mise en cache navigateur/proxy des réponses d'authentification (`/api/auth/me`) et d'anciennes versions de `index.html`.

## [1.2.1] - 2026-12-22

### Améliorations — Administration & Invitations multi-Espaces
- **Sélecteur d'Espace (Admin)** : ajout d'un sélecteur d'Espace cible directement dans le formulaire de création d'invitations du panneau Administration (pré-sélectionné sur l'Espace actif).
- **Lisibilité des invitations** : affichage du nom de l'Espace rattaché sur chaque lien d'invitation actif dans la liste Admin.
- **Tests E2E** : ajout du scénario Playwright validant la création d'un second Espace, son isolation et le basculement via le rail latéral.

## [1.2.0] - 2026-12-22

### Nouveautés — Espaces isolés (*Spaces*)
- **Cloisonnement multi-Espaces (`SCHEMA_VERSION = 6`)** : ajout des tables `spaces` et `space_members` (`owner`, `admin`, `member`) avec migration rétrocompatible automatique des bases existantes vers l'Espace par défaut (*Principal*).
- **Isolation stricte** : canaux publics/privés, messages directs (DM), annuaire (`GET /api/users`), synchronisation (`/api/sync`), recherche `FTS5` (`/api/search`) et webhooks sortants strictement cloisonnés par `space_id`.
- **Invitations multi-Espaces** : ciblage par `space_id` à la création d'une invitation et nouvel endpoint `POST /api/invites/{code}/join` permettant à un compte existant de rejoindre un autre Espace sans recréer de compte.
- **Gouvernance** : création d'Espaces réservée aux administrateurs par défaut, ouvrable aux membres via `ALLOW_SPACE_CREATION=true`.
- **Interface & Tests** : barre d'Espaces dans la sidebar (Desktop & Mobile PWA) avec pastilles de non-lus, modale *Créer / Rejoindre un espace*, et nouvelle suite `tests/test_spaces.py` validant l'isolation complète inter-Espaces.

## [1.1.0] - Durcissement sécurité (audit externe K1-K9)

### Sécurité — P0/P1
- **K1 (SECRET_KEY d'exemple)** : toute valeur de secret copiée depuis la documentation est désormais **refusée au démarrage** (`SECRET_KEY`, `METRICS_TOKEN`, `OIDC_CLIENT_SECRET`) — l'exemple `SECRET_KEY` a été retiré du README et du compose (la clé reste auto-générée dans `/data/.secret_key`). Le décodage JWT exige maintenant les claims `exp` et `sub`.
- **K2 (liaison OIDC)** : avec `OIDC_AUTO_LINK=true`, la liaison ne se fait que sur un **e-mail complet stocké localement** et vérifié (jamais sur la partie locale), avec restriction optionnelle par domaine via `OIDC_AUTO_LINK_DOMAINS`.
- **K3 (webhook entrant)** : le jeton est vérifié **avant** toute lecture du corps ; refus immédiat sur `Content-Length` > 64 Ko puis lecture en flux avec plafond strict (plus de lecture mémoire non bornée avant authentification).
- **K4 (Web Push)** : les endpoints d'abonnement push sont restreints aux **services push publics connus en HTTPS** (FCM, Mozilla, Apple, Microsoft), avec `timeout=10` par requête sortante et plafond de latence 15 s.
- **K5 (révocation de sessions)** : nouvelle colonne `users.token_version` (schéma v5) embarquée dans le JWT (`tver`) et vérifiée dans `get_current_user` **et** `/ws` (à la connexion + revalidation toutes les 5 min sur les sockets longues). Incrémentée au logout, au changement de mot de passe et à l'activation/désactivation du 2FA — les autres sessions sont immédiatement révoquées.

### Sécurité — P2
- **K6 (rate-limit login)** : ne compte **que les échecs**, par couple (IP, utilisateur), fenêtre 5 min, avec délai progressif (0,5 s → 4 s) ; les connexions réussies ne sont jamais comptées (pas de blocage de compte légitime) et un plafond d'échecs par IP reste en garde-fou DoS.
- **K7 (proxy)** : `--forwarded-allow-ips` configurable via `FORWARDED_ALLOW_IPS` (défaut `127.0.0.1`) pour des rate-limits par client réel derrière le reverse proxy recommandé.
- **K8 (bcrypt)** : hachage vérifié hors de la boucle asyncio (`asyncio.to_thread`) sur toutes les routes qui vérifient un mot de passe, avec rate-limit dédié (`/api/profile/2fa/disable`, `PATCH /api/profile`) ; temps de réponse égalisé quand le compte n'existe pas (anti-énumération).
- **K9 (VAPID)** : copie des claims par appel (`dict(VAPID_CLAIMS)`) — la mutation `aud` de pywebpush ne pollue plus les envois suivants.
- **Commun #3 (CSRF)** : contrôle `Sec-Fetch-Site` / `Origin` sur toute requête de modification authentifiée par cookie (complément à `SameSite=Lax` qui laisse passer les sous-domaines voisins). Exemptions : webhooks entrants (auth par jeton) et callback OIDC.
- **Commun #4** : refus au démarrage des secrets d'exemple (voir K1).
- **COOKIE_SECURE** : `true` par défaut dans le code (aligné sur la doc). Une instance volontairement en HTTP clair doit poser explicitement `COOKIE_SECURE=false`.

### Qualité & Chaîne d'approvisionnement
- **Versions Python figées** (`requirements.txt` en `==`) : builds Docker reproductibles, Pillow inclus.
- **CI** : actions GitHub épinglées par SHA, `permissions: contents: read` par défaut (`packages: write` limité au job Docker), job **Gitleaks** réel (annoncé mais absent auparavant).
- **Tests** : 81 tests (15 nouvelles régressions K1-K9 + CSRF + secrets d'exemple).

### Notes de mise à jour
- Migration schéma SQLite `v4 → v5` automatique au démarrage (`users.token_version`), sans action requise ; les sessions existantes restent valides.
- Si ton instance tourne en HTTP clair (déconseillé), définis explicitement `COOKIE_SECURE=false` sous peine de voir les navigateurs refuser le cookie.

## [1.0.0] - 2026-12-03

### Release Majeure (Stable)
- **Contrat de stabilité & Production** : Gel de l'API REST, du protocole WebSocket et du schéma SQLite `v4` (`PRAGMA user_version`) pour une architecture mono-conteneur légère et souveraine.
- **Sécurité & Contrôle d'accès** : Validation continue via 81 tests automatisés (matrice paramétrée de 120 assertions d'autorisation par rôle), 2FA TOTP anti-rejeu, SSO OIDC PKCE (`S256`) et CSP stricte.
- **Accessibilité & Expérience** : Conformité WCAG 2.1 AA / RGAA 4.1 validée par Playwright + `axe-core`, file d'attente hors-ligne (*Outbox*), sourdine par canal, badge PWA natif et galerie média.

## [0.8.1] - 2026-12-03

### Corrigé & Documentation
- **Isolation des tests (`tests/conftest.py`)** : initialisation anticipée de `DATA_DIR` (répertoire temporaire) et `SECRET_KEY` avant tout import de `app.auth`, permettant d'exécuter chaque fichier de test isolément (`pytest tests/test_authz_matrix.py`) sans privilèges sur `/data`.
- **Documentation (`README.md`)** : ajout des captures d'écran desktop et mobile (`docs/screenshots/`), de la matrice complète des 18 variables d'environnement et du guide de dépannage (*Troubleshooting*).

## [0.8.0] - 2026-12-03

### Ajouté & Qualité
- **Matrice d'autorisation paramétrée (`tests/test_authz_matrix.py`)** : validation automatisée de 30 routes critiques sur 4 profils (*Anonyme*, *Membre extérieur*, *Membre du canal*, *Administrateur*), soit 120 contrôles d'accès continus.
- **Test CI de restauration et migration SQLite (`tests/test_migrations.py`)** : validation de montée de version `PRAGMA user_version` depuis une sauvegarde héritée `v0.5.0` vers le schéma courant `v4` avec reconstruction FTS5 et préservation des données.
- **Packaging PEP 621 (`pyproject.toml`)** : centralisation des métadonnées projet et des règles `ruff` et `pytest`.

## [0.7.0] - 2026-12-03

### Ajouté
- **File d'attente d'envoi hors-ligne (*Outbox*)** : persistance locale (`localStorage`) des messages saisis lors d'une coupure réseau/WebSocket et envoi séquentiel automatique dès la reconnexion.
- **Sourdine par canal (`POST /api/channels/{id}/mute`) & Badge PWA (`navigator.setAppBadge`)** : mise en sourdine par canal ou DM (coupe les notifications Web Push et les pastilles globales sauf `@mention`), avec synchronisation du badge natif de l'application installée.
- **Galerie média par canal (`GET /api/channels/{id}/media`)** : modale dédiée regroupant les images, documents et notes vocales partagés dans le salon courant avec filtres et téléchargement direct.
- **Politique d'épinglage (`PIN_ROLE=member|admin`)** : possibilité de restreindre l'épinglage des messages aux seuls administrateurs.
- **Recherche enrichie** : filtre par auteur (`author`) dans `GET /api/search` et surlignage visuel des termes correspondants.

## [0.6.8] - 2026-12-03

### Sécurité
- **Durcissement de la liaison de compte OIDC (`OIDC_AUTO_LINK=false` par défaut)** : suppression de la liaison automatique silencieuse par `username` (prévention de prise de contrôle de compte sur IdP multi-locataire), ajout de l'endpoint administrateur `POST /api/admin/users/{id}/oidc` pour la liaison explicite, exigence du claim `email_verified: true` si `OIDC_AUTO_LINK=true` est activé, et journalisation dédiée `auth.oidc_link`.
- **Métriques `/metrics` via en-tête uniquement** : suppression du paramètre de requête `?token=` afin d'éviter toute exposition du `METRICS_TOKEN` dans les journaux d'accès des proxys inverses.
- **Rétention du journal d'audit** : purge automatique des entrées `audit_logs` expirées lors de l'exécution de `RETENTION_DAYS`.

## [0.6.7] - 2026-12-03

### Corrigé
- **Ancrage plein écran mobile (`fixed inset-0`) & suppression de l'auto-focus sur smartphone** : empêche le défilement vertical du document provoqué par `100vh` et le focus automatique de la zone de saisie sur Chrome Android, garantissant la visibilité permanente de l'en-tête (`☰`, nom du canal, recherche).

## [0.6.6] - 2026-12-03

### Corrigé
- **Cache-busting des assets statiques (`?v=0.6.6`) & tiroir mobile `hidden md:flex`** : invalidation immédiate du cache HTTP 24 h de `/static/styles.css` et `/static/app.js` lors des mises à jour, et masquage natif (`hidden`) du tiroir latéral sur mobile tant qu'il n'est pas ouvert via `☰`.

## [0.6.5] - 2026-12-03

### Corrigé
- **Affichage responsive mobile (`< 768px`)** : transformation de la barre latérale fixe en tiroir coulissant accessible (`#mobile-sidebar`, bouton `☰`, voile sombre, fermeture automatique au choix d'un canal/DM ou via `Échap`), permettant à la zone de discussion et à la barre d'envoi d'occuper toute la largeur sur smartphone sans débordement horizontal.

## [0.6.4] - 2026-12-03

### Ajouté
- **Authentification OpenID Connect (OIDC / SSO) optionnelle (`app/api/oidc.py`)** : flux Authorization Code + PKCE (`S256`) + `nonce` avec vérification cryptographique JWKS, liaison de compte (`oidc_sub`) ou provisionnement automatique (`OIDC_AUTO_PROVISION`), compatible Stalwart, Authentik, Keycloak et Pocket ID.
- **2FA obligatoire pour les administrateurs (`REQUIRE_ADMIN_2FA`)** : politique optionnelle imposant l'activation du TOTP 2FA aux comptes administrateurs pour accéder aux endpoints d'administration.
- **Journal d'audit administrateur (`GET /api/admin/audit-logs`)** : enregistrement des événements d'authentification et actions sensibles dans la table `audit_logs` (migration SQLite `v3`) avec onglet dédié dans la modale d'administration.
- **Observabilité (`/healthz` & `/metrics` Prometheus)** : sonde de santé SQLite/WAL sur `/healthz` et export des métriques applicatives, WebSocket, disque et HTTP au format Prometheus sur `/metrics` (protégé par `METRICS_TOKEN` ou session administrateur).

## [0.6.3] - 2026-12-03

### Ajouté
- **Sondages natifs temps réel (`POST /api/channels/{id}/polls`, `/api/polls/{id}/vote`, `/api/polls/{id}/close`)** : création de sondages à choix unique ou multiple (2 à 8 options), votes et clôture diffusés en direct via WebSocket (`poll_update`), migration SQLite versionnée `v2`.
- **Visionneuse Lightbox clavier-friendly (`#modal-lightbox`)** : aperçu plein écran des images partagées avec téléchargement direct, fermeture `Échap` et restauration du focus.
- **Vitesse de lecture des notes vocales (`1x` / `1.5x` / `2x`)** : contrôle rapide de cadence sur chaque lecteur audio sans script inline.
- **Brouillons persistés par canal (`localStorage`)** : sauvegarde automatique du texte en cours de saisie par salon et nettoyage à l'envoi.

## [0.6.2] - 2026-12-03

### Architecture & Sécurité
- **Découpage modulaire en routeurs FastAPI (`app/api/`, `app/services/`)** : extraction des domaines (`auth`, `channels`, `messages`, `media`, `webhooks`, `admin`, `ws_router`), centralisation de `require_channel_access` et réduction de `app/main.py` à ~75 lignes.
- **Migrations SQLite versionnées (`PRAGMA user_version` + `schema_migrations`)** : remplacement des migrations silencieuses par un registre versionné idempotent avec inspection explicite des colonnes (`PRAGMA table_info`).
- **CSP stricte `script-src 'self'`** : suppression des 10 attributs `onclick` inline dans `app/static/app.js` au profit d'une délégation d'événements `data-action`, éliminant `'unsafe-inline'` de `script-src`.

## [0.6.1] - 2026-12-03

### Ajouté
- **Export RGPD personnel (`GET /api/profile/export`)** : génération d'une archive ZIP contenant profil, canaux accessibles, messages, messages directs, réactions et pièces jointes de l'utilisateur (sans fuite de canal tiers).
- **Suppression de compte self-service (`POST /api/profile/delete`)** : effacement complet du compte, des messages et des fichiers associés après vérification du mot de passe (et du code 2FA TOTP si activé), avec protection du dernier administrateur.
- **Rétention configurable (`RETENTION_DAYS`) & maintenance SQLite (`POST /api/admin/maintenance`)** : purge périodique des messages anciens, suppression des fichiers orphelins sur disque, optimisation FTS5 (`messages_fts`), `PRAGMA optimize`, checkpoint WAL et `VACUUM` admin.

## [0.6.0] - 2026-12-03

### Ajouté
- **Resynchronisation automatique après coupure WebSocket (`GET /api/sync`)** : récupération automatique des messages manqués lors de la reconnexion (`ws.onopen`), filtrage strict selon les droits d'accès aux canaux, déduplication DOM (`msg-<id>`) et mise à jour des compteurs de non-lus.
- **Heartbeat WebSocket & éviction des connexions zombies** : échange applicatif `ping`/`pong` toutes les 25 s côté client et timeout de réception de 75 s côté serveur derrière reverse proxy.

### Performance
- **Debounce de `broadcast_presence` (`app/ws.py`)** : snapshot de présence immédiat à la connexion et regroupement des diffusions aux autres clients sur une fenêtre de `1,2 s` pour éviter les rafales $O(N^2)$.

## [0.5.5] - 2026-12-03

### Performance & Fiabilité SQLite
- **Durcissement des connexions SQLite (`app/database.py`)** : ajout de `timeout=5.0`, `PRAGMA busy_timeout=5000`, `synchronous=NORMAL`, `temp_store=MEMORY` et `cache_size=-8000` pour éliminer les erreurs `database is locked` en écriture concurrente.
- **Mode WAL initialisé au démarrage** : déplacement de `PRAGMA journal_mode=WAL` et `wal_autocheckpoint=1000` dans `init_db()` au lieu de les réexécuter à chaque requête.

## [0.5.4] - 2026-12-03

### Ajouté
- **Icône de profil pour les webhooks entrants** : téléversement et suppression d'une icône locale (PNG, JPEG, WebP, GIF, max 2 Mo, sans lien externe) depuis la modale Administration, affichée en temps réel et dans l'historique des messages du webhook (avec nettoyage automatique du fichier disque).

### Accessibilité
- **Contraste des avatars webhook par défaut** : passage du fond d'initiales webhook à `#b45309` (`5.02:1` avec texte blanc, WCAG 2.1 AA).

## [0.5.3] - 2026-12-03

### Amélioré
- **Webhooks entrants multi-formats (`/api/webhooks/in/{token}`)** : prise en charge native des alertes **Maintenant** (`alert` avec pastille de sévérité, entité, statut et message), Discord (`content`), outils génériques (`title`/`message`), Alertmanager/Grafana (`alerts`) et repli JSON formaté, en complément du format natif `text` (plafond 64 Ko).

## [0.5.2] - 2026-12-02

### Accessibilité (WCAG 2.1 AA) & CI
- **Contrastes vérifiés (≥ 4.5:1)** : palette d'avatars recalibrée (≥ 5.0:1 sur blanc), accent et teintes d'alerte (`amber`, `rose`, `emerald`) renforcés en thème Clair.
- **Navigation clavier complète** : accès clavier aux actions de message (`focus-within`), piégeage et restauration du focus sur les modales, lien d'évitement (*skip link*), `aria-current="page"`, contour `:focus-visible` et support de `prefers-reduced-motion`.
- **Audit CI réel** : compilation de `styles.css` avant Playwright E2E, vérification `HTTP 200` du CSS et audit `axe-core` (0 violation `critical`, `serious` ou `moderate`) sur les 3 thèmes et les 3 modales.

## [0.5.1] - 2026-12-02

### Sécurité & Documentation
- **Anti-rejeu TOTP atomique** : enregistrement du dernier créneau validé (`users.totp_last_step`) empêchant toute réutilisation d'un code à 6 chiffres déjà consommé (y compris lors de requêtes concurrentes).
- **Durcissement des codes de secours 2FA** : passage à 64 bits d'entropie (`XXXX-XXXX-XXXX-XXXX`) et hachage en **HMAC-SHA256 clé** vérifié à temps constant (`hmac.compare_digest`).
- **Gouvernance** : ajout des fichiers `SECURITY.md` et `ACCESSIBILITY.md`.

## [0.5.0] - 2026-12-02

### Ajouté
- **Authentification à deux facteurs (2FA TOTP)** : implémentation RFC 6238 native sans dépendance externe (`app/totp.py`) avec génération de QR code SVG 100 % local, 8 codes de secours hachés à usage unique, validation lors de la connexion et réinitialisation par un administrateur.
- **Réponses en citation (`reply_to_id`)** : possibilité de citer un message précis (`↩️`), bandeau d'aperçu au-dessus de la saisie, défilement rapide vers le message parent et gestion du marqueur *Message supprimé*.
- **Markdown léger 100 % local** : prise en charge des blocs de code multi-lignes avec bouton *Copier*, du code en ligne, du **gras** et de l'*italique* sans bibliothèque tierce.
- **Recherche FTS5 paginée & E2E** : filtre par canal et pagination (`offset`, `X-Has-More`) sur `/api/search`, ainsi que tests Playwright étendus (Markdown, citations, `@mentions`, épinglage).

## [0.4.2] - 2026-12-02

### Corrigé & Sécurisé
- **Notifications push sur `@mentions`** : branchement de `extract_mentions` dans `app/push.py` et l'envoi WebSocket — les utilisateurs mentionnés (`@username`) contournent désormais le statut *Occupé* et reçoivent une notification dédiée (*« t'a mentionné »*).
- **Protection de l'épinglage** : ajout d'un rate-limit (`5 actions/min/utilisateur`) et d'un plafond de `25` messages épinglés par canal sur `POST /api/messages/{id}/pin`.

## [0.4.1] - 2026-12-02

### Ajouté
- **Autocomplétion des `@mentions`** : menu contextuel interactif lors de la saisie de `@` dans la barre de message (filtrage par identifiant ou nom affiché, navigation au clavier `↑`/`↓`/`Entrée`/`Tab`/`Échap` et clic).
- **Messages épinglés** : épinglage et désépinglage de messages importants (`POST /api/messages/{id}/pin`, `GET /api/channels/{id}/pins`) avec bandeau récapitulatif en haut du canal, défilement rapide vers le message et synchronisation temps réel WebSocket.

## [0.4.0] - 2026-12-02

### Ajouté
- **Pagination de l'historique (`before_id`)** : prise en charge du curseur `before_id` et de l'en-tête `X-Has-More` sur `GET /api/channels/{channel_id}/messages` avec bouton *Charger les messages plus anciens* en haut du fil de discussion.
- **Persistance des messages non lus** : stockage serveur dans SQLite (`channel_reads`) conservant les compteurs de messages non lus entre les rechargements de page et entre appareils.
- **Édition de messages** : modification de ses propres messages (`PATCH /api/messages/{message_id}`) avec mise à jour temps réel WebSocket et marqueur *(modifié)*.
- **Mentions `@pseudo`** : mise en surbrillance visuelle des mentions `@username` dans le fil et notification prioritaire même en statut *Occupé*.

## [0.3.4] - 2026-12-02

### Corrigé
- **Suppression d'utilisateur (contrainte FK `channels.created_by`)** : détachement automatique (`created_by = NULL`) des canaux créés par l'utilisateur avant sa suppression, nettoyage des DM orphelins et suppression de son fichier avatar sur disque (corrige l'erreur HTTP 500 `IntegrityError`).

### Green IT & Accessibilité
- **Compression & Cache** : ajout de `GZipMiddleware` (`minimum_size=1024`) et d'un en-tête `Cache-Control: public, max-age=86400` sur les ressources `/static/*`.
- **Navigation clavier & lecteurs d'écran** : fermeture des modales et du sélecteur d'emojis avec la touche `Échap` et ajout d'`aria-label` explicites sur les boutons emojis.

## [0.3.3] - 2026-12-02

### Correctifs
- **Manifeste PWA derrière SSO** : ajout de `crossorigin="use-credentials"` sur `<link rel="manifest">` et de `manifest-src 'self'` dans la CSP pour éviter la redirection vers l'authentification du reverse proxy.
- **Avatar dans la barre latérale** : synchronisation de `avatar_url` lors de la connexion (`/api/auth/login`) et du rafraîchissement des données (`refreshData()`).

## [0.3.2] - 2026-12-02

### Sécurité & Correctifs
- **M2 (Webhooks sortants)** : les webhooks configurés sur *Tous les canaux publics* (`channel_id IS NULL`) ignorent désormais strictement les canaux privés et les messages directs.
- **Connexion BDD explicite** : `get_user_avatar_url()` ouvre et ferme explicitement sa propre connexion SQLite sans dépendre d'attributs internes d'`aiosqlite`.
- **Durcissement & Performance** : rate-limit sur `/api/auth/register` et `/api/profile/avatar`, plafond Pillow `MAX_IMAGE_PIXELS = 20_000_000`, décrémentation atomique des invitations (`uses < max_uses`), exécution non-bloquante de la sauvegarde SQLite (`asyncio.to_thread`) et purge des clés expirées dans `_RATE_BUCKETS`.

### Interface & Administration
- **Suppression des canaux déplacée en Administration** : retrait du bouton de suppression dans l'en-tête de discussion et ajout d'un onglet dédié **Canaux** dans la fenêtre **Administration** (avec protection de `#général`).
- **Footer utilisateur** : affichage explicite du rôle (`Administrateur` / `Membre`) dans le pied de la barre latérale.

## [0.3.1] - 2026-12-02

### Ajouté
- **Photo de profil** : upload d'avatar depuis la modale **Mon profil** avec recadrage carré automatique (`256×256 px` WebP), bouton de suppression pour revenir aux initiales par défaut, encart agrandi (`96×96 px` dans le profil, `44×44 px` dans la barre latérale) et affichage dans les discussions.
- **Messages directs personnels** : possibilité de s'écrire à soi-même (`<Nom> (moi)` en tête des messages directs) pour conserver des notes, liens ou fichiers.

### Supprimé
- **Export des canaux** : retrait des fonctions d'export Markdown/JSON des canaux et conversations (la sauvegarde SQLite `.db` reste disponible dans l'administration).

## [0.3.0] - 2026-12-02

### Sécurité (suite à audit complet)
- **C1 (Critique)** : correction d'une faille XSS stockée sur les réactions (validation stricte des emojis côté serveur + échappement et `data-emoji` côté client).
- **E1 & E2 (Élevé)** : rechargement de l'utilisateur et de son rôle depuis SQLite à chaque requête (`get_current_user`) et à la connexion WebSocket — révocation immédiate des admins rétrogradés et des comptes supprimés.
- **E3 & M5** : ajout d'un rate-limiter sur `/api/auth/login` (par IP et par utilisateur) et sur les messages WebSocket.
- **M1–M4** : bornage strict de `limit` (`1..100`), exclusion des canaux privés/DM des webhooks sortants globaux, vérification d'entropie de `SECRET_KEY` (≥ 32 car.), upload en streaming avec quota global (`MAX_STORAGE_MB`) et écriture asynchrone.
- **M6, F1, F3, F5** : exécution du conteneur Docker en utilisateur non-root (`conv`, UID `1000`) avec `HEALTHCHECK`, activation de `COOKIE_SECURE=true` par défaut dans `docker-compose.yml`, ajout des headers de sécurité (`CSP`, `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`) et suivi des tâches `asyncio`.
- **Tests** : ajout d'une suite de tests de régression sécurité (`tests/test_security.py`).

## [0.2.0] - 2026-12-02

### Sécurité & Infrastructure
- **Durcissement Docker (Alpine)** : migration du runtime final de `python:3.12-slim` (Debian 13) vers `python:3.12-alpine` avec `apk upgrade`, éliminant les vulnérabilités OS Debian (`util-linux`, `sqlite`, `openssl`, `systemd`, `ncurses`, `perl-base`, etc.).
- **Suppression de `pip` en runtime** : élimination des CVE liées à `pip` dans l'image finale.
- **CI/CD** : ajout du scan de vulnérabilités Trivy et de l'audit d'accessibilité `axe-core` dans GitHub Actions.

### Ajouté
- **Identité visuelle** : intégration de l'icône Conversations sur l'écran de connexion, dans la barre latérale et dans le manifeste PWA (SVG, 192px, 512px).

## [0.1.0] - 2026-12-02

### Ajouté
- **Socle & Temps réel** : authentification locale (JWT/cookie HttpOnly), liens d'invitation configurables, canaux publics/privés, messages directs (DM) et WebSockets natifs.
- **Médias & Interactions** : upload de fichiers (drag & drop / collage), enregistrement de notes vocales (`MediaRecorder`), sélecteur d'emojis, réactions rapides et recherche plein texte SQLite `FTS5`.
- **Intégrations** : visioconférence Jitsi configurable et gestion des webhooks entrants/sortants (avec signature HMAC-SHA256).
- **Profil & Présence** : statuts En ligne / Absent / Occupé / Hors ligne, liste de contacts VIP pour le mode Occupé et absence automatique configurable.
- **PWA & Notifications** : manifeste PWA, Service Worker et notifications Web Push (clés VAPID auto-générées).
- **Modération & Exports** : gestion des membres/rôles, suppression de messages/canaux, export Markdown/JSON et sauvegarde SQLite à chaud.
- **Design & Autonomie** : 3 thèmes (**BoWiz**, Sombre, Clair) et compilation locale de Tailwind CSS dans le build Docker (zéro CDN).

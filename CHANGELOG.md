# Changelog

Toutes les modifications notables de **Conversations** sont documentées ici.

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

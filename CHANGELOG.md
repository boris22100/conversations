# Changelog

Toutes les modifications notables de **Conversations** sont documentées ici.

## [0.1.0] - 2026-12-02

### Ajouté
- **Socle & Temps réel** : authentification locale (JWT/cookie HttpOnly), liens d'invitation configurables, canaux publics/privés, messages directs (DM) et WebSockets natifs.
- **Médias & Interactions** : upload de fichiers (drag & drop / collage), enregistrement de notes vocales (`MediaRecorder`), sélecteur d'emojis, réactions rapides et recherche plein texte SQLite `FTS5`.
- **Intégrations** : visioconférence Jitsi configurable et gestion des webhooks entrants/sortants (avec signature HMAC-SHA256).
- **Profil & Présence** : statuts En ligne / Absent / Occupé / Hors ligne, liste de contacts VIP pour le mode Occupé et absence automatique configurable.
- **PWA & Notifications** : manifeste PWA, Service Worker et notifications Web Push (clés VAPID auto-générées).
- **Modération & Exports** : gestion des membres/rôles, suppression de messages/canaux, export Markdown/JSON et sauvegarde SQLite à chaud.
- **Design & Autonomie** : 3 thèmes (**BoWiz**, Sombre, Clair) et compilation locale de Tailwind CSS dans le build Docker (zéro CDN).
- **CI/CD** : suite de tests `pytest` et build d'images Docker multi-architectures (`linux/amd64` et `linux/arm64`).

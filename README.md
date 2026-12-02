# Conversations

Messagerie temps réel auto-hébergée, légère et souveraine. Conçue dans un seul conteneur Docker non-root (Python/FastAPI + SQLite WAL + WebSockets natifs), sans base de données externe ni dépendance CDN.

## Fonctionnalités

* **Canaux & Messages directs** : canaux publics, privés, DM et espace de notes personnelles avec présence temps réel, indicateur de frappe, pagination de l'historique et persistance des messages non lus.
* **Médias & Vocaux** : envoi de fichiers (drag & drop, `Ctrl+V`, trombone), aperçu inline des images et enregistrement de messages vocaux (`MediaRecorder` Opus/WebM).
* **Visioconférence Jitsi** : serveur Jitsi configurable depuis l'administration, création de salon en un clic dans chaque canal.
* **Webhooks entrants & sortants** : intégration simple (n8n, monitoring, scripts) avec signature HMAC-SHA256 optionnelle (canaux publics uniquement pour les webhooks globaux).
* **Recherche plein texte** : indexation instantanée via SQLite `FTS5`.
* **Profil & Statuts** : photo de profil recadrée automatiquement, édition des messages, autocomplétion et notifications `@pseudo` prioritaires, messages épinglés par canal, statuts En ligne, Absent, Occupé (coupe les notifications sauf contacts **VIP** et mentions), Hors ligne et absence automatique configurable.
* **PWA & Web Push (VAPID)** : installable sur mobile/bureau avec notifications push navigateur fermé.
* **3 thèmes** : **BoWiz** (par défaut), Sombre et Clair.
* **Administration & Souveraineté** : invitations par lien, gestion des rôles/modération avec révocation immédiate et sauvegarde SQLite à chaud (`.db`).

## Déploiement rapide (Docker Compose)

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
      # Taille max par fichier (en Mo) et quota global de stockage (en Mo)
      - MAX_UPLOAD_MB=25
      - MAX_STORAGE_MB=1024
      # Optionnel : généré automatiquement dans /data/.secret_key si omis (32 car. min si défini)
      # - SECRET_KEY=une-cle-aleatoire-de-plus-de-32-caracteres
    volumes:
      - ./data:/data
    networks:
      - proxy-net

networks:
  proxy-net:
    external: true
```

Le conteneur s'exécute sous l'utilisateur non-root `conv` (`UID 1000`). Prépare le répertoire de données avant le premier démarrage :

```bash
mkdir -p data && sudo chown -R 1000:1000 data
docker network create proxy-net 2>/dev/null || true
docker compose pull && docker compose up -d
```

Au premier accès, le premier compte créé devient automatiquement **administrateur** et le canal `#général` est initialisé.

> **Note :** avec `COOKIE_SECURE=true`, l'accès doit se faire via un reverse proxy **HTTPS** (également requis par les navigateurs pour les messages vocaux, le mode PWA et les notifications Web Push).

## Webhooks entrants

```bash
curl -X POST https://votre-domaine/api/webhooks/in/VOTRE_TOKEN \
  -H "Content-Type: application/json" \
  -d '{"text": "Sauvegarde terminée avec succès", "username": "Backup"}'
```

## Développement & Tests

```bash
pip install -r requirements-dev.txt
pytest -v
```

## Sécurité & Accessibilité

- Politique de sécurité et durcissement : voir [SECURITY.md](SECURITY.md).
- Engagements et audits d'accessibilité : voir [ACCESSIBILITY.md](ACCESSIBILITY.md).

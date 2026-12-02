# Conversations

Messagerie temps réel auto-hébergée, légère et souveraine. Conçue dans un seul conteneur Docker (Python/FastAPI + SQLite WAL + WebSockets natifs), sans base de données externe ni dépendance CDN.

## Fonctionnalités

* **Canaux & Messages directs** : canaux publics, privés et DM avec présence temps réel et indicateur de frappe.
* **Médias & Vocaux** : envoi de fichiers (drag & drop, `Ctrl+V`, trombone), aperçu inline des images et enregistrement de messages vocaux (`MediaRecorder` Opus/WebM).
* **Visioconférence Jitsi** : serveur Jitsi configurable depuis l'administration, création de salon en un clic dans chaque canal.
* **Webhooks entrants & sortants** : intégration simple (n8n, monitoring, scripts) avec signature HMAC-SHA256 optionnelle.
* **Recherche plein texte** : indexation instantanée via SQLite `FTS5`.
* **Profil & Statuts** : En ligne, Absent, Occupé (coupe les notifications sauf contacts **VIP**), Hors ligne et absence automatique configurable.
* **PWA & Web Push (VAPID)** : installable sur mobile/bureau avec notifications push navigateur fermé.
* **3 thèmes** : **BoWiz** (par défaut), Sombre et Clair.
* **Administration & Souveraineté** : invitations par lien, gestion des rôles/modération, export des canaux (`.md` / `.json`) et sauvegarde SQLite à chaud (`.db`).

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
      # Passer à "true" derrière un reverse proxy HTTPS
      - COOKIE_SECURE=false
      - MAX_UPLOAD_MB=25
    volumes:
      - ./data:/data
    networks:
      - proxy-net

networks:
  proxy-net:
    external: true
```

```bash
docker network create proxy-net 2>/dev/null || true
docker compose pull && docker compose up -d
```

Au premier accès, le premier compte créé devient automatiquement **administrateur** et le canal `#général` est initialisé.

> **Note :** les messages vocaux, le mode PWA et les notifications Web Push nécessitent **HTTPS** (ou `localhost`).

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

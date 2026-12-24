# Guide d'exploitation (OPERATIONS)

Procédures d'exploitation courantes pour une instance Conversations en production.
Public cible : l'opérateur de l'instance (accès Docker + sauvegardes).

---

## 1. Sauvegardes et restauration

### 1.1 Sauvegarde

La base SQLite est en mode WAL : **ne copiez jamais `conversations.db` à chaud sans
utiliser l'API de backup SQLite** (risque de copie incohérente avec les fichiers `-wal`).
Deux options sûres :

```bash
# Option A (recommandée) : arrêt propre puis copie froide
docker compose stop
cp -a data/conversations.db "backups/conversations-$(date +%F-%H%M).db"
docker compose up -d

# Option B : à chaud, via l'API de backup SQLite (à l'intérieur du conteneur)
docker compose exec -T app python - <<'PY'
import sqlite3
src = sqlite3.connect("/data/conversations.db")
dst = sqlite3.connect("/tmp/backup.db")
src.backup(dst)
dst.close(); src.close()
PY
docker cp $(docker compose ps -q app):/tmp/backup.db "backups/conversations-$(date +%F-%H%M).db"
```

Sauvegardez aussi le volume `data/` complet si des fichiers uploadés (pièces jointes,
avatars) doivent être conservés : `tar czf backups/data-$(date +%F).tgz data/`.

### 1.2 Vérification d'intégrité

- **Au démarrage** : `PRAGMA quick_check` est exécuté automatiquement ; toute anomalie
  est loggée en `ERROR` (visible via `docker compose logs app | grep quick_check`).
- **Chaque jour** : `PRAGMA integrity_check` complet tourne dans la boucle de
  maintenance ; une anomalie est loggée en `ERROR` avec le détail.
- **Manuellement** :
  ```bash
  docker compose exec app python -c "import sqlite3; print(sqlite3.connect('/data/conversations.db').execute('PRAGMA integrity_check').fetchall())"
  ```

### 1.3 Restauration

```bash
docker compose stop
cp backups/conversations-YYYY-MM-DD-HHMM.db data/conversations.db
rm -f data/conversations.db-wal data/conversations.db-shm   # supprime le WAL obsolète
docker compose up -d
curl -fsS http://127.0.0.1:8005/readyz   # doit renvoyer {"ok": true}
```

Un test de restauration complet (backup → restauration dans un DATA_DIR vierge →
démarrage → connexion) est exécuté en CI à chaque push ; reproduisez-le avant
de faire confiance à un jeu de sauvegardes :

```bash
mkdir -p /tmp/restore-test && cp backups/conversations-*.db /tmp/restore-test/conversations.db
DATA_DIR=/tmp/restore-test docker run --rm -v /tmp/restore-test:/data -p 8006:8005 ghcr.io/boris22100/conversations:latest &
sleep 5 && curl -fsS http://127.0.0.1:8006/readyz && kill %1
```

---

## 2. Rotation de `SECRET_KEY` (sans déconnexion générale)

Les JWT de session sont signés HS256 avec `SECRET_KEY` (variable d'environnement ou
`/data/.secret_key`). Une rotation brutale déconnecte **tous** les clients ; la
procédure ci-dessous évite cela.

1. Copiez la valeur courante de la clé dans `SECRET_KEY_PREVIOUS` (ancienne clé,
   utilisée **uniquement au décodage**) :

   ```bash
   OLD=$(cat data/.secret_key)          # si la clé est auto-générée
   # ou : OLD="<ancienne valeur de SECRET_KEY>"

   # compose.yml (environment:) :
   #   SECRET_KEY: "<nouvelle clé aléatoire ≥ 32 caractères>"
   #   SECRET_KEY_PREVIOUS: "$OLD"
   python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # nouvelle clé

   docker compose up -d
   curl -fsS http://127.0.0.1:8005/readyz
   ```

2. `SECRET_KEY_PREVIOUS` accepte plusieurs clés séparées par des virgules (deux
   rotations successives maximum recommandé).
3. Après **7 jours** (durée de vie maximale des jetons), retirez
   `SECRET_KEY_PREVIOUS` et redémarrez. Les jetons signés avec l'ancienne clé
   expirent naturellement avant.

Contraintes : chaque clé doit faire ≥ 32 caractères aléatoires ; les valeurs
d'exemple de la documentation sont refusées au démarrage (le process ne démarre pas).

---

## 3. Rotation des clés VAPID (Web Push)

Les clés VAPID sont auto-générées dans `/data/.vapid_*` au premier démarrage si
`VAPID_PRIVATE_KEY`/`VAPID_PUBLIC_KEY` ne sont pas définies.

1. Générez une paire :
   ```bash
   docker compose exec app python -c "
   from py_vapid import Vapid01; import json
   v = Vapid01(); v.generate_keys()
   print(v.private_key_pem().decode(), v.public_key) "
   ```
   (ou toute autre méthode de génération P-256.)
2. Définissez `VAPID_PRIVATE_KEY` / `VAPID_PUBLIC_KEY` (nouvelles valeurs) et
   redémarrez.
3. **Impact** : les abonnements push existants peuvent être refusés par les
   services push (l'`aud` et la clé de chiffrement changent côté client) — les
   clients se réabonnent automatiquement à la prochaine notification échouée
   (abonnements 404/410 purgés). Prévenez les utilisateurs d'une possible
   interruption temporaire des notifications.
4. Conservez l'ancienne paire quelques jours en secours (hors conteneur).

---

## 4. Supervision et incidents

### 4.1 Sondes

| Sonde | Rôle | Dépendances |
|---|---|---|
| `/livez` | Process vivant (redémarrage auto) | aucune |
| `/readyz` | Prêt à servir | SQLite + schéma à jour (503 sinon) |
| `/healthz` | Sonde historique (compatibilité) | SQLite |

Configurez votre reverse proxy / Docker (`HEALTHCHECK` déjà en place) sur
`/readyz` pour le routage et `/livez` pour les redémarrages.

### 4.2 Corrélation de logs (X-Request-ID)

Chaque requête porte un identifiant : en-tête de réponse `X-Request-ID`,
injecté dans **tous** les enregistrements de log applicatifs.

En cas d'incident, demandez le `X-Request-ID` (ou extrayez-le de la réponse) et :

```bash
docker compose logs app | grep "REQUEST_ID_A_ICI"
```

Toute la trace de la requête (auth, WS, erreurs) est alors corrélée.

### 4.3 Métriques

`/metrics` (Bearer `METRICS_TOKEN` ou session admin) expose : compteurs HTTP
(histogramme de latence), WebSocket, uploads rejetés (signature), rate-limit
déclenchés, version de schéma BDD. Alerte minimale conseillée :
`conversations_ws_slow_clients_total` qui augmente (clients lents déconnectés)
et taux d'erreur 5xx.

### 4.4 Incidents courants

| Symptôme | Cause probable | Action |
|---|---|---|
| 503 sur `/readyz` (`reason: schema_version`) | migration non terminée / BDD ancienne | vérifiez `docker compose logs app` au démarrage |
| `quick_check`/`integrity_check` KO en log | corruption SQLite | restaurez le dernier backup (§ 1.3), ne redémarrez pas en boucle |
| Utilisateurs déconnectés en masse | `SECRET_KEY` changée sans `SECRET_KEY_PREVIOUS` | suivre § 2, ou laisser les clients se reconnecter |
| Notifications push absentes | clés VAPID changées | les clients se réabonnent ; vérifiez `/metrics` |
| 1013 sur les WebSocket | client trop lent (file 256 pleine) | normal (backpressure) ; investiguer le client |

---

## 5. Cycle de mise à jour (rappel)

```bash
mkdir -p backups
docker compose stop && cp -a data/conversations.db "backups/conversations-$(date +%F-%H%M).db"
docker compose pull && docker compose up -d
curl -fsS http://127.0.0.1:8005/readyz && curl -fsS http://127.0.0.1:8005/livez
```

Les images publiées sont signées (cosign keyless) et accompagnées d'un SBOM
(CycloneDX + SPDX) téléchargeable sur la release GitHub.

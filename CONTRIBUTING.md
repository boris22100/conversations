# Contribuer à Conversations

Merci de votre intérêt ! Ce document décrit le processus de contribution : environnement de développement, conventions de code et de branches, et cycle de release.

## Signaler un problème

- **Vulnérabilité de sécurité** : ne pas ouvrir d'issue publique. Suivre [SECURITY.md](SECURITY.md) (divulgation privée).
- **Bug** : ouvrir une issue avec le template « Bug report » (étapes de reproduction, comportement attendu/observé, version).
- **Évolution** : ouvrir une issue avec le template « Feature request ». Les priorités sont la stabilité, la sécurité et le durcissement ; les nouvelles fonctionnalités sont acceptées au cas par cas.

## Environnement de développement

Prérequis : Python 3.12, Node.js (pour vérifier le JS frontal), Docker (optionnel).

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt ruff

# Lancer l'application en local
PYTHONPATH=. python -m uvicorn app.main:app --reload --port 8000

# Lancer la suite de tests complète
PYTHONPATH=. python -m pytest tests/ -q

# Lint (le CI exécute le même sous-ensemble strict)
ruff check app tests --select E9,F63,F7,F82

# Vérification syntaxe du JS frontal
node --check app/static/app.js
```

Variables d'environnement utiles en dev : `DATA_DIR` (dossier de données, défaut `./data`), `SECRET_KEY` (sinon générée dans `$DATA_DIR/.secret_key`), `COOKIE_SECURE=false` pour tester en HTTP local. Voir [README.md](README.md) pour la liste complète et [OPERATIONS.md](OPERATIONS.md) pour l'exploitation.

## Conventions

- **Branches** : `vibe/<slug-court>-36343e` ou tout nom descriptif ; jamais de push direct sur `main`.
- **Commits** : messages concis à l'impératif (`fix:`, `feat:`, `chore:`…).
- **Python** : ruff doit passer ; imports paresseux dans les modules circulairement dépendants (`ws`/`metrics`/`common`) ; typage et docstrings courts en français.
- **Frontend** : JS vanilla sans dépendance externe ni CDN ; échappement HTML systématique ; `node --check` doit passer.
- **Migrations** : toute évolution du schéma passe par `PRAGMA user_version` et une migration versionnée dans `app/database.py` + un test de migration.
- **Tests** : toute correction de bug ou nouvelle fonctionnalité s'accompagne d'un test ; la couverture CI exige **≥ 82 %** (`--cov-fail-under=82`).

## Process de Pull Request

1. Créer une branche depuis `main` à jour.
2. Vérifier localement : `ruff`, `node --check`, suite pytest complète (avec `--cov=app --cov-fail-under=82`).
3. Ouvrir la PR en remplissant le template (Summary / Verification).
4. La CI (backend, frontend, e2e Playwright/axe, build Android) doit être verte.
5. Merge par le mainteneur (squash ou merge commit).

## Cycle de release

1. Merge de la PR de release dans `main` (bump de version dans `app/version.py`, `pyproject.toml`, `android/gradle.properties`, `app/static/index.html`, `CHANGELOG.md`).
2. Pousser le tag `vX.Y.Z` sur le commit de merge.
3. La CI construit et publie automatiquement : image Docker (`ghcr.io`), SBOM (syft), signature cosign, APK/AAB Android, `SHA256SUMS`.
4. Vérifier la release GitHub (assets complets, marquée *Latest*).

## Références

- [SECURITY.md](SECURITY.md) — politique de sécurité, matrice de support des versions, divulgation.
- [OPERATIONS.md](OPERATIONS.md) — sauvegardes, restauration, rotation de `SECRET_KEY`, sondes, incidents.
- [CHANGELOG.md](CHANGELOG.md) — historique des versions.

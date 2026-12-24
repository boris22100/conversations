## Summary

- Objectif de la PR (1 à 3 puces) ; mentionner l'issue ou le point d'audit concerné le cas échéant (C/D/M/K…).

## Changes

- Principaux fichiers modifiés et nature du changement.
- Migration de schéma (`user_version`) : oui/non.
- Impact API/client mobile (contrats, endpoints, payloads) : oui/non.

## Verification

- Commandes exécutées localement :
  - `ruff check app tests --select E9,F63,F7,F82`
  - `node --check app/static/app.js`
  - `PYTHONPATH=. python -m pytest tests/ -q --cov=app --cov-fail-under=82`
- Résultats (nombre de tests, couverture, vérifications manuelles).

## Checklist

- [ ] Pas de push direct sur `main` (branche dédiée)
- [ ] Tests ajoutés/mis à jour pour le changement
- [ ] CHANGELOG.md mis à jour si changement visible
- [ ] Pas de secret ni valeur d'exemple de secret dans les fichiers modifiés

# Déclaration d'accessibilité — Conversations

**Conversations** vise une conformité pragmatique aux critères **WCAG 2.1 niveau AA** et **RGAA 4.1**, tout en conservant une interface légère et sans dépendance externe.

## Dispositifs mis en œuvre

### Structure sémantique & ARIA
- **Régions structurantes** : découpage par balises sémantiques (`<main>`, `<aside>`, `<nav>`, `<header>`, `<form>`) dotées d'`aria-label` explicites.
- **Zones dynamiques (`aria-live`)** :
  - Fil de discussion (`role="log"`, `aria-live="polite"`).
  - Indicateur de frappe en cours (`aria-live="polite"`).
  - Statut WebSocket et enregistrement vocal (`role="status"`).
  - Messages d'erreur d'authentification (`role="alert"`).
- **Modales** : attributs `role="dialog"`, `aria-modal="true"` et `aria-labelledby`.
- **Formulaires & icônes** : association systématique `<label for="...">` (y compris étiquettes `.sr-only`), attributs `aria-hidden="true"` sur les icônes purement décoratives, textes alternatifs sur les images et `role="img"` / `aria-label` sur le QR code 2FA SVG.

### Navigation au clavier
- **Touche `Échap`** : ferme la modale active, le sélecteur d'emojis, le menu d'autocomplétion `@mentions` et annule une réponse en citation.
- **Autocomplétion `@mentions`** : composant `role="listbox"` / `role="option"` avec état `aria-selected`, pilotable intégralement via `↑`, `↓`, `Entrée`, `Tab` et `Échap`.

### Lisibilité, contrastes & sobriété
- **3 thèmes intégrés** (*BoWiz*, *Sombre*, *Clair*) validés pour le contraste texte/fond.
- **Zéro CDN externe** : aucune police distante bloquante ni script tiers.

## Vérification automatisée en CI

Le pipeline GitHub Actions exécute `tests/e2e_playwright.py` avec **Playwright + axe-core** sur :
1. L'écran de connexion et de configuration initiale.
2. L'interface principale en thème **BoWiz** (avec messages Markdown, citation, `@mention` et message épinglé).
3. L'interface principale en thème **Clair**.
4. La fenêtre **Mon profil** (incluant la configuration 2FA).

Toute violation de sévérité `critical` ou `serious` bloque la validation CI.

## Améliorations prévues

- Piégeage du focus clavier (*focus trap*) et restauration du focus à la fermeture des modales.
- Accès clavier permanent aux actions de message (réagir, répondre, épingler, modifier, supprimer) sans dépendre uniquement du survol souris.
- Vérification manuelle complète avec lecteurs d'écran (NVDA, Orca, VoiceOver).

## Signaler un obstacle d'accessibilité

Si vous rencontrez une difficulté de navigation clavier, de contraste ou de restitution au lecteur d'écran, ouvrez une issue sur le dépôt `boris22100/conversations` en indiquant le navigateur, le thème et la technologie d'assistance utilisés.

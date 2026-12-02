# Déclaration d'accessibilité — Conversations

**Conversations** vise une conformité pragmatique aux critères **WCAG 2.1 niveau AA** et **RGAA 4.1**, tout en conservant une interface légère sans dépendance externe.

## Dispositifs mis en œuvre

### Structure sémantique & ARIA
- **Régions structurantes** : découpage par balises sémantiques (`<main>`, `<aside>`, `<nav>`, `<header>`, `<form>`) avec `aria-label` explicites et lien d'évitement (*skip link*) vers la zone de discussion.
- **État courant** : attribut `aria-current="page"` synchronisé automatiquement sur le canal ou le fil DM actif.
- **Zones dynamiques (`aria-live`)** :
  - Fil de discussion (`role="log"`, `aria-live="polite"`).
  - Indicateur de frappe (`aria-live="polite"`).
  - Statut WebSocket, enregistrement vocal et retours de la modale Profil (`role="status"`).
  - Messages d'erreur d'authentification (`role="alert"`).
- **Modales** : attributs `role="dialog"`, `aria-modal="true"`, `aria-labelledby`, piégeage du focus clavier (*focus trap*) et restauration automatique du focus sur le bouton déclencheur à la fermeture.
- **Formulaires & médias** : association `<label for="...">`, `aria-hidden="true"` sur les icônes décoratives, `role="img"` / `aria-label` sur le QR code 2FA SVG.

### Navigation au clavier & préférences système
- **Actions de message au clavier** : la barre d'actions (*Réagir*, *Répondre*, *Épingler*, *Modifier*, *Supprimer*) reste dans l'ordre de tabulation et devient visible via `focus-within`.
- **Indicateur de focus** : contour `:focus-visible` contrasté sur tous les contrôles interactifs.
- **Touche `Échap`** : ferme la modale active, le sélecteur d'emojis, le menu `@mentions` et annule une citation.
- **Autocomplétion `@mentions`** : `role="listbox"` / `role="option"` avec `aria-selected`, pilotable par `↑`, `↓`, `Entrée`, `Tab` et `Échap`.
- **Réduction des animations** : prise en charge de `@media (prefers-reduced-motion: reduce)`.

### Contrastes (WCAG 2.1 AA — ≥ 4.5:1)
- **3 thèmes vérifiés** (*BoWiz*, *Sombre*, *Clair*), incluant des teintes dédiées pour les alertes (`amber` / `rose` / `emerald`) en thème Clair.
- **Palette d'avatars** : 10 couleurs toutes garanties ≥ 5.0:1 avec le texte blanc.

## Vérification automatisée en CI

Le job `Playwright E2E & Accessibility (axe-core)` compile d'abord le véritable `app/static/styles.css` (vérifié en `HTTP 200`), contrôle la navigation clavier (citation, épinglage, restauration du focus) et exécute **axe-core** (zéro violation `critical`, `serious` ou `moderate`) sur :
1. L'écran Auth / Setup.
2. L'interface principale en thèmes **BoWiz**, **Sombre** et **Clair**.
3. Les modales **Nouveau canal**, **Mon profil (avec Setup 2FA)** et **Administration (en thème Clair)**.

## Amélioration continue

Des tests manuels périodiques avec lecteurs d'écran (NVDA, Orca, VoiceOver) complètent la vérification automatisée. Tout obstacle d'accessibilité peut être signalé dans une issue sur `boris22100/conversations`.

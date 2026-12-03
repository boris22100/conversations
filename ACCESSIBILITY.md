# Déclaration d'accessibilité — Conversations

**Conversations** vise une conformité pragmatique aux critères **WCAG 2.1 niveau AA** et **RGAA 4.1**, sur ordinateur comme sur mobile, tout en conservant une interface légère sans dépendance externe.

## Dispositifs mis en œuvre

### Structure sémantique, mobile & ARIA
- **Régions structurantes** : découpage par balises sémantiques (`<main>`, `<aside>`, `<nav>`, `<header>`, `<form>`) avec `aria-label` explicites et lien d'évitement (*skip link*) encapsulé dans un landmark ARIA vers la zone de discussion.
- **Navigation mobile accessible (`< 768px`)** : bouton menu `☰` doté de `aria-controls="mobile-sidebar"` et `aria-expanded`, tiroir latéral masqué nativement (`hidden`) lorsqu'il est fermé afin d'éviter toute tabulation dans des éléments invisibles, fermeture au clavier par `Échap` ou au clic sur le voile sombre avec restauration du focus.
- **État courant & contrôles interactifs** : `aria-current="page"` synchronisé sur le canal ou le fil DM actif ; `aria-pressed` sur les options de sondages temps réel et sur le bouton de sourdine du canal (`#btn-mute-channel`) ; contrôles dédiés pour la vitesse de lecture des notes vocales (`1x`, `1.5x`, `2x`).
- **Zones dynamiques (`aria-live`)** :
  - Fil de discussion (`role="log"`, `aria-live="polite"`).
  - Indicateur de frappe (`aria-live="polite"`).
  - Statut WebSocket, file d'attente hors-ligne (`#outbox-banner`), enregistrement vocal et retours des modales Profil / Sondage (`role="status"`).
  - Messages d'erreur d'authentification (`role="alert"`).
- **Modales & Lightbox** : attributs `role="dialog"`, `aria-modal="true"`, `aria-labelledby`, piégeage du focus clavier (*focus trap*) et restauration automatique du focus sur l'élément déclencheur à la fermeture (y compris pour la visionneuse d'images plein écran `#modal-lightbox`, la galerie média du canal `#modal-media-gallery` et la modale de création de sondage `#modal-poll`).
- **Formulaires & médias** : association `<label for="...">`, `aria-hidden="true"` sur les icônes décoratives, `role="img"` / `aria-label` sur le QR code 2FA SVG.

### Navigation au clavier & préférences système
- **Actions de message au clavier** : la barre d'actions (*Réagir*, *Répondre*, *Épingler*, *Modifier*, *Supprimer*) reste dans l'ordre de tabulation et devient visible via `focus-within`.
- **Indicateur de focus** : contour `:focus-visible` contrasté sur tous les contrôles interactifs.
- **Touche `Échap`** : ferme la modale ou la Lightbox active, le tiroir mobile, le sélecteur d'emojis, le menu `@mentions` et annule une citation.
- **Autocomplétion `@mentions`** : `role="listbox"` / `role="option"` avec `aria-selected`, pilotable par `↑`, `↓`, `Entrée`, `Tab` et `Échap`.
- **Réduction des animations** : prise en charge de `@media (prefers-reduced-motion: reduce)`.

### Contrastes (WCAG 2.1 AA — ≥ 4.5:1)
- **3 thèmes vérifiés** (*BoWiz*, *Sombre*, *Clair*), incluant des teintes dédiées pour les alertes (`amber` / `rose` / `emerald`) en thème Clair.
- **Palette d'avatars** : 10 couleurs toutes garanties ≥ 5.0:1 avec le texte blanc.

## Vérification automatisée en CI

Le job `Playwright E2E & Accessibility (axe-core)` compile d'abord le véritable `app/static/styles.css` (vérifié en `HTTP 200` avec cache-busting `?v=x.y.z`), contrôle la navigation clavier (citation, épinglage, restauration du focus), vérifie l'absence de débordement horizontal et le tiroir de navigation sur viewport mobile (`390×844`), et exécute **axe-core** (zéro violation `critical`, `serious` ou `moderate`) sur :
1. L'écran Auth / Setup.
2. L'interface principale en thèmes **BoWiz**, **Sombre** et **Clair**.
3. Les modales **Administration (en thème Clair)**, **Mon profil (avec Setup 2FA)** et **Nouveau canal**.
4. L'interface mobile (`390×844`) avec le tiroir de navigation fermé puis ouvert.

## Amélioration continue

Des tests manuels périodiques avec lecteurs d'écran (NVDA, Orca, VoiceOver / TalkBack) complètent la vérification automatisée. Tout obstacle d'accessibilité peut être signalé dans une issue sur `boris22100/conversations`.

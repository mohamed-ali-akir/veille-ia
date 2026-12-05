# Journal des versions

Toutes les évolutions notables du projet sont notées ici.
Format inspiré de [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/), versions selon le
[versionnage sémantique](https://semver.org/lang/fr/). Le texte de chaque release GitHub reprend la
section de sa version (voir `.github/workflows/release.yml`).

## [1.0.0] - 2026-12-05

Première version publiée : la veille tourne seule deux fois par jour depuis octobre 2026.

### Ajouté

- **Collecte** des articles de 14 flux RSS (`sources.yml`) : articles de plus de 30 jours ignorés,
  doublons repérés par l'adresse ou par le titre dans une même source, flux inchangé non retéléchargé
  (`ETag`, `Last-Modified`).
- **Tri** par mots-clés (`mots_cles.yml`), puis analyse par une IA (Gemini, ou Mistral en secours) :
  résumé en français, tags pris dans une liste fixe, note de 0 à 5 et justification de la note.
- **Base SQLite** partagée par toutes les commandes, avec migration automatique.
- **Site** publié sur GitHub Pages : recherche instantanée, filtres (source, période, note, tag), onglet
  « Favoris », pages « Méthodologie » et « Statistiques » (articles par source et par catégorie).
- **Flux RSS** de la veille (articles notés 4 ou 5).
- **L'essentiel de la semaine** : synthèse en 5 points sourcés tous les 7 jours, sur le site et sur Discord.
- **Discord** : alerte pour chaque article noté 4 ou 5 ; une réaction ⭐ en fait un favori (site et salon #favoris).
- Brouillon de **synthèse mensuelle** en Markdown et **recherche en ligne de commande**.
- **Automatisation** par GitHub Actions : veille deux fois par jour, favoris, publication du site, tests à
  chaque push ; les données vivent sur une branche `data` séparée du code.
- **Tests** automatiques sans internet ni clé d'API (Python et JavaScript du site), dont une attaque de
  bout en bout par un article piégé.
- **Audit OWASP Top 10 (2025)** du dépôt (`docs/OWASP.md`) et revue de sécurité par IA de chaque pull request.
- **Paquet Python `veille-ia`** (`src/veille/`, `pyproject.toml`) avec un point d'entrée unique
  `python -m veille <commande>`, et commande `export` (articles en JSON et CSV).
- **Release** automatique à chaque tag `v*`, avec l'export de la base en pièces jointes.

### Sécurité

- Seuls les liens `http` et `https` sont enregistrés et rendus cliquables.
- Content-Security-Policy sur chaque page du site ; textes insérés avec `textContent`, jamais comme du HTML.
- Consigne de l'IA séparée du texte des articles (injection de prompt) ; réponse de l'IA vérifiée avant
  d'être enregistrée.
- Messages Discord sans mention possible, caractères Markdown neutralisés.
- Requêtes SQL paramétrées ; noms de colonnes de la migration vérifiés.
- Taille maximale de 5 Mo et délai maximal pour toute réponse reçue du réseau.
- Actions GitHub épinglées par commit (SHA), bibliothèques Python par empreinte SHA-256, permissions
  minimales pour chaque job.
- Description du flux RSS échappée ; dans l'export CSV, une cellule ne peut pas devenir une formule.

### Corrigé

- Un article déjà envoyé sur Discord n'est plus renvoyé en double : le travail fait est sauvegardé même
  après un plantage, et la veille et les favoris n'écrivent jamais la base en même temps.
- Un article que l'IA n'arrive pas à analyser n'est plus réessayé sans fin ; une réponse mal formée ou
  en UTF-8 invalide n'arrête plus la veille.
- Un message refusé par Discord ne bloque plus les suivants ; la synthèse de la semaine est renvoyée si
  son envoi a échoué et n'est jamais coupée au milieu d'un lien.
- Dates futures ou inconnues mieux rangées, liens avec espace refusés, nombre d'articles borné par flux.
- Recherche en ligne de commande : `%` et `_` cherchés tels quels.
- Flux Reddit désactivés (réponses 404 et 429 aux serveurs de GitHub).

[1.0.0]: https://github.com/mohamed-ali-akir/veille-ia/releases/tag/v1.0.0

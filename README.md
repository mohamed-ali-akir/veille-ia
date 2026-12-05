# Veille IA

Outil de **veille technologique automatisée** sur l'intelligence artificielle,
du point de vue d'un développeur. Réalisé dans le cadre du **BTS SIO option SLAM**.

[![Page d'accueil du site de la veille : liste d'articles sur l'IA avec barre de recherche et filtres](docs/captures/veille-ia-site.png)](https://mohamed-ali-akir.github.io/veille-ia/)

[![Tests](https://github.com/mohamed-ali-akir/veille-ia/actions/workflows/tests.yml/badge.svg)](https://github.com/mohamed-ali-akir/veille-ia/actions/workflows/tests.yml)
[![Veille automatique](https://github.com/mohamed-ali-akir/veille-ia/actions/workflows/veille.yml/badge.svg)](https://github.com/mohamed-ali-akir/veille-ia/actions/workflows/veille.yml)
[![Licence MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)

🔎 **Site de la veille :** https://mohamed-ali-akir.github.io/veille-ia/

📡 **Suivre la veille dans un lecteur RSS :** https://mohamed-ali-akir.github.io/veille-ia/flux.xml

## Ce que ça fait

- **Collecte** : chaque jour, le programme récupère les articles de 14 sources (flux RSS).
- **Tri** : il garde ceux qui parlent d'IA, puis les fait résumer en français et noter de 0 à 5 par une IA (Google Gemini), qui justifie sa note.
- **Stockage** : tout est enregistré dans une base SQLite.
- **Site** : les articles sont publiés sur un site avec **recherche instantanée**, filtres (source, période, note, tag) et onglet « Favoris ». Une page **Statistiques** donne les articles par source et par catégorie (calculés à chaque génération du site).
- **Discord** : les articles les plus importants (4 ou 5 étoiles) sont aussi envoyés sur **Discord** ; une réaction ⭐ sous une alerte en fait un favori.
- **Synthèse** : chaque semaine, l'IA écrit **« L'essentiel de la semaine »** en 5 points sourcés.
- **Flux RSS** : la veille devient elle-même une source, à suivre dans n'importe quel lecteur RSS.

## Exemple d'alerte Discord

Voici le format d'un message envoyé sur Discord (un article **fictif**, donné uniquement à titre d'exemple). Le message est une « carte » dont la couleur dépend de la note (orange pour 5, bleu pour 4).

```text
Veille IA                                        <- auteur, lien vers le site
Exemple : un nouveau modèle de langage open source publié  <- titre, lien vers l'article

Résumé en français écrit par l'IA (exemple fictif : ce texte
n'est pas un vrai article).

Note        Source           Tags
★★★★☆       Source exemple   modèles, open source

Réagis avec ⭐ pour l'ajouter à tes favoris      <- pied de carte
```

## Stack

| Couche | Outil | Version |
|---|---|---|
| Langage | Python | 3.12 (celle des workflows) |
| Lecture des flux RSS | feedparser | 6.0.14 |
| Fichiers de réglages | PyYAML | 6.0.3 |
| Base de données | SQLite (module `sqlite3` de Python) | fournie avec Python |
| IA | API Google Gemini, ou Mistral s'il n'y a pas de clé Gemini | `gemini-flash-lite-latest`, `mistral-small-latest` |
| Site | HTML, CSS et JavaScript sans framework, publié par GitHub Pages | |
| Automatisation | GitHub Actions (6 workflows) | |
| Alertes et favoris | Discord (webhook pour écrire, bot pour lire les réactions) | API v10 |

## Utilisation sur mon PC (Windows)

Le code est un paquet Python, `veille-ia` (dossier `src/veille/`, décrit par `pyproject.toml`), avec un seul
point d'entrée : `py -m veille <commande>` (`py -m veille --aide` liste les commandes).

```bash
py -m pip install -r requirements.txt   # installer les bibliothèques, empreintes vérifiées (une seule fois)
py -m pip install --no-deps -e .        # installer le paquet en mode éditable (une seule fois)
git fetch origin data                   # récupérer les dernières données de la veille...
git restore --source=origin/data --worktree -- data/veille.db docs/articles.json docs/flux.xml   # ...et les copier ici
py -m veille collecte                   # récupérer les nouveaux articles
py -m veille tri                        # filtrer + analyser par l'IA
py -m veille essentiel --forcer         # écrire l'essentiel de la semaine tout de suite
py -m veille site                       # mettre à jour docs/articles.json et docs/flux.xml
py -m veille alertes                    # envoyer les alertes Discord
py -m veille favoris                    # synchroniser les favoris (réactions ⭐)
py -m unittest -v tests                 # lancer les tests
py -m veille chercher agent             # chercher un article en ligne de commande
py -m veille synthese                   # brouillon de la synthèse du mois (syntheses/)
py -m veille export                     # exporter les articles en JSON et CSV (export/)
py -m http.server --directory docs      # voir le site sur http://localhost:8000
```

Sous Linux (GitHub Actions), on remplace `py` par `python`. Les workflows n'installent pas le paquet :
ils donnent `PYTHONPATH=src`, ce qui revient au même sans rien télécharger d'autre que `requirements.txt`.
La base, les réglages (`sources.yml`, `mots_cles.yml`) et le site (`docs/`) restent à la racine du dépôt.

> ⚠️ GitHub Actions modifie la base deux fois par jour. Avant de travailler sur mon PC, je récupère
> les dernières données (les deux commandes `git` ci-dessus). Les fichiers de données sont ignorés par git sur
> `main` : une base modifiée sur mon PC n'est jamais envoyée par erreur.

## Tests

```bash
py -m unittest -v tests                 # tous les tests (paquet installé, voir plus haut)
node --test tests_site.mjs              # tests du JavaScript du site (surlignage de la recherche)
```

Les tests tournent **sans internet et sans clé d'API** : les réponses du réseau sont imitées.
Ils vérifient le nettoyage des textes, le refus des liens qui ne sont pas `http`/`https`, les doublons,
le filtre par mots-clés, la vérification des réponses de l'IA, la séparation entre la consigne et les articles,
les messages Discord (mentions, caractères spéciaux), la base (migration, noms de colonnes), le flux RSS,
les pannes réseau, les favoris, la Content-Security-Policy des pages du site, le point d'entrée `python -m veille`,
l'export CSV (aucune cellule ne peut devenir une formule) et l'accord entre `pyproject.toml`, `requirements.txt`,
`CHANGELOG.md` et les commandes lancées par les workflows.

Au 05/12/2026, la suite compte **134 tests Python** et **10 tests Node** (JavaScript du site), tous réussis en local.

Ils sont lancés par `tests.yml` à chaque push et pull request (avec ceux du site), et par `veille.yml` avant chaque veille :
si un test échoue, la veille ne tourne pas.

## Versions et releases

Les évolutions sont notées dans [CHANGELOG.md](CHANGELOG.md). Pousser un tag `vX.Y.Z` lance `release.yml`,
qui crée la release GitHub : son texte reprend la section de la version dans le CHANGELOG et donne le nombre
d'articles de la base, et l'export des articles (JSON et CSV, depuis la branche `data`) y est attaché.

## Architecture

```mermaid
flowchart LR
    A[sources.yml<br/>14 flux RSS] --> B[collecte.py<br/>1. Récupérer]
    B --> DB[(data/veille.db<br/>SQLite)]
    DB --> C[tri.py<br/>2. Trier]
    K[mots_cles.yml] --> C
    G[API Gemini<br/>via ia.py] <--> C
    C --> DB
    DB --> H[essentiel.py<br/>synthèse 7 jours]
    G <--> H
    H --> DB
    DB --> D[generer_site.py<br/>3. Exporter]
    D --> J[docs/articles.json]
    D --> R[docs/flux.xml<br/>flux RSS]
    J --> S[Site GitHub Pages<br/>HTML + CSS + JS]
    DB --> E[alerte_discord.py<br/>Bonus]
    E --> X[Salon Discord]
    H --> X
```

Toute la chaîne est lancée **deux fois par jour** par **GitHub Actions**
(`.github/workflows/veille.yml`), sans que mon ordinateur soit allumé.

| Étape | Fichier | Rôle |
|---|---|---|
| 1. Récupérer | `collecte.py` | Lit les flux RSS, ignore les doublons et les articles de plus de 30 jours |
| 2. Trier | `tri.py` | Filtre par mots-clés, puis l'IA écrit un résumé en français, choisit des tags, donne une note de 0 à 5 et **justifie sa note** |
| 3. Stocker | `base.py` → `data/veille.db` | Base SQLite partagée par tous les scripts (avec migration automatique) |
| 4. Retrouver | `generer_site.py` → `docs/` | Exporte les articles en JSON et en **flux RSS** ; le site les affiche avec recherche et filtres |
| Synthèse | `essentiel.py` | Tous les 7 jours, « L'essentiel de la semaine » en 5 points, chacun relié à son article |
| Bonus | `alerte_discord.py` | Envoie les articles notés 4 ou 5 sur Discord, un message par article (la synthèse, elle, est envoyée par `essentiel.py`) |
| Favoris | `favoris.py` | Un bot Discord lit mes réactions ⭐ : l'article passe dans l'onglet « Favoris » du site et le salon #favoris |
| Qualité | `tests.py` | Tests automatiques (sans internet ni clé d'API), lancés à chaque push et avant chaque veille |

## Structure du projet

```
veille-ia/
├── sources.yml            liste des flux RSS (modifiable sans toucher au code)
├── mots_cles.yml          mots-clés du filtre
├── pyproject.toml         description du paquet veille-ia (version, bibliothèques)
├── CHANGELOG.md           journal des versions
├── src/veille/            le code (paquet Python), lancé par « py -m veille <commande> »
│   ├── __main__.py        point d'entrée unique : liste des commandes
│   ├── base.py            ouverture de la base SQLite (structure des tables, migration)
│   ├── ia.py              appel à l'IA (Gemini ou Mistral), partagé par tri et essentiel
│   ├── reseau.py          erreurs réseau et nouvel essai automatique en cas de panne passagère
│   ├── commun.py          ce qui sert à plusieurs scripts (adresse du site, note en étoiles, adresse d'un lien)
│   ├── collecte.py        étape 1 : récupérer
│   ├── tri.py             étape 2 : trier (mots-clés + IA)
│   ├── generer_site.py    étape 3 : exporter pour le site
│   ├── essentiel.py       « L'essentiel de la semaine » (synthèse IA tous les 7 jours)
│   ├── alerte_discord.py  bonus : alertes Discord
│   ├── favoris.py         favoris : réactions ⭐ sur Discord → base → site
│   ├── chercher.py        recherche en ligne de commande (secours)
│   ├── synthese.py        brouillon de synthèse mensuelle → syntheses/
│   └── export.py          export des articles en JSON et CSV (pièces jointes des releases)
├── tests.py               tests automatiques
├── tests_site.mjs         tests du JavaScript du site (Node, sans navigateur)
├── data/veille.db         la base de données (branche data)
├── docs/                  le site web (publié par GitHub Pages)
│   ├── index.html         page de recherche
│   ├── methodologie.html  explication de la démarche
│   ├── style.css          apparence (mode sombre, version mobile)
│   ├── app.js             recherche instantanée et filtres
│   ├── methodologie.js    chiffres et tableau des sources de la méthodologie
│   ├── articles.json      données (fichier généré, branche data)
│   └── flux.xml           flux RSS des articles 4-5★ (fichier généré, branche data)
└── .github/
    ├── sauvegarder-donnees.sh   enregistre la base et les fichiers générés sur la branche data
    └── workflows/
        ├── veille.yml     la veille complète, 2 fois par jour
        ├── favoris.yml    synchronisation des favoris ⭐, toutes les 5 minutes
        ├── site.yml       publication du site (code de main + données de data)
        ├── tests.yml      tests à chaque push et pull request
        ├── audit-ia.yml   revue de sécurité par IA de chaque pull request
        └── release.yml    release d'un tag v* avec l'export de la base (JSON, CSV)
```

### Deux branches : le code et les données

- **`main`** contient le code. Son historique ne montre que les vrais changements.
- **`data`** contient seulement ce que la veille produit : `data/veille.db`, `docs/articles.json` et `docs/flux.xml`.
  Elle garde un seul commit, remplacé à chaque sauvegarde : la base contient déjà tout l'historique des articles,
  inutile d'en garder deux copies par jour (le dépôt grossirait sans fin).

Le site publié assemble les deux : le HTML, le CSS et le JavaScript de `main`, les données de `data`.

## Fiabilité

La veille tourne seule, sans personne pour la surveiller. Elle est donc conçue pour encaisser les pannes :

- **Pannes réseau** : toutes les erreurs possibles (site injoignable, délai dépassé, connexion coupée, réponse tronquée) sont regroupées dans `reseau.py`. Une panne passagère de l'API d'IA (erreur 5xx, connexion coupée) est tentée 3 fois au total (2 nouveaux essais), avec une pause qui double à chaque essai. Une source en échec n'arrête jamais les autres. Si Discord refuse un message précis (erreur 400), on passe au suivant au lieu de bloquer tous les autres ; s'il est en panne ou limite le débit, les alertes restantes attendent le lancement suivant, et une copie ou une suppression refusée dans #favoris est refaite au lancement suivant.
- **Rien n'est perdu** : la base enregistre chaque article dès qu'il est traité, et le workflow sauvegarde ce qui a été fait même si une étape plante. Un article envoyé sur Discord est donc toujours marqué comme envoyé : il ne sera jamais renvoyé en double.
- **Pas de conflit** : la veille et les favoris ne modifient jamais la base en même temps. La veille attend la fin des favoris déjà commencés, et les favoris ne font rien tant qu'une veille est en attente ou en cours. Chacun a son groupe de concurrence, pour qu'un favori lancé toutes les 5 minutes ne prenne jamais la place d'une veille en attente. Les données vont sur la branche `data`, où personne d'autre n'écrit : un commit poussé sur `main` pendant la veille ne la gêne plus.
- **Pas d'essai sans fin** : un article que l'IA n'arrive pas à analyser est laissé de côté après 3 essais, et après 3 pannes de suite de l'API l'analyse s'arrête jusqu'au lancement suivant.
- **Téléchargement conditionnel** : la collecte renvoie à chaque site les en-têtes `ETag` et `Last-Modified` reçus la fois précédente. Un flux qui n'a pas changé répond `304` sans être téléchargé à nouveau.
- **Versions figées** des bibliothèques (`requirements.txt`), avec leurs empreintes SHA-256, mises à jour par Dependabot après passage des tests.

## Sécurité

Tout ce qui vient d'Internet (flux RSS, réponses de l'IA, messages Discord) est traité comme non fiable :

- **Liens** : seuls les liens `http` et `https` sont enregistrés (`collecte.py`) et rendus cliquables (`docs/app.js`). Un lien `javascript:` venu d'un flux piraté est refusé.
- **Affichage** : le site insère les textes avec `textContent`, jamais comme du HTML : une balise `<script>` dans un titre s'affiche, elle ne s'exécute pas. En plus, chaque page porte une **Content-Security-Policy** (balise `meta`) : elle n'exécute que les scripts des fichiers du site (`app.js`, `methodologie.js`), jamais un script écrit dans le HTML ni venu d'ailleurs.
- **IA** : la consigne et les articles partent dans deux messages séparés, et les articles sont encadrés par des balises : un article ne peut pas donner d'ordres à l'IA (injection de prompt). Sa réponse est vérifiée avant d'être enregistrée (note ramenée entre 0 et 5, tags pris dans une liste fixe, textes coupés), et chaque point de la synthèse doit renvoyer à un article qu'on lui a vraiment donné.
- **Discord** : aucune mention n'est autorisée dans les messages (`@everyone` ne prévient personne) et les caractères spéciaux des titres et des résumés sont neutralisés (pas de lien à l'adresse cachée). Le bot n'a que deux droits : voir le salon et lire l'historique.
- **SQL** : requêtes paramétrées (`?`) partout ; les noms de colonnes ajoutés par la migration sont vérifiés.
- **Réseau** : chaque requête a un délai maximum, chaque réponse une taille maximum (5 Mo).
- **GitHub Actions** : chaque job n'a que les permissions dont il a besoin, les actions sont épinglées par commit (SHA) et les bibliothèques Python par empreinte SHA-256.
- **Audit OWASP Top 10 (2025) assisté par IA** : [docs/OWASP.md](docs/OWASP.md), revue IA sur chaque PR (`audit-ia.yml`).

### Secrets (jamais dans le code)

Le dépôt est public : les clés sont dans des **variables d'environnement**.

| Nom | Où le mettre | Rôle |
|---|---|---|
| `GEMINI_API_KEY` | PC : `setx GEMINI_API_KEY "..."` · GitHub : Settings > Secrets and variables > Actions | clé de l'API Gemini |
| `MISTRAL_API_KEY` | idem (facultatif) | IA de secours si pas de clé Gemini |
| `DISCORD_WEBHOOK_URL` | idem | adresse du salon Discord des alertes |
| `DISCORD_BOT_TOKEN` | idem | jeton du bot qui lit les réactions ⭐ (droits : voir le salon, lire l'historique) |
| `DISCORD_WEBHOOK_FAVORIS` | idem | adresse du salon #favoris |

## Ajouter une source

Ouvre `sources.yml` et ajoute un bloc :

```yaml
  - nom: Nom du site
    url: https://adresse-du-flux-rss
    categorie: Actualité FR
```

Une alerte Google donne aussi une adresse de flux : sur google.com/alerts, choisir « Flux RSS » comme mode d'envoi, puis coller l'adresse obtenue dans `url`.

## Limites connues

- Les résumés et les notes sont écrits par une IA : ils peuvent être faux. Chaque article garde le lien vers l'original et la justification de sa note, pour vérifier.
- L'offre gratuite de Gemini limite le débit : 50 articles analysés au maximum par lancement, les autres attendent le suivant.
- Une source qui ne répond plus est seulement signalée dans le journal du workflow : rien ne me prévient.
- Reddit est désactivé dans `sources.yml` : ses flux répondent 404 ou 429 aux serveurs de GitHub, car il refuse les robots sans compte. Les communautés ne sont donc représentées que par Hacker News.
- Le site télécharge tous les articles dans un seul fichier (`articles.json`), même s'il n'en affiche que 30 à la fois. Ce fichier grossit avec le temps : il n'y a pas encore d'archivage des anciens articles.
- Un même sujet traité par deux sources apparaît deux fois : les doublons ne sont repérés que par la même adresse (toutes sources confondues) ou par le même titre dans une même source.
- Les favoris arrivent sur le site avec retard : `favoris.yml` est programmé toutes les 5 minutes, mais GitHub ne garantit pas l'heure des lancements programmés, et en novembre 2026 il ne l'a lancé que toutes les 3 à 14 heures (écart médian : 7 heures). La veille, elle, relit aussi les réactions deux fois par jour. Toute réaction ⭐ dans le salon compte, quel que soit son auteur.
- La branche `data` ne garde qu'un seul commit : il n'y a pas d'historique des anciennes versions de la base.

## Licence

Code sous licence MIT : voir [LICENSE](LICENSE).

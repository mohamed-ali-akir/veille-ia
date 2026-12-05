# Audit de sécurité : OWASP Top 10 (2025) et OWASP Top 10 pour les applications LLM (2025)

- **Date** : 5 décembre 2026
- **Commit audité** : `191d9a4` (branche `main`). Les corrections de cet audit sont dans les commits qui suivent.
- **Méthode** : audit assisté par IA, relu par l'auteur. Lecture de tout le code (scripts Python, JavaScript du site,
  pages HTML, workflows GitHub Actions, script de sauvegarde, dépendances), puis tests d'attaque automatisés.
  Outils : `unittest` et `node --test` (suites du dépôt), `feedparser` comme lecteur RSS de référence pour vérifier ce que
  voit un abonné, `actionlint` 1.7.12 sur les workflows, recherche de secrets par motifs (clés Google, webhooks et jetons
  Discord, clés Anthropic) dans tout l'historique git (`git log --all -p`) : aucun trouvé.
  Semgrep, Gitleaks et ZAP n'ont pas été lancés (pas installables dans l'environnement de l'audit) : ce sont des pistes.
- **Périmètre** : le site est statique (GitHub Pages, sans serveur ni compte utilisateur). Les entrées non fiables
  sont les flux RSS, les réponses des IA (Gemini, Mistral) et les réponses de Discord.

## Synthèse

| Catégorie | État | Gravité la plus haute | Contrôle automatique |
|---|---|---|---|
| A01 Contrôle d'accès défaillant | Protégé (moindre privilège partout) | Faible | `audit-ia.yml`, `actionlint` |
| A02 Mauvaise configuration de sécurité | Protégé (CSP stricte) | Faible | `TestSecuriteSite` |
| A03 Chaîne d'approvisionnement logicielle | Protégé (SHA, empreintes, Dependabot) | Faible | `pip` en mode empreintes, Dependabot |
| A04 Défaillances cryptographiques | Protégé (secrets hors du code, HTTPS) | Aucune | `test_cle_gemini_jamais_dans_l_adresse` |
| A05 Injection | **1 constat élevé, corrigé** (HTML dans le flux RSS) | Élevée (corrigée) | `TestArticlePiege`, `TestDiscordSecurite`, tests Node |
| A06 Conception non sécurisée | Note de l'IA influençable | Moyenne | `TestArticlePiege` |
| A07 Défaillances d'authentification | Sans objet pour le site ; jetons limités | Aucune | — |
| A08 Intégrité des logiciels ou des données | Protégé ; branche `data` sans historique | Faible | `TestValidationIA`, `TestEssentiel` |
| A09 Journalisation et alerte | Pas d'alerte quand une source ou l'IA tombe | Moyenne | — (piste) |
| A10 Conditions exceptionnelles | Protégé (très testé) | Aucune | `TestReseau`, `TestEssaisIA`, `TestFavoris` |
| LLM01 Injection de prompt | Protégé, risque résiduel sur la note | Moyenne | `TestInjectionDeConsignes`, `TestArticlePiege` |
| LLM02 Divulgation d'informations sensibles | Protégé | Aucune | `test_cle_gemini_jamais_dans_l_adresse` |
| LLM05 Traitement de sortie non sécurisé | **Corrigé** (flux RSS) ; liens en clair sur Discord | Élevée (corrigée) | `TestArticlePiege`, tests Node |
| LLM06 Autonomie excessive | Protégé (l'IA n'a aucun outil) | Aucune | `audit-ia.yml` (agent en lecture seule) |
| LLM10 Consommation non bornée | Protégé ; pas de plafond de jetons en sortie | Faible | `TestEssaisIA`, `TestReseau` |

**Bilan : 0 critique, 1 élevée (corrigée), 3 moyennes, 7 faibles.**

## Constats

| N° | Catégorie | Gravité | Constat | État |
|---|---|---|---|---|
| E1 | A05 / LLM05 | Élevée | Le résumé écrit par l'IA était publié dans `<description>` du flux RSS sans échappement HTML | **Corrigé**, test `test_flux_rss_ne_publie_aucune_balise` |
| M1 | A06 / LLM01 | Moyenne | Un article piégé peut obtenir la note 5 : il passe « À la une », sur Discord et dans le flux RSS | Piste |
| M2 | LLM05 | Moyenne | Une adresse écrite en clair par l'IA devient un lien cliquable sur Discord | Piste |
| M3 | A09 | Moyenne | Une source muette, une IA en panne ou une tentative d'injection ne préviennent personne | Piste |
| F1 | A02 | Faible | CSP en balise `meta` : `frame-ancestors` impossible (page intégrable dans une autre) | Piste |
| F2 | A02 | Faible | `tests.yml` garde le jeton (lecture seule) dans `.git/config` pendant les tests | Piste |
| F3 | A03 | Faible | Pas d'analyse des vulnérabilités connues des dépendances (pip-audit, OSV) | Piste |
| F4 | A01 | Faible | Toute réaction ⭐ dans le salon Discord compte, quel que soit son auteur | Piste |
| F5 | A05 | Faible | Le titre du flux RSS garde `<` et `>` (texte brut pour les lecteurs actuels) | Piste |
| F6 | A08 | Faible | La branche `data` est réécrite à chaque sauvegarde : pas de retour arrière possible | Piste |
| F7 | LLM10 | Faible | Pas de plafond de jetons de sortie (`maxOutputTokens`, `max_tokens`) | Piste |

## Détail par catégorie

### A01 Contrôle d'accès défaillant

- **Ce qui protège** : chaque job déclare ses permissions, au plus juste : `tests.yml:16` (`contents: read`),
  `veille.yml:40-42` et `favoris.yml:38-39` (`contents: write` seulement pour pousser sur `data`), `site.yml`
  (Pages). Aucun workflow n'utilise `pull_request_target`. Le bot Discord n'a que deux droits (voir le salon, lire
  l'historique, `src/veille/favoris.py:17-20`). Le nouvel `audit-ia.yml` ne donne aucun droit d'écriture au job qui lance l'IA.
- **Ce qui manque** : F4, toute personne du salon peut marquer un favori.
- **Gravité** : faible (salon privé, effet limité à l'onglet « Favoris »).
- **Piste F4** : lire la liste des utilisateurs de la réaction (`GET /channels/{id}/messages/{id}/reactions/⭐`) et ne
  garder que l'identifiant du propriétaire (nouvelle variable `DISCORD_PROPRIETAIRE_ID`).
- **Contrôle automatique** : `actionlint` ; `audit-ia.yml` relit chaque PR (A01 dans sa consigne).

### A02 Mauvaise configuration de sécurité

- **Ce qui protège** : CSP stricte sur chaque page (`docs/index.html:9`, idem `methodologie.html`, `statistiques.html`) :
  `default-src 'none'; script-src 'self'; base-uri 'none'; form-action 'none'`, aucun script ni style en ligne.
  `yaml.safe_load` pour les réglages (`src/veille/collecte.py:71`, `src/veille/tri.py`). Fichiers de secrets ignorés (`.gitignore`).
- **Ce qui manque** : F1, une CSP en `meta` ne peut pas porter `frame-ancestors` et GitHub Pages ne permet pas
  d'en-têtes HTTP. F2, `actions/checkout` sans `persist-credentials: false` dans `tests.yml:25`.
- **Gravité** : faible (site sans action sensible à détourner ; jeton en lecture seule).
- **Pistes** : F1, rien de simple sur Pages (un CDN devant le site pourrait ajouter l'en-tête). F2, ajouter
  `persist-credentials: false` à `tests.yml` (pas fait ici : cet audit ne modifie pas les workflows existants).
- **Contrôle automatique** : `TestSecuriteSite` (`tests.py:1416`) vérifie la CSP et l'absence de script en ligne.

### A03 Défaillances de la chaîne d'approvisionnement logicielle

- **Ce qui protège** : actions épinglées par SHA de commit (`veille.yml:79`, `:90`, `tests.yml:25-27`, etc.) ;
  bibliothèques Python épinglées avec leurs empreintes SHA-256 (`requirements.txt`, `pip` refuse un paquet modifié) ;
  Dependabot (`.github/dependabot.yml`) pour `pip` et `github-actions`. Le JavaScript du site n'a aucune dépendance.
- **Ce qui manque** : F3, aucun outil ne signale une faille connue dans une version épinglée.
- **Gravité** : faible (3 bibliothèques ; Dependabot propose déjà les mises à jour).
- **Piste F3** : activer les alertes de sécurité Dependabot dans les réglages du dépôt, ou un job `pip-audit`.
- **Contrôle automatique** : `pip install -r requirements.txt` en mode empreintes (CI), Dependabot.

### A04 Défaillances cryptographiques

- **Ce qui protège** : aucun secret dans le code (variables d'environnement, README « Secrets ») ; la clé Gemini part
  dans un en-tête et jamais dans l'adresse (`src/veille/ia.py:96`) ; toutes les API et sources sont en HTTPS.
  Aucune donnée personnelle n'est stockée (la base ne contient que des articles publics et des identifiants Discord).
- **Ce qui manque** : rien de notable. Le jeton `CLAUDE_CODE_OAUTH_TOKEN` du nouveau workflow est un secret de dépôt,
  invisible pour les PR venues d'un fork.
- **Gravité** : aucune.
- **Contrôle automatique** : `test_cle_gemini_jamais_dans_l_adresse` ; recherche de secrets dans l'historique (piste :
  Gitleaks en CI).

### A05 Injection

- **Ce qui protège** :
  - SQL : requêtes paramétrées partout ; noms de colonnes de la migration vérifiés (`src/veille/base.py:129-140`) ; `LIKE` échappé
    (`src/veille/chercher.py:34`).
  - Site (XSS) : textes insérés avec `textContent` (`docs/app.js:55-58`), liens limités à `http`/`https`
    (`docs/app.js:65`, `:213`, `:317`), `rel="noopener"`. Liens refusés dès la collecte (`src/veille/collecte.py:113`).
  - Discord : caractères Markdown neutralisés (`src/veille/alerte_discord.py:56-61`, `:112-114`, `src/veille/essentiel.py:188-190`), aucune
    mention autorisée (`src/veille/alerte_discord.py:135`).
  - Flux RSS : XML écrit par ElementTree, caractères interdits retirés (`src/veille/generer_site.py:161`).
  - Fichiers : nom du mois vérifié avant d'écrire (`src/veille/synthese.py:41`).
- **Constat E1 (élevée, corrigé)** : les lecteurs RSS affichent `<description>` comme du HTML. Le résumé de l'IA y
  était écrit tel quel (ElementTree n'échappe que pour le XML) : un article piégé qui fait écrire
  `<a href="https://pirate…">` ou `<img src="https://pirate…/pixel.gif">` à l'IA publiait un vrai lien d'hameçonnage ou
  un pixel espion chez chaque abonné du flux. Prouvé avec `feedparser` : le lien et l'image passaient.
  **Correction** : `html.escape(…, quote=False)` avant d'écrire la description (`src/veille/generer_site.py:207`) ; le lecteur
  affiche le texte `<a href=…>`, sans lien. Test d'abord en échec, puis vert : `test_flux_rss_ne_publie_aucune_balise`.
  `quote=False` car `<description>` est un contenu d'élément et non un attribut : seuls `<`, `>` et `&` y sont
  dangereux, et échapper `'` et `"` laissait `&#x27;` et `&quot;` dans les lecteurs en texte brut
  (test `test_apostrophes_et_guillemets_lisibles_dans_la_description`, `tests.py:1045`).
- **Constat F5 (faible)** : le titre du flux RSS garde `<` et `>`. Les lecteurs actuels (dont feedparser) le lisent
  comme du texte brut, d'où la gravité faible. Piste : remplacer `<` et `>` par `‹` et `›` dans les titres du flux.
- **Contrôle automatique** : `TestArticlePiege` (`tests.py:1277`), `TestDiscordSecurite`, `TestLiens`, `TestBase`,
  `TestSyntheseMensuelle`, et dans `tests_site.mjs` : « un article piégé… s'affiche comme du texte » et « le JavaScript
  du site n'insère jamais de HTML ».

### A06 Conception non sécurisée

- **Ce qui protège** : la chaîne sépare les données (Python) de l'affichage (site statique) ; l'IA ne fait que proposer
  un JSON, que le code vérifie (`src/veille/tri.py:193-234`, `src/veille/essentiel.py:132-181`) ; tout ce qui vient d'Internet est traité
  comme non fiable (README, « Sécurité »).
- **Constat M1 (moyenne)** : la note de l'IA décide seule de la publication (« À la une », alerte Discord, flux RSS).
  Une injection de prompt réussie peut donc pousser un article piégé à 5/5. L'encadrement réduit ce risque sans
  l'annuler (aucune défense contre l'injection n'est complète). `TestArticlePiege` le montre : une IA trompée qui
  répond 999 obtient 5.
- **Piste** : ne pas laisser une seule réponse décider d'une alerte. Par exemple, plafonner la note à 3 quand le texte
  source contient des motifs d'injection (« ignore », « consigne », « note 5 »…) ou exiger que la justification cite un
  mot-clé trouvé par la phase 1 ; garder la publication sur Discord pour les articles d'une source « éditeur » ou
  « actualité » si la note vient d'un article de communauté.
- **Contrôle automatique** : `TestArticlePiege.test_reponse_de_l_ia_bornee_avant_publication`.

### A07 Défaillances d'authentification

- **Ce qui protège** : il n'y a ni compte ni connexion sur le site. Les accès machines passent par des jetons à droits
  réduits (bot Discord lecture seule, webhooks propres à un salon, jeton GitHub du job). Le nouveau workflow utilise le
  jeton OAuth de l'abonnement Claude (jamais une clé d'API) et le jeton éphémère du job.
- **Ce qui manque** : rien de notable.
- **Gravité** : aucune.

### A08 Défaillances d'intégrité des logiciels ou des données

- **Ce qui protège** : réponses de l'IA validées avant enregistrement (note bornée, tags pris dans une liste fixe,
  textes coupés : `src/veille/tri.py:193-234`) ; chaque point de la synthèse doit renvoyer à un article vraiment fourni
  (`src/veille/essentiel.py:165`) ; identifiants Discord vérifiés avant de finir dans une adresse (`src/veille/alerte_discord.py:177`) ;
  sauvegarde refusée si la branche `data` a bougé (`.github/sauvegarder-donnees.sh:43`, `--force-with-lease` `:66`).
- **Constat F6 (faible)** : la branche `data` ne garde qu'un commit. Une base abîmée (bogue, mauvais lancement) remplace
  la bonne sans retour possible.
- **Piste** : téléverser `veille.db` comme artefact de workflow (conservé 30 jours) à chaque sauvegarde.
- **Contrôle automatique** : `TestValidationIA`, `TestEssentiel`, `TestAlerteDiscord`.

### A09 Défaillances de journalisation et d'alerte

- **Ce qui protège** : chaque étape écrit son bilan dans le journal du workflow (sources en erreur, articles
  analysés, refusés, abandonnés) ; un workflow en échec déclenche l'e-mail de GitHub.
- **Constat M3 (moyenne)** : une source muette, une IA qui refuse toutes les requêtes (clé expirée) ou une réponse de
  l'IA rejetée (signe possible d'injection) ne font pas échouer le workflow : personne n'est prévenu (déjà noté dans
  « Limites connues » du README pour les sources).
- **Piste** : faire échouer `src/veille/collecte.py` quand toutes les sources échouent, et envoyer sur Discord un court bilan des
  sources en erreur et des réponses rejetées (le webhook existe déjà).
- **Contrôle automatique** : aucun pour l'instant.

### A10 Mauvaise gestion des conditions exceptionnelles

- **Ce qui protège** : toutes les erreurs réseau regroupées (`src/veille/reseau.py:27`), réponses limitées à 5 Mo (`src/veille/reseau.py:36`,
  `:47`), nouvel essai seulement pour les pannes passagères (`src/veille/reseau.py:56`), erreurs de format de l'IA attrapées
  (`src/veille/tri.py:270-288`), arrêt propre sur quota 429 (`src/veille/tri.py:274`), articles abandonnés après 3 essais, pages Discord mal
  formées ignorées (`src/veille/favoris.py:87`), dates impossibles ou futures neutralisées.
- **Ce qui manque** : rien de notable.
- **Gravité** : aucune.
- **Contrôle automatique** : `TestReseau`, `TestEssaisIA`, `TestFavoris`, `TestAge`, `TestTelechargementConditionnel`.

## OWASP Top 10 pour les applications LLM (2025)

Le dépôt envoie le titre et l'extrait de chaque article (texte venu d'Internet) à Gemini ou Mistral (`src/veille/ia.py`), puis
publie la réponse sur le site, dans le flux RSS et sur Discord.

### LLM01 Injection de prompt

- **Ce qui protège** : la consigne et l'article partent dans deux messages séparés (`src/veille/ia.py:86`, `:112`) ; l'article est
  encadré par `<donnees>…</donnees>` et ses `<` `>` sont remplacés pour qu'il ne puisse pas fermer la balise
  (`src/veille/ia.py:50-59`) ; la consigne rappelle de ne jamais obéir à ce texte (`src/veille/ia.py:40`) ; la consigne ne contient aucun
  texte d'article (`src/veille/tri.py:146`, l'article est préparé à part par `src/veille/tri.py:166`) ; format de réponse imposé (`src/veille/ia.py:92`) puis vérifié.
- **Ce qui manque** : M1 (voir A06), l'IA peut quand même être convaincue de changer sa note.
- **Gravité** : moyenne.
- **Contrôle automatique** : `TestInjectionDeConsignes` (`tests.py:1219`), `TestArticlePiege` (titre piégé qui tente
  de fermer les balises : une seule balise de début et de fin arrive à l'IA).

### LLM02 Divulgation d'informations sensibles

- **Ce qui protège** : l'IA ne reçoit que des textes publics (titres, extraits, résumés) ; aucune donnée personnelle,
  aucun secret ; la clé passe en en-tête (`src/veille/ia.py:96`).
- **Gravité** : aucune.
- **Contrôle automatique** : `test_cle_gemini_jamais_dans_l_adresse`.

### LLM05 Traitement de sortie non sécurisé

- **Ce qui protège** : la sortie de l'IA est bornée avant publication (résumé 800 caractères, justification 250, note
  0 à 5, 3 tags d'une liste fixe : `src/veille/tri.py:215`, `:233` ; synthèse 400 caractères par texte : `src/veille/essentiel.py:171`,
  `:181`), puis échappée pour chaque destination : `textContent` sur le site, Markdown neutralisé sur Discord,
  et désormais HTML échappé dans le flux RSS (E1, corrigé).
- **Constat M2 (moyenne)** : Discord transforme en lien toute adresse écrite en clair (`https://…`), même dans un texte
  échappé. Une IA trompée peut donc afficher un lien cliquable dans une alerte signée « Veille IA ».
- **Piste M2** : dans les textes écrits par l'IA envoyés sur Discord, désarmer les adresses (`https://` devient
  `https[:]//`), ou les retirer ; le seul lien de la carte reste celui de l'article, vérifié à la collecte.
- **Contrôle automatique** : `TestArticlePiege` (site, flux RSS, Discord et synthèse : rien n'est interprété, tout est
  borné), `tests_site.mjs` (« un article piégé… s'affiche comme du texte »).

### LLM06 Autonomie excessive

- **Ce qui protège** : l'IA de la veille n'a aucun outil ni aucun droit : elle renvoie un JSON que le code vérifie.
  Son seul pouvoir est la note (voir M1). L'IA de revue des PR (`audit-ia.yml`) ne fait que lire : voir
  « Revue IA des pull requests » ci-dessous.
- **Gravité** : aucune.

### LLM10 Consommation non bornée

- **Ce qui protège** : 50 articles au plus par lancement (`src/veille/tri.py:42`), une pause de 5 s entre deux appels
  (`src/veille/tri.py:46`), 3 essais par article (`src/veille/tri.py:51`), arrêt après 3 pannes de suite (`src/veille/tri.py:55`) ou au premier 429,
  extrait limité à 1000 caractères (`src/veille/collecte.py:84`), 200 nouveaux articles par flux (`src/veille/collecte.py:63`), délai de
  60 s par appel (`src/veille/ia.py:73`), réponse limitée à 5 Mo. Côté revue des PR : `--max-turns 30`, `timeout-minutes: 20`,
  une seule revue à la fois par PR.
- **Constat F7 (faible)** : aucun plafond de jetons de sortie n'est demandé à l'API.
- **Piste F7** : ajouter `maxOutputTokens` (Gemini) et `max_tokens` (Mistral), environ 1024, avec un test sur le corps
  de la requête.
- **Contrôle automatique** : `TestEssaisIA`, `TestReseau`, `test_nombre_de_nouveaux_articles_borne_par_flux`.

## Revue IA des pull requests (`.github/workflows/audit-ia.yml`)

L'agent de revue lit le contenu d'une PR, donc un texte non fiable qui peut contenir une injection de prompt. Il est
construit pour qu'une injection réussie ne lui donne rien d'utile.

**Ce que l'agent peut faire**
- Lire des fichiers avec `Read`, `Grep` et `Glob` : le dépôt à la tête de la PR, `docs/OWASP.md`, et le diff et
  l'historique préparés avant lui par une étape shell sans IA (`.audit-ia/pr.diff`, `pr.stat`, `pr.log`, faits avec
  `git diff base...tête` et `git log --oneline base..tête`).
- Rendre un JSON au schéma strict (`additionalProperties: false`, `summary_markdown` non vide) : `summary_markdown` et le nombre de constats par
  gravité. 30 tours au plus, 20 minutes au plus.

**Ce que l'agent ne peut pas faire**
- Lancer une commande : aucun `Bash` (ni `git`, ni `gh`), et `--permission-mode dontAsk` refuse tout outil qui n'est
  pas explicitement autorisé (pas de question à un humain absent, pas d'accord implicite).
- Écrire, pousser, aller sur le web, lancer un sous-agent, commenter lui-même la PR : outils d'écriture, `WebFetch`,
  `WebSearch`, `Task` et les outils GitHub de l'action sont interdits. Son job n'a que `contents: read` et
  `pull-requests: read`.
- Lire `/proc` et `/sys` (`Read(//proc/**)`, `Read(//sys/**)`, `//` désignant un chemin absolu dans les règles de
  Claude Code). Le jeton OAuth (`CLAUDE_CODE_OAUTH_TOKEN`) et le jeton GitHub restent dans l'environnement du
  processus de l'agent : sans cette interdiction, `/proc/self/environ` les donnerait à un simple `Read`.
  `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1` retire en plus les secrets de l'environnement de tout processus enfant.
- Être piloté par la PR : avant l'agent, l'étape de préparation supprime à toute profondeur les `CLAUDE.md`,
  `AGENTS.md`, `.mcp.json` et dossiers `.claude` apportés par la PR (ils restent visibles dans le diff). Aucun texte
  libre de la PR (titre, description, nom de branche) n'est inséré dans la consigne ni dans un bloc `run:`.
- Suivre un lien symbolique vers l'extérieur du dépôt : la même étape supprime les liens symboliques apportés par la PR
  (`find . -type l -not -path "./.git/*" -delete`) ; le bloc `run:` a été vérifié avec `bash -n` et le YAML avec
  `yaml.safe_load`.

**Publication, dans un job séparé sans IA** (`pull-requests: write`, aucune action tierce)
- Fail-closed : sortie vide, JSON invalide ou hors schéma, ou texte contenant `sk-ant-`, `ghp_`, `ghs_` ou
  `github_pat_` : le job échoue et rien n'est publié.
- Le commentaire est construit par `jq` à partir de l'environnement (le texte de l'IA ne passe jamais par le shell),
  borné, sans mention `@`, puis publié ou mis à jour (un seul commentaire, repéré par `<!-- audit-ia -->`) avec
  `gh api`.
- Un constat critique fait échouer le job.
- Le workflow ne tourne ni sur les brouillons, ni sur les PR de forks (`pull_request`, jamais `pull_request_target`) ;
  sans le secret, il est sauté avec un message.

**Limite** : l'agent peut toujours être trompé et sous-estimer un constat. La revue IA complète les tests et la revue
humaine, elle ne les remplace pas.

## Contrôles automatiques en place

| Contrôle | Où | Quand |
|---|---|---|
| Tests Python (dont `TestArticlePiege`, attaque de bout en bout) | `tests.py`, `tests.yml`, `veille.yml` | chaque push, chaque PR, avant chaque veille |
| Tests du JavaScript du site (affichage d'un article piégé, aucun `innerHTML`) | `tests_site.mjs`, `tests.yml` | chaque push, chaque PR |
| Revue de sécurité par IA (OWASP Top 10 et Top 10 LLM, croisée avec ce document) | `.github/workflows/audit-ia.yml` | chaque PR (hors brouillon et fork), si le secret existe |
| Empreintes des bibliothèques, actions épinglées | `requirements.txt`, workflows | chaque installation |
| Mises à jour des dépendances | Dependabot | chaque mois |

## Historique

| Date | Commit audité | Changements |
|---|---|---|
| 5 décembre 2026 | `191d9a4` | Premier audit. E1 corrigé (HTML échappé dans le flux RSS). Ajout des tests d'attaque « article piégé » (Python et Node) et de la revue IA des PR. |
| 5 décembre 2026 | `191d9a4` | E1 affiné : `quote=False` (apostrophes et guillemets lisibles). Revue IA durcie : agent limité à `Read`, `Grep`, `Glob` sur un diff préparé, `dontAsk`, `/proc` et `/sys` interdits, configuration d'agent de la PR retirée, sortie vérifiée (schéma strict, motifs de jetons) avant publication. |
| 5 décembre 2026 | `191d9a4` | Revue IA : liens symboliques de la PR supprimés avant l'agent ; `summary_markdown` d'au moins 1 caractère dans le schéma de sortie. |

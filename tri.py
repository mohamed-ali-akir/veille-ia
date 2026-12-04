"""
=============================================================
 ÉTAPE 2 : TRIER les articles
=============================================================
Ce script travaille en deux phases :

  PHASE 1 - Filtre par mots-clés (rapide, gratuit, hors ligne)
    Cherche les mots de mots_cles.yml dans le titre et l'extrait
    de chaque nouvel article. Aucun mot trouvé = hors sujet (note 0).

  PHASE 2 - Analyse par une IA (Gemini ou Mistral, voir ia.py)
    Pour chaque article gardé, l'IA écrit :
      - un résumé en français,
      - 1 à 3 tags (pris dans une liste fixe),
      - une note de pertinence de 0 à 5,
      - une phrase qui justifie cette note.
    La réponse de l'IA est VÉRIFIÉE avant d'être enregistrée.

La clé de l'API est lue dans GEMINI_API_KEY (ou MISTRAL_API_KEY).

Pour le lancer :  py tri.py
=============================================================
"""

import re
import time
from pathlib import Path

import yaml

from base import ouvrir_base
from ia import RAPPEL_DONNEES, choisir_ia, encadrer_donnees
from reseau import ERREURS_RESEAU


# ---------- Réglages ----------

FICHIER_MOTS_CLES = Path(__file__).parent / "mots_cles.yml"

# Nombre maximum d'articles envoyés à l'IA à chaque lancement
# (l'offre gratuite limite le nombre de requêtes par jour)
MAX_ARTICLES_IA = 50

# Pause (en secondes) entre deux appels à l'IA
# (l'offre gratuite limite aussi le nombre de requêtes par minute)
PAUSE_ENTRE_APPELS = 5

# Nombre maximum d'essais pour un même article. Pour certains articles, l'IA renvoie
# à chaque fois une réponse inutilisable : sans limite, ils seraient renvoyés à chaque
# lancement, pour toujours, et gaspilleraient le quota à la place des nouveaux articles.
MAX_ESSAIS_IA = 3

# Si l'API échoue X fois de suite (panne, clé refusée...), inutile d'insister
# sur les articles suivants : on arrête et on reprendra au prochain lancement.
MAX_PANNES_DE_SUITE = 3

# Liste FIXE des tags : l'IA doit choisir dedans.
# Une liste fixe permet de filtrer les articles par tag sur le site
# (sinon l'IA inventerait "LLM", "llm", "Grands modèles"... pour la même chose).
TAGS_AUTORISES = [
    "LLM",
    "Agents IA",
    "Outils dev",
    "Open source",
    "Recherche",
    "Sécurité",
    "Régulation",
    "Éthique & société",
    "Entreprises",
    "Matériel & GPU",
    "Image & vidéo",
    "Audio & voix",
    "Robotique",
    "Éducation",
]


# =============================================================
#  PHASE 1 : filtre par mots-clés
# =============================================================

def charger_motifs():
    """
    Lit mots_cles.yml et prépare une "expression régulière" (regex)
    pour chaque mot. Renvoie une liste de couples (mot, motif).
    """
    with open(FICHIER_MOTS_CLES, encoding="utf-8") as fichier:
        contenu = yaml.safe_load(fichier)

    motifs = []
    for mot in contenu["mots_cles"]:
        # \b = limite de mot : "IA" ne doit pas être trouvé dans "via"
        # re.IGNORECASE = sans tenir compte des majuscules
        motif = re.compile(r"\b" + re.escape(mot) + r"\b", re.IGNORECASE)
        motifs.append((mot, motif))
    for sigle in contenu["sigles"]:
        # Pas de re.IGNORECASE ici : "AI" oui, "j'ai" non
        motif = re.compile(r"\b" + re.escape(sigle) + r"\b")
        motifs.append((sigle, motif))
    return motifs


def trouver_mots_cles(texte, motifs):
    """Renvoie la liste des mots-clés présents dans le texte."""
    trouves = []
    for mot, motif in motifs:
        if motif.search(texte):
            trouves.append(mot)
    return trouves


def phase_1_mots_cles(connexion):
    """Filtre tous les articles qui n'ont pas encore été filtrés."""
    motifs = charger_motifs()
    articles = connexion.execute(
        "SELECT id, titre, description FROM articles WHERE mots_cles IS NULL"
    ).fetchall()

    gardes = 0
    for article in articles:
        texte = article["titre"] + " " + (article["description"] or "")
        trouves = trouver_mots_cles(texte, motifs)

        if trouves:
            gardes += 1
            connexion.execute(
                "UPDATE articles SET mots_cles = ? WHERE id = ?",
                (", ".join(trouves), article["id"]),
            )
        else:
            # Aucun mot-clé : hors sujet, note 0
            connexion.execute(
                "UPDATE articles SET mots_cles = '', note = 0 WHERE id = ?",
                (article["id"],),
            )

    connexion.commit()
    print(f"Phase 1 : {len(articles)} article(s) filtré(s), "
          f"{gardes} gardé(s), {len(articles) - gardes} hors sujet.")


# =============================================================
#  PHASE 2 : analyse par l'IA
# =============================================================

def construire_consigne():
    """
    Écrit la consigne (le "prompt") envoyée à l'IA : la même pour tous les articles.
    Elle ne contient AUCUN texte venu d'un article (voir decrire_article).
    """
    return f"""Tu aides un étudiant en BTS SIO option SLAM (développement d'applications)
à faire sa veille technologique sur l'intelligence artificielle.

Analyse l'article fourni et réponds UNIQUEMENT avec un objet JSON contenant :
- "resume" : un résumé en français, en 2 ou 3 phrases simples, même si l'article est en anglais ;
- "tags" : une liste de 1 à 3 tags choisis UNIQUEMENT dans cette liste : {", ".join(TAGS_AUTORISES)} ;
- "note" : la pertinence pour un développeur qui suit l'actualité de l'IA, nombre entier de 0 à 5 :
    0 = l'article ne parle pas vraiment d'intelligence artificielle
    1 = anecdotique, 2 = peu utile, 3 = intéressant, 4 = important,
    5 = incontournable (nouveau modèle, outil ou technique qui change la façon de développer) ;
- "justification" : UNE phrase courte en français (moins de 25 mots) qui explique cette note.

{RAPPEL_DONNEES}"""


def decrire_article(article):
    """
    Prépare le texte de l'article envoyé à l'IA, à part de la consigne.
    Le titre et l'extrait viennent d'Internet : ils sont encadrés par des balises
    pour que l'IA les lise comme un texte à analyser, pas comme des ordres.
    """
    extrait = article["description"] or "(pas d'extrait)"
    return encadrer_donnees(
        f"Titre : {article['titre']}\n"
        f"Source : {article['source']}\n"
        f"Extrait : {extrait}"
    )


# Format de réponse IMPOSÉ à l'IA (utilisé par Gemini)
SCHEMA_ANALYSE = {
    "type": "OBJECT",
    "properties": {
        "resume": {"type": "STRING"},
        "tags": {"type": "ARRAY", "items": {"type": "STRING", "enum": TAGS_AUTORISES}},
        "note": {"type": "INTEGER"},
        "justification": {"type": "STRING"},
    },
    "required": ["resume", "tags", "note", "justification"],
}


def valider_resultat(resultat):
    """
    Vérifie la réponse de l'IA : on ne lui fait JAMAIS confiance aveuglément.
    Renvoie un dictionnaire propre, ou None si la réponse est inutilisable.
    """
    if not isinstance(resultat, dict):
        return None

    # Le résumé doit être un texte non vide
    resume = resultat.get("resume")
    if not isinstance(resume, str) or not resume.strip():
        return None

    # La note doit être un nombre entier, ramené entre 0 et 5
    # (OverflowError : le JSON accepte "Infinity", que int() ne sait pas convertir ;
    # un booléen est refusé : int(true) vaudrait 1, une note que l'IA n'a jamais donnée)
    if isinstance(resultat.get("note"), bool):
        return None
    try:
        note = int(resultat.get("note"))
    except (TypeError, ValueError, OverflowError):
        return None
    note = max(0, min(5, note))

    # Les tags : on garde seulement ceux de la liste autorisée, sans doublon, 3 max.
    # Si l'IA renvoie autre chose qu'une liste (un nombre, un texte...), on ignore
    # ses tags : sans ce contrôle, "tags": 5 arrêtait toute l'analyse des articles suivants.
    tags_proposes = resultat.get("tags")
    if not isinstance(tags_proposes, list):
        tags_proposes = []
    tags = []
    for tag in tags_proposes:
        if tag in TAGS_AUTORISES and tag not in tags:
            tags.append(tag)

    # La justification : un texte court ; si elle manque, on met un texte vide
    justification = resultat.get("justification")
    if not isinstance(justification, str):
        justification = ""

    return {"resume": resume.strip()[:800], "tags": tags[:3], "note": note,
            "justification": justification.strip()[:250]}


def phase_2_ia(connexion):
    """
    Fait analyser par l'IA les articles gardés qui n'ont pas encore de justification :
    les nouveaux articles, mais aussi les anciens analysés avant l'ajout de cette colonne.
    """
    nom_ia, appeler_ia, cle = choisir_ia()
    if appeler_ia is None:
        print("Phase 2 : aucune clé d'API trouvée "
              "(GEMINI_API_KEY ou MISTRAL_API_KEY). Analyse IA ignorée.")
        return

    # Les plus récents d'abord : le site affiche en priorité l'actualité fraîche.
    # "essais_ia < ?" : on laisse de côté les articles déjà essayés MAX_ESSAIS_IA fois.
    articles = connexion.execute(
        """
        SELECT id, titre, source, description FROM articles
        WHERE mots_cles != '' AND justification IS NULL AND essais_ia < ?
        ORDER BY COALESCE(date_publication, date_collecte) DESC
        LIMIT ?
        """,
        (MAX_ESSAIS_IA, MAX_ARTICLES_IA),
    ).fetchall()
    print(f"Phase 2 : {len(articles)} article(s) à analyser avec {nom_ia}...")

    consigne = construire_consigne()
    analyses = 0
    pannes_de_suite = 0
    for numero, article in enumerate(articles, start=1):
        if numero > 1:
            time.sleep(PAUSE_ENTRE_APPELS)

        try:
            resultat = appeler_ia(consigne, decrire_article(article), cle, SCHEMA_ANALYSE)
        except ERREURS_RESEAU as erreur:
            # L'API n'a pas répondu normalement : ce n'est pas la faute de l'article,
            # il sera réessayé plus tard sans compter d'essai raté.
            code = getattr(erreur, "code", None)  # code HTTP (429, 500...) s'il y en a un
            if code == 429:
                # 429 = "Too Many Requests" : quota de l'offre gratuite atteint.
                # On s'arrête proprement, les articles restants seront
                # analysés au prochain lancement.
                print("  Quota de l'API atteint (erreur 429) : arrêt, "
                      "on reprendra au prochain lancement.")
                break
            print(f"  [ERREUR {code or 'réseau'}] {article['titre'][:60]} : {erreur}")
            pannes_de_suite += 1
            if pannes_de_suite >= MAX_PANNES_DE_SUITE:
                print(f"  {pannes_de_suite} pannes de suite : l'API a un problème, arrêt, "
                      "on reprendra au prochain lancement.")
                break
            continue
        except (KeyError, IndexError, TypeError, ValueError) as erreur:
            # L'API a répondu, mais pas au format attendu (réponse vide, bloquée...).
            # ValueError couvre le JSON invalide ET l'UTF-8 invalide (UnicodeDecodeError),
            # qui faisait planter tout le tri.
            print(f"  [ERREUR] {article['titre'][:60]} : {erreur}")
            pannes_de_suite = 0
            noter_essai_rate(connexion, article)
            continue

        pannes_de_suite = 0
        propre = valider_resultat(resultat)
        if propre is None:
            print(f"  [RÉPONSE INVALIDE] {article['titre'][:60]}")
            noter_essai_rate(connexion, article)
            continue

        connexion.execute(
            "UPDATE articles SET resume = ?, tags = ?, note = ?, justification = ? WHERE id = ?",
            (propre["resume"], ", ".join(propre["tags"]), propre["note"],
             propre["justification"], article["id"]),
        )
        connexion.commit()  # on enregistre après chaque article : rien n'est perdu si ça plante
        analyses += 1
        print(f"  [{propre['note']}/5] {article['titre'][:70]}")

    restants = connexion.execute(
        "SELECT COUNT(*) FROM articles "
        "WHERE mots_cles != '' AND justification IS NULL AND essais_ia < ?",
        (MAX_ESSAIS_IA,),
    ).fetchone()[0]
    abandonnes = connexion.execute(
        "SELECT COUNT(*) FROM articles "
        "WHERE mots_cles != '' AND justification IS NULL AND essais_ia >= ?",
        (MAX_ESSAIS_IA,),
    ).fetchone()[0]
    print(f"Phase 2 : {analyses} article(s) analysé(s), {restants} en attente, "
          f"{abandonnes} abandonné(s) après {MAX_ESSAIS_IA} essais.")


def noter_essai_rate(connexion, article):
    """Compte un essai raté pour cet article (voir MAX_ESSAIS_IA)."""
    connexion.execute("UPDATE articles SET essais_ia = essais_ia + 1 WHERE id = ?",
                      (article["id"],))
    connexion.commit()


# ---------- Programme principal ----------

def main():
    connexion = ouvrir_base()
    phase_1_mots_cles(connexion)
    phase_2_ia(connexion)
    connexion.close()


if __name__ == "__main__":
    main()

"""
=============================================================
 ÉTAPE 5 : préparer la SYNTHÈSE MENSUELLE
=============================================================
Crée un brouillon de synthèse pour un mois donné dans le
dossier syntheses/ (format Markdown, lisible sur GitHub) :
  - les chiffres du mois,
  - les tags les plus fréquents (= les tendances),
  - les 10 articles les mieux notés,
  - une partie "Mon analyse" à compléter À LA MAIN.

Le script ne remplace jamais une synthèse existante,
pour ne pas effacer l'analyse déjà écrite.

Pour le lancer :  py synthese.py            -> mois en cours
                  py synthese.py 2026-10    -> mois choisi
=============================================================
"""

import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from alerte_discord import echapper_markdown
from base import ouvrir_base
from commun import adresse_pour_lien, etoiles


# ---------- Réglages ----------

DOSSIER_SYNTHESES = Path(__file__).parent / "syntheses"
NOMBRE_ARTICLES = 10

MOIS_EN_FRANCAIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
                    "août", "septembre", "octobre", "novembre", "décembre"]


# ---------- Programme principal ----------

def mois_valide(mois):
    """
    Renvoie True si le mois est écrit AAAA-MM avec un mois de 01 à 12.
    Le mois sert à nommer le fichier : sans ce contrôle, "../../x-1" écrivait
    hors du dossier syntheses/, "2026-13" plantait et "2026-0" donnait « décembre ».
    """
    return re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", mois) is not None


def bloc_article(article):
    """
    Renvoie les lignes Markdown d'un article : titre en lien, note, résumé.
    Le titre vient du flux et le résumé de l'IA : un "]" ou un "[clique](site-pirate)"
    casserait le lien ou en ajouterait un faux. Leurs caractères spéciaux sont donc
    neutralisés (même règle que pour Discord), et les parenthèses de l'adresse encodées.
    """
    titre = echapper_markdown(article["titre"], 2000)
    adresse = adresse_pour_lien(article["url"])
    return [
        f"### [{titre}]({adresse})",
        # Sans tag, on écrit « - » (avant : « None », ou un point « · » final tout seul)
        f"{etoiles(article['note'])} · {article['source']} · {article['tags'] or '-'}",
        "",
        echapper_markdown(article["resume"] or "", 3000),
        "",
    ]


def main():
    # Mois demandé (ex : "2026-10"), sinon le mois en cours
    mois = sys.argv[1] if len(sys.argv) > 1 else datetime.now().strftime("%Y-%m")
    if not mois_valide(mois):
        print(f"Mois invalide : {mois!r}. Exemple : py synthese.py 2026-10")
        return
    annee, numero_mois = mois.split("-")
    nom_du_mois = f"{MOIS_EN_FRANCAIS[int(numero_mois) - 1]} {annee}"

    fichier = DOSSIER_SYNTHESES / f"{mois}.md"
    if fichier.exists():
        print(f"{fichier.name} existe déjà : je ne l'écrase pas.")
        return

    connexion = ouvrir_base()
    # LIKE '2026-10%' = toutes les dates qui commencent par "2026-10".
    # Un article sans date de publication compte au mois où il a été collecté
    # (avant, il n'apparaissait dans aucune synthèse).
    articles = connexion.execute(
        """
        SELECT titre, url, source, tags, resume, note FROM articles
        WHERE note >= 1 AND COALESCE(date_publication, date_collecte) LIKE ?
        ORDER BY note DESC, COALESCE(date_publication, date_collecte) DESC
        """,
        (f"{mois}%",),
    ).fetchall()
    connexion.close()

    if not articles:
        print(f"Aucun article pertinent pour {nom_du_mois}.")
        return

    # Compte combien de fois chaque tag apparaît
    compteur_tags = Counter()
    for article in articles:
        for tag in (article["tags"] or "").split(", "):
            if tag:
                compteur_tags[tag] += 1

    lignes = [
        f"# Synthèse de veille IA — {nom_du_mois}",
        "",
        f"**{len(articles)} articles pertinents** ce mois-ci, "
        f"dont **{sum(1 for a in articles if a['note'] >= 4)}** notés 4 ou 5.",
        "",
        "## Les tendances du mois (tags les plus fréquents)",
        "",
    ]
    for tag, nombre in compteur_tags.most_common(5):
        lignes.append(f"- **{tag}** : {nombre} articles")

    lignes += ["", f"## Les {NOMBRE_ARTICLES} articles marquants", ""]
    for article in articles[:NOMBRE_ARTICLES]:
        lignes += bloc_article(article)

    lignes += [
        "## Mon analyse",
        "",
        "> À compléter : ce que je retiens de ce mois, ce qui change pour un",
        "> développeur, et mon avis personnel.",
        "",
    ]

    DOSSIER_SYNTHESES.mkdir(exist_ok=True)
    fichier.write_text("\n".join(lignes), encoding="utf-8")
    print(f"Brouillon créé : syntheses/{fichier.name} ({len(articles)} articles)")


if __name__ == "__main__":
    main()

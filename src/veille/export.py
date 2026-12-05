"""
=============================================================
 EXPORT DE LA BASE : JSON et CSV (attachés aux releases)
=============================================================
Lit docs/articles.json (écrit par la commande site, sauvegardé
sur la branche data) et écrit dans un dossier :
  - veille-ia-articles.json : la liste des articles, lisible ;
  - veille-ia-articles.csv  : le même contenu, pour un tableur.

Les textes viennent d'Internet (flux RSS) ou de l'IA : une cellule
qui commence par = + - @ serait prise pour une formule par Excel
ou LibreOffice (injection de formule). Elle est précédée d'une
apostrophe, qui la fait lire comme du texte.

Pour le lancer :  py -m veille export            -> dossier export/
                  py -m veille export mon_dossier
=============================================================
"""

import csv
import json
import sys
from pathlib import Path

from .commun import RACINE

# Même fichier que generer_site.FICHIER_JSON, sans importer generer_site : l'export
# n'a besoin que des bibliothèques intégrées à Python (ni feedparser ni PyYAML).
FICHIER_JSON = RACINE / "docs" / "articles.json"

NOM_FICHIERS = "veille-ia-articles"

# Colonnes du CSV, dans l'ordre (mêmes noms que dans articles.json)
COLONNES = ["id", "date", "titre", "url", "source", "categorie", "note", "tags",
            "mots_cles", "resume", "justification", "favori", "collecte"]

# Premiers caractères qu'un tableur lit comme le début d'une formule
DEBUTS_DE_FORMULE = ("=", "+", "-", "@", "\t", "\r")


def cellule(valeur):
    """Transforme une valeur de articles.json en texte de cellule CSV sans formule."""
    if valeur is None:
        return ""
    if isinstance(valeur, bool):
        return "oui" if valeur else "non"
    if isinstance(valeur, list):
        valeur = ", ".join(str(element) for element in valeur)
    texte = str(valeur)
    if texte.startswith(DEBUTS_DE_FORMULE):
        texte = "'" + texte
    return texte


def lire_articles(fichier=None):
    """Renvoie la liste des articles de articles.json (erreur claire si le fichier manque)."""
    fichier = Path(fichier or FICHIER_JSON)
    if not fichier.is_file():
        raise FileNotFoundError(
            f"{fichier} n'existe pas : récupérer la branche data ou lancer py -m veille site")
    donnees = json.loads(fichier.read_text(encoding="utf-8"))
    articles = donnees.get("articles") if isinstance(donnees, dict) else None
    if not isinstance(articles, list):
        raise ValueError(f"{fichier} ne contient pas de liste « articles »")
    return articles


def exporter(articles, dossier):
    """Écrit les deux fichiers d'export dans le dossier. Renvoie leurs chemins (JSON, CSV)."""
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)

    fichier_json = dossier / f"{NOM_FICHIERS}.json"
    fichier_json.write_text(json.dumps(articles, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")

    fichier_csv = dossier / f"{NOM_FICHIERS}.csv"
    # utf-8-sig : la marque en tête de fichier fait lire les accents correctement par Excel
    with open(fichier_csv, "w", encoding="utf-8-sig", newline="") as sortie:
        ecrivain = csv.writer(sortie)
        ecrivain.writerow(COLONNES)
        for article in articles:
            ecrivain.writerow([cellule(article.get(colonne)) for colonne in COLONNES])

    return fichier_json, fichier_csv


def main():
    dossier = sys.argv[1] if len(sys.argv) > 1 else "export"
    articles = lire_articles()
    fichier_json, fichier_csv = exporter(articles, dossier)
    print(f"{len(articles)} article(s) exporté(s) : {fichier_json} et {fichier_csv}")

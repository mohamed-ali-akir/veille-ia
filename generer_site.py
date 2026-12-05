"""
=============================================================
 ÉTAPE 3 : EXPORTER les articles pour le site web
=============================================================
Un navigateur ne sait pas lire une base SQLite.
Ce script transforme donc les articles pertinents (note >= 1)
en un fichier JSON : docs/articles.json

Le site (docs/index.html + style.css + app.js) est écrit une
fois pour toutes. Il lit ce fichier JSON et affiche les articles.
=> Séparation des DONNÉES (Python) et de la PRÉSENTATION (HTML/CSS/JS).

Le script écrit aussi docs/flux.xml : un flux RSS des articles
importants (4 et 5 étoiles). Ma veille devient elle-même une
source qu'on peut suivre dans n'importe quel lecteur RSS !

Pour le lancer :  py generer_site.py
=============================================================
"""

import html
import json
import xml.etree.ElementTree as ET  # bibliothèque XML intégrée à Python
from datetime import datetime, timezone
from email.utils import format_datetime  # format de date imposé par le RSS
from pathlib import Path

from base import ouvrir_base
from collecte import charger_sources
from commun import URL_SITE, etoiles


# ---------- Réglages ----------

FICHIER_JSON = Path(__file__).parent / "docs" / "articles.json"
FICHIER_FLUX = Path(__file__).parent / "docs" / "flux.xml"

# Le flux RSS contient seulement les articles importants, les plus récents
NOTE_MINIMALE_FLUX = 4
NOMBRE_ARTICLES_FLUX = 30


# ---------- Fonctions ----------

def en_liste(texte):
    """Transforme "LLM, Outils dev" en ["LLM", "Outils dev"]."""
    if not texte:
        return []
    return [morceau.strip() for morceau in texte.split(",") if morceau.strip()]


def lire_articles(connexion):
    """Renvoie la liste des articles à afficher sur le site."""
    lignes = connexion.execute(
        """
        SELECT id, titre, url, source, categorie, date_publication,
               date_collecte, tags, mots_cles, resume, note, justification, favori
        FROM articles
        WHERE note >= 1
        ORDER BY COALESCE(date_publication, date_collecte) DESC
        """
    ).fetchall()

    articles = []
    for ligne in lignes:
        articles.append({
            "id": ligne["id"],
            "titre": ligne["titre"],
            "url": ligne["url"],
            "source": ligne["source"],
            "categorie": ligne["categorie"],
            # Si la date de publication est inconnue, on prend la date de collecte
            "date": ligne["date_publication"] or ligne["date_collecte"],
            "collecte": ligne["date_collecte"],
            "tags": en_liste(ligne["tags"]),
            "mots_cles": en_liste(ligne["mots_cles"]),
            "resume": ligne["resume"],
            "note": ligne["note"],
            "justification": ligne["justification"],
            "favori": ligne["favori"] == 1,  # True / False en JSON
        })
    return articles


def lire_statistiques(connexion):
    """Compte les articles à chaque étape (affiché sur la page Méthodologie)."""
    # Chaque requête est écrite en entier : aucun morceau de texte n'est collé dans le SQL
    def compter(requete):
        return connexion.execute(requete).fetchone()[0]

    return {
        "collectes": compter("SELECT COUNT(*) FROM articles"),
        "gardes_mots_cles": compter("SELECT COUNT(*) FROM articles WHERE mots_cles != ''"),
        "analyses_ia": compter("SELECT COUNT(*) FROM articles WHERE resume IS NOT NULL"),
        "affiches": compter("SELECT COUNT(*) FROM articles WHERE note >= 1"),
    }


def nombre_sources_actives(sources):
    """
    Nombre de sources actives : celles de sources.yml (liste renvoyée par charger_sources).
    On ne compte pas les noms vus dans les articles : la base garde les articles
    d'anciennes sources retirées du fichier (Reddit), qui gonflaient le total.
    """
    return len({source["nom"] for source in sources})


def calculer_repartition(articles, sources):
    """
    Compte les articles affichés par source et par catégorie (page Statistiques).
    « par_source » et « par_categorie » ne couvrent que les sources actives (celles de
    sources.yml), les plus fournies d'abord ; une source active sans article apparaît avec 0.
    Les articles d'anciennes sources retirées du fichier (Reddit) restent en base :
    ils sont comptés à part, dans « retirees ».
    """
    actives = {}
    for source in sources:
        actives[source["nom"]] = {"nom": source["nom"], "categorie": source["categorie"], "nombre": 0}
    retirees = {}
    for article in articles:
        if article["source"] in actives:
            ligne = actives[article["source"]]
        else:
            ligne = retirees.setdefault(
                article["source"],
                {"nom": article["source"], "categorie": article["categorie"], "nombre": 0})
        ligne["nombre"] += 1

    par_categorie = {}
    for ligne in actives.values():
        categorie = par_categorie.setdefault(ligne["categorie"], {"nom": ligne["categorie"], "nombre": 0})
        categorie["nombre"] += ligne["nombre"]

    def classer(lignes):
        return sorted(lignes, key=lambda ligne: (-ligne["nombre"], ligne["nom"]))

    return {
        "par_source": classer(actives.values()),
        "par_categorie": classer(par_categorie.values()),
        "retirees": classer(retirees.values()),
        "total_actives": sum(ligne["nombre"] for ligne in actives.values()),
        "total_retirees": sum(ligne["nombre"] for ligne in retirees.values()),
    }


def lire_essentiel(connexion):
    """Renvoie la dernière synthèse "L'essentiel de la semaine", ou None."""
    ligne = connexion.execute(
        "SELECT debut, fin, introduction, points FROM essentiels "
        "ORDER BY date_creation DESC LIMIT 1"
    ).fetchone()
    if ligne is None:
        return None
    return {
        "debut": ligne["debut"],
        "fin": ligne["fin"],
        "introduction": ligne["introduction"],
        "points": json.loads(ligne["points"]),  # texte JSON -> liste Python
    }


def texte_xml(texte):
    """
    Retire les caractères interdits en XML 1.0 (caractères de contrôle comme U+0001).
    ElementTree les écrirait tels quels : un seul titre qui en contient (par exemple
    "&#1;" dans un flux, décodé par html.unescape) rendait tout flux.xml illisible.
    """
    return "".join(
        caractere for caractere in texte
        if caractere in "\t\n\r"
        or 0x20 <= ord(caractere) <= 0xD7FF
        or 0xE000 <= ord(caractere) <= 0xFFFD
        or ord(caractere) >= 0x10000
    )


def creer_flux_rss(articles):
    """
    Fabrique le flux RSS (format XML) des articles importants.
    ElementTree échappe automatiquement les caractères spéciaux
    (< > &) ; texte_xml retire ceux qu'il ne sait pas écrire :
    un titre bizarre ne peut pas "casser" le fichier XML.
    """
    rss = ET.Element("rss", version="2.0")
    canal = ET.SubElement(rss, "channel")
    ET.SubElement(canal, "title").text = "Veille IA : les articles importants"
    ET.SubElement(canal, "link").text = URL_SITE
    ET.SubElement(canal, "description").text = (
        "Actualité de l'intelligence artificielle pour les développeurs, "
        "résumée et notée par une IA (articles notés 4 ou 5 sur 5).")
    ET.SubElement(canal, "language").text = "fr"
    ET.SubElement(canal, "lastBuildDate").text = format_datetime(datetime.now(timezone.utc))

    importants = [article for article in articles if article["note"] >= NOTE_MINIMALE_FLUX]
    for article in importants[:NOMBRE_ARTICLES_FLUX]:
        item = ET.SubElement(canal, "item")
        ET.SubElement(item, "title").text = texte_xml(article["titre"])
        ET.SubElement(item, "link").text = texte_xml(article["url"])
        # guid = identifiant unique : les lecteurs RSS s'en servent contre les doublons
        ET.SubElement(item, "guid").text = texte_xml(article["url"])
        ET.SubElement(item, "pubDate").text = format_datetime(
            datetime.fromisoformat(article["date"]))
        # Les lecteurs RSS affichent la description comme du HTML : un "<a href=...>" ou un
        # "<img>" écrit par l'IA (trompée par un article piégé) y deviendrait un vrai lien ou une
        # image. html.escape en fait du texte : le lecteur affiche "<a href=...>", sans lien.
        # quote=False : c'est un contenu d'élément, pas un attribut. Seuls < > & sont dangereux ;
        # échapper ' et " laissait "&#x27;" et "&quot;" dans les lecteurs en texte brut.
        ET.SubElement(item, "description").text = texte_xml(html.escape(
            f"{article['resume']}\n\n{etoiles(article['note'])} · {article['source']}",
            quote=False))
        for tag in article["tags"]:
            ET.SubElement(item, "category").text = texte_xml(tag)

    ET.indent(rss)  # met en forme le XML (retours à la ligne, indentation)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(rss, encoding="unicode")


# ---------- Programme principal ----------

def main():
    connexion = ouvrir_base()
    articles = lire_articles(connexion)
    statistiques = lire_statistiques(connexion)
    essentiel = lire_essentiel(connexion)
    connexion.close()
    sources = charger_sources()

    donnees = {
        "genere_le": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "statistiques": statistiques,
        "nombre_sources": nombre_sources_actives(sources),
        "repartition": calculer_repartition(articles, sources),
        "essentiel": essentiel,
        "articles": articles,
    }

    FICHIER_JSON.parent.mkdir(exist_ok=True)
    with open(FICHIER_JSON, "w", encoding="utf-8") as fichier:
        # ensure_ascii=False : garde les accents lisibles (é au lieu de \u00e9)
        # separators : aucun espace ni retour à la ligne entre les valeurs. Le fichier est
        # lu par le navigateur, pas par un humain : environ 10 % de moins à télécharger.
        json.dump(donnees, fichier, ensure_ascii=False, separators=(",", ":"))

    FICHIER_FLUX.write_text(creer_flux_rss(articles), encoding="utf-8")

    print(f"{len(articles)} article(s) exporté(s) dans {FICHIER_JSON.name}")
    print(f"Flux RSS mis à jour : {FICHIER_FLUX.name}")
    print(f"Statistiques : {statistiques}")


if __name__ == "__main__":
    main()

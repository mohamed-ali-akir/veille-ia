"""
=============================================================
 ÉTAPE 1 : RÉCUPÉRER et STOCKER les articles
=============================================================
Ce script :
  1. lit la liste des sources dans le fichier sources.yml
  2. télécharge le flux RSS de chaque source
  3. enregistre chaque nouvel article dans une base SQLite
     (data/veille.db)
  4. ignore les articles déjà enregistrés (pas de doublons)
     et les articles trop anciens (plus de 30 jours)

Pour le lancer :  py collecte.py   (Windows)
                  python collecte.py   (Linux / GitHub Actions)
=============================================================
"""

import html
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

import feedparser  # bibliothèque qui sait lire les flux RSS
import yaml        # bibliothèque qui sait lire le fichier sources.yml

from base import ouvrir_base  # notre module partagé (base.py)
from commun import USER_AGENT
from reseau import ERREURS_RESEAU, lire_reponse


# ---------- Réglages ----------

# Fichier qui contient la liste des sources
FICHIER_SOURCES = Path(__file__).parent / "sources.yml"

# On ignore les articles publiés il y a plus de X jours.
# Sans cette limite, certains flux (OpenAI, Hugging Face) envoient
# toutes leurs archives : plus de 2000 vieux articles !
AGE_MAX_JOURS = 30

# Pause (en secondes) entre deux sources, pour ne pas être bloqué
# par les sites qui limitent les requêtes trop rapides (Reddit)
PAUSE_ENTRE_SOURCES = 1

# Temps maximum (en secondes) pour attendre la réponse d'un site.
# Sans ça, un site en panne pourrait bloquer le script indéfiniment.
DELAI_MAX = 20

# Valeur renvoyée par telecharger_flux quand le site répond que son flux
# n'a pas changé depuis le dernier téléchargement (code HTTP 304)
PAS_DE_NOUVEAUTE = "pas de nouveauté"

# Longueur maximum de l'adresse d'un article. Discord refuse une carte dont le lien dépasse
# 2048 caractères : un seul article trop long bloquait toutes les alertes suivantes.
LONGUEUR_MAX_URL = 2000

# Nombre maximum de nouveaux articles enregistrés par flux et par lancement. Le plus grand
# nombre vu dans la vraie base est 71 (premier lancement) ; un flux piégé de 5 Mo pouvait
# en ajouter des dizaines de milliers d'un coup, à analyser puis à afficher sur le site.
MAX_NOUVEAUX_PAR_FLUX = 200


# ---------- Fonctions ----------

def charger_sources():
    """Lit le fichier sources.yml et renvoie la liste des sources."""
    with open(FICHIER_SOURCES, encoding="utf-8") as fichier:
        contenu = yaml.safe_load(fichier)
    return contenu["sources"]


def nettoyer_texte(texte):
    """Enlève les balises HTML d'un texte et le raccourcit."""
    if not texte:
        return None
    # Supprime les balises <...>. [^<>] et pas [^>] : avec [^>], une longue suite de « < » sans
    # « > » était relue depuis chaque « < » (40 000 caractères : 0,5 s ; un flux de 5 Mo : des heures)
    texte = re.sub(r"<[^<>]+>", " ", texte)
    texte = html.unescape(texte)             # transforme &amp; en &, etc.
    texte = re.sub(r"\s+", " ", texte).strip()  # supprime les espaces en trop
    return texte[:1000]                      # garde 1000 caractères maximum


def date_de_publication(entree):
    """Renvoie la date de publication de l'article au format texte."""
    date = entree.get("published_parsed") or entree.get("updated_parsed")
    if date:
        try:
            date = datetime(*date[:6], tzinfo=timezone.utc)
        except (TypeError, ValueError, OverflowError):
            return None  # date impossible (an 0, seconde 60...) : avant, toute la collecte plantait
        # Date dans le futur (erreur ou flux piégé) : l'article serait resté en tête du site
        # pour toujours. On la traite comme inconnue (le site prend alors la date de collecte).
        # Un jour de marge : certains sites datent leurs articles du lendemain (fuseau horaire).
        if date > datetime.now(timezone.utc) + timedelta(days=1):
            return None
        return date.isoformat()
    return None


def est_trop_ancien(date_texte):
    """Renvoie True si l'article a été publié il y a plus de AGE_MAX_JOURS."""
    if date_texte is None:
        return False  # date inconnue : on garde l'article par prudence
    date = datetime.fromisoformat(date_texte)
    limite = datetime.now(timezone.utc) - timedelta(days=AGE_MAX_JOURS)
    return date < limite


def est_lien_web(url):
    """
    Renvoie True si l'adresse est un vrai lien web : http:// ou https://, avec un nom de site.
    Un flux piraté pourrait fournir "javascript:..." à la place de l'adresse de l'article :
    ce lien exécuterait du code chez le visiteur qui clique dessus, donc on refuse l'article.
    """
    if not isinstance(url, str) or len(url) > LONGUEUR_MAX_URL:
        return False
    # Caractères invisibles (retour à la ligne...) : urlsplit les retire sans rien dire, mais ils
    # restaient dans l'adresse enregistrée et pouvaient casser un lien Markdown [texte](adresse).
    # L'espace aussi (code 32) : une vraie adresse l'écrit %20. Avant, « https:// x » passait
    # pour un lien avec un nom de site (" "), que le site refusait ensuite de rendre cliquable.
    if any(ord(caractere) <= 32 or ord(caractere) == 127 for caractere in url):
        return False
    try:
        morceaux = urlsplit(url)
    except ValueError:
        return False  # adresse mal formée
    return morceaux.scheme in ("http", "https") and bool(morceaux.netloc)


def etiquette_valide(valeur):
    """
    Renvoie l'étiquette (en-tête ETag ou Last-Modified) reçue d'un site si elle peut être
    renvoyée telle quelle au téléchargement suivant, sinon None (téléchargement complet).
    Elle vient d'Internet : un retour à la ligne ou un caractère de contrôle dedans faisait
    lever une ValueError par Python au moment de la renvoyer, et toute la collecte plantait.
    """
    if not isinstance(valeur, str) or len(valeur) > 200:
        return None
    if any(ord(caractere) < 32 or ord(caractere) > 126 for caractere in valeur):
        return None
    return valeur


def lire_cache(connexion, url):
    """
    Renvoie (etag, last_modified) : les deux "étiquettes" que le site a données
    au dernier téléchargement de ce flux, ou (None, None) si on ne l'a jamais téléchargé.
    """
    ligne = connexion.execute(
        "SELECT etag, last_modified FROM cache_flux WHERE url = ?", (url,)
    ).fetchone()
    if ligne is None:
        return None, None
    return ligne["etag"], ligne["last_modified"]


def telecharger_flux(url, etag=None, last_modified=None):
    """
    Télécharge un flux RSS. Renvoie (contenu, en-têtes de la réponse), ou :
      - (PAS_DE_NOUVEAUTE, None) si le site répond que le flux n'a pas changé ;
      - (None, None) si le site ne répond pas ou si sa réponse est trop grosse.
    On télécharge nous-mêmes, au lieu de laisser faire feedparser, pour limiter
    la taille de la réponse (voir TAILLE_MAX_REPONSE dans reseau.py).
    """
    entetes = {
        "User-Agent": USER_AGENT,
        # Ce qu'on accepte de recevoir : un flux Atom ou RSS (les deux sont du XML)
        "Accept": "application/atom+xml, application/rss+xml, application/xml;q=0.9, */*;q=0.1",
    }
    # TÉLÉCHARGEMENT CONDITIONNEL : on renvoie au site les étiquettes qu'il nous a données
    # la dernière fois. S'il n'a rien publié depuis, il répond seulement "304 Not Modified",
    # sans renvoyer tout le flux : moins de données pour lui et pour nous.
    if etag:
        entetes["If-None-Match"] = etag
    if last_modified:
        entetes["If-Modified-Since"] = last_modified

    requete = urllib.request.Request(url, headers=entetes)
    try:
        with urllib.request.urlopen(requete, timeout=DELAI_MAX) as reponse:
            return lire_reponse(reponse), reponse.headers
    except urllib.error.HTTPError as erreur:
        # Python range la réponse 304 parmi les erreurs HTTP, mais ce n'en est pas une
        if erreur.code == 304:
            return PAS_DE_NOUVEAUTE, None
        print(f"  Téléchargement impossible : {erreur}")
        return None, None
    except ERREURS_RESEAU as erreur:
        print(f"  Téléchargement impossible : {erreur}")
        return None, None


def deja_publie(connexion, nom_source, titre):
    """
    Renvoie True si cette source a déjà un article avec exactement ce titre,
    collecté ces AGE_MAX_JOURS derniers jours.
    L'adresse (URL) ne suffit pas à repérer un doublon : certains sites republient
    le même article à une nouvelle adresse (par exemple quand la date écrite dans
    l'adresse change). Sans ce contrôle, l'article serait analysé, affiché et
    envoyé sur Discord une deuxième fois.
    """
    limite = (datetime.now(timezone.utc) - timedelta(days=AGE_MAX_JOURS)).isoformat()
    doublon = connexion.execute(
        "SELECT 1 FROM articles WHERE source = ? AND titre = ? AND date_collecte >= ?",
        (nom_source, titre, limite),
    ).fetchone()
    return doublon is not None


def collecter_source(connexion, source):
    """
    Télécharge le flux d'une source et enregistre ses nouveaux articles.
    Renvoie le nombre de nouveaux articles, ou None en cas d'erreur.
    """
    etag, last_modified = lire_cache(connexion, source["url"])
    contenu, entetes = telecharger_flux(source["url"], etag, last_modified)
    if contenu is None:
        return None
    if contenu == PAS_DE_NOUVEAUTE:
        return 0  # le flux n'a pas changé depuis la dernière fois : aucun nouvel article
    # "content-type" donne à feedparser l'encodage annoncé par le site (UTF-8...)
    flux = feedparser.parse(contenu,
                            response_headers={"content-type": entetes.get("Content-Type", "")})

    # Si le flux n'a renvoyé aucun article, c'est qu'il y a un problème
    if not flux.entries:
        return None

    nouveaux = 0
    maintenant = datetime.now(timezone.utc).isoformat()

    for entree in flux.entries:
        if nouveaux >= MAX_NOUVEAUX_PAR_FLUX:
            print(f"  {source['nom']} : plus de {MAX_NOUVEAUX_PAR_FLUX} nouveaux articles, la suite est ignorée")
            break
        url = entree.get("link")
        titre = entree.get("title")
        if not url or not titre:
            continue  # article incomplet, on passe au suivant
        if not est_lien_web(url):
            continue  # lien qui n'est pas une adresse web (sécurité), on passe au suivant

        date = date_de_publication(entree)
        if est_trop_ancien(date):
            continue  # article trop vieux, on passe au suivant

        titre = nettoyer_texte(titre)
        if not titre:
            continue  # titre fait seulement de balises ou d'espaces : il serait vide sur le site
        if deja_publie(connexion, source["nom"], titre):
            continue  # même article republié à une autre adresse, on passe au suivant

        # "INSERT OR IGNORE" : si l'URL existe déjà, SQLite ignore l'article
        curseur = connexion.execute(
            """
            INSERT OR IGNORE INTO articles
                (titre, url, source, categorie,
                 date_publication, date_collecte, description)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                titre,
                url,
                source["nom"],
                source.get("categorie"),
                date,
                maintenant,
                nettoyer_texte(entree.get("summary")),
            ),
        )
        nouveaux += curseur.rowcount  # 1 si ajouté, 0 si déjà présent

    # On garde les étiquettes de ce téléchargement pour le prochain (voir telecharger_flux).
    # Elles sont enregistrées dans le même commit que les articles : si le script plante
    # avant, on ne risque pas d'avoir les étiquettes sans les articles qui vont avec.
    connexion.execute(
        "INSERT OR REPLACE INTO cache_flux (url, etag, last_modified) VALUES (?, ?, ?)",
        (source["url"], etiquette_valide(entetes.get("ETag")),
         etiquette_valide(entetes.get("Last-Modified"))),
    )
    connexion.commit()
    return nouveaux


# ---------- Programme principal ----------

def main():
    connexion = ouvrir_base()

    sources = charger_sources()
    print(f"Collecte de {len(sources)} sources...\n")

    total_nouveaux = 0
    sources_en_erreur = []

    for source in sources:
        resultat = collecter_source(connexion, source)
        if resultat is None:
            print(f"  [ERREUR] {source['nom']} : flux introuvable ou vide")
            sources_en_erreur.append(source["nom"])
        else:
            print(f"  [OK]     {source['nom']} : {resultat} nouvel(s) article(s)")
            total_nouveaux += resultat
        time.sleep(PAUSE_ENTRE_SOURCES)

    total_base = connexion.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
    connexion.close()

    print("\n----------------------------------------")
    print(f"Nouveaux articles ajoutés : {total_nouveaux}")
    print(f"Total dans la base        : {total_base}")
    if sources_en_erreur:
        print(f"Sources à vérifier        : {', '.join(sources_en_erreur)}")
    print("----------------------------------------")


# Lance main() seulement si on exécute ce fichier directement
if __name__ == "__main__":
    main()

"""
=============================================================
 BONUS : L'ESSENTIEL DE LA SEMAINE
=============================================================
Tous les 7 jours, l'IA lit les articles les mieux notés des
7 derniers jours et écrit une synthèse en 5 points.
Chaque point renvoie vers l'article d'origine : on peut
toujours vérifier ce que l'IA affirme.

La synthèse est :
  - enregistrée dans la base (table "essentiels"),
  - affichée en haut du site (exportée par generer_site.py),
  - envoyée sur Discord (si DISCORD_WEBHOOK_URL existe), et
    renvoyée au lancement suivant si Discord ne l'a pas reçue.

Pour le lancer :  py essentiel.py           -> seulement si la dernière
                                               synthèse a plus de 7 jours
                  py essentiel.py --forcer  -> tout de suite (pour la démo)
=============================================================
"""

import json
import os
import sys
import urllib.error
from datetime import datetime, timedelta, timezone

from alerte_discord import echapper_markdown, envoyer_sur_discord
from base import ouvrir_base
from commun import URL_SITE, adresse_pour_lien
from ia import RAPPEL_DONNEES, choisir_ia, encadrer_donnees
from reseau import ERREURS_RESEAU


# ---------- Réglages ----------

# Une synthèse tous les X jours, qui résume les X derniers jours
JOURS = 7

# Articles donnés à l'IA : les mieux notés de la période
NOTE_MINIMALE = 3
MAX_ARTICLES = 25

# Nombre de points dans la synthèse
NOMBRE_POINTS = 5

# Longueur maximum du texte de la carte Discord (Discord accepte 4096 caractères)
LONGUEUR_MAX_DISCORD = 4000

# Format de réponse IMPOSÉ à l'IA (utilisé par Gemini)
SCHEMA_ESSENTIEL = {
    "type": "OBJECT",
    "properties": {
        "introduction": {"type": "STRING"},
        "points": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "texte": {"type": "STRING"},
                    "id": {"type": "INTEGER"},
                },
                "required": ["texte", "id"],
            },
        },
    },
    "required": ["introduction", "points"],
}


# ---------- Fonctions ----------

def derniere_synthese_recente(connexion):
    """Renvoie True si la dernière synthèse a été écrite il y a moins de JOURS jours."""
    derniere = connexion.execute(
        "SELECT date_creation FROM essentiels ORDER BY date_creation DESC LIMIT 1"
    ).fetchone()
    if derniere is None:
        return False
    # Marge de 2 heures : les lancements automatiques n'ont jamais lieu
    # exactement à la même minute d'une semaine à l'autre
    limite = datetime.now(timezone.utc) - timedelta(days=JOURS) + timedelta(hours=2)
    return datetime.fromisoformat(derniere["date_creation"]) > limite


def lire_articles(connexion, debut):
    """Renvoie les articles les mieux notés publiés depuis la date de début."""
    return connexion.execute(
        """
        SELECT id, titre, url, source, note, resume FROM articles
        WHERE note >= ? AND COALESCE(date_publication, date_collecte) >= ?
        ORDER BY note DESC, COALESCE(date_publication, date_collecte) DESC
        LIMIT ?
        """,
        (NOTE_MINIMALE, debut.isoformat(), MAX_ARTICLES),
    ).fetchall()


def construire_consigne():
    """
    Écrit la consigne envoyée à l'IA.
    Elle ne contient AUCUN texte venu d'un article (voir lister_articles).
    """
    return f"""Tu aides un étudiant en BTS SIO option SLAM (développement d'applications)
à faire sa veille technologique sur l'intelligence artificielle.

Tu reçois les articles les plus importants des {JOURS} derniers jours, chacun avec son numéro entre crochets.
Écris « L'essentiel de la semaine » et réponds UNIQUEMENT avec un objet JSON contenant :
- "introduction" : une ou deux phrases en français sur la grande tendance de la semaine ;
- "points" : exactement {NOMBRE_POINTS} objets, du plus important au moins important, avec :
    "texte" : une ou deux phrases en français qui expliquent le sujet et pourquoi il compte pour un développeur ;
    "id" : le numéro de l'article qui parle de ce sujet.
Si plusieurs articles parlent du même sujet, fais-en un seul point.
N'invente rien : utilise seulement les informations des articles fournis.

{RAPPEL_DONNEES}"""


def lister_articles(articles):
    """
    Prépare la liste numérotée des articles envoyée à l'IA, à part de la consigne.
    Les titres viennent d'Internet : la liste est encadrée par des balises pour que
    l'IA la lise comme un texte à analyser, pas comme des ordres.
    """
    return encadrer_donnees("\n".join(
        f"[{article['id']}] {article['titre']} ({article['source']}, "
        f"note {article['note']}/5) : {article['resume']}"
        for article in articles
    ))


def valider_essentiel(resultat, articles_par_id):
    """
    Vérifie la réponse de l'IA. Chaque point doit renvoyer vers un article
    qu'on lui a VRAIMENT donné : un numéro inventé est supprimé.
    Renvoie un dictionnaire propre, ou None si la réponse est inutilisable.
    """
    if not isinstance(resultat, dict):
        return None

    introduction = resultat.get("introduction")
    if not isinstance(introduction, str) or not introduction.strip():
        return None

    # "points" doit être une liste : un nombre ou un texte à la place faisait planter le script
    points_proposes = resultat.get("points")
    if not isinstance(points_proposes, list):
        return None

    points = []
    ids_utilises = []
    for point in points_proposes:
        if not isinstance(point, dict):
            continue
        texte = point.get("texte")
        if isinstance(point.get("id"), bool):
            continue  # int(true) vaudrait 1 : le point renverrait au 1er article par erreur
        try:
            numero = int(point.get("id"))
        except (TypeError, ValueError, OverflowError):
            continue
        # Texte vide, article inconnu ou déjà utilisé : on ignore ce point
        if not isinstance(texte, str) or not texte.strip():
            continue
        if numero not in articles_par_id or numero in ids_utilises:
            continue

        article = articles_par_id[numero]
        ids_utilises.append(numero)
        points.append({
            "texte": texte.strip()[:400],
            "id": numero,
            "titre": article["titre"],
            "url": article["url"],
            "source": article["source"],
        })

    # Moins de 3 points valables : la synthèse n'est pas assez fiable
    if len(points) < 3:
        return None
    return {"introduction": introduction.strip()[:400], "points": points[:NOMBRE_POINTS]}


def creer_message_discord(essentiel, debut, fin):
    """Transforme la synthèse en message Discord (une grande carte)."""
    # Les textes écrits par l'IA s'appuient sur des titres venus d'Internet : leurs
    # caractères spéciaux sont neutralisés (voir echapper_markdown dans alerte_discord.py)
    description = echapper_markdown(essentiel["introduction"], 400) + "\n"
    for numero, point in enumerate(essentiel["points"], start=1):
        texte = echapper_markdown(point["texte"], 400)
        # Dans l'adresse, les parenthèses et les espaces sont encodés (voir commun.py)
        adresse = adresse_pour_lien(point["url"])
        # [texte](adresse) = lien cliquable dans Discord
        ligne = f"\n**{numero}.** {texte} [→ {point['source']}]({adresse})"
        # Limite de Discord : 4096 caractères. On garde des points ENTIERS : avant, le texte était
        # coupé à 4000 caractères n'importe où, et un lien coupé s'affichait en Markdown brut.
        if len(description) + len(ligne) > LONGUEUR_MAX_DISCORD:
            break
        description += ligne
    return {
        "username": "Veille IA",
        "embeds": [{
            "title": "📰 L'essentiel de la semaine IA",
            "url": URL_SITE,
            "description": description,
            "color": 0x3B5BDB,
            "footer": {"text": f"Du {debut:%d/%m} au {fin:%d/%m/%Y} · résumé écrit par une IA"},
        }],
    }


def envoyer_synthese(connexion, url_webhook, identifiant, essentiel, debut, fin):
    """Envoie une synthèse enregistrée sur Discord, et la note envoyée si Discord l'a reçue."""
    if not envoyer_sur_discord(url_webhook, creer_message_discord(essentiel, debut, fin)):
        print("Synthèse pas envoyée sur Discord : nouvel essai au prochain lancement.")
        return
    connexion.execute("UPDATE essentiels SET envoyee_discord = 1 WHERE id = ?", (identifiant,))
    connexion.commit()
    print("\nSynthèse envoyée sur Discord.")


def renvoyer_synthese_en_attente(connexion, url_webhook):
    """
    Renvoie sur Discord la dernière synthèse de moins de JOURS jours dont l'envoi a échoué.
    Avant, une synthèse refusée par Discord (panne, webhook injoignable) n'y arrivait jamais :
    elle était déjà enregistrée, et la suivante n'était écrite que 7 jours plus tard.
    """
    limite = (datetime.now(timezone.utc) - timedelta(days=JOURS)).isoformat()
    ligne = connexion.execute(
        "SELECT id, debut, fin, introduction, points FROM essentiels "
        "WHERE envoyee_discord = 0 AND date_creation >= ? ORDER BY date_creation DESC LIMIT 1",
        (limite,),
    ).fetchone()
    if ligne is None:
        return
    print("Une synthèse n'a pas pu être envoyée sur Discord : nouvel essai.")
    essentiel = {"introduction": ligne["introduction"], "points": json.loads(ligne["points"])}
    envoyer_synthese(connexion, url_webhook, ligne["id"], essentiel,
                     datetime.fromisoformat(ligne["debut"]), datetime.fromisoformat(ligne["fin"]))


# ---------- Programme principal ----------

def main():
    forcer = "--forcer" in sys.argv
    connexion = ouvrir_base()
    url_webhook = os.environ.get("DISCORD_WEBHOOK_URL")
    if url_webhook:
        renvoyer_synthese_en_attente(connexion, url_webhook)

    if not forcer and derniere_synthese_recente(connexion):
        print(f"La dernière synthèse a moins de {JOURS} jours : rien à faire.")
        connexion.close()
        return

    nom_ia, appeler_ia, cle = choisir_ia()
    if appeler_ia is None:
        print("Aucune clé d'API trouvée : synthèse de la semaine ignorée.")
        connexion.close()
        return

    fin = datetime.now(timezone.utc)
    debut = fin - timedelta(days=JOURS)
    articles = lire_articles(connexion, debut)
    if len(articles) < NOMBRE_POINTS:
        print(f"Seulement {len(articles)} article(s) noté(s) {NOTE_MINIMALE}+ : pas de synthèse.")
        connexion.close()
        return

    print(f"Synthèse de {len(articles)} articles avec {nom_ia}...")
    try:
        resultat = appeler_ia(construire_consigne(), lister_articles(articles), cle,
                              SCHEMA_ESSENTIEL)
    except urllib.error.HTTPError as erreur:
        print(f"Erreur de l'API ({erreur.code}) : synthèse reportée au prochain lancement.")
        connexion.close()
        return
    # ValueError : JSON invalide, mais aussi UTF-8 invalide (UnicodeDecodeError)
    except (*ERREURS_RESEAU, KeyError, IndexError, TypeError, ValueError) as erreur:
        print(f"Erreur : {erreur}. Synthèse reportée au prochain lancement.")
        connexion.close()
        return

    essentiel = valider_essentiel(resultat, {article["id"]: article for article in articles})
    if essentiel is None:
        print("Réponse de l'IA invalide : synthèse reportée au prochain lancement.")
        connexion.close()
        return

    # envoyee_discord = 0 : la synthèse reste « à envoyer » tant que Discord ne l'a pas reçue
    # (sans webhook, il n'y a rien à envoyer : 1)
    curseur = connexion.execute(
        """
        INSERT INTO essentiels (date_creation, debut, fin, introduction, points, envoyee_discord)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (fin.isoformat(), debut.isoformat(), fin.isoformat(), essentiel["introduction"],
         json.dumps(essentiel["points"], ensure_ascii=False), 0 if url_webhook else 1),
    )
    connexion.commit()

    print(f"\n{essentiel['introduction']}\n")
    for numero, point in enumerate(essentiel["points"], start=1):
        print(f"  {numero}. {point['texte']}\n     -> {point['source']}")

    if url_webhook:
        envoyer_synthese(connexion, url_webhook, curseur.lastrowid, essentiel, debut, fin)
    connexion.close()


if __name__ == "__main__":
    main()

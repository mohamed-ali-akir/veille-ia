"""
=============================================================
 BONUS : ALERTES sur Discord
=============================================================
Envoie sur un salon Discord les articles les plus importants
(note 4 ou 5) qui n'ont pas encore été envoyés.

Discord fournit un "webhook" : une adresse web secrète.
Quand on envoie un message JSON à cette adresse, il apparaît
dans le salon. L'adresse est lue dans la variable
d'environnement DISCORD_WEBHOOK_URL (jamais dans le code :
n'importe qui pourrait écrire dans le salon avec).

Chaque article est envoyé dans un message SÉPARÉ, dont on garde
l'identifiant : si je réagis avec ⭐ sous le message, favoris.py
saura de quel article il s'agit.

Pour le lancer :  py alerte_discord.py
=============================================================
"""

import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

from base import ouvrir_base
from commun import URL_SITE, USER_AGENT, etoiles
from reseau import ERREURS_RESEAU, lire_reponse


# ---------- Réglages ----------

# Note minimale pour qu'un article soit envoyé
NOTE_MINIMALE = 4

# Nombre maximum d'articles envoyés à chaque lancement
MAX_ARTICLES = 10

# On n'envoie que les articles collectés depuis moins de X jours
# (évite d'envoyer de vieux articles la première fois)
AGE_MAX_JOURS = 2

# Pause (en secondes) entre deux messages : Discord limite le nombre
# de messages qu'un webhook peut envoyer en peu de temps
PAUSE_ENTRE_MESSAGES = 1

# Couleur de la carte selon la note (format hexadécimal converti en nombre)
COULEURS = {5: 0xE8590C, 4: 0x1C7ED6}

# Caractères qui ont un sens spécial dans un message Discord (le "Markdown") :
# **gras**, _italique_, ~~barré~~, `code`, ||texte masqué||, > citation, # titre,
# [texte](adresse) = lien dont l'adresse est cachée, <@123> = mention d'un membre.
CARACTERES_MARKDOWN = "\\*_~`|>#[]<"


# ---------- Fonctions ----------

def echapper_markdown(texte, longueur_max):
    """
    Met une barre oblique inverse devant chaque caractère spécial de Discord, pour
    qu'il s'affiche comme un simple caractère, et coupe le texte à longueur_max.
    Le titre et le résumé viennent d'Internet : sans ça, un article piégé pourrait
    afficher un lien trompeur, par exemple [Clique ici](https://site-pirate).
    """
    resultat = ""
    for caractere in texte:
        if caractere in CARACTERES_MARKDOWN:
            caractere = "\\" + caractere
        # On s'arrête AVANT de dépasser, pour ne jamais couper entre la barre et son caractère
        if len(resultat) + len(caractere) > longueur_max:
            break
        resultat += caractere
    return resultat


def lire_erreur(erreur):
    """
    Lit le début du message joint à une erreur de Discord, pour l'afficher dans le journal.
    On lit 1000 octets au plus (la réponse pourrait être énorme) et les octets qui ne
    sont pas de l'UTF-8 sont remplacés par « � » : avant, ils faisaient planter le script.
    """
    try:
        return erreur.read(1000).decode("utf-8", errors="replace")[:200]
    except ERREURS_RESEAU:
        return ""  # connexion coupée pendant la lecture : le code de l'erreur suffit


def lire_articles_a_envoyer(connexion):
    """Renvoie les articles importants, récents et pas encore envoyés."""
    limite = (datetime.now(timezone.utc) - timedelta(days=AGE_MAX_JOURS)).isoformat()
    return connexion.execute(
        """
        SELECT id, titre, url, source, tags, resume, note FROM articles
        WHERE note >= ? AND alerte_envoyee = 0 AND date_collecte >= ?
        ORDER BY note DESC, COALESCE(date_publication, date_collecte) DESC
        LIMIT ?
        """,
        (NOTE_MINIMALE, limite, MAX_ARTICLES),
    ).fetchall()


def creer_carte(article):
    """
    Transforme un article en "carte" Discord (un embed).
    Aussi utilisée par favoris.py pour le salon #favoris.
    """
    return {
        "author": {"name": "Veille IA", "url": URL_SITE},
        "title": echapper_markdown(article["titre"], 250),
        "url": article["url"],
        "description": echapper_markdown(article["resume"] or "", 1000),
        "color": COULEURS.get(article["note"], 0x868E96),
        "fields": [
            {"name": "Note", "value": etoiles(article["note"]), "inline": True},
            {"name": "Source", "value": article["source"], "inline": True},
            {"name": "Tags", "value": article["tags"] or "-", "inline": True},
        ],
    }


def envoyer_sur_discord(url_webhook, message, refus=None):
    """
    Envoie un message (dictionnaire) sur un webhook Discord.
    "?wait=true" demande à Discord de répondre avec le message créé
    (dont son identifiant). Renvoie ce message, ou None en cas d'erreur.
    refus : liste facultative, où l'on ajoute le code de l'erreur quand Discord
    répond par une erreur HTTP (voir refuse_pour_son_contenu).
    Aussi utilisée par essentiel.py et favoris.py.
    """
    # "allowed_mentions" vide = aucune mention autorisée : même si un titre contient
    # "@everyone" ou la mention d'un membre, Discord ne prévient (ne "ping") personne.
    message = {**message, "allowed_mentions": {"parse": []}}
    requete = urllib.request.Request(
        url_webhook + "?wait=true",
        data=json.dumps(message).encode("utf-8"),
        # Discord refuse les requêtes sans "User-Agent" (carte d'identité du programme)
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
        method="POST",
    )
    try:
        with urllib.request.urlopen(requete, timeout=30) as reponse:
            contenu = lire_reponse(reponse)
    except urllib.error.HTTPError as erreur:
        print(f"Erreur Discord {erreur.code} : {lire_erreur(erreur)}")
        if refus is not None:
            refus.append(erreur.code)
        return None
    except ERREURS_RESEAU as erreur:
        print(f"Discord injoignable : {erreur}")
        return None

    # Ici le message est PARTI. Même si la réponse est illisible, on ne renvoie pas None :
    # l'appelant croirait à un échec et renverrait l'article en double au prochain lancement.
    try:
        message_cree = json.loads(contenu)
    except ValueError:
        message_cree = None
    if not isinstance(message_cree, dict):
        print("Réponse de Discord illisible : message envoyé, identifiant inconnu.")
        return {"envoye": True}
    return message_cree


def refuse_pour_son_contenu(refus):
    """
    True si Discord a refusé le message lui-même (erreur 400 : carte mal formée, texte
    trop long...). Le renvoyer tel quel serait refusé de nouveau : on passe au suivant.
    Les autres erreurs (429 = trop de requêtes, 5xx = panne, 401/404 = webhook supprimé)
    touchent tous les messages : on s'arrête et on réessaie au lancement suivant.
    """
    return 400 in refus


def identifiant_discord(message, cle):
    """
    Renvoie l'identifiant message[cle] s'il a la forme d'un identifiant Discord
    (des chiffres), sinon None. La réponse vient d'Internet : une clé absente ne
    doit pas faire planter le script après l'envoi, et une valeur bizarre ne doit
    pas finir dans une adresse de l'API (favoris.py y met l'identifiant du salon).
    """
    valeur = message.get(cle)
    if isinstance(valeur, str) and valeur.isascii() and valeur.isdigit() and len(valeur) <= 25:
        return valeur
    return None


def supprimer_sur_discord(url_webhook, message_id):
    """
    Supprime un message envoyé par ce webhook (un webhook a le droit de
    supprimer ses propres messages). Renvoie True si le message n'existe plus.
    Utilisée par favoris.py quand une étoile est retirée.
    """
    requete = urllib.request.Request(
        f"{url_webhook}/messages/{message_id}",
        headers={"User-Agent": USER_AGENT},
        method="DELETE",
    )
    try:
        with urllib.request.urlopen(requete, timeout=30):
            return True
    except urllib.error.HTTPError as erreur:
        if erreur.code == 404:
            return True  # déjà supprimé (par exemple à la main) : c'est bon aussi
        print(f"Erreur Discord {erreur.code} : {lire_erreur(erreur)}")
    except ERREURS_RESEAU as erreur:
        print(f"Discord injoignable : {erreur}")
    return False


# ---------- Programme principal ----------

def main():
    url_webhook = os.environ.get("DISCORD_WEBHOOK_URL")
    if not url_webhook:
        print("Pas de variable DISCORD_WEBHOOK_URL : alertes Discord ignorées.")
        return

    connexion = ouvrir_base()
    articles = lire_articles_a_envoyer(connexion)

    envoyes = 0
    for numero, article in enumerate(articles, start=1):
        if numero > 1:
            time.sleep(PAUSE_ENTRE_MESSAGES)

        carte = creer_carte(article)
        carte["footer"] = {"text": "Réagis avec ⭐ pour l'ajouter à tes favoris"}
        refus = []
        message_envoye = envoyer_sur_discord(url_webhook, {"username": "Veille IA", "embeds": [carte]},
                                             refus)
        if message_envoye is None:
            if refuse_pour_son_contenu(refus):
                # Cet article-là est refusé : avant, on s'arrêtait, et comme il revenait en tête
                # à chaque lancement, il bloquait toutes les alertes suivantes pendant 2 jours
                print(f"Article {article['id']} refusé par Discord : on passe au suivant.")
                continue
            break  # Discord a un problème : on réessaiera au prochain lancement

        # On garde l'identifiant du message et du salon, pour lire les réactions plus tard,
        # et on note l'article comme envoyé pour ne jamais le renvoyer. S'il manque l'un
        # des deux, on ne garde aucun des deux (pas d'étoile possible sur cet article),
        # mais l'article reste noté comme envoyé.
        message_id = identifiant_discord(message_envoye, "id")
        canal_id = identifiant_discord(message_envoye, "channel_id")
        if message_id is None or canal_id is None:
            message_id = canal_id = None
        connexion.execute(
            """
            UPDATE articles
            SET alerte_envoyee = 1, discord_message_id = ?, discord_canal_id = ?
            WHERE id = ?
            """,
            (message_id, canal_id, article["id"]),
        )
        connexion.commit()
        envoyes += 1

    if articles:
        print(f"{envoyes} article(s) envoyé(s) sur Discord.")
    else:
        print("Aucun nouvel article important à envoyer sur Discord.")
    connexion.close()


if __name__ == "__main__":
    main()

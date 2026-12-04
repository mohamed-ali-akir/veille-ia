"""
=============================================================
 FAVORIS : synchroniser les réactions ⭐ de Discord
=============================================================
Sous chaque alerte Discord, je peux réagir avec ⭐ :
l'article devient alors un de mes favoris.

Ce script :
  1. lit les messages récents du salon des alertes,
  2. repère ceux qui ont une réaction ⭐,
  3. met à jour la colonne "favori" de la base
     (ajout si j'ai mis ⭐, retrait si je l'ai enlevée),
  4. recopie les nouveaux favoris dans le salon #favoris,
     et y supprime la copie quand l'étoile est retirée.
Le site affiche ensuite l'onglet "Favoris" (via generer_site.py).

Pourquoi un BOT ? Un webhook sait seulement ÉCRIRE dans un salon.
Pour LIRE les réactions, il faut un bot Discord avec un jeton
secret (DISCORD_BOT_TOKEN). Il n'a que deux droits : voir le
salon et lire l'historique (principe du moindre privilège).

Pour le lancer :  py favoris.py
=============================================================
"""

import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

from alerte_discord import (PAUSE_ENTRE_MESSAGES, creer_carte, envoyer_sur_discord,
                            identifiant_discord, refuse_pour_son_contenu, supprimer_sur_discord)
from base import ouvrir_base
from reseau import ERREURS_RESEAU, lire_reponse


# ---------- Réglages ----------

# L'emoji qui veut dire "favori"
EMOJI_FAVORI = "⭐"

# On regarde les messages des X derniers jours
FENETRE_JOURS = 30

# Sécurité : 10 pages de 100 messages maximum par salon
MAX_PAGES = 10

API_DISCORD = "https://discord.com/api/v10"

# Au plus 20 copies et 20 suppressions dans #favoris par lancement (une pause d'une
# seconde entre deux messages) : le reste attend le lancement suivant
MAX_ACTIONS_FAVORIS = 20

# Valeur notée à la place de l'identifiant d'une copie quand Discord ne l'a pas donné :
# la copie est partie (on ne la renvoie pas), mais on ne pourra pas la supprimer
COPIE_SANS_IDENTIFIANT = "inconnu"

# Discord impose ce format de "User-Agent" pour les bots
USER_AGENT_BOT = "DiscordBot (https://github.com/mohamed-ali-akir/veille-ia, 1.0)"


# ---------- Fonctions ----------

def lire_messages(canal_id, jeton):
    """
    Lit les messages du salon, du plus récent au plus ancien, page par page
    (100 messages par page), jusqu'à dépasser FENETRE_JOURS.
    """
    limite = datetime.now(timezone.utc) - timedelta(days=FENETRE_JOURS)
    messages = []
    avant = None  # identifiant du dernier message lu (pour demander la page suivante)

    for _ in range(MAX_PAGES):
        url = f"{API_DISCORD}/channels/{canal_id}/messages?limit=100"
        if avant:
            url += f"&before={avant}"
        requete = urllib.request.Request(url, headers={
            "Authorization": f"Bot {jeton}",
            "User-Agent": USER_AGENT_BOT,
        })
        with urllib.request.urlopen(requete, timeout=30) as reponse:
            page = json.loads(lire_reponse(reponse))
        # La page vient d'Internet : si ce n'est pas une liste, on ne peut rien en tirer
        # (avant, une réponse bizarre faisait planter le script au milieu de la boucle)
        if not isinstance(page, list):
            raise ValueError("page de messages Discord illisible")

        for message in page:
            date = date_du_message(message)
            if date is None:
                continue  # message incomplet : on l'ignore
            if date < limite:
                return messages  # trop ancien : on s'arrête là
            messages.append(message)

        if len(page) < 100:
            break  # dernière page
        # L'identifiant finit dans l'adresse de la page suivante : chiffres seulement
        avant = identifiant_discord(page[-1], "id") if isinstance(page[-1], dict) else None
        if avant is None:
            break

    return messages


def date_du_message(message):
    """
    Renvoie la date d'un message Discord, ou None s'il n'a pas la forme attendue
    (pas un objet, identifiant absent, date absente ou illisible, date sans fuseau).
    """
    if not isinstance(message, dict) or identifiant_discord(message, "id") is None:
        return None
    try:
        date = datetime.fromisoformat(message.get("timestamp"))
    except (TypeError, ValueError):
        return None
    if date.tzinfo is None:
        return None  # comparer une date sans fuseau à une date avec fuseau plante
    return date


def a_une_etoile(message):
    """Renvoie True si le message a au moins une réaction ⭐."""
    reactions = message.get("reactions")
    if not isinstance(reactions, list):
        return False
    for reaction in reactions:
        if not isinstance(reaction, dict) or not isinstance(reaction.get("emoji"), dict):
            continue  # réaction incomplète : on l'ignore
        nombre = reaction.get("count")
        if (reaction["emoji"].get("name") == EMOJI_FAVORI
                and isinstance(nombre, int) and not isinstance(nombre, bool) and nombre > 0):
            return True
    return False


def calculer_changements(messages, favori_par_message):
    """
    Compare les réactions Discord avec la base.
    favori_par_message : {identifiant du message: 0 ou 1} pour les articles envoyés.
    Renvoie deux listes d'identifiants de messages : (ajouts, retraits).
    """
    ajouts = []
    retraits = []
    for message in messages:
        if message["id"] not in favori_par_message:
            continue  # message qui n'est pas une alerte d'article (ex : synthèse)
        etoile = a_une_etoile(message)
        deja_favori = favori_par_message[message["id"]] == 1
        if etoile and not deja_favori:
            ajouts.append(message["id"])
        elif not etoile and deja_favori:
            retraits.append(message["id"])
    return ajouts, retraits


# ---------- Programme principal ----------

def main():
    jeton = os.environ.get("DISCORD_BOT_TOKEN")
    if not jeton:
        print("Pas de variable DISCORD_BOT_TOKEN : favoris Discord ignorés.")
        return

    connexion = ouvrir_base()
    lignes = connexion.execute(
        "SELECT discord_message_id, discord_canal_id, favori FROM articles "
        "WHERE discord_message_id IS NOT NULL"
    ).fetchall()
    favori_par_message = {ligne["discord_message_id"]: ligne["favori"] for ligne in lignes}
    canaux = {ligne["discord_canal_id"] for ligne in lignes}  # set = sans doublon

    ajouts = []
    retraits = []
    for canal_id in canaux:
        try:
            messages = lire_messages(canal_id, jeton)
        except urllib.error.HTTPError as erreur:
            if erreur.code == 404:
                # Salon supprimé (par exemple un ancien salon des alertes) : avant, on s'arrêtait
                # là, et les favoris des autres salons n'étaient plus jamais lus
                print(f"Salon {canal_id} introuvable sur Discord : ignoré.")
                continue
            if erreur.code in (401, 403):
                # 401 = jeton invalide ; 403 = le bot n'a pas accès au salon
                print(f"Erreur Discord {erreur.code} : vérifie le jeton du bot "
                      "et qu'il a bien accès au salon des alertes.")
            else:
                # 429 = trop de requêtes, 5xx = panne de Discord : passager
                print(f"Erreur Discord {erreur.code} : on réessaiera au prochain lancement.")
            connexion.close()
            return
        except ERREURS_RESEAU as erreur:
            print(f"Discord injoignable : {erreur}")
            connexion.close()
            return
        except ValueError as erreur:
            # Réponse qui n'est pas du JSON (ou pas de l'UTF-8), ou pas une liste
            print(f"Réponse de Discord illisible ({erreur}) : on réessaiera au prochain lancement.")
            connexion.close()
            return
        nouveaux, enleves = calculer_changements(messages, favori_par_message)
        ajouts += nouveaux
        retraits += enleves

    # La base suit les étoiles, même si Discord refuse ensuite la copie dans #favoris :
    # le site montre toujours les vrais favoris.
    for message_id in ajouts:
        connexion.execute("UPDATE articles SET favori = 1 WHERE discord_message_id = ?", (message_id,))
    for message_id in retraits:
        connexion.execute("UPDATE articles SET favori = 0 WHERE discord_message_id = ?", (message_id,))
    connexion.commit()

    # Salon #favoris : on y recopie les favoris et on y supprime les anciens
    url_favoris = os.environ.get("DISCORD_WEBHOOK_FAVORIS")
    if url_favoris:
        synchroniser_salon_favoris(connexion, url_favoris)

    total = connexion.execute("SELECT COUNT(*) FROM articles WHERE favori = 1").fetchone()[0]
    print(f"Favoris : {len(ajouts)} ajouté(s), {len(retraits)} retiré(s), {total} au total.")
    connexion.close()


def synchroniser_salon_favoris(connexion, url_favoris):
    """
    Met le salon #favoris d'accord avec la base, en partant de ce qu'elle contient
    (et non des seuls changements du jour) : une copie ou une suppression qui a échoué
    est donc refaite au lancement suivant, au lieu d'être oubliée.
      - favori sans copie connue -> on envoie la copie ;
      - copie connue d'un article qui n'est plus favori -> on la supprime.
    Si Discord refuse, on s'arrête là : le reste attendra le lancement suivant.
    """
    a_copier = connexion.execute(
        "SELECT discord_message_id, titre, url, source, tags, resume, note FROM articles "
        "WHERE favori = 1 AND discord_favori_message_id IS NULL "
        "ORDER BY id LIMIT ?", (MAX_ACTIONS_FAVORIS,)
    ).fetchall()
    for article in a_copier:
        refus = []
        copie = envoyer_sur_discord(url_favoris, {"username": "Veille IA", "embeds": [creer_carte(article)]},
                                    refus)
        if copie is None:
            if refuse_pour_son_contenu(refus):
                # Cette carte-là est refusée (erreur 400) : avant, on s'arrêtait, et comme elle
                # revenait en tête à chaque lancement, elle bloquait pour toujours les autres
                # copies et toutes les suppressions. On passe au favori suivant.
                continue
            return  # Discord a refusé : la copie sera retentée au prochain lancement
        # On garde l'identifiant de la copie, pour pouvoir la supprimer plus tard. S'il manque
        # dans la réponse, la copie est quand même partie : on le note, pour ne pas la renvoyer.
        connexion.execute(
            "UPDATE articles SET discord_favori_message_id = ? WHERE discord_message_id = ?",
            (identifiant_discord(copie, "id") or COPIE_SANS_IDENTIFIANT, article["discord_message_id"]),
        )
        # On enregistre après chaque copie : si le script plante à la suivante, celle-ci
        # reste connue (sinon elle serait renvoyée en double)
        connexion.commit()
        time.sleep(PAUSE_ENTRE_MESSAGES)

    a_supprimer = connexion.execute(
        "SELECT discord_message_id, discord_favori_message_id FROM articles "
        "WHERE favori = 0 AND discord_favori_message_id IS NOT NULL "
        "ORDER BY id LIMIT ?", (MAX_ACTIONS_FAVORIS,)
    ).fetchall()
    for article in a_supprimer:
        copie_id = article["discord_favori_message_id"]
        # Copie partie sans identifiant : impossible de la retrouver, on l'oublie
        if copie_id != COPIE_SANS_IDENTIFIANT:
            if not supprimer_sur_discord(url_favoris, copie_id):
                return  # Discord a refusé : la suppression sera retentée au prochain lancement
            time.sleep(PAUSE_ENTRE_MESSAGES)
        connexion.execute(
            "UPDATE articles SET discord_favori_message_id = NULL WHERE discord_message_id = ?",
            (article["discord_message_id"],),
        )
        connexion.commit()  # même raison : une suppression faite n'est jamais perdue


if __name__ == "__main__":
    main()

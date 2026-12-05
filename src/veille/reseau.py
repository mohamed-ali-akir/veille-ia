"""
=============================================================
 MODULE PARTAGÉ : les erreurs réseau
=============================================================
Sur Internet, une requête peut échouer de plein de façons :
site injoignable, délai dépassé, connexion coupée en plein
milieu, réponse tronquée... Python les range dans des
familles différentes : si on en oublie une, le script plante
et toute la veille s'arrête.

Ce module les regroupe à UN SEUL endroit, et sait refaire
une requête quand l'erreur est passagère.
=============================================================
"""

import http.client
import json
import time
import urllib.error
import urllib.request

# Toutes les erreurs réseau "normales" :
#   - OSError regroupe URLError (site injoignable), HTTPError (code 4xx/5xx),
#     TimeoutError et ConnectionResetError (connexion coupée) ;
#   - http.client.HTTPException regroupe IncompleteRead (réponse tronquée)
#     et les réponses mal formées, qui ne sont PAS des OSError.
ERREURS_RESEAU = (OSError, http.client.HTTPException)

# Nombre d'essais pour une requête, et pause avant le 2e essai (doublée ensuite)
NOMBRE_ESSAIS = 3
PAUSE_INITIALE = 2

# Taille maximum d'une réponse : 5 Mo. Le plus gros flux RSS suivi fait environ 2 Mo,
# une réponse de l'IA ou de Discord quelques kilo-octets. Sans limite, un site piraté
# ou en panne pourrait envoyer des gigaoctets et remplir toute la mémoire.
TAILLE_MAX_REPONSE = 5 * 1024 * 1024


class ReponseTropGrosse(OSError):
    """
    La réponse dépasse TAILLE_MAX_REPONSE.
    C'est une OSError : elle fait donc partie de ERREURS_RESEAU, et tous les
    scripts la traitent déjà comme une panne réseau (ils ne plantent pas).
    """


def lire_reponse(reponse):
    """Lit le contenu d'une réponse HTTP, sans jamais dépasser TAILLE_MAX_REPONSE."""
    # On demande 1 octet de plus que la limite : si on le reçoit, la réponse est trop grosse
    contenu = reponse.read(TAILLE_MAX_REPONSE + 1)
    if len(contenu) > TAILLE_MAX_REPONSE:
        raise ReponseTropGrosse(f"réponse de plus de {TAILLE_MAX_REPONSE // (1024 * 1024)} Mo")
    return contenu


def est_passagere(erreur):
    """
    Renvoie True si l'erreur vaut la peine de réessayer : panne du serveur (5xx)
    ou problème de connexion. Une erreur 4xx (requête refusée, quota 429...)
    ne s'arrangera pas en réessayant tout de suite, une réponse trop grosse non plus.
    """
    if isinstance(erreur, urllib.error.HTTPError):
        return erreur.code >= 500
    if isinstance(erreur, ReponseTropGrosse):
        return False
    return isinstance(erreur, ERREURS_RESEAU)


def lire_json(requete, timeout, attendre=time.sleep):
    """
    Envoie la requête et renvoie la réponse JSON décodée.
    Réessaie jusqu'à NOMBRE_ESSAIS fois si l'erreur est passagère,
    sinon laisse remonter l'erreur à l'appelant.
    """
    pause = PAUSE_INITIALE
    for essai in range(1, NOMBRE_ESSAIS + 1):
        try:
            with urllib.request.urlopen(requete, timeout=timeout) as reponse:
                return json.loads(lire_reponse(reponse))
        except ERREURS_RESEAU as erreur:
            if essai == NOMBRE_ESSAIS or not est_passagere(erreur):
                raise
            print(f"  Erreur passagère ({erreur}), nouvel essai dans {pause} s...")
            attendre(pause)
            pause *= 2

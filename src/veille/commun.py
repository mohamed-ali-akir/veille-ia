"""
=============================================================
 MODULE PARTAGÉ : ce qui sert à plusieurs scripts
=============================================================
L'adresse du site, la "carte d'identité" du programme et
l'affichage d'une note en étoiles sont utilisés par plusieurs
scripts. Ils sont écrits ici UNE seule fois : avant, ils
étaient recopiés dans chaque fichier, et pour en changer un
il fallait penser à le modifier partout.
=============================================================
"""

from pathlib import Path

# Racine du dépôt (src/veille/commun.py, trois niveaux plus haut). La base (data/),
# les réglages (sources.yml, mots_cles.yml) et le site (docs/) y restent, hors du paquet.
RACINE = Path(__file__).resolve().parents[2]

# Adresse du site, ajoutée dans les messages Discord et dans le flux RSS
URL_SITE = "https://mohamed-ali-akir.github.io/veille-ia/"

# "Carte d'identité" envoyée aux sites. Certains sites, comme Reddit ou Discord,
# refusent les programmes qui ne se présentent pas.
USER_AGENT = "VeilleIA/1.0 (projet etudiant BTS SIO)"


def etoiles(note):
    """Transforme une note en étoiles : 4 -> "★★★★☆"."""
    return "★" * note + "☆" * (5 - note)


def adresse_pour_lien(url):
    """
    Prépare une adresse pour un lien Markdown [texte](adresse) (Discord, synthèse) :
    les parenthèses et les espaces sont encodés, sinon une ")" fermerait le lien trop tôt.
    """
    return url.replace("(", "%28").replace(")", "%29").replace(" ", "%20")

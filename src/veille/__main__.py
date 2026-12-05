"""
=============================================================
 POINT D'ENTRÉE UNIQUE : python -m veille <commande>
=============================================================
Chaque commande lance la fonction main() d'un module du paquet.
Exemples :
    py -m veille collecte
    py -m veille essentiel --forcer
    py -m veille chercher agent

Le module n'est importé qu'au moment de le lancer : la commande
favoris, par exemple, n'a besoin que des bibliothèques intégrées
à Python, sans feedparser ni PyYAML.
=============================================================
"""

import importlib
import sys

# Commande -> (module du paquet, description affichée par l'aide).
# Seuls ces noms sont acceptés : ce qui est tapé ne choisit jamais un module librement.
COMMANDES = {
    "collecte": ("collecte", "étape 1 : récupérer les articles des flux RSS"),
    "tri": ("tri", "étape 2 : filtrer par mots-clés, puis analyse par l'IA"),
    "essentiel": ("essentiel", "l'essentiel de la semaine (--forcer : tout de suite)"),
    "site": ("generer_site", "étape 3 : écrire docs/articles.json et docs/flux.xml"),
    "alertes": ("alerte_discord", "envoyer les articles 4-5★ sur Discord"),
    "favoris": ("favoris", "synchroniser les favoris (réactions ⭐ sur Discord)"),
    "chercher": ("chercher", "chercher un article en ligne de commande [mot]"),
    "synthese": ("synthese", "brouillon de la synthèse du mois [AAAA-MM]"),
    "export": ("export", "exporter les articles en JSON et CSV [dossier]"),
}


def aide():
    """Texte d'aide : la liste des commandes."""
    lignes = ["Usage : python -m veille <commande> [arguments]", "", "Commandes :"]
    lignes += [f"  {nom:<10} {description}" for nom, (_, description) in COMMANDES.items()]
    return "\n".join(lignes)


def main(arguments=None):
    """Lance la commande demandée. Renvoie le code de sortie (0 = tout va bien)."""
    if arguments is None:
        arguments = sys.argv[1:]

    if not arguments or arguments[0] in ("-h", "--help", "--aide"):
        print(aide())
        return 0 if arguments else 2

    commande, *reste = arguments
    if commande not in COMMANDES:
        print(f"Commande inconnue : {commande!r}\n\n{aide()}", file=sys.stderr)
        return 2

    module = importlib.import_module(f"veille.{COMMANDES[commande][0]}")
    # Les scripts lisent leurs arguments dans sys.argv (--forcer, mot cherché, mois) :
    # on leur donne la même liste qu'avant, sans le nom de la commande.
    sys.argv = [f"veille {commande}", *reste]
    module.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())

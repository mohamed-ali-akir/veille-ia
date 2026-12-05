"""
=============================================================
 MODULE PARTAGÉ : la base de données SQLite
=============================================================
Tous les scripts du projet (collecte, tri, generer_site,
alerte_discord, chercher) ouvrent la base avec la fonction
ouvrir_base() de ce fichier.

Avantage : la structure de la table "articles" n'est écrite
qu'à UN SEUL endroit. Si on ajoute une colonne, on la
modifie ici et tous les scripts en profitent.
=============================================================
"""

import re
import sqlite3
from pathlib import Path

from .commun import RACINE

# Fichier de la base de données (créé automatiquement)
FICHIER_BDD = RACINE / "data" / "veille.db"

# Seuls types acceptés quand la migration ajoute une colonne (voir ajouter_colonne_si_absente)
TYPES_AUTORISES = ("TEXT", "INTEGER NOT NULL DEFAULT 0", "INTEGER NOT NULL DEFAULT 1")


def ouvrir_base(fichier=FICHIER_BDD):
    """
    Ouvre la base (et la crée si besoin), puis renvoie la connexion.
    Les scripts n'indiquent pas de fichier : ils ouvrent tous data/veille.db.
    Les tests donnent ":memory:" : une base vide, en mémoire, effacée à la fin du test.
    """
    # Crée le dossier "data" s'il n'existe pas
    Path(fichier).parent.mkdir(exist_ok=True)

    connexion = sqlite3.connect(fichier)

    # Permet d'écrire article["titre"] au lieu de article[1]
    connexion.row_factory = sqlite3.Row

    connexion.execute("""
        CREATE TABLE IF NOT EXISTS articles (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            titre            TEXT NOT NULL,
            url              TEXT NOT NULL UNIQUE,  -- UNIQUE = pas de doublon
            source           TEXT NOT NULL,
            categorie        TEXT,
            date_publication TEXT,
            date_collecte    TEXT NOT NULL,
            description      TEXT,

            -- Colonnes remplies par tri.py (étape 2)
            mots_cles        TEXT,     -- NULL = pas encore filtré, '' = hors sujet
            tags             TEXT,     -- tags choisis par l'IA, séparés par ", "
            resume           TEXT,     -- résumé en français écrit par l'IA
            note             INTEGER,  -- 0 = hors sujet, 1 à 5 = pertinence
            justification    TEXT,     -- une phrase de l'IA : "pourquoi cette note ?"
            essais_ia        INTEGER NOT NULL DEFAULT 0,  -- réponses inutilisables de l'IA

            -- Colonnes remplies par alerte_discord.py
            alerte_envoyee   INTEGER NOT NULL DEFAULT 0,  -- 1 = déjà envoyé sur Discord
            discord_message_id TEXT,   -- identifiant du message Discord de l'alerte
            discord_canal_id   TEXT,   -- identifiant du salon où il a été envoyé

            -- Colonnes remplies par favoris.py
            favori           INTEGER NOT NULL DEFAULT 0,  -- 1 = réaction ⭐ sur Discord
            discord_favori_message_id TEXT  -- copie de l'article dans le salon #favoris
        )
    """)

    # Synthèses "L'essentiel de la semaine" (remplie par essentiel.py)
    connexion.execute("""
        CREATE TABLE IF NOT EXISTS essentiels (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            date_creation TEXT NOT NULL,
            debut         TEXT NOT NULL,  -- début de la période résumée
            fin           TEXT NOT NULL,  -- fin de la période résumée
            introduction  TEXT NOT NULL,  -- la grande tendance de la semaine
            points        TEXT NOT NULL,  -- les points clés, au format JSON
            envoyee_discord INTEGER NOT NULL DEFAULT 1  -- 0 = envoi sur Discord à refaire
        )
    """)

    # Étiquettes du dernier téléchargement de chaque flux RSS (remplie par collecte.py).
    # Au téléchargement suivant, le site peut répondre "rien de nouveau" sans renvoyer
    # tout le flux. Une table à part : les bases existantes la reçoivent telle quelle
    # à la première ouverture, sans toucher à la table "articles".
    connexion.execute("""
        CREATE TABLE IF NOT EXISTS cache_flux (
            url           TEXT PRIMARY KEY,  -- adresse du flux (sources.yml)
            etag          TEXT,  -- en-tête "ETag" : empreinte du flux donnée par le site
            last_modified TEXT   -- en-tête "Last-Modified" : date de dernière modification
        )
    """)

    # MIGRATION : "CREATE TABLE IF NOT EXISTS" ne modifie pas une table qui
    # existe déjà. Les colonnes ajoutées après coup doivent donc être
    # ajoutées à la main dans les bases existantes, avec ALTER TABLE.
    ajouter_colonne_si_absente(connexion, "articles", "justification", "TEXT")
    ajouter_colonne_si_absente(connexion, "articles", "discord_message_id", "TEXT")
    ajouter_colonne_si_absente(connexion, "articles", "discord_canal_id", "TEXT")
    ajouter_colonne_si_absente(connexion, "articles", "favori", "INTEGER NOT NULL DEFAULT 0")
    ajouter_colonne_si_absente(connexion, "articles", "discord_favori_message_id", "TEXT")
    ajouter_colonne_si_absente(connexion, "articles", "essais_ia", "INTEGER NOT NULL DEFAULT 0")
    # Valeur 1 par défaut : les synthèses déjà en base sont considérées comme envoyées,
    # pour qu'aucune ancienne synthèse ne reparte sur Discord à l'ajout de la colonne
    ajouter_colonne_si_absente(connexion, "essentiels", "envoyee_discord", "INTEGER NOT NULL DEFAULT 1")

    # INDEX : comme l'index à la fin d'un livre, il permet à SQLite de trouver des
    # lignes sans relire toute la table. On en crée un pour les colonnes qui servent
    # à chercher : la note (site, alertes, synthèse), l'identifiant du message
    # Discord (favoris.py retrouve l'article de chaque message), et le couple
    # source + titre (collecte.py repère un article republié à une autre adresse).
    # "IF NOT EXISTS" : les bases existantes le reçoivent à la première ouverture,
    # ensuite cette ligne ne fait plus rien.
    connexion.execute(
        "CREATE INDEX IF NOT EXISTS index_articles_note ON articles (note)")
    connexion.execute(
        "CREATE INDEX IF NOT EXISTS index_articles_message_discord "
        "ON articles (discord_message_id)")
    connexion.execute(
        "CREATE INDEX IF NOT EXISTS index_articles_source_titre ON articles (source, titre)")

    connexion.commit()
    return connexion


def ajouter_colonne_si_absente(connexion, table, colonne, type_sql):
    """Ajoute une colonne à une table, seulement si elle n'existe pas encore."""
    # Un nom de table ou de colonne ne peut pas être passé avec "?" comme une valeur :
    # il est collé dans le texte de la requête. Ces noms sont écrits dans le code
    # ci-dessus, mais on vérifie quand même leur forme (lettres minuscules, chiffres
    # et "_") : même si un jour un nom venait d'ailleurs, il ne pourrait pas
    # glisser du SQL dans la requête (injection SQL).
    for nom in (table, colonne):
        if not re.fullmatch("[a-z_][a-z0-9_]*", nom):
            raise ValueError(f"Nom de table ou de colonne refusé : {nom!r}")
    if type_sql not in TYPES_AUTORISES:
        raise ValueError(f"Type de colonne refusé : {type_sql!r}")

    # PRAGMA table_info renvoie une ligne par colonne de la table
    colonnes = [ligne["name"] for ligne in connexion.execute(f"PRAGMA table_info({table})")]
    if colonne not in colonnes:
        connexion.execute(f"ALTER TABLE {table} ADD COLUMN {colonne} {type_sql}")
        print(f"Base mise à jour : colonne '{colonne}' ajoutée à la table '{table}'.")

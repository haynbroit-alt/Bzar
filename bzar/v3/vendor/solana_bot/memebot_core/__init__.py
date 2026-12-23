"""memebot_core : modules à frontières nettes, typés (mypy) et testés.

sources   (health.py)    : lecture des données externes, compteurs, panne = refus visible
signals   (signals.py)   : caractéristiques -> score -> porte d'entrée (fonctions pures)
risk      (../guard.py)  : bornes dures, autorisation datée, disjoncteurs, audit chaîné
execution (jupiter.py)   : construction des requêtes de vente/achat, simulation de transaction
exits     (exits.py)     : décision de sortie (fonction pure)
temoin    (temoin.py)    : jeton témoin tiré au sort + juge exact
reporting (slog.py, ../dash_push.py) : journaux structurés, tableau de bord
replay    (replay.py)    : rejeu déterministe de données enregistrées dans toute la chaîne de décision
"""

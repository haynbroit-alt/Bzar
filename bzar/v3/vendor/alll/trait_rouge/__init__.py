"""Trait Rouge : radar des changements silencieux dans les CGU, CGV et brochures tarifaires publiques.

Second produit sur le même noyau que l'Atlas (``socle/``) : capture → normalisation → différence ligne à ligne →
filtre de bruit → preuve JSON (SHA-256) ancrée par OpenTimestamps. Aucune opinion : seulement l'ancien texte
officiel, le nouveau, l'URL, l'horodatage et les empreintes.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

DOSSIER = Path(__file__).parent
CIBLES = DOSSIER / "cibles.json"
DONNEES = Path(os.environ.get("TRAIT_ROUGE_DONNEES") or DOSSIER / "donnees")


def cibles() -> list[dict[str, Any]]:
    return list(json.loads(CIBLES.read_text(encoding="utf-8"))["cibles"])

"""Motifs sensibles (Python). Les mêmes motifs, lus dans motifs.json, servent le scanner du navigateur.

Chaque trouvaille est une ligne du texte capturé, citée mot pour mot, avec son numéro : aucune interprétation.
« Non mentionné » veut dire : absent du document capturé, et rien de plus (il peut figurer dans un autre document).
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

FICHIER = Path(__file__).parent / "motifs.json"
CITATION_MAX = 240
CITATIONS_PAR_FAMILLE = 3
LONGUEUR_MAX = 5000  # une ligne plus longue n'est analysée que sur ses 5000 premiers caractères (Python et navigateur)


@dataclass(frozen=True)
class Famille:
    id: str
    libelle: str
    regex: re.Pattern[str]


def familles() -> list[Famille]:
    donnees = json.loads(FICHIER.read_text(encoding="utf-8"))
    return [
        Famille(f["id"], f["libelle"], re.compile("|".join(f"(?:{m})" for m in f["motifs"]), re.IGNORECASE))
        for f in donnees["familles"]
    ]


def fenetre(texte: str, debut: int, fin: int) -> tuple[str, int, int]:
    """Extrait d'au plus CITATION_MAX caractères qui contient la trouvaille ; « … » aux bords coupés."""
    if len(texte) <= CITATION_MAX:
        return texte, debut, fin
    depart = max(0, min(debut - 60, len(texte) - CITATION_MAX))
    arriere = depart + CITATION_MAX
    avant, apres = ("…" if depart > 0 else ""), ("…" if arriere < len(texte) else "")
    decal = len(avant) - depart
    return avant + texte[depart:arriere] + apres, debut + decal, min(fin + decal, len(avant) + arriere - depart)


def analyser(lignes: list[str]) -> dict[str, dict[str, Any]]:
    """Par famille : nombre de lignes concernées et premières citations (numéro, extrait exact, position)."""
    resultat: dict[str, dict[str, Any]] = {}
    for fam in familles():
        trouvees = []
        for i, x in enumerate(lignes):
            m = fam.regex.search(x[:LONGUEUR_MAX])
            if m:
                trouvees.append((i + 1, x, m.start(), m.end()))
        citations = []
        for n, t, d, f in trouvees[:CITATIONS_PAR_FAMILLE]:
            texte, debut, fin = fenetre(t, d, f)
            citations.append({"ligne": n, "texte": texte, "debut": debut, "fin": fin})
        resultat[fam.id] = {"libelle": fam.libelle, "lignes": len(trouvees), "citations": citations}
    return resultat


def familles_touchees(lignes: list[str]) -> list[str]:
    """Identifiants des familles dont au moins une ligne correspond."""
    return [fam.id for fam in familles() if any(fam.regex.search(x) for x in lignes)]


def familles_modifiees(ancien: list[str], nouveau: list[str], neutre: Callable[[str], str] = str) -> list[str]:
    """Familles dont les lignes concernées diffèrent entre l'ancien et le nouveau texte (``neutre`` retire ce qui ne
    compte pas, comme un numéro d'article) : une clause répétée à l'identique n'est pas une clause modifiée."""
    return [
        fam.id
        for fam in familles()
        if sorted(neutre(x) for x in ancien if fam.regex.search(x))
        != sorted(neutre(x) for x in nouveau if fam.regex.search(x))
    ]

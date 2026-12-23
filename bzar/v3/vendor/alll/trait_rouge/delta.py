"""Delta chiffré exact entre l'ancien et le nouveau texte, et score d'impact (0 à 100) d'un changement.

Les nombres viennent des deux textes officiels, tels qu'écrits ; seule la différence est calculée (``Decimal``,
jamais de virgule flottante). Un nombre absent de l'ancien texte n'est jamais présenté comme « 0 » : il est « absent ».
"""

from __future__ import annotations

import difflib
import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from . import motifs

_ESP = r"[ \u00a0\u202f]"  # espace, insécable, insécable fine
_FIN_MOT = r"(?![A-Za-zÀ-ÿ])"
_NOMBRE = (
    rf"(?<![\d,.])(?P<n>\d{{1,3}}(?:{_ESP}\d{{3}}){{1,8}}(?:,\d{{1,12}})?|\d{{1,30}}(?:[,.]\d{{1,12}})?)"
    rf"(?P<u>(?:{_ESP}?(?:€|euros?{_FIN_MOT}|%|cts?{_FIN_MOT}|centimes?{_FIN_MOT})"
    rf"(?:{_ESP}?(?:TTC|HT))?(?:{_ESP}?(?:/|par ){_ESP}?[a-zéû]+)?)?)"
)
_JETON = re.compile(_NOMBRE, re.IGNORECASE)
UNITES_FORTES = ("€", "euro", "%", "ct", "centime")
SEUIL_SIGNAL = 30  # au-dessous : « journal » (écrit, publié, mais pas mis en avant)


_MOIS = "janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|septembre|octobre|novembre|décembre|decembre"
_DATE = re.compile(
    rf"\b\d{{1,2}}[/.-]\d{{1,2}}[/.-]\d{{2,4}}\b|\b\d{{4}}-\d{{2}}-\d{{2}}\b|\b\d{{1,2}}(?:er)? (?:{_MOIS}) \d{{4}}\b|"
    rf"\b(?:{_MOIS}) \d{{4}}\b",
    re.IGNORECASE,
)


# Numéros d'articles, de paragraphes et capital social : des nombres qui ne sont ni un prix ni une durée.
_NUMEROTATION = re.compile(
    r"^[\s#*\\|>_-]*\d+(?:\.\d+)+(?=[\s*.)]*\s+\S)|^[\s#*\\|>_-]*\d+[.)](?=\s+[A-Za-zÀ-ÿ])|"
    r"(?:\b(?:articles?|sections?|paragraphes?|alinéas?|chapitres?)\s+|§\s*)\d+(?:\.\d+)*|\b\d+(?:\.\d+){2,}\b|"
    r"\bcapital(?: social)?(?: de)?\s+[\d\s.,\u00a0\u202f]+(?:€|euros?)?",
    re.IGNORECASE,
)
_DUREE = re.compile(r"\(?(\d{1,4})\)?\s*(jours?|mois|ans?|semaines?|heures?)\b", re.IGNORECASE)


def _sans_numerotation(ligne: str) -> str:
    return " ".join(_NUMEROTATION.sub(" ", ligne).split())


def durees(lignes: list[str]) -> list[tuple[int, str]]:
    """Durées écrites (14 jours, 5 ans, 18 ans) : le délai de rétractation ou l'âge requis sont des obligations."""
    return sorted((int(m.group(1)), m.group(2).lower().rstrip("s")) for x in lignes for m in _DUREE.finditer(x))


def jetons(lignes: list[str]) -> list[tuple[Decimal, str, str]]:
    """(valeur, unité telle qu'écrite, texte exact) pour chaque nombre des lignes.

    Une date n'est pas un montant, ni une année seule (1900 à 2100, sans unité) : elles sont ignorées.
    """
    sortie = []
    for brute in lignes:
        ligne = _NUMEROTATION.sub(" ", _DATE.sub(" ", brute))
        for m in _JETON.finditer(ligne):
            if not m.group("u").strip() and re.fullmatch(r"(19|20)\d\d", m.group("n")):
                continue
            brut = re.sub(r"[   ]", "", m.group("n")).replace(",", ".")
            sortie.append((Decimal(brut), m.group("u").strip(), m.group(0).strip()))
    return sortie


def formater(valeur: Decimal, signe: bool = False, decimales: int | None = None) -> str:
    """Nombre à la française (espace des milliers, virgule). ``decimales`` conserve les zéros écrits (4,50)."""
    texte = f"{valeur:.{decimales}f}" if decimales is not None else f"{valeur:f}"
    if decimales is None and "." in texte:
        texte = texte.rstrip("0").rstrip(".")
    negatif = texte.startswith("-")
    entier, _, dec = texte.lstrip("-").partition(".")
    sortie = f"{int(entier):,}".replace(",", " ") + (f",{dec}" if dec else "")
    return ("-" if negatif else "+" if signe and valeur > 0 else "") + sortie


def _decimales(*valeurs: Decimal) -> int:
    return max(max(-int(v.as_tuple().exponent) for v in valeurs), 0)


Jeton = tuple[Decimal, str, str]
MAX_JETONS = 1000  # au-delà, l'alignement des nombres serait quadratique : seuls les 1000 premiers sont comparés
VERSION = 3  # à augmenter à chaque changement des règles de ce module : scellé dans chaque preuve


def cle_unite(unite: str) -> str:
    """Unité comparable : « euros » = « € », « par mois » = « /mois » ; TTC et HT ne comptent pas."""
    u = re.sub(r"[\u00a0\u202f]", " ", unite.lower())
    u = re.sub(r"\b(ttc|ht)\b", "", u)
    u = re.sub(r"euros?(?![a-zà-ÿ])", "€", u)
    u = re.sub(r"\s*(/|par )\s*", "/", u)
    return re.sub(r"\s+", "", u)


def paires(ancien: list[str], nouveau: list[str]) -> list[tuple[Jeton | None, Jeton | None]]:
    """Nombres qui changent : (avant, après), l'un des deux pouvant manquer.

    Dans un bloc modifié, un nombre n'est associé qu'à un nombre de même unité (« € par mois » avec « € par mois ») :
    « 2 € par mois → 24 € par an » n'est jamais un écart, mais un nombre qui disparaît et un qui apparaît.
    « 10 euros » et « 10 € » sont le même montant.
    """
    a, n = jetons(ancien)[:MAX_JETONS], jetons(nouveau)[:MAX_JETONS]
    cles_a = [(x[0], cle_unite(x[1])) for x in a]
    cles_n = [(x[0], cle_unite(x[1])) for x in n]
    sortie: list[tuple[Jeton | None, Jeton | None]] = []
    for code, a1, a2, n1, n2 in difflib.SequenceMatcher(None, cles_a, cles_n, autojunk=False).get_opcodes():
        if code == "equal":
            continue
        droite = list(n[n1:n2])
        for x in a[a1:a2]:
            ami = next((y for y in droite if cle_unite(y[1]) == cle_unite(x[1])), None)
            if ami is not None:
                droite.remove(ami)
            sortie.append((x, ami))
        sortie.extend((None, y) for y in droite)
    return sortie


def delta(ancien: list[str], nouveau: list[str]) -> list[dict[str, Any]]:
    """Nombres qui changent, avec l'écart et le pourcentage calculés en ``Decimal``.

    Un nombre sans équivalent est « absent → valeur » (ajout) ou « valeur → absent » (suppression), jamais « 0 » :
    seul un « 0 » écrit dans l'ancien texte est présenté comme 0.
    """
    sortie = []
    for x, y in paires(ancien, nouveau):
        ref = y or x
        assert ref is not None
        fiche: dict[str, Any] = {"avant": x[2] if x else "absent", "apres": y[2] if y else "absent", "unite": ref[1]}
        if x and y and x[0] != y[0]:
            ecart = y[0] - x[0]
            fiche["ecart"] = formater(ecart, signe=True, decimales=_decimales(x[0], y[0]))
            if x[0] != 0:
                try:
                    relatif = (ecart * 100 / x[0]).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
                except InvalidOperation:  # écart démesuré : jamais de pourcentage inventé
                    relatif = Decimal(0)
                if relatif != 0:  # un écart négligeable n'est pas affiché « -0 % »
                    fiche["relatif"] = formater(relatif, signe=True) + " %"
        sortie.append(fiche)
    return sortie


BASCULES = frozenset(
    [
        "sans",
        "avec",
        "hors",
        "gratuit",
        "gratuite",
        "gratuits",
        "gratuites",
        "gratuitement",
        "payant",
        "payante",
        "payants",
        "obligatoire",
        "obligatoires",
        "facultatif",
        "facultative",
        "automatique",
        "automatiquement",
        "manuellement",
        "illimité",
        "illimitée",
        "limité",
        "limitée",
        "jamais",
        "toujours",
        "immédiat",
        "immédiate",
        "différé",
        "différée",
    ]
)
_MOT = re.compile(r"[a-zà-ÿ]+", re.IGNORECASE)


def bascules(ancien: list[str], nouveau: list[str]) -> list[dict[str, str]]:
    """Mots qui renversent le sens d'une clause (sans → avec, gratuit → payant) : ceux qui disparaissent, ceux qui
    apparaissent, parmi une liste fermée. Constat de mots, pas d'interprétation."""
    mots_a = {m.lower() for x in ancien for m in _MOT.findall(x)}
    mots_n = {m.lower() for x in nouveau for m in _MOT.findall(x)}
    partis, venus = sorted((mots_a - mots_n) & BASCULES), sorted((mots_n - mots_a) & BASCULES)
    return [
        {"avant": partis[k] if k < len(partis) else "absent", "apres": venus[k] if k < len(venus) else "absent"}
        for k in range(max(len(partis), len(venus)))
    ]


def phrase(d: dict[str, Any]) -> str:
    """« 12,13 → 12,93 (+0,8 ; +6,6 %) » : la forme affichée sur la carte et dans la vidéo."""
    detail = " ; ".join(x for x in (d.get("ecart"), d.get("relatif")) if x)
    return f"{d['avant']} → {d['apres']}" + (f" ({detail})" if detail else "")


def _monetaire(jeton: Jeton, tarifaire: bool) -> bool:
    """Un nombre avec une unité d'argent est un montant ; sans unité, seulement un nombre décimal d'un document
    tarifaire (12,13 est un prix ; « page 7 » ou un numéro de téléphone n'en sont pas)."""
    if any(u in jeton[1].lower() for u in UNITES_FORTES):
        return True
    return tarifaire and not jeton[1] and jeton[0] != jeton[0].to_integral_value()


def impact(changement: dict[str, Any], tarifaire: bool = False) -> int:
    """Score 0 à 100, calculé et recalculable : nature, nombres monétaires, ampleur, familles de clauses, taille.

    Dans un document tarifaire (``tarifaire``), un nombre sans unité est un montant ; ailleurs (version, numéro
    d'article), il compte peu. Les dates et les années ne comptent jamais.
    """
    ancien, nouveau = changement["ancien"], changement["nouveau"]
    points = {"modification": 10, "ajout": 15, "suppression": 15}[changement["nature"]]
    couples = paires(ancien, nouveau)
    if couples:
        fort = any(_monetaire(j, tarifaire) for c in couples for j in c if j)
        points += 35 if fort else 5  # un nombre sans unité d'argent : numéro, page, téléphone, quantité
        if fort:
            relatifs = [abs((y[0] - x[0]) * 100 / x[0]) for x, y in couples if x and y and x[0] != 0]
            points += min(25, int(max(relatifs, default=Decimal(0)) / 2))
            if any(x is None for x, _ in couples):
                points += 20  # un montant qui apparaît
    if durees(ancien) != durees(nouveau):
        points += 25  # un délai ou un âge qui change
    if bascules(ancien, nouveau):
        points += 20
    touchees = motifs.familles_modifiees(ancien, nouveau, _sans_numerotation)
    # une clause qui apparaît ou disparaît dans une famille pèse plus qu'une phrase retouchée
    points += min(20, (20 if changement["nature"] != "modification" else 10) * len(touchees))
    points += min(10, len(ancien) + len(nouveau))
    return max(0, min(100, points))

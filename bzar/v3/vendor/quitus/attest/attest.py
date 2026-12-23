#!/usr/bin/env python3
"""ATTEST v2 — langage minimal de preuve, durci adversairement.

Convergence indépendante Fable 5.2 / Opus 5.5 (2026-12-11) : un
verdict sans preuve est invalide ; INTROUVABLE exige une preuve
d'absence par voisins dans un arbre de Merkle trié ; la borne
statistique est recalculée par le vérificateur, jamais déclarée ;
le critère est engagé (haché) avant exécution.

Durcissement v2 (2026-12-11, voir ATTEST-DURCI.md) — failles v1
confirmées par sondes puis corrigées :
1. ABSENT à un seul voisin accepté sans preuve d'extrémité :
   une clé EXISTANTE pouvait être déclarée INTROUVABLE. La taille
   du registre est désormais engagée dans la racine
   (RACINE = H("RACINE:v2:<taille>:<racine_arbre>")), la longueur
   du chemin et l'indice extrême du voisin unique sont imposés.
2. Registre auto-ancré : racine et engagement lus dans le fichier
   même, donc forgeables en bloc. verifier_texte exige désormais
   les ancres externes (racine_attendue, engagement_attendu),
   obtenues hors bande AVANT exécution ; sans ancre, invalide.
3. Rejeu entre documents : ligne DOCUMENT (hash) optionnelle mais,
   si présente, obligatoirement ancrée aussi ; ligne FIN chaînant
   toutes les lignes (troncature/réordonnancement/duplication
   détectés) ; verdicts triés, sans doublon, au moins un.
4. Clés : forme canonique imposée (NFC, stable NFKC, sans contrôle,
   zéro-largeur ni bidi), doublons et collisions de squelette
   confusable (homoglyphes cyrilliques/grecs, casse, accents)
   rejetés à la construction ; encodage pourcent canonique dans le
   format texte (espace/@/saut de ligne ne peuvent plus injecter
   de fausses lignes ni casser le parseur).
5. Parseur strict et total : grammaire exacte ligne à ligne,
   aucun token en trop, aucune ligne vide, hashes hex minuscules
   de 64, côté D/G exact ; toute entrée malformée rend
   {"valide": False} — jamais d'exception.
6. borne_fuite : paramètres validés (entiers vrais, 0<=ratés<=n,
   0<confiance<1), calcul stable par bêta incomplète régularisée
   (v1 : OverflowError et valeurs absurdes/complexes hors domaine).
   Ajout borne_wilson et CompteurCumule chaîné (compteur cumulé
   monotone, historique non réécrivable sans casser la chaîne).

Rupture v1 -> v2 assumée : racines, engagements et format changent
(domaines de hachage v2) ; un fichier v1 est rejeté explicitement.
Les ancres restent à distribuer hors bande (horodatage de
l'engagement avant exécution) : ce module ne peut pas le prouver.
"""
from __future__ import annotations

import bisect
import hashlib
import math
import re
import unicodedata
from statistics import NormalDist

VERSION = 2
_MAX_TEXTE = 5_000_000          # caractères, anti-DoS parseur
_MAX_LIGNES = 200_001
_MAX_VERDICTS = 100_000
_MAX_TAILLE = 10 ** 15          # profondeur chemin <= 50
_MAX_CLE = 512
_MAX_CRITERE = 1000
_HASH_RE = re.compile(r"[0-9a-f]{64}\Z")
# Caractères invisibles ou de contrôle directionnel : interdits
# partout (clés, critère) — ils rendent deux textes visuellement
# identiques mais bitairement différents.
_INVISIBLE = frozenset(
    chr(c) for c in list(range(0x200B, 0x2010)) + list(range(0x202A, 0x202F))
    + [0x2060, 0x2064, 0xFEFF, 0x00AD])
# Homoglyphes fréquents -> lettre latine (squelette confusable).
_CONFUSABLES = str.maketrans({
    # cyrillique
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y",
    "х": "x", "і": "i", "ј": "j", "ѕ": "s", "һ": "h", "ԁ": "d",
    "А": "a", "В": "b", "Е": "e", "К": "k", "М": "m", "Н": "h",
    "О": "o", "Р": "p", "С": "c", "Т": "t", "Х": "x",
    # grec
    "α": "a", "ε": "e", "ι": "i", "κ": "k", "ν": "v", "ο": "o",
    "ρ": "p", "τ": "t", "υ": "u", "χ": "x", "ω": "w", "Α": "a",
    "Β": "b", "Ε": "e", "Η": "h", "Ι": "i", "Κ": "k", "Μ": "m",
    "Ν": "n", "Ο": "o", "Ρ": "p", "Τ": "t", "Χ": "x", "Ζ": "z",
})


def _h(texte: str) -> str:
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()


def _feuille(cle: str) -> str:
    # Longueur préfixée : aucune ambiguïté de frontière.
    return _h(f"FEUILLE:v2:{len(cle.encode('utf-8'))}:{cle}")


def _noeud(gauche: str, droite: str) -> str:
    return _h(f"NOEUD:v2:{gauche}:{droite}")


def _racine_engagee(taille: int, racine_arbre: str) -> str:
    return _h(f"RACINE:v2:{taille}:{racine_arbre}")


# ---------------------------------------------------------- canonique
def _texte_canonique(texte, maxi: int) -> bool:
    if not isinstance(texte, str) or not (1 <= len(texte) <= maxi):
        return False
    if texte != unicodedata.normalize("NFC", texte):
        return False
    if texte != unicodedata.normalize("NFKC", texte):
        return False  # pleine largeur, ligatures, exposants...
    if texte.strip() != texte:
        return False
    for ch in texte:
        if ch in _INVISIBLE or unicodedata.category(ch) in ("Cc", "Cf"):
            return False
    return True


def cle_canonique(cle) -> bool:
    """Clé admissible : canonique, sans blanc de bord. L'espace
    interne est permis (encodé %20 dans le format texte)."""
    return _texte_canonique(cle, _MAX_CLE)


def critere_canonique(critere) -> bool:
    """Critère lisible non ambigu : canonique, espaces simples,
    aucune tabulation. Deux critères visuellement identiques ont
    donc le même engagement, et réciproquement."""
    return (_texte_canonique(critere, _MAX_CRITERE)
            and "  " not in critere and "\t" not in critere)


def squelette(cle: str) -> str:
    """Forme confusable : casse, accents et homoglyphes repliés.
    Deux clés distinctes de même squelette sont indiscernables à
    l'œil pour un lecteur pressé : interdites dans un registre."""
    replie = unicodedata.normalize("NFKD", cle.translate(_CONFUSABLES))
    sans_accent = "".join(c for c in replie
                          if not unicodedata.combining(c))
    return sans_accent.casefold()


def engagement(critere: str) -> str:
    if not critere_canonique(critere):
        raise ValueError("critère non canonique")
    return _h(f"ENGAGE:v2:{critere}")


# ------------------------------------------------------------ registre
class RegistreTrie:
    """Snapshot de registre : clés canoniques triées, sans doublon
    ni collision confusable, racine Merkle engageant la taille."""

    def __init__(self, cles):
        cles = list(cles)
        if len(cles) > _MAX_TAILLE:
            raise ValueError("registre trop grand")
        for c in cles:
            if not cle_canonique(c):
                raise ValueError(f"clé non canonique: {c!r}")
        if len(set(cles)) != len(cles):
            raise ValueError("clés en doublon dans le registre")
        squelettes = {}
        for c in cles:
            s = squelette(c)
            if s in squelettes:
                raise ValueError(
                    f"clés confusables: {squelettes[s]!r} / {c!r}")
            squelettes[s] = c
        self.cles = sorted(cles)
        self.taille = len(self.cles)
        self.feuilles = [_feuille(c) for c in self.cles]
        self.niveaux = [self.feuilles]
        niveau = self.feuilles
        while len(niveau) > 1:
            suivant = []
            for i in range(0, len(niveau), 2):
                droite = niveau[i + 1] if i + 1 < len(niveau) else niveau[i]
                suivant.append(_noeud(niveau[i], droite))
            self.niveaux.append(suivant)
            niveau = suivant
        self.racine_arbre = niveau[0] if niveau else _h("VIDE:v2")
        self.racine = _racine_engagee(self.taille, self.racine_arbre)

    def chemin(self, indice: int) -> list[tuple[str, str]]:
        """[(hash_frere, cote)] de la feuille vers la racine."""
        chemin, i = [], indice
        for niveau in self.niveaux[:-1]:
            if i % 2 == 0:
                frere = niveau[i + 1] if i + 1 < len(niveau) else niveau[i]
                chemin.append((frere, "D"))
            else:
                chemin.append((niveau[i - 1], "G"))
            i //= 2
        return chemin

    def preuve_membre(self, cle: str) -> dict | None:
        if not cle_canonique(cle):
            raise ValueError(f"clé non canonique: {cle!r}")
        i = bisect.bisect_left(self.cles, cle)
        if i >= self.taille or self.cles[i] != cle:
            return None
        return {"type": "MEMBRE", "cle": cle, "indice": i,
                "taille": self.taille, "chemin": self.chemin(i)}

    def preuve_absent(self, cle: str) -> dict | None:
        """Deux feuilles adjacentes encadrant la clé absente ; au
        bord, un seul voisin dont l'indice extrême (0 ou taille-1,
        taille engagée dans la racine) prouve l'extrémité."""
        if not cle_canonique(cle):
            raise ValueError(f"clé non canonique: {cle!r}")
        i = bisect.bisect_left(self.cles, cle)
        if i < self.taille and self.cles[i] == cle:
            return None
        gauche = ({"cle": self.cles[i - 1], "indice": i - 1,
                   "chemin": self.chemin(i - 1)} if i > 0 else None)
        droite = ({"cle": self.cles[i], "indice": i,
                   "chemin": self.chemin(i)} if i < self.taille else None)
        return {"type": "ABSENT", "cle": cle, "taille": self.taille,
                "gauche": gauche, "droite": droite}


# --------------------------------------------------------- vérification
def _entier(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _profondeur(taille: int) -> int:
    return 0 if taille <= 1 else (taille - 1).bit_length()


def _racine_arbre_depuis(cle, indice, chemin, taille):
    """Racine d'arbre recalculée, ou None si le chemin n'est pas
    exactement le chemin canonique de (indice, taille)."""
    if not cle_canonique(cle) or not _entier(indice) \
            or not _entier(taille) or not (0 < taille <= _MAX_TAILLE) \
            or not (0 <= indice < taille) \
            or not isinstance(chemin, (list, tuple)) \
            or len(chemin) != _profondeur(taille):
        return None
    courant, i, largeur = _feuille(cle), indice, taille
    for etape in chemin:
        if not isinstance(etape, (list, tuple)) or len(etape) != 2:
            return None
        frere, cote = etape
        if not isinstance(frere, str) or not _HASH_RE.match(frere):
            return None
        if i % 2 == 0:
            if cote != "D":
                return None
            if i + 1 >= largeur and frere != courant:
                return None  # duplication du dernier : canonique
            courant = _noeud(courant, frere)
        else:
            if cote != "G":
                return None
            courant = _noeud(frere, courant)
        i //= 2
        largeur = (largeur + 1) // 2
    return courant


def _voisin_valide(voisin, taille, racine) -> bool:
    if not isinstance(voisin, dict) \
            or set(voisin) != {"cle", "indice", "chemin"}:
        return False
    arbre = _racine_arbre_depuis(voisin["cle"], voisin["indice"],
                                 voisin["chemin"], taille)
    return arbre is not None and _racine_engagee(taille, arbre) == racine


def verifier_preuve(preuve, racine) -> bool:
    """Le sceptique ne croit que la racine ancrée et ce calcul.
    Fonction totale : toute entrée malformée rend False."""
    try:
        if not isinstance(racine, str) or not _HASH_RE.match(racine) \
                or not isinstance(preuve, dict):
            return False
        type_ = preuve.get("type")
        if type_ == "MEMBRE":
            if set(preuve) != {"type", "cle", "indice", "chemin",
                               "taille"}:
                return False
            arbre = _racine_arbre_depuis(preuve["cle"], preuve["indice"],
                                         preuve["chemin"],
                                         preuve["taille"])
            return arbre is not None and _racine_engagee(
                preuve["taille"], arbre) == racine
        if type_ == "ABSENT":
            if set(preuve) != {"type", "cle", "gauche", "droite",
                               "taille"}:
                return False
            cle, g, d, taille = (preuve["cle"], preuve["gauche"],
                                 preuve["droite"], preuve["taille"])
            if not cle_canonique(cle) or not _entier(taille) \
                    or not (0 <= taille <= _MAX_TAILLE):
                return False
            if taille == 0:
                return g is None and d is None and racine == \
                    _racine_engagee(0, _h("VIDE:v2"))
            if g is None and d is None:
                return False
            if g is not None:
                if not isinstance(g, dict) or not g.get("cle", "") < cle \
                        or squelette(g["cle"]) == squelette(cle) \
                        or not _voisin_valide(g, taille, racine):
                    return False
            if d is not None:
                if not isinstance(d, dict) or not cle < d.get("cle", "") \
                        or squelette(d["cle"]) == squelette(cle) \
                        or not _voisin_valide(d, taille, racine):
                    return False
            if g is not None and d is not None:
                return d["indice"] == g["indice"] + 1  # adjacence
            if g is None:
                return d["indice"] == 0            # bord gauche prouvé
            return g["indice"] == taille - 1       # bord droit prouvé
        return False
    except Exception:
        return False


# ------------------------------------------------------ bornes et compteur
def _valider_compteurs(n, rates, confiance):
    if not _entier(n) or not _entier(rates) or n < 0 \
            or not (0 <= rates <= n):
        raise ValueError("compteurs invalides: 0 <= ratés <= n requis")
    if isinstance(confiance, bool) \
            or not isinstance(confiance, (int, float)) \
            or not math.isfinite(confiance) \
            or not (0 < confiance < 1):
        raise ValueError("confiance invalide: 0 < confiance < 1 requis")


def _betainc_reg(x: float, a: float, b: float) -> float:
    """Bêta incomplète régularisée I_x(a,b), fraction continue
    (Numerical Recipes), stable pour très grands n."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    ln_bt = (math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
             + a * math.log(x) + b * math.log1p(-x))
    bt = math.exp(ln_bt)

    def fraction(aa, bb, xx):
        tiny = 1e-300
        qab, qap, qam = aa + bb, aa + 1, aa - 1
        c, d = 1.0, 1 - qab * xx / qap
        d = 1 / (d if abs(d) > tiny else tiny)
        h = d
        for m in range(1, 1000):
            m2 = 2 * m
            for num, den in (
                    (m * (bb - m) * xx / ((qam + m2) * (aa + m2)),
                     None),
                    (-(aa + m) * (qab + m) * xx / ((aa + m2) * (qap + m2)),
                     None)):
                d = 1 + num * d
                if abs(d) < tiny:
                    d = tiny
                c = 1 + num / c
                if abs(c) < tiny:
                    c = tiny
                d = 1 / d
                delta = d * c
                h *= delta
            if abs(delta - 1) < 3e-14:
                break
        return h

    if x < (a + 1) / (a + b + 2):
        return bt * fraction(a, b, x) / a
    return 1 - bt * fraction(b, a, 1 - x) / b


def borne_fuite(n: int, rates: int, confiance: float = 0.95) -> float:
    """Borne haute exacte (Clopper-Pearson) du taux de fuite.
    Recalculée par le vérificateur, jamais déclarée dans le fichier.
    Hors domaine : ValueError, jamais une valeur absurde."""
    _valider_compteurs(n, rates, confiance)
    if n == 0 or rates == n:
        return 1.0
    if rates == 0:
        return 1 - (1 - confiance) ** (1 / n)
    # P(X <= rates | p) = I_{1-p}(n-rates, rates+1) = 1-confiance
    bas, haut = rates / n, 1.0
    for _ in range(100):
        p = (bas + haut) / 2
        if _betainc_reg(1 - p, n - rates, rates + 1) > 1 - confiance:
            bas = p
        else:
            haut = p
    return (bas + haut) / 2


def borne_wilson(n: int, rates: int, confiance: float = 0.95) -> float:
    """Borne haute de l'intervalle de score de Wilson. Plus
    conservative que Clopper-Pearson à 0 raté (z²/(n+z²) ≈ 3,84/n
    contre ≈3/n à 95 %) : c'est elle qui se publie."""
    _valider_compteurs(n, rates, confiance)
    if n == 0:
        return 1.0
    z = NormalDist().inv_cdf((1 + confiance) / 2)
    p = rates / n
    denominateur = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denominateur
    marge = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) \
        / denominateur
    return min(1.0, centre + marge)


class CompteurCumule:
    """Compteur cumulé de mutants : monotone, lots chaînés par
    hash — réécrire un lot passé casse la chaîne. La borne publiée
    porte sur le cumul, jamais sur un lot choisi après coup."""

    def __init__(self):
        self.n_total = 0
        self.rates_total = 0
        self.lots: list[dict] = []
        self.chaine = _h("COMPTEUR:v2:genese")

    def ajouter(self, n: int, rates: int,
                confiance: float = 0.95) -> dict:
        _valider_compteurs(n, rates, confiance)
        if n == 0:
            raise ValueError("lot vide")
        self.n_total += n
        self.rates_total += rates
        self.chaine = _h(f"{self.chaine}:{n}:{rates}:"
                         f"{self.n_total}:{self.rates_total}")
        lot = {"n": n, "rates": rates, "n_total": self.n_total,
               "rates_total": self.rates_total, "chaine": self.chaine,
               "borne_clopper_pearson": borne_fuite(
                   self.n_total, self.rates_total, confiance),
               "borne_wilson": borne_wilson(
                   self.n_total, self.rates_total, confiance)}
        self.lots.append(lot)
        return lot

    @staticmethod
    def verifier_chaine(lots) -> bool:
        """Rejoue la chaîne d'un historique de lots exporté."""
        try:
            chaine, n_tot, r_tot = _h("COMPTEUR:v2:genese"), 0, 0
            for lot in lots:
                n, r = lot["n"], lot["rates"]
                _valider_compteurs(n, r, 0.95)
                if n == 0:
                    return False
                n_tot += n
                r_tot += r
                chaine = _h(f"{chaine}:{n}:{r}:{n_tot}:{r_tot}")
                if lot["chaine"] != chaine \
                        or lot["n_total"] != n_tot \
                        or lot["rates_total"] != r_tot:
                    return False
            return True
        except Exception:
            return False


# ------------------------------------------------------------ format texte
_SANS_ENCODE = frozenset(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._~/-")


def _encoder_cle(cle: str) -> str:
    return "".join(ch if ch in _SANS_ENCODE else
                   "".join(f"%{b:02X}" for b in ch.encode("utf-8"))
                   for ch in cle)


def _decoder_cle(token: str):
    """Décodage strict : seul l'encodage canonique est accepté."""
    if not token or len(token) > 4 * _MAX_CLE:
        return None
    octets, i = bytearray(), 0
    while i < len(token):
        if token[i] == "%":
            if not re.match(r"[0-9A-F]{2}\Z", token[i + 1:i + 3]):
                return None
            octets.append(int(token[i + 1:i + 3], 16))
            i += 3
        elif token[i] in _SANS_ENCODE:
            octets.append(ord(token[i]))
            i += 1
        else:
            return None
    try:
        cle = octets.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if not cle_canonique(cle) or _encoder_cle(cle) != token:
        return None
    return cle


def ancres(critere: str, registre: RegistreTrie,
           document_hash: str | None = None) -> dict:
    """Ancres à conserver hors bande AVANT exécution, puis à passer
    à verifier_texte. Sans elles, un fichier ATTEST ne prouve rien :
    il contient sa propre racine et son propre engagement."""
    if document_hash is not None and not _HASH_RE.match(document_hash):
        raise ValueError("document_hash invalide")
    return {"racine_attendue": registre.racine,
            "engagement_attendu": engagement(critere),
            "document_hash_attendu": document_hash}


def emettre(critere: str, racine: str, verdicts: list[dict],
            document_hash: str | None = None) -> str:
    """Émet un fichier ATTEST v2. Refuse d'émettre quoi que ce soit
    que le vérificateur rejetterait : preuve revérifiée ici même,
    verdicts triés sans doublon, au moins un verdict."""
    eng = engagement(critere)  # valide aussi le critère
    if not isinstance(racine, str) or not _HASH_RE.match(racine):
        raise ValueError("racine invalide")
    if document_hash is not None and not _HASH_RE.match(document_hash):
        raise ValueError("document_hash invalide")
    if not isinstance(verdicts, list) or not verdicts \
            or len(verdicts) > _MAX_VERDICTS:
        raise ValueError("au moins un verdict requis")
    cles = [v.get("cle") if isinstance(v, dict) else None
            for v in verdicts]
    if any(not cle_canonique(c) for c in cles) \
            or len(set(cles)) != len(cles):
        raise ValueError("clés de verdict invalides ou en doublon")
    verdicts = sorted(verdicts, key=lambda v: v["cle"])
    tailles = set()
    for v in verdicts:
        preuve = v.get("preuve")
        attendu = {"MEMBRE": "CONCORDE",
                   "ABSENT": "INTROUVABLE"}.get(
                       preuve.get("type") if isinstance(preuve, dict)
                       else None)
        if attendu is None or v.get("etat") != attendu \
                or preuve.get("cle") != v["cle"] \
                or not verifier_preuve(preuve, racine):
            raise ValueError(f"verdict non prouvé: {v['cle']!r}")
        tailles.add(preuve["taille"])
    if len(tailles) != 1:
        raise ValueError("tailles de registre incohérentes")
    lignes = ["ATTEST 2",
              f"ENGAGE {eng}",
              f"CRITERE {critere}",
              f"DOCUMENT {document_hash or 'AUCUN'}",
              f"RACINE {racine}",
              f"TAILLE {tailles.pop()}"]
    for v in verdicts:
        lignes.append(f"VERDICT {v['etat']} CLE {_encoder_cle(v['cle'])}")
        p = v["preuve"]
        if p["type"] == "MEMBRE":
            chemin = ",".join(f"{h}:{c}" for h, c in p["chemin"])
            lignes.append(f"PREUVE MEMBRE {p['indice']} [{chemin}]")
        else:
            def fmt(voisin):
                if voisin is None:
                    return "AUCUN"
                chemin = ",".join(f"{h}:{c}" for h, c in voisin["chemin"])
                return (f"{_encoder_cle(voisin['cle'])}@"
                        f"{voisin['indice']}[{chemin}]")
            lignes.append(f"PREUVE ABSENT {fmt(p['gauche'])} "
                          f"{fmt(p['droite'])}")
    lignes.append(f"FIN {_h('FIN:v2:' + chr(10).join(lignes))}")
    return "\n".join(lignes) + "\n"


def _parser_chemin(texte: str):
    if texte == "":
        return []
    chemin = []
    for morceau in texte.split(","):
        m = re.fullmatch(r"([0-9a-f]{64}):([DG])", morceau)
        if not m:
            return None
        chemin.append((m.group(1), m.group(2)))
    return chemin


def _entier_texte(token: str):
    if not re.fullmatch(r"0|[1-9][0-9]{0,18}", token):
        return None
    return int(token)


def verifier_texte(texte, racine_attendue=None, engagement_attendu=None,
                   document_hash_attendu=None,
                   cles_attendues=None) -> dict:
    """Vérifie un fichier ATTEST v2 contre des ancres EXTERNES.
    Sans racine et engagement attendus (hors bande, avant
    exécution), le fichier est auto-ancré donc sans valeur :
    invalide. Fonction totale, jamais d'exception.
    cles_attendues (optionnel) ancre l'ensemble EXACT des clés :
    sans lui, un sous-ensemble de verdicts vrais, FIN recalculée,
    reste valide — la complétude relève alors du critère seul."""
    def invalide(raison):
        return {"valide": False, "raison": raison}

    try:
        if not isinstance(texte, str) or len(texte) > _MAX_TEXTE:
            return invalide("texte absent ou trop grand")
        if not isinstance(racine_attendue, str) \
                or not _HASH_RE.match(racine_attendue) \
                or not isinstance(engagement_attendu, str) \
                or not _HASH_RE.match(engagement_attendu):
            return invalide("ancre externe requise "
                            "(racine + engagement hors bande)")
        if document_hash_attendu is not None and (
                not isinstance(document_hash_attendu, str)
                or not _HASH_RE.match(document_hash_attendu)):
            return invalide("ancre document invalide")
        if not texte.endswith("\n") or texte.endswith("\n\n") \
                or "\r" in texte or texte.startswith("\ufeff"):
            return invalide("fins de ligne non canoniques")
        lignes = texte[:-1].split("\n")
        if len(lignes) > _MAX_LIGNES or any(
                not l or l != l.strip() for l in lignes):
            return invalide("ligne vide ou blanc de bord")
        if len(lignes) < 9:
            return invalide("fichier trop court")
        if lignes[0] != "ATTEST 2":
            return invalide("version ATTEST non prise en charge")
        m = re.fullmatch(r"ENGAGE ([0-9a-f]{64})", lignes[1])
        if not m or m.group(1) != engagement_attendu:
            return invalide("engagement != ancre")
        if not lignes[2].startswith("CRITERE "):
            return invalide("critère absent")
        critere = lignes[2][len("CRITERE "):]
        if not critere_canonique(critere) \
                or engagement(critere) != engagement_attendu:
            return invalide("critère != engagement")
        m = re.fullmatch(r"DOCUMENT ([0-9a-f]{64}|AUCUN)", lignes[3])
        if not m:
            return invalide("ligne DOCUMENT illisible")
        document_hash = None if m.group(1) == "AUCUN" else m.group(1)
        if document_hash != document_hash_attendu:
            return invalide("document != ancre (rejeu entre documents ?)")
        m = re.fullmatch(r"RACINE ([0-9a-f]{64})", lignes[4])
        if not m or m.group(1) != racine_attendue:
            return invalide("racine != ancre")
        m = re.fullmatch(r"TAILLE (0|[1-9][0-9]{0,18})", lignes[5])
        if not m:
            return invalide("ligne TAILLE illisible")
        taille = int(m.group(1))
        if taille > _MAX_TAILLE:
            return invalide("taille hors bornes")
        m = re.fullmatch(r"FIN ([0-9a-f]{64})", lignes[-1])
        if not m or m.group(1) != _h("FIN:v2:" + "\n".join(lignes[:-1])):
            return invalide("chaîne FIN rompue "
                            "(troncature, réordre ou duplication)")
        corps = lignes[6:-1]
        if not corps or len(corps) % 2 or len(corps) // 2 > _MAX_VERDICTS:
            return invalide("nombre de verdicts invalide")
        verdicts, cle_precedente = [], None
        for i in range(0, len(corps), 2):
            m = re.fullmatch(r"VERDICT (CONCORDE|INTROUVABLE) CLE (\S+)",
                             corps[i])
            if not m:
                return invalide(f"ligne illisible: {corps[i][:80]}")
            etat, cle = m.group(1), _decoder_cle(m.group(2))
            if cle is None:
                return invalide("clé non canonique")
            if cle_precedente is not None and not cle_precedente < cle:
                return invalide("verdicts non triés ou en doublon")
            cle_precedente = cle
            ligne = corps[i + 1]
            m2 = re.fullmatch(r"PREUVE MEMBRE (\S+) \[(.*)\]", ligne)
            m3 = re.fullmatch(r"PREUVE ABSENT (\S+) (\S+)", ligne)
            if m2:
                indice = _entier_texte(m2.group(1))
                chemin = _parser_chemin(m2.group(2))
                if indice is None or chemin is None:
                    return invalide("preuve MEMBRE illisible")
                preuve = {"type": "MEMBRE", "cle": cle, "indice": indice,
                          "taille": taille, "chemin": chemin}
                attendu = "CONCORDE"
            elif m3:
                voisins = []
                for partie in m3.groups():
                    if partie == "AUCUN":
                        voisins.append(None)
                        continue
                    mv = re.fullmatch(r"([^@\[]+)@(\S+)\[(.*)\]", partie)
                    if not mv:
                        return invalide("voisin illisible")
                    v_cle = _decoder_cle(mv.group(1))
                    v_indice = _entier_texte(mv.group(2))
                    v_chemin = _parser_chemin(mv.group(3))
                    if v_cle is None or v_indice is None \
                            or v_chemin is None:
                        return invalide("voisin non canonique")
                    voisins.append({"cle": v_cle, "indice": v_indice,
                                    "chemin": v_chemin})
                preuve = {"type": "ABSENT", "cle": cle, "taille": taille,
                          "gauche": voisins[0], "droite": voisins[1]}
                attendu = "INTROUVABLE"
            else:
                return invalide("verdict sans preuve lisible")
            if etat != attendu:
                return invalide(f"état {etat} != preuve {attendu}")
            if not verifier_preuve(preuve, racine_attendue):
                return invalide(f"preuve invalide: {cle}")
            verdicts.append({"etat": etat, "cle": cle})
        if cles_attendues is not None and \
                [v["cle"] for v in verdicts] != sorted(cles_attendues):
            return invalide("ensemble de verdicts != clés attendues "
                            "(sous-ensemble ou ajout ?)")
        return {"valide": True, "verdicts": verdicts,
                "racine": racine_attendue, "taille": taille,
                "critere": critere, "engagement": engagement_attendu,
                "document_hash": document_hash}
    except Exception:
        return invalide("entrée malformée")

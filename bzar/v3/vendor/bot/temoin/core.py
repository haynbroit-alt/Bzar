#!/usr/bin/env python3
"""Le Témoin — implémentation de référence du cœur déterministe (mission 8), version 2 après relecture.

Référence autonome : ne lit ni ne modifie aucun fichier du robot, n'appelle aucun réseau,
ne touche à aucune clé, aucun plafond, aucun veto. Elle n'est branchée sur rien.

Deux fonctions pures :
  tirage(...)  choisit le jeton témoin de façon reproductible ;
  juge(...)    compare des PAIRES (trade du robot, trade du témoin entré au même cycle),
               par un test exact de changement de signe par jour.

Usage :  python3 temoin_reference.py --autotest
"""
from __future__ import annotations
import hashlib, itertools, random, statistics, sys

JALONS = (40, 80, 160)      # nombre de paires, dans l'ordre d'entrée ; fixés avant tout résultat
ALPHA_TOTAL = 0.05          # risque de faux verdict, partagé entre les trois lectures (Bonferroni)
MIN_JOURS = 8               # en dessous, le test par jour ne peut pas conclure : pas de verdict
EXACT_JUSQU_A = 12          # jours : énumération exacte des 2^J signes ; au-delà, 5 000 tirages à graine fixe


def tirage(tete_audit_hex: str, creneau: int, eligibles: list[str], exclus: set[str] | None = None) -> str | None:
    """Jeton témoin pour ce créneau. `eligibles` : adresses au verdict PROPRE à ce cycle.
    `exclus` : adresses déjà tenues, déjà tirées depuis moins de 48 h, ou refusées par un veto
    à ce cycle (on retire alors le refusé et on retire au sort, 3 essais au plus).
    Le créneau est ramené à un entier et l'empreinte en minuscules : même entrée, même sortie partout."""
    pool = sorted(set(eligibles) - (exclus or set()))
    if not pool:
        return None
    graine = hashlib.sha256(f"TEMOIN|{tete_audit_hex.strip().lower()}|{int(creneau)}|{'|'.join(pool)}".encode()).hexdigest()
    return pool[int(graine, 16) % len(pool)]


def fiche_tirage(tete_audit_hex: str, creneau: int, eligibles: list[str], exclus: set[str] | None = None) -> dict:
    """Ce qu'il faut écrire dans l'audit AVANT d'agir, pour que le tirage soit refaisable par un tiers."""
    return {"evt": "TIRAGE_TEMOIN", "tete": tete_audit_hex.strip().lower(), "creneau": int(creneau),
            "eligibles": sorted(set(eligibles)), "exclus": sorted(exclus or set()),
            "tire": tirage(tete_audit_hex, creneau, eligibles, exclus)}


def _p_signes(sommes_jour: list[float], graine: int) -> float:
    """Probabilité, si robot et témoin sont interchangeables, d'un écart au moins aussi grand (deux côtés).
    On change le signe de l'écart de chaque JOUR entier. Exact jusqu'à 12 jours."""
    obs = abs(sum(sommes_jour))
    j = len(sommes_jour)
    if j <= EXACT_JUSQU_A:
        tot = 0
        for signes in itertools.product((1, -1), repeat=j):
            tot += abs(sum(s * x for s, x in zip(signes, sommes_jour))) >= obs - 1e-12
        return tot / 2 ** j
    rng = random.Random(graine)
    n = 5000
    tot = 1                                  # l'observation compte pour un tirage
    for _ in range(n):
        bits = rng.getrandbits(j)
        tot += abs(sum(x if (bits >> k) & 1 else -x for k, x in enumerate(sommes_jour))) >= obs - 1e-12
    return tot / (n + 1)


def juge(paires: list[tuple[str, float, float]], jalons: tuple[int, ...] = JALONS) -> dict:
    """`paires` : (jour d'entrée en heure de Paris, résultat net du robot, résultat net du témoin),
    en unités de mise, dans l'ordre d'ENTRÉE. L'appelant ne passe une paire que lorsque toutes les
    paires entrées avant elle sont closes (sinon les sorties rapides, souvent des pertes, sont sur-représentées).
    Les jalons sont lus dans l'ordre ; le premier verdict tranché est définitif.
    Le juge n'autorise jamais un achat : il informe.
    `jalons` : par défaut ceux de la revue ; un appelant peut en fixer d'autres AVANT toute donnée
    (ils doivent alors être écrits et datés dans ses hypothèses figées)."""
    for r in paires:
        if not (isinstance(r[0], str) and all(isinstance(x, (int, float)) and x == x for x in r[1:])):
            raise ValueError(f"paire invalide : {r!r}")
    n = len(paires)
    jalons = tuple(sorted(int(j) for j in jalons))
    seuil = ALPHA_TOTAL / len(jalons)
    lectures = []
    for j in jalons:
        if n < j:
            break
        lot = paires[:j]
        par_jour: dict[str, float] = {}
        for jour, rob, tem in lot:
            par_jour[jour] = par_jour.get(jour, 0.0) + (rob - tem)
        ecart = sum(par_jour.values()) / j
        rob = [x for _, x, _ in lot]; tem = [x for _, _, x in lot]
        tri = sorted(rob, reverse=True)
        desc = {"jalon": j, "jours": len(par_jour), "ecart_moyen": round(ecart, 4),
                "moyenne_robot": round(statistics.fmean(rob), 4), "moyenne_temoin": round(statistics.fmean(tem), 4),
                "mediane_robot": round(statistics.median(rob), 4), "part_gagnante_robot": round(sum(x > 0 for x in rob) / j, 3),
                "robot_sans_meilleur_trade": round(sum(tri[1:]) / (j - 1), 4)}
        if len(par_jour) < MIN_JOURS:
            desc.update(p=None, verdict=f"NON DÉMONTRÉ (moins de {MIN_JOURS} jours)")
        else:
            graine = int(hashlib.sha256(repr(lot).encode()).hexdigest()[:12], 16)
            p = _p_signes(list(par_jour.values()), graine)
            desc.update(p=round(p, 5), verdict=("DÉMONTRÉ" if ecart > 0 else "RÉFUTÉ") if p < seuil else "NON DÉMONTRÉ")
        lectures.append(desc)
        if desc["verdict"] in ("DÉMONTRÉ", "RÉFUTÉ"):
            return {"etat": "CLOS", "verdict": desc["verdict"], "seuil_p": round(seuil, 5), "lectures": lectures}
    if not lectures:
        return {"etat": "EN COURS", "verdict": "EN COURS", "paires": n, "prochain_jalon": jalons[0]}
    fini = n >= jalons[-1]
    return {"etat": "CLOS" if fini else "EN COURS", "verdict": "NON DÉMONTRÉ" if fini else "EN COURS (rien de tranché)",
            "seuil_p": round(seuil, 5), "lectures": lectures}


# ------------------------------------------------------------------ autotest

def _monde(graine, p_rob, p_tem, n=160, par_jour=10, perte=0.20, choc_jour=0.0, gros=0.0):
    """Paires synthétiques. Gain x2 net de 3 % de frais, sinon perte fixe. `choc_jour` : écart-type d'un
    choc commun aux trades d'un même jour, tiré à part pour chaque bras. `gros` : part de gains à +9."""
    rng = random.Random(graine)
    def res(p, choc):
        u = rng.random()
        return (9.0 if u < gros else 0.97 if u < gros + p else -perte - 0.03) + choc
    out = []
    for k in range(n):
        if k % par_jour == 0:
            cr, ct = rng.gauss(0, choc_jour), rng.gauss(0, choc_jour)
        out.append((f"j{k // par_jour:03d}", res(p_rob, cr), res(p_tem, ct)))
    return out


def _autotest() -> int:
    ok = True
    def check(nom, cond):
        nonlocal ok
        ok = ok and bool(cond)
        print(f"{'OK   ' if cond else 'ÉCHEC'} {nom}")
    mints = [hashlib.sha256(f"mint{k}".encode()).hexdigest()[:44] for k in range(37)]
    tete = hashlib.sha256(b"tete d'audit d'essai").hexdigest()
    a = tirage(tete, 490000, mints)
    check("tirage : même sortie quel que soit l'ordre de la liste", a == tirage(tete, 490000, list(reversed(mints))) and a in mints)
    check("tirage : créneau à virgule (490000.0) et empreinte en majuscules donnent la même sortie", a == tirage(tete.upper(), 490000.0, mints))
    autres = {tirage(hashlib.sha256(f"t{k}".encode()).hexdigest(), 490000, mints) for k in range(200)}
    check(f"tirage : 200 empreintes différentes donnent {len(autres)} jetons distincts sur 37", len(autres) >= 30)
    check("tirage : un jeton exclu n'est jamais tiré", all(tirage(tete, s, mints, {a}) != a for s in range(500)))
    check("tirage : aucune adresse admise -> None", tirage(tete, 1, [], None) is None and tirage(tete, 1, [a], {a}) is None)
    N = 37000; cpt = {m: 0 for m in mints}
    for s in range(N): cpt[tirage(tete, s, mints)] += 1
    chi2 = sum((c - N / 37) ** 2 / (N / 37) for c in cpt.values())
    check(f"tirage : répartition uniforme sur 37 000 créneaux (khi-deux = {chi2:.1f}, limite à 1 pour 1000 : 67,99)", chi2 < 67.99)
    f = fiche_tirage(tete, 490000, mints, {mints[0]})
    check("fiche d'audit : rejouer la fiche redonne le jeton tiré", tirage(f["tete"], f["creneau"], f["eligibles"], set(f["exclus"])) == f["tire"])

    un_jour = [("j000", 0.97, -0.23)] * 80
    check(f"juge : 80 paires sur un seul jour -> {juge(un_jour)['lectures'][-1]['verdict']}", "NON DÉMONTRÉ" in juge(un_jour)["lectures"][-1]["verdict"])
    check("juge : sous le premier jalon -> EN COURS", juge(_monde(1, 0.1, 0.1, n=39))["verdict"] == "EN COURS")
    m = _monde(3, 0.45, 0.05)
    check(f"juge : robot nettement meilleur -> {juge(m)['verdict']} dès le jalon {juge(m)['lectures'][-1]['jalon']}", juge(m)["verdict"] == "DÉMONTRÉ")
    check(f"juge : robot nettement pire -> {juge(_monde(5, 0.02, 0.40))['verdict']}", juge(_monde(5, 0.02, 0.40))["verdict"] == "RÉFUTÉ")
    check("juge : reproductible (deux appels, même sortie)", juge(_monde(3, 0.45, 0.05)) == juge(m))
    check("juge : verdict figé (ajouter des paires après un verdict tranché ne le change pas)", juge(m + _monde(9, 0.0, 0.9, n=200))["verdict"] == "DÉMONTRÉ")
    try:
        juge([("j1", float("nan"), 0.0)]); refuse = False
    except ValueError:
        refuse = True
    check("juge : une valeur invalide est refusée", refuse)

    W = 400
    cas = {"10 paires/jour, sans effet de jour": dict(),
           "10 paires/jour, choc de jour 0,10 par bras": dict(choc_jour=0.10),
           "10 paires/jour, 3 % de très gros gains": dict(gros=0.03),
           "5 paires/jour, choc de jour 0,10 par bras": dict(par_jour=5, choc_jour=0.10)}
    for nom, kw in cas.items():
        faux = sum(juge(_monde(10_000 + k, 0.10, 0.10, **kw))["verdict"] in ("DÉMONTRÉ", "RÉFUTÉ") for k in range(W))
        check(f"faux verdicts, robot et témoin de même loi, sur les trois lectures, {nom} : {faux}/{W} = {100 * faux / W:.1f} % (visé : 5 % au plus)", faux / W <= 0.075)
    for p_r, p_t in ((0.131, 0.018), (0.131, 0.064), (0.25, 0.064)):
        vus = [juge(_monde(50_000 + k, p_r, p_t)) for k in range(W)]
        dem = sum(v["verdict"] == "DÉMONTRÉ" for v in vus)
        a80 = sum(v["verdict"] == "DÉMONTRÉ" and v["lectures"][-1]["jalon"] <= 80 for v in vus)
        print(f"INFO  puissance mesurée, x2 robot {p_r * 100:.1f} % contre témoin {p_t * 100:.1f} %, 10 paires/jour : DÉMONTRÉ au jalon 80 dans {100 * a80 / W:.1f} % des mondes, au jalon 160 au plus tard dans {100 * dem / W:.1f} %")
    print("RÉSULTAT :", "tous les contrôles passent" if ok else "au moins un contrôle échoue")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(_autotest() if "--autotest" in sys.argv else print(__doc__) or 0)

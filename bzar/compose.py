"""BZAR v2 — composition de chaînes de pièces.

Interface consommée (chantier parallèle ``bzar/contracts.py``) :
``PieceSpec(id, function, provenance, capability, requires, provides,
input_types, output_types)`` et ``build_specs()`` (liste de PieceSpec ou
dict id -> PieceSpec). Le chargement des specs est paresseux : ce module
s'importe même si ``contracts`` n'est pas encore là, et toutes les
fonctions acceptent un paramètre optionnel ``specs`` (liste, dict ou
objets PieceSpec) pour être testables sans le package complet.

Règle des connecteurs : une pièce peut suivre les précédentes si
``requires ⊆ {"input"} ∪ provides cumulés des pièces précédentes``.
Une chaîne valide n'utilise chaque pièce qu'une fois (ids réels des
specs uniquement, aucune pièce factice).
"""

import random

__all__ = ["compatible", "validate_chain", "generate_chain", "evolve", "fitness"]


# ---------------------------------------------------------------- specs
def _champ(spec, nom, defaut=None):
    if isinstance(spec, dict):
        return spec.get(nom, defaut)
    return getattr(spec, nom, defaut)


def _ensemble(valeur):
    if valeur is None:
        return set()
    if isinstance(valeur, str):
        return {valeur}
    return set(valeur)


def _types(valeur):
    """Types distincts : contracts donne un dict {clé: type_json},
    on retient les valeurs ; liste/set/str acceptés aussi."""
    if isinstance(valeur, dict):
        return set(valeur.values())
    return _ensemble(valeur)


def _normaliser(specs):
    """-> dict id -> {id, provenance, capability, requires, provides,
    input_types, output_types} avec ensembles. Idempotent."""
    if specs is None:
        specs = _charger_specs()
    if isinstance(specs, dict):
        paires = list(specs.items())
    else:
        paires = [(_champ(s, "id"), s) for s in specs]
    norm = {}
    for cle, spec in paires:
        pid = _champ(spec, "id", cle)
        if pid is None:
            pid = cle
        norm[pid] = {
            "id": pid,
            "provenance": _champ(spec, "provenance", ""),
            "capability": _champ(spec, "capability", ""),
            "requires": _ensemble(_champ(spec, "requires")),
            "provides": _ensemble(_champ(spec, "provides")),
            "input_types": _types(_champ(spec, "input_types")),
            "output_types": _types(_champ(spec, "output_types")),
        }
    return norm


def _charger_specs():
    """Import paresseux de contracts.build_specs(), en package ou à plat."""
    import importlib

    tentatives = []
    if __package__:
        tentatives.append((".contracts", __package__))
    tentatives += [("bzar.contracts", None), ("contracts", None)]
    derniere = None
    for nom, package in tentatives:
        try:
            module = importlib.import_module(nom, package)
            return module.build_specs()
        except ImportError as exc:  # contracts pas encore là / autre layout
            derniere = exc
    raise ImportError(
        "bzar.contracts.build_specs() introuvable "
        f"(dernier essai : {derniere})"
    ) from derniere


def _resoudre(x, norm):
    """Id, PieceSpec ou dict normalisé -> dict normalisé (ou None)."""
    if isinstance(x, str):
        return norm.get(x)
    pid = _champ(x, "id")
    if pid is not None and pid in norm:
        return norm[pid]
    if pid is not None:  # spec hors registre : normaliser à la volée
        return _normaliser([x])[pid]
    return None


# ---------------------------------------------------------- connecteurs
def compatible(a, b, specs=None):
    """``b`` peut-il suivre ``a`` ?

    ``a`` : id, PieceSpec, ou chaîne (liste/tuple/set d'ids ou de specs)
    déjà placée — ses ``provides`` cumulés comptent. ``a=None`` : début
    de chaîne. ``b`` : id ou PieceSpec. ``specs`` : registre (liste ou
    dict) ; un set de chaînes y est lu comme provides cumulés en plus.

    Vrai ssi ``b.requires ⊆ {"input"} ∪ provides cumulés``.
    """
    cumules = set()
    if isinstance(specs, (set, frozenset)):
        cumules |= {s for s in specs if isinstance(s, str)}
        specs = None
    # Registre nécessaire seulement si a/b sont des ids.
    besoin_registre = isinstance(b, str) or isinstance(a, str) or (
        isinstance(a, (list, tuple, set, frozenset))
        and any(isinstance(x, str) for x in a)
    )
    norm = _normaliser(specs) if (specs is not None or besoin_registre) else {}

    spec_b = _resoudre(b, norm)
    if spec_b is None:
        return False
    if a is None:
        pass
    elif isinstance(a, (list, tuple, set, frozenset)):
        for x in a:
            spec_x = _resoudre(x, norm) if not (
                isinstance(x, str) and x not in norm
            ) else None
            if spec_x is not None:
                cumules |= spec_x["provides"]
            elif isinstance(x, str):
                cumules.add(x)  # jeton provides déjà acquis
    else:
        spec_a = _resoudre(a, norm)
        if spec_a is None:
            return False
        cumules |= spec_a["provides"]
    return spec_b["requires"] <= ({"input"} | cumules)


def _valider(ids, norm):
    erreurs = []
    ids = list(ids)
    if not ids:
        erreurs.append("chaîne vide")
    vus = set()
    for pid in ids:
        if pid in vus:
            erreurs.append(f"pièce en double : {pid!r}")
        vus.add(pid)
        if pid not in norm:
            erreurs.append(f"pièce inconnue : {pid!r}")
    disponibles = {"input"}
    provides_final = set()
    for position, pid in enumerate(ids):
        spec = norm.get(pid)
        if spec is None:
            continue
        manquants = spec["requires"] - disponibles
        if manquants:
            erreurs.append(
                f"position {position} ({pid!r}) : requires non satisfaits "
                f"{sorted(manquants)}"
            )
        disponibles |= spec["provides"]
        provides_final |= spec["provides"]
    return {
        "valide": not erreurs,
        "erreurs": erreurs,
        "provides_final": sorted(provides_final),
        "longueur": len(ids),
        "provenances": sorted({norm[p]["provenance"] for p in ids if p in norm}),
    }


def validate_chain(ids, specs=None):
    """Valide une chaîne d'ids -> {valide, erreurs, provides_final, ...}.

    ``provides_final`` : liste triée des provides cumulés de la chaîne
    (``"input"`` exclu, ce n'est le provides d'aucune pièce).
    """
    return _valider(ids, _normaliser(specs))


# ------------------------------------------------------------- fitness
def _fitness(ids, norm):
    types, provenances, provides = set(), set(), set()
    disponibles, connexions = {"input"}, 0
    for pid in ids:
        spec = norm[pid]
        # Connexions réelles: requires satisfaits par les pièces avant.
        connexions += len((spec["requires"] & disponibles) - {"input"})
        disponibles |= spec["provides"]
        types |= spec["output_types"]
        provenances.add(spec["provenance"])
        provides |= spec["provides"]
    return (2 * len(types) + 3 * len(provenances) + len(provides)
            + 2 * connexions)


def fitness(ids, specs=None):
    """2*types distincts + 3*provenances distinctes + provides
    distincts + 2*connexions réelles entre pièces de la chaîne."""
    return _fitness(list(ids), _normaliser(specs))


# ----------------------------------------------------------- génération
def _score_candidat(spec, disponibles, provenances_vues, provides_vus,
                   types_vus, restants, norm):
    nouveaux_provides = spec["provides"] - provides_vus
    score = 0.0
    if spec["provenance"] not in provenances_vues:
        score += 3.0  # diversité de provenance d'abord
    score += 1.5 * len(nouveaux_provides)
    score += 1.0 * len(spec["output_types"] - types_vus)
    # Déblocage : pièces restantes rendues éligibles par ce choix.
    apres = disponibles | spec["provides"]
    score += 0.3 * sum(
        1 for pid in restants
        if pid != spec["id"]
        and not norm[pid]["requires"] <= disponibles
        and norm[pid]["requires"] <= apres
    )
    return score


def _glouton(longueur, rng, norm, jitter):
    chaine, utilises = [], set()
    disponibles = {"input"}
    provenances_vues, provides_vus, types_vus = set(), set(), set()
    tous = list(norm)
    while len(chaine) < longueur:
        eligibles = [
            norm[pid] for pid in tous
            if pid not in utilises and norm[pid]["requires"] <= disponibles
        ]
        if not eligibles:
            return None
        restants = [pid for pid in tous if pid not in utilises]
        choix = max(
            eligibles,
            key=lambda s: (
                _score_candidat(s, disponibles, provenances_vues,
                                provides_vus, types_vus, restants, norm)
                + rng.random() * jitter,
                str(s["id"]),  # départage déterministe
            ),
        )
        chaine.append(choix["id"])
        utilises.add(choix["id"])
        disponibles |= choix["provides"]
        provides_vus |= choix["provides"]
        types_vus |= choix["output_types"]
        provenances_vues.add(choix["provenance"])
    return chaine


def _backtracking(longueur, rng, norm, budget=60000):
    """DFS déterministe (ordre des candidats scoré + jitter seedé)."""
    tous = list(norm)
    chaine, utilises = [], set()
    noeuds = [0]

    def dfs(disponibles, provenances_vues, provides_vus, types_vus):
        if len(chaine) == longueur:
            return True
        noeuds[0] += 1
        if noeuds[0] > budget:
            return False
        eligibles = [
            norm[pid] for pid in tous
            if pid not in utilises and norm[pid]["requires"] <= disponibles
        ]
        restants = [pid for pid in tous if pid not in utilises]
        eligibles.sort(
            key=lambda s: (
                _score_candidat(s, disponibles, provenances_vues,
                                provides_vus, types_vus, restants, norm)
                + rng.random() * 0.5,
                str(s["id"]),
            ),
            reverse=True,
        )
        for spec in eligibles:
            chaine.append(spec["id"])
            utilises.add(spec["id"])
            if dfs(disponibles | spec["provides"],
                   provenances_vues | {spec["provenance"]},
                   provides_vus | spec["provides"],
                   types_vus | spec["output_types"]):
                return True
            chaine.pop()
            utilises.discard(spec["id"])
            if noeuds[0] > budget:
                return False
        return False

    return list(chaine) if dfs({"input"}, set(), set(), set()) else None


def _atteignables(norm):
    """Pièces plaçables un jour : fermeture des requires satisfaisables
    depuis {"input"}. Une pièce dont un require n'a aucun fournisseur
    (lecture optionnelle ctx.get dans contracts) est inatteignable."""
    disponibles = {"input"}
    atteintes = set()
    progres = True
    while progres:
        progres = False
        for pid, spec in norm.items():
            if pid not in atteintes and spec["requires"] <= disponibles:
                atteintes.add(pid)
                disponibles |= spec["provides"]
                progres = True
    return atteintes


def _generer(longueur, seed, norm):
    if longueur < 0:
        raise ValueError("longueur négative")
    if longueur == 0:
        return []
    if longueur > len(norm):
        raise ValueError(
            f"longueur {longueur} > nombre de pièces réelles {len(norm)}"
        )
    atteignables = _atteignables(norm)
    if longueur > len(atteignables):
        inatteignables = sorted(set(norm) - atteignables, key=str)
        raise ValueError(
            f"longueur {longueur} > pièces atteignables "
            f"{len(atteignables)}/{len(norm)} ; requires sans "
            f"fournisseur pour {inatteignables}"
        )
    # Glouton randomisé déterministe, jitter croissant entre relances :
    # la première relance vise le succès, les suivantes la diversité.
    for tentative in range(300):
        rng = random.Random(f"bzar-compose:{seed}:{tentative}")
        chaine = _glouton(longueur, rng, norm, jitter=0.5 + tentative * 0.05)
        if chaine is not None and _valider(chaine, norm)["valide"]:
            return chaine
    rng = random.Random(f"bzar-compose:{seed}:backtracking")
    chaine = _backtracking(longueur, rng, norm)
    if chaine is not None and _valider(chaine, norm)["valide"]:
        return chaine
    raise ValueError(
        f"aucune chaîne valide de longueur {longueur} trouvée "
        f"({len(norm)} pièces, connecteurs trop contraignants)"
    )


def generate_chain(longueur, seed=0, specs=None):
    """Liste d'ids réels formant une chaîne valide de ``longueur``
    pièces, déterministe à ``seed`` fixe, provenance diversifiée."""
    return _generer(longueur, seed, _normaliser(specs))


# ------------------------------------------------------------ évolution
def _muter(chaine, rng, norm):
    """Une mutation swap / insert / remove, longueur conservée.

    Retourne un candidat valide différent, ou None après essais.
    - swap : échange de deux positions, ou remplacement d'une pièce
      par une pièce réelle inutilisée ;
    - insert+remove : insertion d'une inutilisée, retrait d'une autre ;
    - remove+insert : retrait puis réinsertion ailleurs (déplacement)
      ou d'une inutilisée.
    """
    longueur = len(chaine)
    inutilisees = [pid for pid in norm if pid not in chaine]
    for _ in range(40):
        candidat = list(chaine)
        operation = rng.choice(("swap", "remplace", "insert", "remove"))
        if operation == "swap" and longueur >= 2:
            i, j = rng.sample(range(longueur), 2)
            candidat[i], candidat[j] = candidat[j], candidat[i]
        elif operation == "remplace" and inutilisees:
            candidat[rng.randrange(longueur)] = rng.choice(inutilisees)
        elif operation == "insert" and inutilisees:
            candidat.insert(rng.randrange(longueur + 1),
                            rng.choice(inutilisees))
            candidat.pop(rng.randrange(len(candidat)))
        elif operation == "remove":
            retiree = candidat.pop(rng.randrange(longueur))
            candidat.insert(rng.randrange(longueur),
                            rng.choice(inutilisees) if inutilisees
                            and rng.random() < 0.5 else retiree)
        else:
            continue
        if candidat != chaine and len(candidat) == longueur \
                and _valider(candidat, norm)["valide"]:
            return candidat
    return None


def evolve(longueur=12, generations=30, population=40, seed=0, specs=None):
    """Évolution élitiste déterministe à ``seed`` fixe.

    -> {meilleure_chaine, score_initial, score_final,
    historique_scores} ; ``historique_scores`` contient le meilleur
    score initial puis celui après chaque génération
    (``generations + 1`` valeurs, non décroissantes par élitisme).
    Fitness : voir ``fitness``.
    """
    if longueur < 1:
        raise ValueError("longueur >= 1 requise")
    if generations < 0 or population < 1:
        raise ValueError("generations >= 0 et population >= 1 requis")
    norm = _normaliser(specs)
    rng = random.Random(f"bzar-evolve:{seed}")

    pop = [_generer(longueur, f"{seed}:{i}", norm) for i in range(population)]

    def trier(population_):
        return sorted(population_,
                      key=lambda c: (-_fitness(c, norm), [str(x) for x in c]))

    pop = trier(pop)
    score_initial = _fitness(pop[0], norm)
    historique = [score_initial]
    elites = max(1, population // 10)
    parents = max(elites, population // 2)

    for _ in range(generations):
        suivante = [list(c) for c in pop[:elites]]  # élitisme strict
        while len(suivante) < population:
            parent = pop[rng.randrange(parents)]
            enfant = _muter(parent, rng, norm)
            suivante.append(enfant if enfant is not None else list(parent))
        pop = trier(suivante)
        historique.append(_fitness(pop[0], norm))

    return {
        "meilleure_chaine": list(pop[0]),
        "score_initial": score_initial,
        "score_final": historique[-1],
        "historique_scores": historique,
        "longueur": longueur,
        "generations": generations,
        "population": population,
        "seed": seed,
    }

"""BZAR v2 — benchmarks réels (mesures machine, sortie JSON).

Mesure, avec ``time.perf_counter`` et répétitions adaptatives :
``run_dag`` séquentiel vs parallèle (85 pièces), ``generate_chain``,
``evolve`` et ``verify_journal``. Aucun chiffre inventé : chaque durée
est mesurée sur cette machine, répétitions et dispersion rapportées.

Usage : python3 benchmarks/bench.py   (depuis ~/workspace/bzar ou ailleurs)
Sortie : un seul objet JSON sur stdout. Aucun fichier écrit.
"""

import json
import os
import platform
import statistics
import sys
import time

# Racine du projet = parent de benchmarks/, quel que soit le cwd.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bzar.compose import evolve, generate_chain, validate_chain  # noqa: E402
from bzar.engine import run_dag  # noqa: E402
from bzar.verifier import verify_journal  # noqa: E402

ENTREE = "bzar-bench"
WORKERS = 8


def mesurer(fn, repetitions_min=3, repetitions_max=50, cible_s=0.3):
    """Chronomètre ``fn`` : un échauffement non mesuré (caches, dont
    build_specs), puis assez de répétitions mesurées pour approcher
    ``cible_s`` (bornées). Retourne (stats, dernier résultat)."""
    fn()  # échauffement, non mesuré
    durees = []
    resultat = None
    debut = time.perf_counter()
    resultat = fn()
    durees.append(time.perf_counter() - debut)
    visees = int(cible_s / durees[0]) if durees[0] > 0 else repetitions_max
    repetitions = max(repetitions_min, min(repetitions_max, visees))
    while len(durees) < repetitions:
        debut = time.perf_counter()
        resultat = fn()
        durees.append(time.perf_counter() - debut)
    stats = {
        "repetitions": len(durees),
        "total_s": sum(durees),
        "moyenne_s": statistics.fmean(durees),
        "mediane_s": statistics.median(durees),
        "min_s": min(durees),
        "max_s": max(durees),
        "ecart_type_s": statistics.pstdev(durees) if len(durees) > 1 else 0.0,
        "moyenne_ms": statistics.fmean(durees) * 1000.0,
    }
    return stats, resultat


def main():
    rapport = {
        "environnement": {
            "python": platform.python_version(),
            "plateforme": platform.platform(),
            "machine": platform.machine(),
            "cpu_logiques": os.cpu_count(),
            "entree": ENTREE,
            "workers_parallele": WORKERS,
        },
        "mesures": {},
        "controles": {},
    }
    mesures, controles = rapport["mesures"], rapport["controles"]

    # --- run_dag séquentiel vs parallèle, 85 pièces (piece_ids=None)
    fingerprints_seq = []

    def seq():
        r = run_dag(ENTREE, parallel=False)
        fingerprints_seq.append(r["fingerprint"])
        return r

    mesures["run_dag_sequentiel"], resultat_seq = mesurer(seq)

    fingerprints_par = []

    def par():
        r = run_dag(ENTREE, parallel=True, workers=WORKERS)
        fingerprints_par.append(r["fingerprint"])
        return r

    mesures["run_dag_parallele"], resultat_par = mesurer(par)

    controles["pieces_sequentiel"] = len(resultat_seq["journal"])
    controles["pieces_parallele"] = len(resultat_par["journal"])
    controles["fingerprint_sequentiel"] = resultat_seq["fingerprint"]
    controles["fingerprint_parallele"] = resultat_par["fingerprint"]
    controles["fingerprint_seq_egal_par"] = (
        resultat_seq["fingerprint"] == resultat_par["fingerprint"]
    )
    controles["fingerprint_stable_repetitions"] = (
        len(set(fingerprints_seq)) == 1 and len(set(fingerprints_par)) == 1
    )
    for nom, resultat in (("stats_sequentiel", resultat_seq),
                          ("stats_parallele", resultat_par)):
        stats = resultat.get("stats") or {}
        controles[nom] = {
            cle: stats.get(cle)
            for cle in ("total", "ok", "error", "skipped", "nb_niveaux")
        }
        controles[nom]["aretes_cassees"] = len(stats.get("aretes_cassees") or [])
        controles[nom]["conflits"] = len(stats.get("conflits") or [])
    if mesures["run_dag_parallele"]["moyenne_s"] > 0:
        controles["acceleration_parallele"] = (
            mesures["run_dag_sequentiel"]["moyenne_s"]
            / mesures["run_dag_parallele"]["moyenne_s"]
        )

    # --- generate_chain (12, puis tentative 85 rapportée sans masquer)
    mesures["generate_chain_12"], chaine12 = mesurer(
        lambda: generate_chain(12, seed=0),
        repetitions_min=5, repetitions_max=100,
    )
    controles["generate_chain_12"] = chaine12
    controles["generate_chain_12_valide"] = validate_chain(chaine12)["valide"]
    try:
        mesures["generate_chain_85"], chaine85 = mesurer(
            lambda: generate_chain(85, seed=0),
            repetitions_min=3, repetitions_max=20,
        )
        controles["generate_chain_85_longueur"] = len(chaine85)
        controles["generate_chain_85_valide"] = validate_chain(chaine85)["valide"]
    except Exception as exc:  # rapporté, pas masqué
        controles["generate_chain_85_erreur"] = f"{type(exc).__name__}: {exc}"

    # --- evolve (défauts : longueur 12, 30 générations, population 40)
    mesures["evolve"], evolution = mesurer(
        lambda: evolve(longueur=12, generations=30, population=40, seed=0),
        repetitions_min=3, repetitions_max=10, cible_s=0.5,
    )
    controles["evolve"] = evolution
    controles["evolve_meilleure_valide"] = validate_chain(
        evolution["meilleure_chaine"]
    )["valide"]

    # --- verify_journal sur le journal réel de 85 entrées
    mesures["verify_journal_85"], verification = mesurer(
        lambda: verify_journal(resultat_seq),
        repetitions_min=10, repetitions_max=200,
    )
    controles["verify_journal"] = verification

    print(json.dumps(rapport, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())

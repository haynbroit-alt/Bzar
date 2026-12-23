"""B1 : le critère de décision est l'ESPÉRANCE NETTE par trade (unités de mise, frais compris), avec intervalle de
confiance par bootstrap sur des grappes (les entrées d'un même pool ne sont pas indépendantes). Fonctions pures."""
from __future__ import annotations

import random
import statistics
from typing import Sequence


def _mean(xs: Sequence[float]) -> float:
    return sum(xs) / len(xs)


def bootstrap_ci(values: Sequence[float], clusters: Sequence[str], n_boot: int = 2000, seed: int = 1,
                 alpha: float = 0.05) -> tuple[float, float]:
    """IC (1-alpha) de la moyenne, en rééchantillonnant les GRAPPES avec remise. Déterministe (graine)."""
    if len(values) != len(clusters) or not values:
        raise ValueError("valeurs et grappes de même longueur non vide exigées")
    by: dict[str, list[float]] = {}
    for v, c in zip(values, clusters):
        by.setdefault(c, []).append(v)
    keys = sorted(by)
    rng = random.Random(seed)
    stats: list[float] = []
    for _ in range(n_boot):
        tot, n = 0.0, 0
        for _k in keys:
            g = by[keys[rng.randrange(len(keys))]]
            tot += sum(g)
            n += len(g)
        stats.append(tot / n)
    stats.sort()
    return stats[int(alpha / 2 * n_boot)], stats[min(n_boot - 1, int((1 - alpha / 2) * n_boot))]


def diff_ci(a: Sequence[float], ca: Sequence[str], b: Sequence[float], cb: Sequence[str], n_boot: int = 2000,
            seed: int = 1, alpha: float = 0.05) -> tuple[float, float]:
    """IC de mean(a) - mean(b) avec rééchantillonnage des pools communs (a est un sous-ensemble de b)."""
    pools = sorted(set(cb))
    ga: dict[str, list[float]] = {}
    gb: dict[str, list[float]] = {}
    for v, c in zip(a, ca):
        ga.setdefault(c, []).append(v)
    for v, c in zip(b, cb):
        gb.setdefault(c, []).append(v)
    rng = random.Random(seed)
    out: list[float] = []
    for _ in range(n_boot):
        sa = na = sb = nb = 0.0
        for _k in pools:
            p = pools[rng.randrange(len(pools))]
            sa += sum(ga.get(p, ())); na += len(ga.get(p, ()))
            sb += sum(gb.get(p, ())); nb += len(gb.get(p, ()))
        if na > 0 and nb > 0:
            out.append(sa / na - sb / nb)
    out.sort()
    if not out:
        raise ValueError("aucun tirage valide")
    return out[int(alpha / 2 * len(out))], out[min(len(out) - 1, int((1 - alpha / 2) * len(out)))]


def describe(net: Sequence[float], codes: Sequence[str], hit_x2: Sequence[bool], clusters: Sequence[str],
             n_boot: int = 2000, seed: int = 1) -> dict[str, float | int]:
    """Les chiffres que la revue demande de publier à côté de l'espérance."""
    if not net:
        raise ValueError("aucun trade")
    lo, hi = bootstrap_ci(net, clusters, n_boot, seed)
    non_x2 = [v for v, h in zip(net, hit_x2) if not h]
    tri = sorted(net, reverse=True)
    return {"n": len(net), "pools": len(set(clusters)), "moyenne_nette": round(_mean(net), 5), "mediane": round(statistics.median(net), 5),
            "ic95_bas": round(lo, 5), "ic95_haut": round(hi, 5),
            "taux_x2": round(sum(hit_x2) / len(net), 4),
            "taux_stop": round(sum(c == "STOP_DUR" for c in codes) / len(net), 4),
            "moyenne_hors_x2": round(_mean(non_x2), 5) if non_x2 else float("nan"),
            "moyenne_sans_meilleur_trade": round(_mean(tri[1:]), 5) if len(tri) > 1 else float("nan"),
            "part_gagnante": round(sum(v > 0 for v in net) / len(net), 4)}


def verdict(test_net: Sequence[float], test_pools: Sequence[str], univ_net: Sequence[float], univ_pools: Sequence[str],
            n_boot: int = 2000, seed: int = 1) -> dict[str, object]:
    """Critères écrits d'avance (edge/CRITERES_B1.json) : PROUVÉ / ÉCHEC / INCONNU."""
    n, npools = len(test_net), len(set(test_pools))
    lo, hi = bootstrap_ci(test_net, test_pools, n_boot, seed)
    dlo, dhi = diff_ci(test_net, test_pools, univ_net, univ_pools, n_boot, seed)
    if n >= 200 and npools >= 30 and lo > 0 and dlo > 0:
        v = "PROUVÉ"
    elif hi < 0 or dhi < 0:
        v = "ÉCHEC"
    else:
        v = "INCONNU"
    return {"verdict": v, "n": n, "pools": npools, "ic95_moyenne": (round(lo, 5), round(hi, 5)),
            "ic95_difference_vs_univers": (round(dlo, 5), round(dhi, 5))}

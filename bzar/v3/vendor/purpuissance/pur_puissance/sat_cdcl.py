"""Solveur SAT CDCL maison (pur Python, zéro dépendance).

Apprentissage de clauses 1UIP, VSIDS, redémarrages de Luby, watched literals.
Retourne un modèle témoin revérifié par l'appelant, ou None si UNSAT.
Budget en conflits : dépassé = abstention (exception BudgetExceeded),
jamais un faux UNSAT.
"""
from __future__ import annotations


class BudgetExceeded(Exception):
    pass


def _luby(i: int) -> int:
    k = 1
    while (1 << k) - 1 < i:
        k += 1
    if i == (1 << k) - 1:
        return 1 << (k - 1)
    return _luby(i - (1 << (k - 1)) + 1)


def cdcl_solve(clauses, max_conflicts=100000):
    """clauses: list[list[int]] littéraux DIMACS. -> dict|None, lève BudgetExceeded."""
    clauses = [list(dict.fromkeys(c)) for c in clauses]
    # clause tautologique ou vide
    clean = []
    for c in clauses:
        s = set(c)
        if any(-l in s for l in s):
            continue
        if not c:
            return None
        clean.append(c)
    nvars = max((abs(l) for c in clauses for l in c), default=0)
    clauses = clean
    assign = [0] * (nvars + 1)      # 0 libre, 1 vrai, -1 faux (par variable)
    level = [0] * (nvars + 1)
    reason = [None] * (nvars + 1)    # index de clause
    trail = []                        # littéraux vrais, dans l'ordre
    trail_lim = []                    # début de chaque niveau de décision
    activity = [0.0] * (nvars + 1)
    for c in clauses:
        for l in c:
            activity[abs(l)] += 1.0
    var_inc = 1.0
    watches = {l: [] for l in range(-nvars, nvars + 1) if l}
    for ci, c in enumerate(clauses):
        watches[c[0]].append(ci)
        if len(c) > 1:
            watches[c[1]].append(ci)

    def val(lit):
        a = assign[abs(lit)]
        return a if lit > 0 else -a  # 1 vrai, -1 faux, 0 libre

    def enqueue(lit, why=None):
        v = abs(lit)
        if assign[v]:
            return val(lit) == 1
        assign[v] = 1 if lit > 0 else -1
        level[v] = len(trail_lim)
        reason[v] = why
        trail.append(lit)
        return True

    qhead = 0

    def propagate():
        nonlocal qhead
        while qhead < len(trail):
            p = trail[qhead]; qhead += 1
            false_lit = -p
            ws = watches[false_lit]
            i = 0
            while i < len(ws):
                ci = ws[i]
                c = clauses[ci]
                if len(c) == 1:
                    if val(c[0]) == -1:
                        return ci
                    if val(c[0]) == 0:
                        enqueue(c[0], ci)
                    i += 1
                    continue
                # s'assurer que c[1] est le littéral surveillé devenu faux
                if c[0] == false_lit:
                    c[0], c[1] = c[1], c[0]
                if val(c[0]) == 1:
                    i += 1
                    continue
                # chercher un remplaçant non faux
                moved = False
                for k in range(2, len(c)):
                    if val(c[k]) != -1:
                        c[1], c[k] = c[k], c[1]
                        watches[c[1]].append(ci)
                        ws[i] = ws[-1]; ws.pop()
                        moved = True
                        break
                if moved:
                    continue
                if val(c[0]) == -1:
                    return ci
                enqueue(c[0], ci)
                i += 1
        return None

    def cancel_until(lvl):
        nonlocal qhead
        if len(trail_lim) <= lvl:
            return
        target = trail_lim[lvl]
        for lit in trail[target:]:
            assign[abs(lit)] = 0
            reason[abs(lit)] = None
        del trail[target:]
        del trail_lim[lvl:]
        qhead = min(qhead, len(trail))

    for ci, c in enumerate(clauses):
        if len(c) == 1 and not enqueue(c[0], ci):
            return None
    conflicts = 0
    restart_base = 100
    conflicts_at_restart = 0
    restart_i = 1
    while True:
        confl = propagate()
        if confl is not None:
            conflicts += 1
            if conflicts > max_conflicts:
                raise BudgetExceeded(f"budget conflits {max_conflicts}")
            if not trail_lim:
                return None  # UNSAT au niveau 0
            # analyse 1UIP
            learnt = [0]  # placeholder UIP en tête
            seen = [False] * (nvars + 1)
            path_c = 0
            p = None
            idx = len(trail) - 1
            clause = clauses[confl]
            while True:
                for lit in clause:
                    if lit == p:
                        continue  # littéral impliqué de la clause raison, déjà résolu
                    v = abs(lit)
                    if not seen[v] and level[v] > 0:
                        activity[v] += var_inc
                        if activity[v] > 1e100:
                            for j in range(1, nvars + 1):
                                activity[j] *= 1e-100
                            var_inc *= 1e-100
                        seen[v] = True
                        if level[v] >= len(trail_lim):
                            path_c += 1
                        else:
                            learnt.append(lit)
                while idx >= 0 and not seen[abs(trail[idx])]:
                    idx -= 1
                if idx < 0:
                    break
                p = trail[idx]; idx -= 1
                seen[abs(p)] = False
                path_c -= 1
                if path_c <= 0:
                    break
                clause = clauses[reason[abs(p)]]
            learnt[0] = -p
            var_inc *= 1.05  # décroissance VSIDS (incrément croissant)
            # niveau de backjump = max niveau des autres littéraux
            if len(learnt) > 1:
                bj = max(range(1, len(learnt)), key=lambda i: level[abs(learnt[i])])
                learnt[1], learnt[bj] = learnt[bj], learnt[1]
                back = level[abs(learnt[1])]
            else:
                back = 0
            cancel_until(back)
            ci = len(clauses)
            clauses.append(learnt)
            watches[learnt[0]].append(ci)
            if len(learnt) > 1:
                watches[learnt[1]].append(ci)
            enqueue(learnt[0], ci)
            if conflicts - conflicts_at_restart >= restart_base * _luby(restart_i):
                restart_i += 1
                conflicts_at_restart = conflicts
                cancel_until(0)
        else:
            # décision : variable libre la plus active, polarité vraie
            best, best_act = 0, -1.0
            for v in range(1, nvars + 1):
                if not assign[v] and activity[v] > best_act:
                    best, best_act = v, activity[v]
            if not best:
                return {v: assign[v] == 1 for v in range(1, nvars + 1)}
            trail_lim.append(len(trail))
            enqueue(best)

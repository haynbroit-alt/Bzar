"""BZAR v2 — moteur DAG déterministe sur les 85 pièces.

- Arête fournisseur -> consommateur si ``requires ∩ provides`` ;
  fournisseur canonique = premier dans l'ordre PIECES *avant* le
  consommateur. Si le seul fournisseur est après (arête vers
  l'arrière), l'arête est cassée et notée dans ``stats`` — les pièces
  concernées lisent alors leur défaut ``ctx.get``. Les arêtes retenues
  vont toujours d'un indice bas vers un indice haut : pas de cycle ;
  un garde-fou casse et note tout cycle résiduel éventuel.
- Niveaux topologiques ; dans un niveau, chaque pièce tourne sur un
  snapshot ``deepcopy`` de l'état (parallèle ou séquentiel, même
  sémantique), delta = clés nouvelles/modifiées/supprimées hors
  ``_trace``/``_chain``, fusion en ordre canonique PIECES : le
  résultat est identique quel que soit l'ordre d'achèvement.
- Panne isolée : exception (ou ``fail_ids``, pour test) -> statut
  ``error``, détail ``Type: message`` tronqué, l'objet continue.
  ``skipped`` seulement si une clé de ``reads_required`` (lecture
  directe ``ctx["x"]`` non gardée) est absente de l'état.
- Journal canonique chaîné SHA-256 ; ``fingerprint`` = dernière chaîne.
  L'état interne porte ``_trace``/``_chain`` (alimentés par le moteur
  en ordre canonique, pour les pièces qui les lisent) ; l'état rendu
  les exclut, le journal en tient lieu.
"""
from __future__ import annotations

import copy
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor

from .contracts import build_specs

_GENESIS = "0" * 64
_DETAIL_MAX = 200


def _canonical_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), default=str)


def _delta_hash(delta: dict, deletions: list) -> str:
    payload = _canonical_json({"set": delta, "del": sorted(deletions)})
    return hashlib.sha256(payload.encode()).hexdigest()


def _select(specs, piece_ids):
    if piece_ids is None:
        return list(specs)
    wanted = list(dict.fromkeys(piece_ids))
    known = {s.id for s in specs}
    unknown = [p for p in wanted if p not in known]
    if unknown:
        raise ValueError(f"pièces inconnues: {unknown}")
    chosen = set(wanted)
    return [s for s in specs if s.id in chosen]  # ordre canonique PIECES


def _levels(selected):
    """Niveaux topologiques + arêtes cassées (vers l'arrière / cycle)."""
    index = {s.id: i for i, s in enumerate(selected)}
    providers = {}
    for s in selected:
        for key in s.provides:
            providers.setdefault(key, []).append(s.id)

    deps = {s.id: set() for s in selected}
    broken = []
    for s in selected:
        for key in s.requires:
            cands = [p for p in providers.get(key, []) if p != s.id]
            before = [p for p in cands if index[p] < index[s.id]]
            if before:
                deps[s.id].add(before[0])  # canonique : premier avant
            elif cands:
                broken.append({
                    "fournisseur": cands[0],
                    "consommateur": s.id,
                    "cle": key,
                    "raison": "fournisseur après le consommateur, arête cassée",
                })

    level_of = {}
    remaining = [s.id for s in selected]
    while remaining:
        progressed = False
        for pid in list(remaining):
            if deps[pid] <= set(level_of):
                level_of[pid] = 1 + max((level_of[d] for d in deps[pid]), default=-1)
                remaining.remove(pid)
                progressed = True
        if not progressed:  # cycle résiduel : casser les arêtes arrière
            pid = remaining[0]
            for dep in sorted(deps[pid] - set(level_of)):
                broken.append({
                    "fournisseur": dep, "consommateur": pid, "cle": None,
                    "raison": "cycle résiduel, arête cassée",
                })
            deps[pid] &= set(level_of)
    levels = []
    for s in selected:
        while len(levels) <= level_of[s.id]:
            levels.append([])
        levels[level_of[s.id]].append(s)
    return levels, broken


def _run_one(spec, snapshot, fail_ids):
    """Exécute une pièce sur son snapshot ; ne lève jamais."""
    if spec.id in fail_ids:
        return spec, "error", f"panne injectée (fail_ids): {spec.id}", {}, []
    missing = [k for k in spec.reads_required if k not in snapshot]
    if missing:
        return spec, "skipped", f"requires absent: {', '.join(missing)}", {}, []
    ctx = copy.deepcopy(snapshot)
    trace_before = len(ctx.get("_trace", []))
    try:
        result = spec.function(ctx)
    except Exception as exc:  # isolation de panne, détail honnête
        detail = f"{type(exc).__name__}: {exc}"[:_DETAIL_MAX]
        return spec, "error", detail, {}, []
    if not isinstance(result, dict):
        result = ctx
    delta, deletions = {}, []
    for key, value in result.items():
        if key in ("_trace", "_chain"):
            continue
        if key not in snapshot or _canonical_json(snapshot[key]) != _canonical_json(value):
            delta[key] = copy.deepcopy(value)
    for key in snapshot:
        if key not in ("_trace", "_chain") and key not in result:
            deletions.append(key)
    new_traces = result.get("_trace", [])[trace_before:]
    detail = str(new_traces[-1].get("detail", "")) if new_traces else ""
    return spec, "ok", detail, delta, deletions


def run_dag(entree, piece_ids=None, parallel=True, workers=8, fail_ids=frozenset(), specs=None) -> dict:
    started = time.perf_counter()
    specs = build_specs() if specs is None else list(specs)
    selected = _select(specs, piece_ids)
    fail_ids = frozenset(fail_ids or ())
    levels, broken = _levels(selected)

    state = {"input": entree}
    trace = []
    journal = []
    prev = _GENESIS
    counts = {"ok": 0, "error": 0, "skipped": 0}
    conflicts = []

    for level in levels:
        snapshot = copy.deepcopy(state)
        snapshot["_trace"] = copy.deepcopy(trace)
        snapshot["_chain"] = prev
        if parallel and len(level) > 1:
            with ThreadPoolExecutor(max_workers=max(1, min(workers, len(level)))) as pool:
                results = list(pool.map(lambda s: _run_one(s, snapshot, fail_ids), level))
        else:
            results = [_run_one(s, snapshot, fail_ids) for s in level]
        # Fusion + journal en ordre canonique, quel que soit l'achèvement.
        written_in_level = {}
        for spec, status, detail, delta, deletions in results:
            counts[status] += 1
            if status == "ok":
                for key in deletions:
                    state.pop(key, None)
                for key, value in delta.items():
                    if key in written_in_level and written_in_level[key] != spec.id \
                            and _canonical_json(state.get(key)) != _canonical_json(value):
                        conflicts.append({
                            "cle": key,
                            "ecrase": written_in_level[key],
                            "gagnant": spec.id,
                        })
                    state[key] = copy.deepcopy(value)
                    written_in_level[key] = spec.id
            d_hash = _delta_hash(delta if status == "ok" else {},
                                 deletions if status == "ok" else [])
            seq = len(journal)
            chain = hashlib.sha256(
                f"{prev}|{seq}|{spec.id}|{status}|{detail}|{d_hash}".encode()
            ).hexdigest()
            journal.append({
                "seq": seq,
                "piece": spec.id,
                "status": status,
                "detail": detail,
                "delta_hash": d_hash,
                "prev": prev,
                "chain": chain,
            })
            if status == "ok":
                trace.append({"piece": spec.label, "detail": detail,
                              "chain": chain[:16]})
            prev = chain

    return {
        "input": entree,
        "state": state,
        "journal": journal,
        "fingerprint": prev,
        "stats": {
            "total": len(selected),
            "ok": counts["ok"],
            "error": counts["error"],
            "skipped": counts["skipped"],
            "niveaux": [[s.id for s in level] for level in levels],
            "nb_niveaux": len(levels),
            "aretes_cassees": broken,
            "conflits": conflicts,
            "durée_ms": round((time.perf_counter() - started) * 1000, 3),
        },
    }


def replay(entree, journal, specs=None) -> dict:
    """Ré-exécute les pièces du journal et compare chaînes + fingerprint."""
    piece_ids = [entry["piece"] for entry in journal]
    result = run_dag(entree, piece_ids=piece_ids, specs=specs)
    expected = journal[-1]["chain"] if journal else _GENESIS
    chains_match = [e["chain"] for e in journal] == \
        [e["chain"] for e in result["journal"]]
    return {
        "identique": chains_match and result["fingerprint"] == expected,
        "fingerprint_attendu": expected,
        "fingerprint_obtenu": result["fingerprint"],
        "chaines_identiques": chains_match,
    }

"""BZAR v3 — contrats des pièces réelles, dérivés du code des adaptateurs par AST.

Mêmes règles qu'en v2 (bzar/contracts.py) appliquées à pieces_v3.py :
- provides : écritures ctx["x"] = ... ;
- requires : lectures ctx.get("x") / ctx["x"] / "x" in ctx, hors clés auto-fournies,
  et seulement si une autre pièce fournit la clé (sinon optional_requires) ;
- helpers suivis : _graine, _octets, _texte (appelés sans ctx explicite -> non suivis),
  donc chaque lecture de socle passe par ctx.get("socle") écrite dans la pièce.
Provenance et capacité viennent du label _trace "dépôt/capacité" et du commentaire
de la ligne def. L'attribution complète (fichiers, commit, licence) est dans SOURCES.json.
"""
from __future__ import annotations

import ast
import copy
from functools import lru_cache
from pathlib import Path

from ..contracts import PieceSpec, _FnInfo, _comments_by_line, _expand, _json_type
from . import pieces_v3 as _p

VERSION = "3.0.0"
_EXCLUDED = frozenset({"input", "_trace", "_chain"})
_SAMPLE_INPUT = "bzar"


def _delta(fn, ctx):
    before = copy.deepcopy(ctx)
    try:
        result = fn(copy.deepcopy(ctx))
    except Exception:
        return None
    if not isinstance(result, dict):
        return {}
    return {k: v for k, v in result.items()
            if k not in ("_trace", "_chain") and (k not in before or before[k] != v)}


@lru_cache(maxsize=1)
def build_specs_v3() -> tuple:
    source = Path(_p.__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    comments = _comments_by_line(source)
    infos = {n.name: _FnInfo(n) for n in tree.body if isinstance(n, ast.FunctionDef)}
    raw = []
    for fn in _p.PIECES_V3:
        info = infos[fn.__name__]
        provides = [k for k in _expand(info, infos, "writes") if k not in _EXCLUDED]
        reads = [k for k in _expand(info, infos, "reads") if k not in _EXCLUDED and k not in provides]
        guarded = set(_expand(info, infos, "guarded"))
        direct = [k for k in _expand(info, infos, "direct_reads")
                  if k not in _EXCLUDED and k not in provides and k not in guarded]
        label = info.label or fn.__name__
        provenance, _, suffix = label.partition("/")
        capability = comments.get(info.node.lineno) or suffix or fn.__name__
        raw.append([fn, label, provenance, capability, reads, provides, direct])
    fournis = {k for r in raw for k in r[5]}
    echantillon = {}
    sortie = []
    for fn, *_ in raw:
        d = _delta(fn, {"input": _SAMPLE_INPUT}) or {}
        sortie.append({k: _json_type(v) for k, v in d.items()})
        for k, v in d.items():
            echantillon.setdefault(k, v)
    # exécution complète pour amorcer les échantillons des consommateurs
    specs = []
    for (fn, label, provenance, capability, reads, provides, direct), out_t in zip(raw, sortie):
        optional = [k for k in reads if k not in fournis and k not in direct]
        requires = [k for k in reads if k not in optional]
        seeded = {"input": _SAMPLE_INPUT}
        for k in requires:
            if k in echantillon:
                seeded[k] = copy.deepcopy(echantillon[k])
        specs.append(PieceSpec(
            id=fn.__name__, function=fn, provenance=provenance, capability=capability,
            requires=tuple(requires), provides=tuple(provides),
            input_types={k: (_json_type(seeded[k]) if k in seeded else "unknown") for k in requires},
            output_types=out_t, reads_required=tuple(direct), optional_requires=tuple(optional),
            label=label))
    return tuple(specs)


def manifest_v3() -> dict:
    import json
    specs = build_specs_v3()
    src = json.loads((Path(__file__).parent / "SOURCES.json").read_text(encoding="utf-8"))
    pieces = []
    for s in specs:
        d = s.to_dict()
        d["source"] = src["pieces"].get(s.id, {})
        pieces.append(d)
    return {"version": VERSION, "total": len(specs), "langages": src.get("langages", {}),
            "depots": src.get("depots", {}), "pieces": pieces}

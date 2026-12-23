"""BZAR v2 — contrats des pièces, dérivés du code réel de pieces.py.

Dérivation (aucune métadonnée écrite à la main) :
- requires  : lectures ``ctx.get("x")``, ``ctx["x"]`` et ``"x" in ctx``
  dans le corps de la pièce, plus celles des helpers du même fichier
  appelés avec ``ctx`` (``_scene``, ``_serie``, ``_nums``, ``_h``),
  hors ``input``/``_trace``/``_chain`` et hors clés que la pièce
  fournit elle-même (auto-lecture après écriture).
- provides  : écritures ``ctx["x"] = ...`` (idem, helpers inclus).
- optional_requires : lectures ``ctx.get``/``in`` sans aucun fournisseur
  parmi les 85 pièces (entrées externes optionnelles, défaut dans la
  pièce) ; elles ne bloquent pas la composition.
- reads_required : lectures directes ``ctx["x"]`` non gardées par un
  test ``"x" in ctx`` et non auto-fournies. Une lecture via
  ``ctx.get`` est optionnelle (défaut dans la pièce).
- capability : commentaire de la ligne ``def`` ; à défaut (une pièce
  n'en a pas), suffixe du label ``_trace`` après ``/``.
- provenance : label ``_trace`` avant ``/``.
- types : deux runs échantillon isolés par pièce (ctx frais) :
  ``{"input": "bzar"}`` seul pour les types de sortie (delta), et un
  ctx amorcé avec les valeurs échantillon des fournisseurs canoniques
  pour les types d'entrée observés. ``"unknown"`` si jamais observé.
"""
from __future__ import annotations

import ast
import copy
import io
import tokenize
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from . import pieces as _pieces

VERSION = "2.0.0"
_EXCLUDED = frozenset({"input", "_trace", "_chain"})
_SAMPLE_INPUT = "bzar"


@dataclass(frozen=True)
class PieceSpec:
    id: str
    function: object  # callable ctx -> ctx (nom = id)
    provenance: str
    capability: str
    requires: tuple = ()
    provides: tuple = ()
    input_types: dict = field(default_factory=dict)
    output_types: dict = field(default_factory=dict)
    reads_required: tuple = ()
    optional_requires: tuple = ()
    label: str = ""

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "function": self.id,
            "label": self.label,
            "provenance": self.provenance,
            "capability": self.capability,
            "requires": list(self.requires),
            "provides": list(self.provides),
            "reads_required": list(self.reads_required),
            "optional_requires": list(self.optional_requires),
            "input_types": dict(self.input_types),
            "output_types": dict(self.output_types),
        }


def _json_type(value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, (list, tuple)):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _ordered_unique(keys):
    seen, out = set(), []
    for k in keys:
        if k not in seen:
            seen.add(k)
            out.append(k)
    return out


class _FnInfo:
    """Lectures/écritures/appels ctx d'une fonction, en ordre source."""

    def __init__(self, node: ast.FunctionDef):
        self.node = node
        self.reads = []          # (pos, clé) lectures quelconques
        self.direct_reads = []   # ctx["x"] en lecture
        self.guarded = []        # "x" in ctx
        self.writes = []         # ctx["x"] = ...
        self.calls = []          # helpers appelés avec ctx, ordre source
        self.label = ""
        for n in ast.walk(node):
            pos = (getattr(n, "lineno", 0), getattr(n, "col_offset", 0))
            if isinstance(n, ast.Subscript) and _is_ctx(n.value) and _const_str(n.slice):
                key = n.slice.value
                if isinstance(n.ctx, ast.Store):
                    self.writes.append((pos, key))
                elif isinstance(n.ctx, ast.Load):
                    self.reads.append((pos, key))
                    self.direct_reads.append((pos, key))
                else:  # Del
                    self.reads.append((pos, key))
            elif isinstance(n, ast.Call):
                self._call(n, pos)
            elif isinstance(n, ast.Compare) and _const_str(n.left):
                if any(_is_ctx(c) for c in n.comparators) and any(
                    isinstance(op, (ast.In, ast.NotIn)) for op in n.ops
                ):
                    self.reads.append((pos, n.left.value))
                    self.guarded.append((pos, n.left.value))
        # ctx["x"] += ... : lecture + écriture (le Store est déjà capté)
        for n in ast.walk(node):
            if isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Subscript) \
                    and _is_ctx(n.target.value) and _const_str(n.target.slice):
                pos = (n.lineno, n.col_offset)
                self.reads.append((pos, n.target.slice.value))
                self.direct_reads.append((pos, n.target.slice.value))

    def _call(self, n: ast.Call, pos):
        f = n.func
        if isinstance(f, ast.Attribute) and _is_ctx(f.value) and n.args and _const_str(n.args[0]):
            key = n.args[0].value
            if f.attr in ("get", "pop"):
                self.reads.append((pos, key))
            elif f.attr == "setdefault":
                self.reads.append((pos, key))
                self.writes.append((pos, key))
        elif isinstance(f, ast.Name) and n.args and _is_ctx(n.args[0]):
            if f.id == "_trace":
                if len(n.args) > 1 and _const_str(n.args[1]):
                    self.label = n.args[1].value
            else:
                self.calls.append((pos, f.id))

    @staticmethod
    def _keys(pairs):
        return _ordered_unique(k for _, k in sorted(pairs))


def _is_ctx(node) -> bool:
    return isinstance(node, ast.Name) and node.id == "ctx"


def _const_str(node) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, str)


def _comments_by_line(source: str) -> dict:
    out = {}
    for tok in tokenize.generate_tokens(io.StringIO(source).readline):
        if tok.type == tokenize.COMMENT:
            out[tok.start[0]] = tok.string.lstrip("#").strip()
    return out


def _expand(info: _FnInfo, infos: dict, attr: str, seen=frozenset()) -> list:
    """Clés directes puis celles des helpers appelés (transitif, sans cycle)."""
    keys = list(_FnInfo._keys(getattr(info, attr)))
    for _, name in sorted(info.calls):
        if name in infos and name not in seen:
            for k in _expand(infos[name], infos, attr, seen | {name}):
                if k not in keys:
                    keys.append(k)
    return keys


def _sample_delta(fn, ctx: dict) -> dict:
    before = copy.deepcopy(ctx)
    result = fn(copy.deepcopy(ctx))
    if not isinstance(result, dict):
        result = ctx
    return {
        k: copy.deepcopy(v)
        for k, v in result.items()
        if k not in _EXCLUDED - {"input"} and k not in ("_trace", "_chain")
        and (k not in before or before[k] != v)
    }


@lru_cache(maxsize=1)
def _build_specs_cached() -> tuple:
    source = Path(_pieces.__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    comments = _comments_by_line(source)
    infos = {
        node.name: _FnInfo(node)
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }

    raw = []  # (fn, info, requires, provides, reads_required, capability, provenance)
    for fn in _pieces.PIECES:
        info = infos[fn.__name__]
        provides = [k for k in _expand(info, infos, "writes") if k not in _EXCLUDED]
        requires = [
            k for k in _expand(info, infos, "reads")
            if k not in _EXCLUDED and k not in provides
        ]
        guarded = set(_expand(info, infos, "guarded"))
        reads_required = [
            k for k in _expand(info, infos, "direct_reads")
            if k not in _EXCLUDED and k not in provides and k not in guarded
        ]
        label = info.label or fn.__name__
        provenance, _, suffix = label.partition("/")
        capability = comments.get(info.node.lineno) or suffix or fn.__name__
        raw.append((fn, label, provenance, capability, requires, provides, reads_required))

    # Séparer requires (clé fournie par une pièce) et optional_requires
    # (entrée externe lue via ctx.get/in, défaut dans la pièce).
    all_provides = {k for *_x, prov, _r in [(r[0], r[1], r[2], r[3], r[5], r[6]) for r in raw] for k in prov}
    raw2 = []
    for fn, label, provenance, capability, requires, provides, reads_required in raw:
        optional = [k for k in requires if k not in all_provides and k not in reads_required]
        requires = [k for k in requires if k not in optional]
        raw2.append((fn, label, provenance, capability, requires, provides, reads_required, optional))
    raw = raw2

    # Échantillon 1 (isolé, input seul) : delta -> types de sortie,
    # et valeurs échantillon par clé fournie (fournisseur canonique =
    # premier dans l'ordre PIECES).
    sample_values = {}
    output_types = []
    for fn, *_rest in raw:
        delta = _sample_delta(fn, {"input": _SAMPLE_INPUT})
        output_types.append({k: _json_type(v) for k, v in delta.items()})
        for k, v in delta.items():
            sample_values.setdefault(k, v)

    # Échantillon 2 (isolé, amorcé par les fournisseurs) : types d'entrée.
    specs = []
    for (fn, label, provenance, capability, requires, provides, reads_required, optional), out_t in zip(raw, output_types):
        seeded = {"input": _SAMPLE_INPUT}
        for k in requires:
            if k in sample_values:
                seeded[k] = copy.deepcopy(sample_values[k])
        _sample_delta(fn, seeded)  # exécution réelle, résultat non gardé
        input_types = {
            k: (_json_type(seeded[k]) if k in seeded else "unknown")
            for k in requires
        }
        specs.append(PieceSpec(
            id=fn.__name__,
            function=fn,
            provenance=provenance,
            capability=capability,
            requires=tuple(requires),
            provides=tuple(provides),
            input_types=input_types,
            output_types=out_t,
            reads_required=tuple(reads_required),
            optional_requires=tuple(optional),
            label=label,
        ))
    return tuple(specs)


def build_specs() -> list:
    """Contrats des 85 pièces, dans l'ordre canonique PIECES (cachés)."""
    return list(_build_specs_cached())


def manifest_dict() -> dict:
    specs = build_specs()
    return {
        "version": VERSION,
        "total": len(specs),
        "pieces": [s.to_dict() for s in specs],
    }

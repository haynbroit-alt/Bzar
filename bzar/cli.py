"""BZAR v2 — CLI JSON-RPC 2.0, une ligne JSON par requête/réponse.

Méthodes : ``initialize``, ``tools/list``, ``tools/call``
(``{name, arguments}``). Outils : describe, run, compose, validate,
replay, verify. ``compose``/``validate`` délèguent à ``bzar.compose``
et ``verify`` à ``bzar.verifier`` s'ils existent (autre chantier) ;
sinon erreur JSON-RPC propre ``-32601``. Aucune sortie non-JSON
sur stdout ; les notifications (sans ``id``) ne reçoivent pas de réponse.
"""
from __future__ import annotations

import importlib
import json
import sys

from .contracts import VERSION, build_specs, manifest_dict
from .engine import replay, run_dag

_TOOLS = [
    {
        "name": "describe",
        "description": "Manifeste des 85 pièces, ou contrat d'une pièce si piece_id est fourni.",
        "inputSchema": {
            "type": "object",
            "properties": {"piece_id": {"type": "string"}},
            "additionalProperties": False,
        },
    },
    {
        "name": "run",
        "description": "Exécute le DAG (toutes les pièces ou piece_ids) et rend état, journal chaîné, fingerprint, stats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input": {},
                "entree": {},
                "piece_ids": {"type": "array", "items": {"type": "string"}},
                "parallel": {"type": "boolean", "default": True},
                "workers": {"type": "integer", "minimum": 1, "default": 8},
                "fail_ids": {"type": "array", "items": {"type": "string"}},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "compose",
        "description": "Génère une chaîne valide de pièces (bzar.compose.generate_chain/evolve, autre chantier).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "longueur": {"type": "integer", "minimum": 1, "default": 12},
                "seed": {"type": "integer", "default": 0},
                "generations": {"type": "integer", "minimum": 1},
                "population": {"type": "integer", "minimum": 1},
            },
            "additionalProperties": True,
        },
    },
    {
        "name": "validate",
        "description": "Valide une chaîne de pièces (bzar.compose.validate_chain, autre chantier).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "piece_ids": {"type": "array", "items": {"type": "string"}},
                "ids": {"type": "array", "items": {"type": "string"}},
                "chaine": {"type": "array", "items": {"type": "string"}},
            },
            "additionalProperties": True,
        },
    },
    {
        "name": "replay",
        "description": "Ré-exécute les pièces d'un journal et compare fingerprint et chaînes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input": {},
                "entree": {},
                "journal": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["journal"],
            "additionalProperties": False,
        },
    },
    {
        "name": "verify",
        "description": "Vérifie un journal/état (bzar.verifier, autre chantier).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input": {},
                "entree": {},
                "journal": {"type": "array", "items": {"type": "object"}},
                "fingerprint": {"type": "string"},
            },
            "additionalProperties": True,
        },
    },
]


class _RpcError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def _entree(arguments):
    if "entree" in arguments:
        return arguments["entree"]
    return arguments.get("input", "bzar")


def _import_optional(module_name):
    """Module de l'autre chantier s'il existe, sinon erreur propre -32601."""
    try:
        return importlib.import_module(module_name)
    except ModuleNotFoundError as exc:
        if exc.name in (module_name, module_name.rsplit(".", 1)[-1]):
            raise _RpcError(-32601, f"méthode non disponible: {module_name} absent")
        raise


def _delegate(module_name, fn_names, arguments):
    """Repli générique : fn(arguments) ou fn(**arguments), sinon -32601."""
    module = _import_optional(module_name)
    for name in fn_names:
        fn = getattr(module, name, None)
        if callable(fn):
            try:
                return fn(arguments)
            except TypeError:
                return fn(**arguments)
    raise _RpcError(
        -32601,
        f"méthode non disponible: {module_name} sans fonction {'/'.join(fn_names)}",
    )


def _compose(arguments):
    module = _import_optional("bzar.compose")
    longueur = int(arguments.get("longueur", arguments.get("length", 12)))
    seed = int(arguments.get("seed", 0))
    try:
        if "generations" in arguments and callable(getattr(module, "evolve", None)):
            result = module.evolve(
                longueur=longueur,
                generations=int(arguments["generations"]),
                population=int(arguments.get("population", 40)),
                seed=seed,
            )
            return result if isinstance(result, dict) else {"chaine": result}
        if callable(getattr(module, "generate_chain", None)):
            chaine = module.generate_chain(longueur, seed=seed)
            return {"chaine": chaine, "longueur": len(chaine), "seed": seed}
    except ValueError as exc:
        raise _RpcError(-32602, str(exc))
    return _delegate("bzar.compose", ("compose", "run", "main"), arguments)


def _validate(arguments):
    module = _import_optional("bzar.compose")
    ids = arguments.get("piece_ids") or arguments.get("ids") \
        or arguments.get("chaine") or []
    if callable(getattr(module, "validate_chain", None)):
        return module.validate_chain(list(ids))
    return _delegate("bzar.compose", ("validate", "valider"), arguments)


def _verify(arguments):
    module = _import_optional("bzar.verifier")
    data = arguments.get("data") or arguments.get("result") or arguments
    if callable(getattr(module, "verify_journal", None)):
        return module.verify_journal(data)
    return _delegate("bzar.verifier", ("verify", "verifier", "run"), arguments)


def _call_tool(name, arguments):
    if not isinstance(arguments, dict):
        raise _RpcError(-32602, "arguments doit être un objet")
    if name == "describe":
        piece_id = arguments.get("piece_id") or arguments.get("id")
        if piece_id is None:
            return manifest_dict()
        for spec in build_specs():
            if spec.id == piece_id:
                return spec.to_dict()
        raise _RpcError(-32602, f"pièce inconnue: {piece_id}")
    if name == "run":
        try:
            return run_dag(
                _entree(arguments),
                piece_ids=arguments.get("piece_ids"),
                parallel=bool(arguments.get("parallel", True)),
                workers=int(arguments.get("workers", 8)),
                fail_ids=frozenset(arguments.get("fail_ids") or ()),
            )
        except ValueError as exc:
            raise _RpcError(-32602, str(exc))
    if name == "replay":
        journal = arguments.get("journal")
        if not isinstance(journal, list):
            raise _RpcError(-32602, "journal (tableau) requis")
        try:
            return replay(_entree(arguments), journal)
        except (ValueError, KeyError, TypeError) as exc:
            raise _RpcError(-32602, f"journal invalide: {exc}")
    if name == "compose":
        return _compose(arguments)
    if name == "validate":
        return _validate(arguments)
    if name == "verify":
        return _verify(arguments)
    raise _RpcError(-32602, f"outil inconnu: {name}")


def _handle(request):
    if not isinstance(request, dict) or request.get("jsonrpc") != "2.0" \
            or not isinstance(request.get("method"), str):
        raise _RpcError(-32600, "requête JSON-RPC 2.0 invalide")
    method = request["method"]
    params = request.get("params") or {}
    if method == "initialize":
        return {
            "protocolVersion": "2024-11-05",
            "serverInfo": {"name": "bzar", "version": VERSION},
            "capabilities": {"tools": {}},
        }
    if method == "tools/list":
        return {"tools": _TOOLS}
    if method == "tools/call":
        if not isinstance(params, dict) or "name" not in params:
            raise _RpcError(-32602, "params {name, arguments} requis")
        result = _call_tool(params["name"], params.get("arguments") or {})
        return {
            "content": [{"type": "text",
                         "text": json.dumps(result, ensure_ascii=False)}],
            "structuredContent": result,
            "isError": False,
        }
    raise _RpcError(-32601, f"méthode inconnue: {method}")


def main(argv=None) -> int:
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        request_id = None
        try:
            try:
                request = json.loads(line)
            except json.JSONDecodeError as exc:
                raise _RpcError(-32700, f"JSON invalide: {exc.msg}")
            if isinstance(request, dict):
                request_id = request.get("id")
            result = _handle(request)
            if request_id is None:
                continue  # notification : pas de réponse
            response = {"jsonrpc": "2.0", "id": request_id, "result": result}
        except _RpcError as exc:
            if request_id is None and exc.code != -32700:
                continue
            response = {"jsonrpc": "2.0", "id": request_id,
                        "error": {"code": exc.code, "message": exc.message}}
        except Exception as exc:  # jamais de traceback sur stdout
            response = {"jsonrpc": "2.0", "id": request_id,
                        "error": {"code": -32603,
                                  "message": f"{type(exc).__name__}: {exc}"[:200]}}
        out.write(json.dumps(response, ensure_ascii=False) + "\n")
        out.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

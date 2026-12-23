"""BZAR v3 — ligne de commande de l'objet puzzle.

    python -m bzar.v3 run [MOT] [--sortie FICHIER] [--sequentiel]
    python -m bzar.v3 verify FICHIER
    python -m bzar.v3 replay FICHIER
    python -m bzar.v3 manifest

run exécute les 42 pièces, écrit le résultat JSON (état, journal chaîné,
empreinte) et le fait contrôler par le vérificateur indépendant
bzar.verifier. Code de sortie 0 si toutes les pièces sont ok et si le
journal est valide ; 1 sinon ; 2 si les arguments sont invalides.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..engine import replay, run_dag
from ..verifier import verify_journal
from .contracts_v3 import build_specs_v3, manifest_v3


def _emit(obj) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n")


def _load(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m bzar.v3", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_run = sub.add_parser("run")
    p_run.add_argument("mot", nargs="?", default="bzar")
    p_run.add_argument("--sortie")
    p_run.add_argument("--sequentiel", action="store_true")
    p_ver = sub.add_parser("verify")
    p_ver.add_argument("fichier")
    p_rep = sub.add_parser("replay")
    p_rep.add_argument("fichier")
    sub.add_parser("manifest")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 2 if exc.code else 0

    if args.cmd == "manifest":
        _emit(manifest_v3())
        return 0
    specs = build_specs_v3()
    if args.cmd == "run":
        result = run_dag(args.mot, parallel=not args.sequentiel, specs=specs)
        verdict = verify_journal(result)
        result["verification"] = verdict
        if args.sortie:
            Path(args.sortie).write_text(
                json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False, indent=1) + "\n",
                encoding="utf-8")
        st = result["stats"]
        _emit({"ok": st["ok"], "error": st["error"], "skipped": st["skipped"],
               "niveaux": st["nb_niveaux"], "fingerprint": result["fingerprint"],
               "scellement": result["state"].get("scellement"),
               "journal_valide": verdict["valide"], "duree_ms": st["durée_ms"]})
        complet = st["ok"] == st["total"] and verdict["valide"]
        return 0 if complet else 1
    try:
        data = _load(args.fichier)
    except (OSError, json.JSONDecodeError) as exc:
        _emit({"erreur": "fichier illisible: " + str(exc)})
        return 2
    if args.cmd == "verify":
        verdict = verify_journal(data)
        _emit(verdict)
        return 0 if verdict["valide"] else 1
    if not isinstance(data, dict) or not isinstance(data.get("journal"), list):
        _emit({"erreur": "journal absent"})
        return 2
    res = replay(data.get("input", "bzar"), data["journal"], specs=specs)
    _emit(res)
    return 0 if res["identique"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

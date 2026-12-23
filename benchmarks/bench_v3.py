"""BZAR v3 — mesures de performance (aucun chiffre écrit à la main).

    python benchmarks/bench_v3.py [--repetitions 5]

Écrit benchmarks/v3_resultats.json : temps par pièce (exécution isolée, médiane),
temps de l'objet complet en parallèle et en séquentiel, démarrage à froid
(cache de compilation vide) et à chaud.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def mediane_ms(fn, n):
    vals = []
    for _ in range(n):
        t = time.perf_counter()
        fn()
        vals.append((time.perf_counter() - t) * 1000)
    return round(statistics.median(vals), 3), round(min(vals), 3), round(max(vals), 3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repetitions", type=int, default=5)
    args = ap.parse_args()
    from bzar.engine import run_dag
    from bzar.v3.contracts_v3 import build_specs_v3

    t = time.perf_counter()
    specs = build_specs_v3()
    contrats_ms = round((time.perf_counter() - t) * 1000, 3)
    run_dag("bzar", specs=specs)  # préchauffage (imports, binaires en cache)

    par_piece = {}
    for s in specs:
        med, lo, hi = mediane_ms(lambda s=s: s.function({"input": "bzar", **_deps(s)}), args.repetitions)
        par_piece[s.id] = {"mediane_ms": med, "min_ms": lo, "max_ms": hi, "langage": LANG.get(s.provenance, "?")}

    par = mediane_ms(lambda: run_dag("bzar", specs=specs, parallel=True), args.repetitions)
    seq = mediane_ms(lambda: run_dag("bzar", specs=specs, parallel=False), args.repetitions)

    froid = []
    for _ in range(2):
        with tempfile.TemporaryDirectory() as d:
            env = {**os.environ, "BZAR_V3_CACHE": d, "PYTHONDONTWRITEBYTECODE": "1"}
            code = ("import sys,time; sys.path.insert(0, %r); t=time.perf_counter();"
                    "from bzar.v3.contracts_v3 import build_specs_v3; from bzar.engine import run_dag;"
                    "r=run_dag('bzar', specs=build_specs_v3());"
                    "print(round((time.perf_counter()-t)*1000,3), r['stats']['ok'])") % str(ROOT)
            p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, timeout=900)
            ms, ok = p.stdout.split()[-2:]
            froid.append({"ms": float(ms), "ok": int(ok)})

    res = {
        "repetitions": args.repetitions,
        "python": platform.python_version(),
        "machine": platform.machine(),
        "contrats_ast_ms": contrats_ms,
        "objet_complet_parallele_ms": {"mediane": par[0], "min": par[1], "max": par[2]},
        "objet_complet_sequentiel_ms": {"mediane": seq[0], "min": seq[1], "max": seq[2]},
        "demarrage_froid_processus_neuf_ms": froid,
        "par_piece_isolee": dict(sorted(par_piece.items(), key=lambda kv: -kv[1]["mediane_ms"])),
    }
    out = ROOT / "benchmarks" / "v3_resultats.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "par_piece_isolee"}, ensure_ascii=False))
    for k, v in res["par_piece_isolee"].items():
        print(f"{k:18s} {v['mediane_ms']:10.3f} ms")


def _deps(spec):
    base = _BASE
    return {k: base[k] for k in spec.requires if k in base}


LANG = {}
_BASE = {}

if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    from bzar.engine import run_dag as _r
    from bzar.v3.contracts_v3 import build_specs_v3 as _b, manifest_v3 as _m
    _BASE = _r("bzar", specs=_b())["state"]
    LANG = {p["source"].get("depot"): p["source"].get("langage") for p in _m()["pieces"]}
    main()

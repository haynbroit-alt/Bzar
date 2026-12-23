"""BZAR v3 — ponts multi-langages pour les pièces vendored.

Chaque technologie tourne dans son langage d'origine :
- Python  : import direct du module vendored (load_py), même interpréteur ;
- JS      : sous-processus node exécutant bridges/js_bridge.mjs ;
- Go      : binaire origen compilé depuis les sources vendored (mis en cache) ;
- Rust    : binaire knolo_verify compilé depuis le crate vendored (mis en cache) ;
- HTML    : le script embarqué dans la page vendored est extrait puis exécuté par Node.

Règles :
- aucune donnée d'exécution dans le dépôt : caches et temporaires sous le
  répertoire temporaire système (ou BZAR_V3_CACHE) ;
- un outil absent (node, go, cargo) lève OutilAbsent : la pièce est alors
  chaînée en erreur honnête par le moteur, l'objet continue ;
- sorties JSON strictes (NaN/Infinity refusés) pour garder le journal canonique.
"""
from __future__ import annotations

import hashlib
import importlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
VENDOR = HERE / "vendor"
BRIDGES = HERE / "bridges"
TIMEOUT_S = 120
# Le dépôt vendored reste propre : aucun __pycache__ écrit à côté des sources copiées.
sys.dont_write_bytecode = True


class OutilAbsent(RuntimeError):
    """Un langage ou outil requis n'est pas disponible sur la machine."""


class PieceErreur(RuntimeError):
    """La technologie vendored a refusé l'entrée ou a échoué."""


def cache_dir() -> Path:
    base = os.environ.get("BZAR_V3_CACHE") or os.path.join(tempfile.gettempdir(), "bzar-v3-cache")
    p = Path(base)
    p.mkdir(parents=True, exist_ok=True)
    return p


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _tree_hash(root: Path, suffixes: tuple) -> str:
    h = hashlib.sha256()
    for f in sorted(p for p in root.rglob("*") if p.is_file() and p.suffix in suffixes):
        h.update(str(f.relative_to(root)).encode())
        h.update(f.read_bytes())
    return h.hexdigest()


def strict_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False)


# ---------------------------------------------------------------- Python
_LOADED = {}


def vendor_path(sub: str) -> Path:
    p = VENDOR / sub
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
    return p


def load_py(sub: str, module: str):
    """Importe un module vendored comme paquet/module normal (chemin ajouté à sys.path)."""
    vendor_path(sub)
    key = (sub, module)
    if key not in _LOADED:
        _LOADED[key] = importlib.import_module(module)
    return _LOADED[key]


def load_py_file(sub: str, filename: str, name: str):
    """Charge un fichier .py vendored sous un nom unique (évite les collisions de noms)."""
    if name in sys.modules:
        return sys.modules[name]
    path = VENDOR / sub / filename
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    try:
        spec.loader.exec_module(mod)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return mod


# ---------------------------------------------------------------- Node / JS
def _node() -> str:
    exe = shutil.which("node")
    if not exe:
        raise OutilAbsent("node introuvable : pièce JavaScript non exécutable")
    return exe


def run_js(bridge_input: dict) -> dict:
    proc = subprocess.run(
        [_node(), str(BRIDGES / "js_bridge.mjs")],
        input=json.dumps(bridge_input, ensure_ascii=False),
        capture_output=True, text=True, timeout=TIMEOUT_S,
        env={**os.environ, "TZ": "UTC", "LC_ALL": "C.UTF-8"},
    )
    if proc.returncode != 0:
        raise PieceErreur(f"node code {proc.returncode}: {proc.stderr.strip()[-300:]}")
    try:
        out = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise PieceErreur(f"sortie node non JSON: {exc}") from exc
    if not out.get("ok"):
        raise PieceErreur(f"{bridge_input.get('piece')}: {out.get('erreur')}")
    return out["resultat"]


# ---------------------------------------------------------------- Go
def origen_binary() -> Path:
    go = shutil.which("go")
    src = VENDOR / "origen"
    digest = _tree_hash(src, (".go", ".mod"))[:16]
    out = cache_dir() / f"origen-{digest}"
    if out.exists():
        return out
    if not go:
        raise OutilAbsent("go introuvable : pièce origen (Go) non compilable")
    tmp = out.with_suffix(".tmp")
    env = {**os.environ, "GOFLAGS": "-mod=mod", "GOTOOLCHAIN": "local", "CGO_ENABLED": "0"}
    proc = subprocess.run([go, "build", "-trimpath", "-o", str(tmp), "./cmd/origen"],
                          cwd=src, capture_output=True, text=True, timeout=600, env=env)
    if proc.returncode != 0:
        raise PieceErreur(f"compilation origen: {proc.stderr.strip()[-300:]}")
    os.replace(tmp, out)
    return out


def run_origen(command: str, manifest: dict, result: dict | None = None) -> dict:
    binary = origen_binary()
    with tempfile.TemporaryDirectory(dir=cache_dir()) as d:
        mp = Path(d) / "manifest.json"
        mp.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        args = [str(binary), command, str(mp)]
        if result is not None:
            rp = Path(d) / "result.json"
            rp.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
            args.append(str(rp))
        proc = subprocess.run(args, capture_output=True, text=True, timeout=TIMEOUT_S)
    if command == "verify":
        return {"code": proc.returncode, "sortie": proc.stdout.strip()[-300:],
                "erreur": proc.stderr.strip()[-300:]}
    if proc.returncode != 0:
        raise PieceErreur(f"origen code {proc.returncode}: {proc.stderr.strip()[-300:]}")
    return json.loads(proc.stdout)


# ---------------------------------------------------------------- Rust
def knolo_binary() -> Path:
    src = VENDOR / "knolo"
    digest = _tree_hash(src, (".rs", ".toml", ".lock", ".json", ".bin", ".cbor"))[:16]
    out = cache_dir() / f"knolo_verify-{digest}"
    if out.exists():
        return out
    cargo = shutil.which("cargo")
    if not cargo:
        raise OutilAbsent("cargo introuvable : pièce knolo (Rust) non compilable")
    target = cache_dir() / f"knolo-target-{digest}"
    proc = subprocess.run([cargo, "build", "--release", "--offline",
                           "--target-dir", str(target)],
                          cwd=src, capture_output=True, text=True, timeout=900)
    if proc.returncode != 0:
        raise PieceErreur(f"compilation knolo: {proc.stderr.strip()[-300:]}")
    shutil.copy2(target / "release" / "knolo_verify", out)
    return out


def run_knolo(image: Path) -> dict:
    binary = knolo_binary()
    proc = subprocess.run([str(binary), str(image)], capture_output=True, text=True, timeout=TIMEOUT_S)
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise PieceErreur(f"sortie knolo non JSON (code {proc.returncode}): {exc}") from exc
    data["code"] = proc.returncode
    return data

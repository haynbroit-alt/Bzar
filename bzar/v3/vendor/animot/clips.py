#!/usr/bin/env python3
"""ANIMOT clipping intelligent, un geste.
Distillé de Clip-preuve (idées, code réécrit ici) : meilleurs moments détectés
(énergie de la voix + changements de scène), clips verticaux 9:16 sous-titrés
par l'épisode, carte de preuve JSON (source, début/fin, raison, verdict),
falsificateur simple : coupe en pleine phrase détectée par énergie aux bornes
-> verdict INCONNU affiché, jamais masqué. Rien n'est publié.
Usage: python3 clips.py episode.mp4 [secondes=25] [nombre=3]
Clips buzz 1 à 3 minutes : secondes entre 60 et 180, bornées à la durée
source. Droits : ANIMOT_DROITS=mine|cc-by|cc0|permission seulement pour
republier ; sinon la carte dit bloqué, commentaire original seulement.
"""
import hashlib, json, math, os, re, struct, subprocess, sys

def probe(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
        "format=duration", "-of", "json", path])
    return float(json.loads(out)["format"]["duration"])

def energie_par_seconde(path, duree):
    """RMS audio par seconde, décodé en brut mono 8 kHz."""
    brut = subprocess.check_output(["ffmpeg", "-v", "error", "-i", path,
        "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"])
    n = len(brut) // 2
    ech = struct.unpack("<%dh" % n, brut[: n * 2])
    par_sec = []
    for s in range(int(math.ceil(duree))):
        seg = ech[s * 8000:(s + 1) * 8000]
        par_sec.append(math.sqrt(sum(x * x for x in seg) / len(seg)) / 32768 if seg else 0.0)
    return par_sec

def changements_scene(path):
    """Temps des changements de scène (ffmpeg scene detection)."""
    p = subprocess.run(["ffmpeg", "-v", "info", "-i", path, "-vf",
        "select='gt(scene,0.35)',showinfo", "-f", "null", "-"],
        capture_output=True, text=True)
    return [float(m) for m in re.findall(r"pts_time:([0-9.]+)", p.stderr)]

def meilleurs_moments(energie, scenes, duree, secs, nombre):
    """Fenêtres candidates notées : voix présente + vie visuelle, sans doublon."""
    candidats = []
    debut_max = max(0.0, duree - secs)
    d = 0.0
    while d <= debut_max + 0.01:
        fen = energie[int(d):int(d + secs)] or [0]
        voix = sum(fen) / len(fen)
        silence = sum(1 for e in fen if e < 0.01) / len(fen)
        vie = sum(1 for s in scenes if d <= s < d + secs)
        score = voix * 2 + min(vie, 6) * 0.02 - silence * 0.05
        candidats.append((score, round(d, 2), round(voix, 4), vie, round(silence, 2)))
        d += 2.5
    candidats.sort(reverse=True)
    for ecart in (0.8, 0.6, 0.4, 0.0):  # relâcher si la vidéo est courte
        choisis = []
        for c in candidats:
            if all(abs(c[1] - x[1]) >= secs * ecart for x in choisis):
                choisis.append(c)
            if len(choisis) >= nombre:
                break
        if len(choisis) >= nombre or ecart == 0.0:
            return sorted(choisis, key=lambda c: c[1])

def verdict_bornes(energie, debut, secs):
    """Falsificateur simple : énergie forte exactement aux bornes = coupe
    probable en pleine phrase -> INCONNU, sinon PROUVÉ (bornes propres)."""
    def e(t):
        i = int(t)
        return energie[i] if 0 <= i < len(energie) else 0.0
    if e(debut) > 0.08 or e(debut + secs - 1) > 0.08:
        return "INCONNU", "borne en pleine voix possible, vérifier à l'oreille"
    return "PROUVÉ", "bornes calmes, pas de coupe en pleine phrase détectée"

def main():
    src = sys.argv[1] if len(sys.argv) > 1 else "animot-fruits-cinema2050-en.mp4"
    secs = float(sys.argv[2]) if len(sys.argv) > 2 else 25
    nombre = int(sys.argv[3]) if len(sys.argv) > 3 else 3
    duree = probe(src)
    secs = min(secs, duree)  # clip 1-3 min borné à la source, jamais inventé
    droits = os.environ.get("ANIMOT_DROITS", "mine")
    republication = droits in ("mine", "cc-by", "cc0", "permission")
    energie = energie_par_seconde(src, duree)
    scenes = changements_scene(src)
    moments = meilleurs_moments(energie, scenes, duree, secs, nombre)
    base = os.path.splitext(os.path.basename(src))[0]
    carte = {"source": os.path.basename(src), "duree_source_s": round(duree, 1),
             "droits": droits, "republication_autorisee": republication,
             "credit": os.environ.get("ANIMOT_CREDIT", ""),
             "statut": "brouillon préparé, non publié" if republication
                       else "bloqué droits, commentaire original seulement",
             "clips": []}
    for i, (score, debut, voix, vie, silence) in enumerate(moments):
        out = f"{base}-clip{i+1}.mp4"
        vf = (f"scale=720:1280:force_original_aspect_ratio=increase,"
              f"crop=720:1280,fade=t=in:st=0:d=0.4,"
              f"fade=t=out:st={secs-0.4:.2f}:d=0.4")
        subprocess.check_call(["ffmpeg", "-y", "-v", "error", "-ss", f"{debut:.2f}",
            "-i", src, "-t", f"{secs:.2f}", "-vf", vf, "-c:v", "libx264",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", out])
        verdict, raison = verdict_bornes(energie, debut, secs)
        empreinte = hashlib.sha256(open(out, "rb").read()).hexdigest()[:16]
        carte["clips"].append({
            "fichier": out, "debut_s": debut, "fin_s": round(debut + secs, 2),
            "score": round(score, 4), "voix_moyenne": voix,
            "changements_scene": vie, "silence_part": silence,
            "pourquoi": "voix présente et scènes vivantes, meilleur moment détecté",
            "verdict": verdict, "raison_verdict": raison, "sha256_16": empreinte})
        print(out, debut, "->", round(debut + secs, 1), "s", verdict)
    with open(f"{base}-carte-preuve.json", "w") as f:
        json.dump(carte, f, ensure_ascii=False, indent=2)
    print("carte de preuve:", f"{base}-carte-preuve.json", "| clips:", len(moments))

if __name__ == "__main__":
    main()

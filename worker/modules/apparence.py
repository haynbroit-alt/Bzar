"""BZAR decide de son apparence. Aucune forme n'est imposee.

REGLE DE GENERATION (corrections de Qui, a la lettre) :
- Ce n'est pas a l'agent de decider a quoi ressemble le site.
  C'est l'objet BZAR qui decide.
- Cherche pas lui donner une forme : aucune forme imposee, pas de
  puzzle dessine, pas de spirale, pas de grille, pas de silhouette
  choisie par l'agent, aucune forme decorative decidee par l'agent.
- L'ecran reste sans forme propre : seule l'execution de l'objet
  produit ce qui apparait, et ca peut ne ressembler a rien de connu.
- L'agent ecrit uniquement le MECANISME : des transducteurs neutres
  (octet -> coordonnee, octet -> teinte, octet -> sommet, octet ->
  frequence). Il n'y a aucun vocabulaire de formes, aucune
  topologie, aucune matiere, aucune police, aucune gamme dans ce
  fichier : chaque contour est un polygone irregulier dont les
  sommets sont lus dans le delta et la chaine de la piece.
- L'OBJET choisit toutes les valeurs : execution des 85 pieces,
  contrats (requires/provides), journal chaine SHA-256, empreinte
  finale et composition (graine tiree de l'empreinte) determinent
  contours, couleurs, positions, mouvements, sons et ordre.
- Chaque entree donne un site different decide par l'objet ;
  meme entree = meme empreinte = meme apparence, reproductible.
"""
import hashlib
import json
import math

try:  # Worker (modules plats) et package local
    from engine import run_dag
    from compose import generate_chain, validate_chain, fitness
    from contracts import MANIFEST
    from verifier import verify_journal
except ImportError:  # pragma: no cover
    from .engine import run_dag
    from .compose import generate_chain, validate_chain, fitness
    from .contracts import MANIFEST
    from .verifier import verify_journal

REGLE = (
    "Aucune forme imposee : l'agent ecrit le mecanisme, l'objet "
    "choisit l'apparence. Execution des 85 pieces, contrats, journal "
    "chaine, empreinte et composition determinent contours, couleurs, "
    "positions, mouvements, sons et ordre. L'ecran n'a pas de forme "
    "propre. Meme entree = meme apparence."
)


def _flux(*morceaux):
    """Flux d'octets deterministe tire des donnees de l'objet."""
    graine = "|".join(str(m) for m in morceaux).encode("utf-8")
    compteur = 0
    while True:
        bloc = hashlib.sha256(graine + b"#" + str(compteur).encode()).digest()
        for octet in bloc:
            yield octet
        compteur += 1


def _prendre(flux, n):
    return [next(flux) for _ in range(n)]


def generer_apparence(entree):
    """Execute BZAR et laisse l'objet produire ce qui apparait."""
    entree = str(entree)[:5000]
    resultat = run_dag(entree, parallel=False)
    empreinte = resultat["fingerprint"]
    journal = resultat["journal"]
    contrats = {p["id"]: p for p in MANIFEST["pieces"]}

    # Composition decidee par l'objet : graine = debut de l'empreinte.
    # Elle ne dessine rien ; elle dit seulement qui attire qui.
    graine_compose = int(empreinte[:8], 16)
    chaine = generate_chain(len(journal), seed=graine_compose)
    voisins = {}
    for i, pid in enumerate(chaine):
        voisins[pid] = [chaine[i - 1]] if i > 0 else []
        if i + 1 < len(chaine):
            voisins[pid].append(chaine[i + 1])

    # Decisions globales : lues dans l'empreinte, aucune forme.
    g = _flux("global", empreinte)
    b = _prendre(g, 16)
    global_ = {
        "fond_teinte": (b[0] / 255) * 360,
        "fond_saturation": (b[1] / 255) * 90,
        "fond_luminosite": (b[2] / 255) * 14,
        "accent_teinte": (b[3] / 255) * 360,
        "gravite": 0.2 + (b[4] / 255) * 1.8,
        "tourbillon": ((b[5] / 255) - 0.5) * 2,
        "vitesse": 0.4 + (b[6] / 255) * 1.6,
        "duree_assemblage_ms": 2600 + (b[7] % 40) * 110,
        "vibration": [8 + (b[8] % 40), 20 + (b[9] % 60), 8 + (b[10] % 40)],
        "derive_fond": ((b[11] / 255) - 0.5) * 2,
    }

    pieces = []
    for entree_journal in journal:
        pid = entree_journal["piece"]
        contrat = contrats.get(pid, {})
        f = _flux("piece", empreinte, pid,
                  entree_journal.get("delta_hash", ""),
                  entree_journal.get("chain", ""))
        o = _prendre(f, 64)
        # Contour sans nom : sommets lus dans le delta et la chaine.
        # Nombre de sommets, angles et rayons viennent de l'objet.
        nombre_sommets = 3 + (o[0] % 9)
        sommets = []
        angle = (o[1] / 255) * math.tau
        for k in range(nombre_sommets):
            angle += 0.25 + (o[2 + k] / 255) * (math.tau / nombre_sommets)
            rayon = 0.25 + (o[16 + k] / 255) * 1.15
            sommets.append([round(angle, 6), round(rayon, 6)])
        pieces.append({
            "id": pid,
            "label": contrat.get("label", pid),
            "provenance": contrat.get("provenance", ""),
            "capability": contrat.get("capability", ""),
            "seq": entree_journal["seq"],
            "statut": entree_journal.get("status", ""),
            "detail": entree_journal.get("detail", ""),
            "delta_hash": entree_journal.get("delta_hash", ""),
            "chain": entree_journal.get("chain", ""),
            "voisins": voisins.get(pid, []),
            "sommets": sommets,
            "teinte": (o[28] / 255) * 360,
            "saturation": (o[29] / 255) * 100,
            "luminosite": 18 + (o[30] / 255) * 64,
            "alpha": 0.35 + (o[31] / 255) * 0.65,
            "taille": 6 + len(contrat.get("provides", [])) * 2.4
                      + (o[32] / 255) * 10,
            "repos_x": 0.04 + (o[33] / 255) * 0.92,
            "repos_y": 0.05 + (o[34] / 255) * 0.80,
            "cible_x": 0.04 + (o[35] / 255) * 0.92,
            "cible_y": 0.05 + (o[36] / 255) * 0.80,
            "derive_x": ((o[37] / 255) - 0.5) * 2,
            "derive_y": ((o[38] / 255) - 0.5) * 2,
            "rotation_vitesse": ((o[39] / 255) - 0.5) * 0.03,
            "rotation_depart": (o[40] / 255) * math.tau,
            "son_hz": 60 * (2 ** ((o[41] % 36) / 12)),
            "son_duree": 0.12 + (o[42] / 255) * 0.55,
            "eclat": 0.4 + (o[43] / 255) * 0.6,
        })

    spec = {
        "regle": REGLE,
        "entree": entree,
        "empreinte": empreinte,
        "verdict": (resultat.get("state") or {}).get("verdict", ""),
        # Compteurs stables seulement : aucune mesure de temps ne doit
        # changer l'apparence, meme entree = meme site.
        "stats": {k: (resultat.get("stats") or {}).get(k)
                  for k in ("total", "ok", "error", "skipped")},
        "verification": verify_journal(resultat),
        "global": global_,
        "pieces": pieces,
        "composition": {
            "graine": graine_compose,
            "chaine": chaine,
            "validation": validate_chain(chaine),
            "fitness": fitness(chaine),
        },
    }
    canonique = json.dumps(spec, sort_keys=True, ensure_ascii=False,
                           separators=(",", ":"))
    spec["spec_hash"] = hashlib.sha256(canonique.encode("utf-8")).hexdigest()
    return spec

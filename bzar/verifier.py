"""BZAR v2 — vérificateur indépendant de journal.

Aucun import du package ``bzar`` : bibliothèque standard seule, pour que la
vérification ne dépende pas du code vérifié.

Format attendu (produit par ``engine.run_dag``) : un dict contenant au
minimum ``journal`` (liste d'entrées) et ``fingerprint``. Chaque entrée :
``{seq, piece, status, detail, delta_hash, prev, chain}`` avec
``chain = sha256(f"{prev}|{seq}|{piece}|{status}|{detail}|{delta_hash}")``.

Usage CLI :
    python3 bzar/verifier.py fichier.json
Le fichier peut contenir le résultat complet de ``run_dag`` ou simplement
``{journal, fingerprint}``. Sortie JSON sur stdout ; code de sortie 0 si
valide, 1 si invalide, 2 si le fichier est illisible.
"""

import hashlib
import json
import sys

_CHAMPS = ("seq", "piece", "status", "detail", "delta_hash", "prev", "chain")
_GENESIS = "0" * 64


def _chain(prev, seq, piece, status, detail, delta_hash):
    """Recalcule un maillon exactement selon la formule du moteur."""
    payload = f"{prev}|{seq}|{piece}|{status}|{detail}|{delta_hash}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def verify_journal(data):
    """Vérifie un journal chaîné.

    ``data`` : dict ``run_dag`` complet ou ``{journal, fingerprint}``
    (une liste seule est aussi acceptée comme journal, sans fingerprint
    à confronter).

    Retourne ``{valide, erreurs, pieces, fingerprint, ...}`` où
    ``pieces`` est le nombre d'entrées, ``fingerprint`` l'empreinte
    recalculée (dernier maillon recalculé, ``None`` si journal vide) et
    ``fingerprint_fourni`` celle présente dans les données.
    """
    erreurs = []

    if isinstance(data, list):
        journal, fingerprint_fourni = data, None
        fingerprint_present = False
    elif isinstance(data, dict):
        journal = data.get("journal")
        fingerprint_fourni = data.get("fingerprint")
        fingerprint_present = "fingerprint" in data
    else:
        return {
            "valide": False,
            "erreurs": [f"données de type {type(data).__name__}, dict ou liste attendu"],
            "pieces": 0,
            "pieces_ids": [],
            "fingerprint": None,
            "fingerprint_fourni": None,
        }

    if not isinstance(journal, list):
        return {
            "valide": False,
            "erreurs": ["champ 'journal' absent ou pas une liste"],
            "pieces": 0,
            "pieces_ids": [],
            "fingerprint": None,
            "fingerprint_fourni": fingerprint_fourni,
        }

    pieces_ids = []
    seq_precedent = None
    chain_precedent = None  # chain fourni de l'entrée précédente
    fingerprint_recalcule = None

    for index, entree in enumerate(journal):
        ou = f"entrée {index}"
        if not isinstance(entree, dict):
            erreurs.append(f"{ou} : pas un dict ({type(entree).__name__})")
            chain_precedent = None
            continue

        manquants = [c for c in _CHAMPS if c not in entree]
        if manquants:
            erreurs.append(f"{ou} : champs manquants {manquants}")
            # Sans tous les champs, aucun recalcul fiable pour cette entrée.
            chain_precedent = entree.get("chain")
            if "piece" in entree:
                pieces_ids.append(entree["piece"])
            continue

        seq = entree["seq"]
        piece = entree["piece"]
        pieces_ids.append(piece)
        ou = f"entrée {index} (seq={seq!r}, piece={piece!r})"

        # seq : entier, strictement croissante.
        if isinstance(seq, bool) or not isinstance(seq, int):
            erreurs.append(f"{ou} : seq n'est pas un entier")
        else:
            if seq_precedent is not None and seq <= seq_precedent:
                erreurs.append(
                    f"{ou} : seq {seq} non strictement croissante "
                    f"(précédente {seq_precedent})"
                )
            seq_precedent = seq

        # prev : chaîné sur le chain fourni de l'entrée précédente.
        # (La valeur genesis de la première entrée n'est pas imposée :
        # seule la formule de chain la contraint, via le recalcul.)
        if index > 0 and chain_precedent is not None and entree["prev"] != chain_precedent:
            erreurs.append(
                f"{ou} : prev ne correspond pas au chain de l'entrée précédente"
            )

        # chain : recalcul indépendant depuis les champs fournis.
        recalcule = _chain(
            entree["prev"], seq, piece, entree["status"],
            entree["detail"], entree["delta_hash"],
        )
        if recalcule != entree["chain"]:
            erreurs.append(f"{ou} : chain invalide (recalcul différent)")
        fingerprint_recalcule = recalcule
        chain_precedent = entree["chain"]

    # Fingerprint final : dernier maillon recalculé.
    if journal:
        if not fingerprint_present:
            erreurs.append("fingerprint absent des données")
        elif fingerprint_fourni != fingerprint_recalcule:
            erreurs.append(
                "fingerprint final différent du dernier maillon recalculé"
            )
    else:
        if fingerprint_present and fingerprint_fourni not in (None, "", _GENESIS):
            erreurs.append("journal vide mais fingerprint non genesis")
        fingerprint_recalcule = None

    return {
        "valide": not erreurs,
        "erreurs": erreurs,
        "pieces": len(journal),
        "pieces_ids": pieces_ids,
        "fingerprint": fingerprint_recalcule,
        "fingerprint_fourni": fingerprint_fourni,
    }


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 1:
        print(json.dumps({
            "valide": False,
            "erreurs": ["usage : python3 bzar/verifier.py fichier.json"],
            "pieces": 0,
            "fingerprint": None,
        }, ensure_ascii=False, indent=2))
        return 2
    try:
        with open(argv[0], "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as exc:
        print(json.dumps({
            "valide": False,
            "erreurs": [f"fichier illisible : {exc}"],
            "pieces": 0,
            "fingerprint": None,
        }, ensure_ascii=False, indent=2))
        return 2
    resultat = verify_journal(data)
    print(json.dumps(resultat, ensure_ascii=False, indent=2))
    return 0 if resultat["valide"] else 1


if __name__ == "__main__":
    sys.exit(main())

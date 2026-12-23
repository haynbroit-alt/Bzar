# Générateur de tâches du noyau. Graine fixe -> tâches reproductibles.
import random, math, json

def _csv(rows, sep=";"):
    return "\n".join(sep.join(str(c) for c in r) for r in rows) + "\n"

def t_somme(rng):
    n = rng.randint(8, 25); vals = [round(rng.uniform(-200, 400), 2) for _ in range(n)]
    txt = _csv([["Date", "Libellé", "Montant"]] + [[f"{i%28+1:02d}/04/2026", f"Op {i}", f"{v:.2f}".replace(".", ",")] for i, v in enumerate(vals)])
    return {"famille": "somme_montants", "consigne": "Donne la somme de tous les montants du relevé (colonne Montant).", "entree": txt, "attendu": round(sum(vals), 2), "type": "nombre"}

def t_nb_ops(rng):
    n = rng.randint(6, 30); vals = [round(rng.uniform(1, 90), 2) for _ in range(n)]
    txt = _csv([["date", "label", "amount"]] + [[f"2026-05-{i%28+1:02d}", f"x{i}", f"{v:.2f}"] for i, v in enumerate(vals)], ",")
    return {"famille": "nombre_operations", "consigne": "Combien d'opérations contient ce relevé ?", "entree": txt, "attendu": n, "type": "nombre"}

def t_copies(rng):
    n = rng.randint(15, 30); base = []
    for i in range(n):
        cat = "courses" if i % 2 else "transport"
        base.append([f"{i%28+1:02d}/03/2026", f"Op {cat} {i%4}", f"-{15 + (i*7) % 6},00", cat])
    d = rng.randint(1, 4)
    rows = base + [list(base[k*3]) for k in range(d)]
    return {"famille": "copies_exactes", "consigne": "Compte les copies exactes : lignes du relevé strictement identiques à une ligne précédente (même date, libellé, montant, catégorie).", "entree": _csv([["Date", "Libellé", "Montant", "Catégorie"]] + rows), "attendu": d, "type": "nombre"}

def t_negatifs(rng):
    n = rng.randint(10, 30); vals = [round(rng.uniform(-100, 100), 2) for _ in range(n)]
    txt = _csv([["Date", "Libellé", "Montant"]] + [[f"{i%28+1:02d}/06/2026", f"Op {i}", f"{v:.2f}".replace(".", ",")] for i, v in enumerate(vals)])
    return {"famille": "depenses", "consigne": "Combien d'opérations sont des dépenses (montant négatif) ?", "entree": txt, "attendu": sum(v < 0 for v in vals), "type": "nombre"}

def t_somme_depenses(rng):
    n = rng.randint(10, 30); vals = [round(rng.uniform(-100, 100), 2) for _ in range(n)]
    txt = _csv([["Date", "Libellé", "Montant"]] + [[f"{i%28+1:02d}/06/2026", f"Op {i}", f"{v:.2f}".replace(".", ",")] for i, v in enumerate(vals)])
    return {"famille": "total_depenses", "consigne": "Donne le total des dépenses, c'est-à-dire la somme des montants négatifs (un nombre négatif).", "entree": txt, "attendu": round(sum(v for v in vals if v < 0), 2), "type": "nombre"}

def t_moyenne_ventes(rng):
    n = rng.randint(8, 20); vals = [rng.randint(5, 300) for _ in range(n)]
    txt = _csv([["jour", "ventes"]] + [[i + 1, v] for i, v in enumerate(vals)], ",")
    return {"famille": "moyenne", "consigne": "Donne la moyenne de la colonne ventes.", "entree": txt, "attendu": sum(vals) / n, "type": "nombre"}

def t_mediane(rng):
    n = rng.choice([7, 9, 11, 13]); vals = rng.sample(range(1, 500), n)
    txt = _csv([["capteur", "mesure"]] + [[f"c{i}", v] for i, v in enumerate(vals)], ",")
    return {"famille": "mediane", "consigne": "Donne la médiane de la colonne mesure.", "entree": txt, "attendu": sorted(vals)[n // 2], "type": "nombre"}

def t_max(rng):
    n = rng.randint(8, 20); vals = [round(rng.uniform(0, 1000), 1) for _ in range(n)]
    txt = _csv([["ville", "temperature"]] + [[f"v{i}", v] for i, v in enumerate(vals)], ",")
    return {"famille": "maximum", "consigne": "Quelle est la température maximale de la colonne temperature ?", "entree": txt, "attendu": max(vals), "type": "nombre"}

def t_distinct(rng):
    cats = ["a", "b", "c", "d", "e", "f"]; n = rng.randint(10, 25)
    vals = [rng.choice(cats) for _ in range(n)]
    txt = _csv([["id", "categorie"]] + [[i, v] for i, v in enumerate(vals)], ",")
    return {"famille": "categories_distinctes", "consigne": "Combien de catégories différentes apparaissent dans la colonne categorie ?", "entree": txt, "attendu": len(set(vals)), "type": "nombre"}

def t_groupe(rng):
    cats = ["livres", "jeux", "sport"]; n = rng.randint(10, 24)
    rows = [[i, rng.choice(cats), rng.randint(1, 50)] for i in range(n)]
    cible = rng.choice(cats)
    txt = _csv([["id", "rayon", "quantite"]] + rows, ",")
    return {"famille": "somme_par_groupe", "consigne": f"Donne la somme de la colonne quantite pour les lignes dont le rayon est « {cible} ».", "entree": txt, "attendu": sum(r[2] for r in rows if r[1] == cible), "type": "nombre", "parametre": cible}

def _b58_len(a):
    n = 0
    for c in a:
        n = n * 58 + "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz".index(c)
    taille = (n.bit_length() + 7) // 8
    return taille + len(a) - len(a.lstrip("1"))

def t_adresses_invalides(rng):
    A = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    bonnes = []
    while len(bonnes) < rng.randint(3, 7):
        a = "".join(rng.choice(A) for _ in range(rng.randint(32, 44)))
        if _b58_len(a) == 32: bonnes.append(a)
    mauvaises = ["".join(rng.choice(A) for _ in range(rng.randint(10, 25))) for _ in range(rng.randint(1, 4))]
    mauvaises += ["0" + "".join(rng.choice(A) for _ in range(33))][: rng.randint(0, 1)]
    lst = bonnes + mauvaises; rng.shuffle(lst)
    return {"famille": "adresses_invalides", "consigne": "Compte les adresses invalides (une adresse par ligne). Une adresse est valide si elle est en base58 et se décode en exactement 32 octets.", "entree": "\n".join(lst), "attendu": len(mauvaises), "type": "nombre"}

def t_adresses_doublons(rng):
    A = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    bonnes = ["".join(rng.choice(A) for _ in range(40)) for _ in range(rng.randint(4, 7))]
    d = rng.randint(1, 3)
    lst = bonnes + [rng.choice(bonnes) for _ in range(d)]; rng.shuffle(lst)
    return {"famille": "doublons_liste", "consigne": "Combien de lignes de cette liste répètent une ligne déjà vue (doublons) ?", "entree": "\n".join(lst), "attendu": len(lst) - len(set(lst)), "type": "nombre"}

def t_robot(rng):
    robots = ["GPTBot", "ClaudeBot", "CCBot", "Google-Extended", "PerplexityBot"]
    bloques = rng.sample(robots, rng.randint(1, 3)); cible = rng.choice(robots)
    txt = "".join(f"User-agent: {b}\nDisallow: /\n\n" for b in bloques) + "User-agent: *\nDisallow: /admin\n"
    return {"famille": "robot_autorise", "consigne": f"D'après ce fichier robots.txt, le robot {cible} est-il autorisé à visiter la page d'accueil (/) ? Réponds vrai ou faux.", "entree": txt, "attendu": cible not in bloques, "type": "booleen", "parametre": cible}

def t_autonomie(rng):
    solde = rng.randint(2000, 50000); dep = rng.randint(500, 6000)
    jours = round(solde * 30 / dep, 1)  # convention : mois de 30 jours, arrondi au dixième
    exact = (solde * 300 * 1000000 + dep * 1000000 // 2) // (dep * 1000000) / 10
    return {"famille": "autonomie", "consigne": "Avec ce solde et ces dépenses mensuelles (unité stable, 6 décimales), combien de jours d'autonomie reste-t-il ? Un mois = 30 jours.", "entree": {"solde": str(solde), "depenses": str(dep)}, "attendu": exact, "type": "nombre"}

def t_degre(rng):
    d = rng.choice([1, 2, 3]); coef = [rng.uniform(-2, 2) for _ in range(d + 1)]
    rows = [["x", "y"]]
    for i in range(30):
        x = i / 3; rows.append([round(x, 4), round(sum(c * x ** k for k, c in enumerate(coef)), 6)])
    return {"famille": "degre_polynome", "consigne": "Ces mesures (x, y) suivent un polynôme. En ajustant sur les 70 % de x les plus petits et en jugeant sur les 30 % de x les plus grands, quel degré de 1 à 5 donne la plus petite erreur ?", "entree": _csv(rows, ","), "attendu": d, "type": "nombre"}

def t_prediction(rng):
    a = rng.uniform(-3, 3); b = rng.uniform(0.5, 4)
    rows = [["x", "y"]] + [[i, round(a + b * i, 6)] for i in range(12)]
    x = rng.choice([3.5, 6, 8.5])
    return {"famille": "prediction_droite", "consigne": f"Ces points (x, y) suivent une droite. Ajuste la droite et donne la valeur prédite pour x = {x}.", "entree": _csv(rows, ","), "attendu": a + b * x, "type": "nombre", "parametre": x}

def t_glb(rng):
    n = rng.randint(3, 40)
    rows = [["x", "y", "z"]] + [[round(rng.uniform(-5, 5), 3) for _ in range(3)] for _ in range(n)]
    return {"famille": "taille_glb", "consigne": "Convertis ce nuage de points (x, y, z) en fichier 3D .glb et donne la taille du fichier en octets.", "entree": _csv(rows, ","), "attendu": None, "type": "nombre", "calcule_par": "nuage"}

def t_cert_algo(rng, cert):
    return {"famille": "certificat_algorithme", "consigne": "Quel est l'algorithme de la clé publique de ce certificat ? Réponds par le texte exact, par exemple « RSA 2048 ».", "entree": cert, "attendu": "RSA 2048", "type": "texte"}

def t_cert_jours(rng, cert):
    ref = rng.choice(["2026-12-23", "2027-06-01", "2028-01-01"])
    import datetime
    fin = datetime.datetime(2036, 12, 20, 19, 17, 16, tzinfo=datetime.timezone.utc)
    r = datetime.datetime.fromisoformat(ref).replace(tzinfo=datetime.timezone.utc)
    jours = math.floor((fin - r).total_seconds() / 86400)
    return {"famille": "certificat_jours", "consigne": f"Combien de jours reste-t-il avant l'expiration de ce certificat, à la date du {ref} (jours entiers, arrondis vers le bas) ?", "entree": cert, "attendu": jours, "type": "nombre", "parametre": ref}

FAMILLES_ENTRAINEMENT = [t_somme, t_nb_ops, t_copies, t_negatifs, t_moyenne_ventes, t_max, t_adresses_invalides, t_robot, t_autonomie, t_degre, t_cert_algo]
FAMILLES_TEST = [t_somme_depenses, t_mediane, t_distinct, t_groupe, t_adresses_doublons, t_prediction, t_glb, t_cert_jours]

def generer(familles, n_par_famille, graine, cert):
    rng = random.Random(graine); out = []
    for f in familles:
        for k in range(n_par_famille):
            t = f(rng, cert) if f in (t_cert_algo, t_cert_jours) else f(rng)
            t["id"] = f"{t['famille']}-{k+1}"
            out.append(t)
    return out

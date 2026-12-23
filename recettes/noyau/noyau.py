#!/usr/bin/env python3
"""Noyau Bzar : compose des recettes d'ingrédients, les vérifie par exécution, garde les gagnantes,
les fait évoluer et adapte son propre flux de travail (méta-boucle).
Modèle : Qwen2.5-Coder-3B local (gratuit). Aucun accès réseau externe, aucun secret."""
import json, re, subprocess, time, urllib.request, hashlib, os, random, sys, copy

ICI = os.path.dirname(os.path.abspath(__file__))
LLM_URL = os.environ.get("BZAR_LLM", "http://127.0.0.1:8613/v1/chat/completions")

class Compteur:
    def __init__(self):
        self.appels = 0; self.tokens = 0; self.secondes = 0.0; self.cache = {}
    def stats(self):
        return {"appels_llm": self.appels, "tokens": self.tokens, "secondes_llm": round(self.secondes, 1)}

def llm(systeme, utilisateur, temperature, cpt, graine=None, max_tokens=500):
    cle = hashlib.sha256(json.dumps([systeme, utilisateur, temperature, graine]).encode()).hexdigest()
    if cle in cpt.cache:
        return cpt.cache[cle]
    corps = {"messages": [{"role": "system", "content": systeme}, {"role": "user", "content": utilisateur}],
             "temperature": temperature, "max_tokens": max_tokens}
    if graine is not None:
        corps["seed"] = graine
    t = time.time()
    for essai in range(3):
        try:
            r = urllib.request.urlopen(urllib.request.Request(LLM_URL, json.dumps(corps).encode(), {"Content-Type": "application/json"}), timeout=600)
            d = json.load(r); break
        except Exception as e:
            if essai == 2: raise
            time.sleep(3)
    cpt.appels += 1; cpt.tokens += d.get("usage", {}).get("completion_tokens", 0); cpt.secondes += time.time() - t
    txt = d["choices"][0]["message"]["content"]
    cpt.cache[cle] = txt
    return txt

def catalogue():
    return subprocess.run(["node", "-e", "import('./operateurs.js').then(m=>process.stdout.write(m.catalogue()))"], cwd=ICI, capture_output=True, text=True, check=True).stdout

def extraire_recette(txt):
    m = re.search(r"\[.*\]", txt, re.S)
    if not m: return None
    brut = m.group(0)
    for tentative in (brut, re.sub(r",\s*([\]\}])", r"\1", brut)):
        try:
            v = json.loads(tentative)
            if isinstance(v, list):
                return [e if isinstance(e, dict) else {"op": str(e)} for e in v]
        except Exception:
            pass
    return None

def entree_avec_parametre(t):
    if "parametre" not in t: return t["entree"]
    if isinstance(t["entree"], dict): return {**t["entree"], "parametre": t["parametre"]}
    return {"texte": t["entree"], "parametre": t["parametre"]}

def executer(recettes, taches):
    """recettes: dict id->recette ; taches: liste. -> dict recette -> tache -> résultat"""
    if not recettes: return {}
    req = {"recettes": [{"id": k, "recette": v} for k, v in recettes.items()], "taches": [{"id": t["id"], "entree": entree_avec_parametre(t)} for t in taches]}
    p = subprocess.run(["node", "executer.mjs"], cwd=ICI, input=json.dumps(req), capture_output=True, text=True, timeout=600)
    if p.returncode != 0:
        raise RuntimeError(p.stderr[-2000:])
    return json.loads(p.stdout)

def juste(res, t):
    if not res or not res.get("ok"): return False
    s = res.get("sortie"); a = t["attendu"]
    if t["type"] == "nombre":
        try:
            if isinstance(s, bool): return False
            s = float(str(s).replace(",", ".").replace("\u202f", "").replace(" ", ""))
        except Exception:
            return False
        tol = 0.011 if abs(a) < 1000 else abs(a) * 1e-5
        if t["famille"] == "taille_glb": tol = 0
        return abs(s - a) <= tol
    if t["type"] == "booleen":
        if isinstance(s, str): s = s.strip().lower() in ("true", "vrai", "oui")
        return isinstance(s, bool) and s == a
    return str(s).strip().lower() == str(a).strip().lower()

def decrire_tache(t):
    e = t["entree"] if isinstance(t["entree"], str) else json.dumps(t["entree"], ensure_ascii=False)
    lignes = e.split("\n")
    apercu = "\n".join(lignes[:7]) + ("\n..." if len(lignes) > 7 else "")
    return f"Tâche : {t['consigne']}\nExemple d'entrée :\n{apercu}\nType de sortie attendu : {t['type']}."

SYSTEME = ("Tu construis des recettes de traitement de données. Une recette est une liste JSON d'étapes exécutées dans l'ordre : "
           "la sortie d'une étape devient l'entrée de la suivante. Chaque étape est un objet {\"op\": \"nom\", ...paramètres}. "
           "La dernière étape doit produire la réponse finale. Réponds uniquement par la liste JSON.")

def proposer(t, cat, cpt, temperature, graine, exemples=None, retour=None, precedente=None):
    u = "Opérateurs disponibles :\n" + cat + "\n\n"
    if exemples:
        u += "Recettes déjà vérifiées pour d'autres tâches (bibliothèque) :\n"
        for ex in exemples:
            u += "- " + ex["consigne"] + " => " + json.dumps(ex["recette"], ensure_ascii=False) + "\n"
        u += "\n"
    u += decrire_tache(t)
    if precedente is not None:
        u += "\n\nRecette précédente : " + json.dumps(precedente, ensure_ascii=False) + "\nRésultat de son exécution : " + retour + "\nCorrige-la."
    return extraire_recette(llm(SYSTEME, u, temperature, cpt, graine))

def resume_execution(res, t):
    if not res.get("ok"): return "erreur : " + str(res.get("erreur"))
    return "sortie obtenue : " + json.dumps(res.get("sortie"), ensure_ascii=False)[:200] + " ; sortie attendue : " + json.dumps(t["attendu"], ensure_ascii=False)

# ---------------------------------------------------------------- bras
def bras_appel_unique(taches_dev, cat, cpt, graine=1):
    recettes = {}
    for i, t in enumerate(taches_dev):
        recettes[t["famille"]] = proposer(t, cat, cpt, 0.2, graine * 100 + i)
    return recettes, {"bibliotheque": []}

def bras_fixe(taches_dev, cat, cpt):
    fixe = json.load(open(os.path.join(ICI, "recettes_fixes.json")))
    return {f: r for f, r in fixe.items()}, {"bibliotheque": []}

def score(recette, taches, resultats_par_tache):
    return sum(juste(resultats_par_tache.get(t["id"]), t) for t in taches)

MUTATIONS_AJOUT = ["arrondir", "absolu", "nombres"]

def muter(recette, ops, rng):
    r = copy.deepcopy(recette) or []
    choix = rng.choice(["remplacer", "supprimer", "inserer", "param"])
    if choix == "supprimer" and len(r) > 1:
        r.pop(rng.randrange(len(r)))
    elif choix == "inserer":
        r.insert(rng.randrange(len(r) + 1), {"op": rng.choice(ops)})
    elif choix == "remplacer" and r:
        i = rng.randrange(len(r)); r[i] = {"op": rng.choice(ops), **{k: v for k, v in r[i].items() if k != "op"}}
    elif r:
        i = rng.randrange(len(r))
        for k, v in list(r[i].items()):
            if k != "op" and isinstance(v, (int, float)) and not isinstance(v, bool):
                r[i][k] = v + rng.choice([-1, 1])
    return r

CONFIG_DEPART = {"candidats": 3, "reparation": True, "bibliotheque": True, "mutation": True, "temperature": 0.8}

def noyau_famille(dev, cat, ops, cpt, config, biblio, rng, journal, budget=8):
    """Cherche une recette pour une famille sur ses tâches de développement. budget = appels LLM max."""
    utilises = 0; candidats = []
    exemples = None
    if config.get("bibliotheque") and biblio:
        exemples = sorted(biblio, key=lambda b: -b.get("score", 0))[:4]
    for k in range(config.get("candidats", 3)):
        if utilises >= budget: break
        temp = 0.2 if k == 0 else config.get("temperature", 0.8)
        r = proposer(dev[0], cat, cpt, temp, rng.randrange(10**6), exemples=exemples)
        utilises += 1
        if r: candidats.append(r)
    # évaluation par exécution
    def evaluer(liste):
        res = executer({str(i): r for i, r in enumerate(liste)}, dev)
        return [score(r, dev, res[str(i)]) for i, r in enumerate(liste)]
    scores = evaluer(candidats) if candidats else []
    journal.append({"famille": dev[0]["famille"], "phase": "candidats", "n": len(candidats), "scores": scores, "sur": len(dev)})
    # réparation guidée par l'exécution (Reflexion)
    if config.get("reparation") and candidats:
        ordre = sorted(range(len(candidats)), key=lambda i: -scores[i])
        for i in ordre[:2]:
            if scores[i] == len(dev) or utilises >= budget: break
            res = executer({"r": candidats[i]}, dev)["r"]
            echec = next((t for t in dev if not juste(res.get(t["id"]), t)), dev[0])
            nr = proposer(echec, cat, cpt, 0.3, rng.randrange(10**6), exemples=exemples, retour=resume_execution(res.get(echec["id"]), echec), precedente=candidats[i])
            utilises += 1
            if nr:
                s = evaluer([nr])[0]
                candidats.append(nr); scores.append(s)
                journal.append({"famille": dev[0]["famille"], "phase": "reparation", "score": s, "sur": len(dev)})
    # mutations (évolution) sur le meilleur
    if config.get("mutation") and candidats:
        for _ in range(3):
            i = max(range(len(candidats)), key=lambda j: scores[j])
            if scores[i] == len(dev): break
            m = muter(candidats[i], ops, rng)
            s = evaluer([m])[0]
            candidats.append(m); scores.append(s)
            journal.append({"famille": dev[0]["famille"], "phase": "mutation", "score": s, "sur": len(dev)})
    if not candidats:
        return None, 0, utilises
    i = max(range(len(candidats)), key=lambda j: (scores[j], -len(candidats[j])))
    return candidats[i], scores[i], utilises

def bras_noyau(groupes_dev, cat, cpt, config, graine=1, journal=None):
    rng = random.Random(graine); journal = journal if journal is not None else []
    ops = [l.split(" : ")[0] for l in cat.split("\n")]
    biblio = []; recettes = {}
    for fam, dev in groupes_dev.items():
        r, s, u = noyau_famille(dev, cat, ops, cpt, config, biblio, rng, journal, budget=config.get("budget", 8))
        recettes[fam] = r
        if r is not None and s > 0:
            biblio.append({"famille": fam, "consigne": dev[0]["consigne"], "recette": r, "score": s / len(dev)})
        journal.append({"famille": fam, "phase": "retenue", "score": s, "sur": len(dev), "appels": u, "recette": r})
    return recettes, {"bibliotheque": biblio}

# Méta-boucle : le flux de travail du noyau est lui-même modifiable ; on garde la variante
# qui fait le mieux sur les tâches de développement (jamais sur le test).
VARIANTES_META = [
    {"nom": "complet", "candidats": 3, "reparation": True, "bibliotheque": True, "mutation": True},
    {"nom": "sans_bibliotheque", "candidats": 3, "reparation": True, "bibliotheque": False, "mutation": True},
    {"nom": "sans_reparation", "candidats": 4, "reparation": False, "bibliotheque": True, "mutation": True},
    {"nom": "reparation_seule", "candidats": 1, "reparation": True, "bibliotheque": True, "mutation": False},
    {"nom": "plus_de_candidats", "candidats": 5, "reparation": True, "bibliotheque": True, "mutation": True},
]

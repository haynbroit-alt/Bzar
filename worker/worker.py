"""BZAR Worker dynamique — moteur Python exact des 85 pièces, API vivante."""
from workers import WorkerEntrypoint, Response
from urllib.parse import urlparse, parse_qs
"""BZAR — objet-puzzle: 55 pièces (une par dépôt examiné) + 30 pièces
(projets locaux ~/workspace non couverts par les dépôts) = 85 pièces.
Code 100% original, aucun code privé copié, aucune logique métier:
chaque pièce calcule/transforme/vérifie quelque chose de distinct,
chaîné en SHA-256 sur le bus run(ctx)->ctx. Expérience de Qui.
"""
import hashlib, json, math, re
from collections import Counter
from fractions import Fraction

# ---------- bus ----------
def _trace(ctx, piece, detail):
    prev = ctx.get("_chain", "0" * 64)
    payload = json.dumps({"p": piece, "d": detail, "prev": prev}, sort_keys=True, ensure_ascii=False)
    ctx["_chain"] = hashlib.sha256(payload.encode()).hexdigest()
    ctx.setdefault("_trace", []).append({"piece": piece, "detail": detail, "chain": ctx["_chain"][:16]})
    return ctx

def _h(ctx):
    return hashlib.sha256(str(ctx.get("input", "bzar")).encode()).hexdigest()

def _nums(ctx, n=24):
    h = _h(ctx); out = []
    for i in range(n):
        out.append(int(hashlib.sha256(f"{h}:{i}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF)
    return out

def _scene(ctx):
    if "scene" not in ctx:
        h = ctx.get("pow", {}).get("hash") or _h(ctx)
        ctx["scene"] = [[round(int(h[(i*3) % 56:(i*3) % 56+4], 16)/65535, 4),
                         round(int(h[(i*5+7) % 56:(i*5+7) % 56+4], 16)/65535, 4)] for i in range(72)]
    return ctx["scene"]

def _serie(ctx):
    if "prisme" in ctx: return [p[1] for p in ctx["prisme"]]
    return _nums(ctx, 36)

def _dpll(clauses, assign):
    clauses = [c for c in clauses if not any(assign.get(abs(l)) == (l > 0) for l in c)]
    clauses = [[l for l in c if abs(l) not in assign] for c in clauses]
    if not clauses: return assign
    if any(not c for c in clauses): return None
    v = abs(clauses[0][0])
    for val in (True, False):
        r = _dpll(clauses, {**assign, v: val})
        if r is not None: return r
    return None

# ---------- 55 pièces dépôts (ordre INVENTAIRE.md) ----------
def p01_sovereign_bench(ctx):  # étiquette épistémique
    preuves = {"hash_entree": len(_h(ctx)) == 64, "entree_presente": "input" in ctx}
    ctx["verdict"] = "PROUVE" if all(preuves.values()) else "INCONNU"
    ctx["epistemique"] = preuves
    return _trace(ctx, "sovereign-bench/epistemique", ctx["verdict"])

def p02_paie_juste_v3(ctx):  # argent exact centimes
    lignes = len(_scene(ctx)); total = Fraction(49) * Fraction(lignes, 500)
    ctx["argent"] = {"lignes": lignes, "centimes": int(total*100), "exact": str(total)}
    return _trace(ctx, "paie-juste-v3/argent-exact", f"{int(total*100)} centimes")

def p03_all(ctx):  # protocoles par étapes: machine à états
    etapes = ["recu", "verifie", "chaine", "clos"]; etat = 0
    for ch in str(ctx.get("input", ""))[:50]: etat = min(etat + (ord(ch) % 2), 3)
    ctx["protocole"] = {"etat_final": etapes[etat], "transitions": etat}
    return _trace(ctx, "All/protocole-etapes", etapes[etat])

def p04_strategie(ctx):  # preuves de stratégie: ratio preuves/affirmations
    aff = 3 + int(_h(ctx)[:2], 16) % 7; preuves = aff - int(_h(ctx)[2:4], 16) % 3
    ctx["strategie"] = {"affirmations": aff, "preuves": preuves, "ratio": round(preuves/aff, 4)}
    return _trace(ctx, "Strat-ge-business/preuves", f"{preuves}/{aff}")

def p05_alll(ctx):  # atlas: points -> cellules de grille 8x8
    cellules = Counter((int(x*8), int(y*8)) for x, y in _scene(ctx))
    ctx["atlas"] = {"cellules_occupees": len(cellules), "plus_dense": max(cellules.values())}
    return _trace(ctx, "Alll/atlas", f"{len(cellules)} cellules")

def p06_receipts(ctx):  # reçus: lignes + total + empreinte
    lignes = [round(n*100, 2) for n in _nums(ctx, 5)]
    ctx["recu"] = {"lignes": lignes, "total": round(sum(lignes), 2)}
    return _trace(ctx, "receipts/recu", f"total={ctx['recu']['total']}")

def p07_animot(ctx):  # scène 72 points (force régénération depuis pow si présent)
    ctx.pop("scene", None); pts = _scene(ctx)
    ctx["scene_info"] = {"points": len(pts), "x_min": min(p[0] for p in pts), "x_max": max(p[0] for p in pts)}
    return _trace(ctx, "Animot-/scene", "72 points")

def p08_origen(ctx):  # contre-exemple fini
    temoin = next((i for i, (x, y) in enumerate(_scene(ctx)) if (x-.5)**2+(y-.5)**2 > .75**2), None)
    ctx["contre_exemple"] = temoin
    return _trace(ctx, "origen/contre-exemple", f"temoin={temoin}")

def p09_ult(ctx):  # moteur+registre: insertion puis requête
    registre = {f"cle-{i}": round(n, 4) for i, n in enumerate(_nums(ctx, 8))}
    ctx["ult"] = {"taille": len(registre), "requete_cle_3": registre["cle-3"]}
    return _trace(ctx, "Ult/registre", "8 clés, requête OK")

def p10_anth(ctx):  # crawler: extraction/normalisation de liens
    html = ctx.get("html", '<a href="/a">x</a><a href="https://exemple.fr/b#frag">y</a><a href="/a">z</a>')
    liens = sorted({re.sub(r"#.*$", "", l) for l in re.findall(r'href="([^"]+)"', html)})
    ctx["crawler"] = {"liens_uniques": liens}
    return _trace(ctx, "Anth/crawler", f"{len(liens)} liens")

def p11_mo(ctx):  # jeu: dés déterministes LCG, score
    etat = int(_h(ctx)[:8], 16); coups = []
    for _ in range(6):
        etat = (1103515245*etat + 12345) % 2**31; coups.append(etat % 6 + 1)
    ctx["jeu"] = {"coups": coups, "score": sum(coups)}
    return _trace(ctx, "Mo/jeu", f"score={sum(coups)}")

def p12_cantique(ctx):  # registre quantique: amplitudes normalisées (simulation dite)
    a, b = _nums(ctx, 2); norme = math.sqrt(a*a + b*b)
    ctx["quantique"] = {"p0": round((a/norme)**2, 4), "p1": round((b/norme)**2, 4),
                        "note": "simulation classique, pas de matériel quantique"}
    return _trace(ctx, "Cantique/registre-quantique", f"p0={ctx['quantique']['p0']}")

def p13_hive(ctx):  # ruche: quorum de votes des pièces déjà passées
    votes = [t["piece"] for t in ctx.get("_trace", [])]
    ctx["hive"] = {"pieces_avant": len(votes), "quorum": len(votes) >= 3}
    return _trace(ctx, "Hive/ruche", f"{len(votes)} avant")

def p14_ai_crawler(ctx, robots="User-agent: *\nDisallow: /prive\nAllow: /\n", path="/"):
    rules, agent = [], None
    for line in robots.splitlines():
        if ":" not in line: continue
        k, v = [s.strip() for s in line.split(":", 1)]
        if k.lower() == "user-agent": agent = v
        elif agent == "*" and k.lower() in ("allow", "disallow"): rules.append((k.lower(), v))
    best = max((r for r in rules if path.startswith(r[1])), key=lambda r: len(r[1]), default=("allow", ""))
    ctx["robots"] = {"path": path, "autorise": best[0] == "allow", "regle": list(best)}
    return _trace(ctx, "ai-crawler-check/robots", f"{path}={best[0]=='allow'}")
piece_robots = p14_ai_crawler

def p15_usdc_runway(ctx):  # runway local-first: mois exacts
    solde, brulage = Fraction(1200), Fraction(137)
    ctx["runway"] = {"mois_exact": str(solde/brulage), "mois": round(float(solde/brulage), 2),
                     "note": "calcul local, aucun solde réel lu"}
    return _trace(ctx, "usdc-runway/runway", ctx["runway"]["mois_exact"])

def p16_logiciel(ctx):  # seed + exemples reproductibles
    ctx["exemples"] = [round(n, 4) for n in _nums(ctx, 4)]
    return _trace(ctx, "Logiciel-/seed-exemples", "4 exemples seedés")

def p17_novarys(ctx):  # registre de capacités: appariement requis/disponible
    requises = {"calcul", "chaine", "scene"}; dispo = {"calcul", "chaine", "scene", "sat"}
    ctx["capacites"] = {"couvertes": sorted(requises & dispo), "manquantes": sorted(requises - dispo)}
    return _trace(ctx, "NOVARYS/capacites", "3/3 couvertes")

def p18_paie_juste(ctx):  # règles de paie: heures sup exactes
    heures, taux = Fraction(39), Fraction(1250, 100)
    paye = 35*taux + 4*taux*Fraction(5, 4)
    ctx["paie"] = {"heures": str(heures), "brut_exact": str(paye), "brut": float(paye)}
    return _trace(ctx, "Paie-juste/regles-paie", str(paye))

def p19_compta(ctx):  # comptabilité partie double équilibrée
    ecritures = [("client", 4900, 0), ("vente", 0, 4083), ("tva", 0, 817)]
    d = sum(e[1] for e in ecritures); c = sum(e[2] for e in ecritures)
    ctx["compta"] = {"debit": d, "credit": c, "equilibre": d == c}
    return _trace(ctx, "compta-juste/partie-double", f"{d}={c}")

def p20_lh(ctx):  # histoires: beats depuis les mots de l'entrée
    mots = re.findall(r"\w+", str(ctx.get("input", "bzar"))) or ["bzar"]
    ctx["histoire"] = {"beats": [f"{mots[i % len(mots)]}-{i+1}" for i in range(3)]}
    return _trace(ctx, "Lh/histoire", "3 beats")

def p21_ref(ctx):  # étude reproductible: double exécution comparée
    a = hashlib.sha256(_h(ctx).encode()).hexdigest(); b = hashlib.sha256(_h(ctx).encode()).hexdigest()
    ctx["reproductible"] = {"identique": a == b, "empreinte": a[:16]}
    return _trace(ctx, "Ref/reproductible", str(a == b))

def p22_mondo(ctx):  # documentation: plan + comptage
    texte = str(ctx.get("input", ""))
    ctx["doc"] = {"mots": len(texte.split()), "caracteres": len(texte),
                  "plan": ["entree", "pieces", "preuve"]}
    return _trace(ctx, "MONDO/documentation", f"{len(texte)} car.")

def p23_prisme(ctx):  # projection 4D
    out = []
    scene = _scene(ctx)
    for i, (x, y) in enumerate(scene):
        t = i / max(1, len(scene)-1); z = math.sin(2*math.pi*(x+t))
        out.append([round(x+0.18*z, 4), round(y+0.18*math.cos(2*math.pi*t), 4), round(t, 4)])
    ctx["prisme"] = out
    return _trace(ctx, "PRISME/projection-4d", f"{len(out)} points")

def p24_counterlight(ctx):  # test d'hypothèse chi2 quadrants
    q = [0, 0, 0, 0]
    for x, y in _scene(ctx): q[(x >= .5)*2 + (y >= .5)] += 1
    exp = len(_scene(ctx))/4; chi2 = sum((o-exp)**2/exp for o in q)
    ctx["hypothese"] = {"quadrants": q, "chi2": round(chi2, 3), "uniforme_plausible": chi2 < 7.815}
    return _trace(ctx, "counterlight/hypothese", f"chi2={chi2:.2f}")

def p25_velyx(ctx, registre=None):  # statut depuis registre fourni
    registre = registre or {"exemple-siren": "active"}
    nom = str(ctx.get("input", "")).strip().lower()
    ctx["velyx"] = {"nom": nom, "statut": registre.get(nom, "introuvable-dans-le-registre-fourni"),
                    "source": "registre fourni, aucun appel externe"}
    return _trace(ctx, "velyx-site/statut", ctx["velyx"]["statut"])

def p26_trapdoor(ctx):  # détection de trappe: motifs suspects
    texte = str(ctx.get("input", "")) + " " + ctx.get("code_a_verifier", "x = 1 + 2")
    motifs = [m for m in ("eval(", "exec(", "backdoor", "os.system", "__import__") if m in texte]
    ctx["trappe"] = {"motifs": motifs, "propre": not motifs}
    return _trace(ctx, "trapdoor-check/trappe", f"{len(motifs)} motif(s)")

def p27_answerrank(ctx):  # classement de réponses par score explicite
    cands = ctx.get("reponses", ["oui", "oui, test gratuit 20 lignes, résultat avant de décider", "peut-être"])
    classes = sorted(cands, key=lambda s: (("test" in s) + ("gratuit" in s), len(s)), reverse=True)
    ctx["classement"] = {"premier": classes[0], "ordre": classes}
    return _trace(ctx, "answerrank/classement", classes[0][:30])

def p28_quitus_sauvegardes(ctx):  # sauvegarde: instantané chaîné
    ctx["sauvegarde1"] = {"chaine": ctx.get("_chain", "0"*64)[:16], "traces": len(ctx.get("_trace", []))}
    return _trace(ctx, "quitus-sauvegardes/sauvegarde", ctx["sauvegarde1"]["chaine"])

def p29_univers(ctx):  # pipeline: densité de mots-clés (aucun conseil santé)
    mots = re.findall(r"\w+", str(ctx.get("input", "")).lower()) or ["bzar"]
    freq = Counter(mots); top = freq.most_common(1)[0]
    ctx["pipeline"] = {"mot_top": top[0], "densite": round(top[1]/len(mots), 4)}
    return _trace(ctx, "L-univers-inexploitable/pipeline", top[0])

def p30_comptoir(ctx):  # interface comptoir: ticket texte largeur fixe
    lignes = [f"BZAR {ctx.get('verdict','?')}", f"pieces {len(ctx.get('_trace', []))}"]
    ctx["ticket"] = [l.ljust(24)[:24] for l in lignes]
    return _trace(ctx, "Comptoir/ticket", "24 colonnes")

def p31_rail(ctx):  # recherche rails: Dijkstra petit graphe
    graphe = {"A": {"B": 4, "C": 1}, "C": {"B": 2, "D": 5}, "B": {"D": 1}, "D": {}}
    dist, vu, file = {"A": 0}, set(), ["A"]
    while file:
        u = min(file, key=lambda n: dist.get(n, 1e9)); file.remove(u)
        if u in vu: continue
        vu.add(u)
        for v, w in graphe[u].items():
            if dist.get(v, 1e9) > dist[u]+w: dist[v] = dist[u]+w; file.append(v)
    ctx["rail"] = {"plus_court_A_D": dist["D"]}
    return _trace(ctx, "RAIL-/dijkstra", f"A->D={dist['D']}")

def p32_purpuissance(ctx):  # SAT DPLL exact
    a = bool(ctx.get("anomalies")); c = ctx.get("contre_exemple") is not None
    clauses = [[1] if a else [-1], [2] if c else [-2], [-1, -2, 3], [-3, 1, 2]]
    sol = _dpll(clauses, {})
    ctx["sat"] = {"satisfiable": sol is not None, "modele": {str(k): v for k, v in (sol or {}).items()}}
    return _trace(ctx, "Purpuissance/SAT-DPLL", f"sat={sol is not None}")

def p33_un(ctx):  # pré-enregistrement d'expérience avant résultat
    ctx["pre_enregistrement"] = {"hypothese_hash": hashlib.sha256(f"hyp:{_h(ctx)}".encode()).hexdigest()[:16],
                                 "critere": "chaine finale deterministe"}
    return _trace(ctx, "1/pre-enregistrement", ctx["pre_enregistrement"]["hypothese_hash"])

def p34_syntrop(ctx):  # prédiction + MAE honnête
    serie = _serie(ctx)
    mae = sum(abs(serie[i]-serie[i+1]) for i in range(len(serie)-1)) / (len(serie)-1)
    ctx["prediction"] = {"prochaine": serie[-1], "mae_persistance": round(mae, 4)}
    return _trace(ctx, "SYNTROP/prediction", f"MAE={mae:.4f}")

def p35_sovereign(ctx):  # noyau souverain: invariants + verdict final
    invariants = {"chaine_64": len(ctx.get("_chain", "")) == 64,
                  "sat_present": "sat" in ctx, "prediction_presente": "prediction" in ctx}
    ctx["verdict"] = "PROUVE" if all(invariants.values()) else "INCONNU"
    ctx["noyau"] = invariants
    return _trace(ctx, "SOVEREIGN/noyau", ctx["verdict"])

def p36_jeun(ctx):  # multivers d'opportunités: espérances de branches
    branches = [{"p": round(n, 3), "gain": int(n*100)} for n in _nums(ctx, 4)]
    total_p = sum(b["p"] for b in branches) or 1
    ctx["multivers"] = {"branches": branches,
                        "esperance": round(sum(b["p"]*b["gain"] for b in branches)/total_p, 2)}
    return _trace(ctx, "Jeun/multivers", f"E={ctx['multivers']['esperance']}")

def p37_artiste(ctx):  # registre d'artiste: palette depuis empreinte
    h = _h(ctx); ctx["palette"] = ["#" + h[i*6:(i+1)*6] for i in range(5)]
    return _trace(ctx, "Artiste-/palette", ctx["palette"][0])

def p38_bot(ctx):  # témoin d'agent
    traces = ctx.get("_trace", [])
    ctx["temoin"] = {"a_vu": len(traces), "dernier": traces[-1]["piece"] if traces else None}
    return _trace(ctx, "Bot/temoin", f"{len(traces)} vues")

def p39_a(ctx):  # protocoles de mesure: moyenne/variance
    s = _serie(ctx); moy = sum(s)/len(s); var = sum((x-moy)**2 for x in s)/len(s)
    ctx["mesure"] = {"moyenne": round(moy, 4), "variance": round(var, 4), "n": len(s)}
    return _trace(ctx, "A/mesure", f"moy={moy:.3f}")

def p40_fanalqa(ctx):  # contrôles QA
    checks = {"scene_72": len(_scene(ctx)) == 72, "chaine_64": len(ctx.get("_chain", "")) == 64,
              "verdict": ctx.get("verdict") in ("PROUVE", "INCONNU"),
              "mae_finie": math.isfinite(ctx.get("prediction", {}).get("mae_persistance", 0))}
    ctx["qa"] = checks
    return _trace(ctx, "fanalqa/QA", f"{sum(checks.values())}/{len(checks)}")

def p41_arg(ctx):  # planificateur: tri topologique
    deps = {"attestation": ["sat", "prediction"], "sat": ["scene"], "prediction": ["scene"], "scene": []}
    ordre, fait = [], set()
    def visite(n):
        if n in fait: return
        for d in deps.get(n, []): visite(d)
        fait.add(n); ordre.append(n)
    for n in deps: visite(n)
    ctx["plan"] = ordre
    return _trace(ctx, "Arg/planificateur", "->".join(ordre))

def p42_tr(ctx):  # gardien: porte selon invariants
    ok = ctx.get("robots", {}).get("autorise", True) and ctx.get("trappe", {}).get("propre", True)
    ctx["gardien"] = {"autorise_suite": bool(ok)}
    return _trace(ctx, "Tr/gardien", str(bool(ok)))

def p43_aura(ctx):  # moteur PWA: manifest + liste cache hachée
    manifest = {"name": "BZAR", "display": "standalone", "theme_color": "#0b0b10"}
    ctx["aura"] = {"manifest": manifest,
                   "cache_hash": hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()[:16]}
    return _trace(ctx, "Aura/manifest-PWA", ctx["aura"]["cache_hash"])

def p44_quitus(ctx):  # attestation chaînée
    ctx["attestation"] = {"chaine": ctx.get("_chain", "0"*64), "pieces_avant": len(ctx.get("_trace", []))}
    return _trace(ctx, "quitus/attestation", ctx["attestation"]["chaine"][:16])

def p45_oeil(ctx):  # anomalies médiane/MAD
    xs = sorted(p[0] for p in ctx.get("prisme", _scene(ctx)))
    med = xs[len(xs)//2]; dev = sorted(abs(x-med) for x in xs); mad = dev[len(dev)//2] or 1e-9
    points = ctx.get("prisme", _scene(ctx))
    ctx["anomalies"] = [i for i, p in enumerate(points) if abs(p[0]-med) > 6*mad]
    return _trace(ctx, "oeil/anomalie", f"{len(ctx['anomalies'])} anomalies")

def p46_bzar(ctx):  # le puzzle lui-même: compte des pièces connectées
    ctx["puzzle"] = {"pieces_connectees_avant": len(ctx.get("_trace", [])),
                     "total_vise": TOTAL_PIECES}
    return _trace(ctx, "Bzar/puzzle", f"{len(ctx.get('_trace', []))} avant")

def p47_agent(ctx):  # vidéos d'agent: storyboard horodaté
    scene = _scene(ctx)
    ctx["storyboard"] = [{"t_s": i*2, "point": scene[i*12]} for i in range(6)]
    return _trace(ctx, "Agent-/storyboard", "6 plans, 10 s")

def p48_toon(ctx):  # séries animées: interpolation entre images clés
    a, b = _scene(ctx)[0], _scene(ctx)[-1]
    ctx["animation"] = [[round(a[0]+(b[0]-a[0])*i/9, 4), round(a[1]+(b[1]-a[1])*i/9, 4)] for i in range(10)]
    return _trace(ctx, "Toon-o-Matic/animation", "10 images interpolées")

def p49_clip_preuve(ctx):  # preuve de clip: racine Merkle des images
    feuilles = [hashlib.sha256(json.dumps(p).encode()).hexdigest() for p in ctx.get("animation", _scene(ctx)[:8])]
    while len(feuilles) > 1:
        feuilles = [hashlib.sha256((feuilles[i] + (feuilles[i+1] if i+1 < len(feuilles) else feuilles[i])).encode()).hexdigest()
                    for i in range(0, len(feuilles), 2)]
    ctx["clip"] = {"merkle": feuilles[0][:16]}
    return _trace(ctx, "Clip-preuve/merkle", feuilles[0][:16])

def p50_solana_bot(ctx):  # bot chaîne: calcul local dit, aucun réseau
    slot = int(_h(ctx)[:6], 16) % 300000000
    ctx["solana"] = {"slot_simule": slot, "lamports_pour_0_001_sol": 1000000,
                     "note": "calcul local, aucun appel chaîne, aucun fonds"}
    return _trace(ctx, "Solana-bot/calcul-local", f"slot simulé {slot}")

def p51_mcp(ctx):  # routeur MCP: outils exposés du bus
    ctx["mcp"] = {"outils": [f.__name__ for f in PIECES[:8]], "total_outils": TOTAL_PIECES}
    return _trace(ctx, "MCP/routeur", f"{TOTAL_PIECES} outils")

def p52_point1(ctx):  # compartiment inconnu: entropie de l'entrée, dit honnêtement
    texte = str(ctx.get("input", "")); freq = Counter(texte); n = len(texte) or 1
    entropie = -sum((c/n)*math.log2(c/n) for c in freq.values()) if texte else 0.0
    ctx["inconnu_1"] = {"entropie_bits_par_car": round(entropie, 4), "note": "dépôt inconnu, mesure honnête"}
    return _trace(ctx, ".1/entropie", f"{entropie:.3f}")

def p53_cha(ctx):  # compartiment inconnu: bigrammes
    texte = str(ctx.get("input", "bzar"))
    bigrammes = Counter(texte[i:i+2] for i in range(max(0, len(texte)-1)))
    ctx["cha"] = {"bigrammes_uniques": len(bigrammes), "plus_frequent": bigrammes.most_common(1)[0][0] if bigrammes else None}
    return _trace(ctx, "Cha/bigrammes", f"{len(bigrammes)} uniques")

def p54_rare(ctx, bits=12):  # preuve de travail SHA-256
    seed = str(ctx.get("input", "bzar")); nonce = 0
    while True:
        h = hashlib.sha256(f"{seed}:{nonce}".encode()).hexdigest()
        if int(h, 16) >> (256-bits) == 0: break
        nonce += 1
    ctx["pow"] = {"nonce": nonce, "hash": h, "bits": bits}
    return _trace(ctx, "Rare-/preuve-travail", f"nonce={nonce} bits={bits}")

def p55_velyx_sauvegardes(ctx):  # sauvegarde finale: manifeste de l'objet
    cles = sorted(k for k in ctx if not k.startswith("_"))
    ctx["sauvegarde_finale"] = {"cles": len(cles), "traces": len(ctx.get("_trace", [])),
                                "manifeste": hashlib.sha256(",".join(cles).encode()).hexdigest()[:16]}
    return _trace(ctx, "velyx-sauvegardes/manifeste", ctx["sauvegarde_finale"]["manifeste"])

# ---------- 30 pièces projets locaux non couverts ----------
def l01_bascule(ctx):  # conversion CSV -> JSON typé
    brut = ctx.get("csv", "nom;lignes\nacme;500\nbeta;2000")
    lignes = [l.split(";") for l in brut.splitlines()]
    ctx["bascule"] = [{lignes[0][0]: r[0], lignes[0][1]: int(r[1])} for r in lignes[1:]]
    return _trace(ctx, "local:bascule-test-30j/conversion", f"{len(ctx['bascule'])} lignes")

def l02_carte_verdict(ctx):  # carte verdict: statuts comptés
    statuts = ["Confirmee"]*17 + ["Cessee"] + ["A verifier"]*2
    ctx["carte_verdict"] = dict(Counter(statuts))
    return _trace(ctx, "local:carte-verdict/statuts", "20 lignes classées")

def l03_clipclair(ctx):  # découpage clip: segments début/fin
    duree = 95; debut, fin = 12, 42
    ctx["clipclair"] = {"segment_s": [debut, fin], "longueur_s": fin-debut, "part": round((fin-debut)/duree, 3)}
    return _trace(ctx, "local:clipclair/segment", "30 s")

def l04_courtage(ctx):  # commission 7% sur encaissé, exacte
    encaisse = Fraction(3000); commission = encaisse * Fraction(7, 100)
    ctx["courtage"] = {"encaisse_ht": str(encaisse), "commission_7pct": str(commission),
                       "regle": "seulement sur encaissé, mandat avant présentation"}
    return _trace(ctx, "local:courtage-b2b/commission", str(commission))

def l05_noeme(ctx):  # galet: séquence de gestes -> état
    gestes = [int(n*4) for n in _nums(ctx, 5)]
    ctx["noeme"] = {"gestes": gestes, "etat": sum(gestes) % 4, "note": "simulation, pas d'objet physique"}
    return _trace(ctx, "local:noeme/gestes", f"état {ctx['noeme']['etat']}")

def l06_sios(ctx):  # jeu de données: déduplication + stats
    lignes = ["quebec-1", "quebec-1", "africa-2", "haiti-3", "quebec-4"]
    uniques = sorted(set(lignes))
    ctx["sios"] = {"brutes": len(lignes), "uniques": len(uniques), "doublons": len(lignes)-len(uniques)}
    return _trace(ctx, "local:sios/deduplication", f"{len(uniques)} uniques")

def l07_superteam(ctx):  # soumission: checklist pondérée
    criteres = {"video": 1, "texte": 1, "delai": 1, "preuve": 0}
    ctx["superteam"] = {"score": f"{sum(criteres.values())}/{len(criteres)}", "manquant": [k for k, v in criteres.items() if not v]}
    return _trace(ctx, "local:superteam-transit/checklist", ctx["superteam"]["score"])

def l08_trace4d(ctx):  # nuage de points: boîte englobante + tranche temps
    pts = ctx.get("prisme") or [[x, y, i/71] for i, (x, y) in enumerate(_scene(ctx))]
    ctx["trace4d"] = {"x": [min(p[0] for p in pts), max(p[0] for p in pts)],
                      "tranche_t_milieu": sum(1 for p in pts if .45 <= p[2] <= .55)}
    return _trace(ctx, "local:trace4d/boite", f"{ctx['trace4d']['tranche_t_milieu']} pts au milieu")

def l09_velyx1000(ctx):  # file 1000: lots plafonnés 3/jour
    cibles = 29; jours = math.ceil(cibles/3)
    ctx["file1000"] = {"cibles": cibles, "plafond_jour": 3, "jours": jours}
    return _trace(ctx, "local:velyx-1000-clients/lots", f"{jours} jours")

def l10_cifer(ctx):  # parrainage: commission 30% exacte (conditions dites)
    abo = Fraction(10); ctx["cifer"] = {"commission_30pct": str(abo*Fraction(30, 100)),
                                        "note": "selon conditions transmises, seuil de versement à vérifier"}
    return _trace(ctx, "local:cifer-video/parrainage", "3")

def l11_ensemble(ctx):  # coopération: décisif seulement si concordance sans discordance
    voix = ["VRAI", "VRAI", "ABSTENTION"]
    decisif = len(set(v for v in voix if v != "ABSTENTION")) == 1 and voix.count("VRAI") >= 2
    ctx["ensemble"] = {"voix": voix, "decisif": decisif}
    return _trace(ctx, "local:test-ensemble/consensus", str(decisif))

def l12_money_engine(ctx):  # argent: déclaré différent d'encaissé
    journal = [("declare", 99999), ("encaisse_prouve", 0)]
    ctx["money"] = {"declare": journal[0][1], "encaisse_prouve": journal[1][1],
                    "regle": "seul l'encaissé prouvé compte"}
    return _trace(ctx, "local:money-engine-omega/encaisse", "0 prouvé")

def l13_exploration(ctx):  # payeur après déclencheur: score
    signaux = {"payeur_identifie": 1, "declencheur": 1, "paiement_14j_possible": 0}
    ctx["exploration"] = {"score": sum(signaux.values()), "sur": len(signaux)}
    return _trace(ctx, "local:exploration-absolue/payeur-declencheur", f"{sum(signaux.values())}/3")

def l14_prospection(ctx):  # conformité: plafonds + stop définitif
    jour = {"linkedin": 5, "emails": 3, "stop_contacte": False}
    ctx["conformite"] = {"dans_plafonds": jour["linkedin"] <= 5 and jour["emails"] <= 3 and not jour["stop_contacte"]}
    return _trace(ctx, "local:outil-prospection-conforme/plafonds", "conforme")

def l15_adresses(ctx):  # normalisation d'adresse fictive
    brute = ctx.get("adresse", " 12  rue  des  Exemples, 34000 Montpellier ")
    ctx["adresse_norm"] = re.sub(r"\s+", " ", brute).strip().title()
    return _trace(ctx, "local:systeme-adresses/normalisation", ctx["adresse_norm"][:24])

def l16_verite(ctx):  # fraîcheur de preuve: décroissance
    jours = 10; ctx["fraicheur"] = {"jours": jours, "poids": round(0.5**(jours/30), 4)}
    return _trace(ctx, "local:verite-vivante/fraicheur", str(ctx["fraicheur"]["poids"]))

def l17_videos(ctx):  # accroche vidéo: mots lisibles en 1 seconde
    titre = ctx.get("titre_video", "Mon chat exécute un PLAN")
    ctx["accroche"] = {"mots": len(titre.split()), "lisible_1s": len(titre.split()) <= 6}
    return _trace(ctx, "local:videos-ia-buzz/accroche", titre[:24])

def l18_aides(ctx):  # échéances: jours restants depuis dates fixes du contexte
    ctx["echeances"] = {"prime_carburant_jours_depuis_23dec": 8, "regle": "avant 31/12/2026"}
    return _trace(ctx, "local:aides-argent/echeances", "8 jours")

def l19_c2p(ctx):  # exposition: facteurs additionnés (générique, pas un avis)
    facteurs = {"bruit": 1, "chaleur_exterieure": 0}
    ctx["c2p"] = {"facteurs": facteurs, "solides": [k for k, v in facteurs.items() if v]}
    return _trace(ctx, "local:c2p-lhassan/facteurs", "bruit")

def l20_droits(ctx):  # droits: compte à rebours délai
    ctx["droits"] = {"delai": "2026-12-31", "jours_depuis_23dec": 8}
    return _trace(ctx, "local:droits-lhassan/delai", "8 jours")

def l21_decouverte(ctx):  # découverte aveugle: score sans identité
    notes = [round(n*10, 1) for n in _nums(ctx, 3)]
    ctx["aveugle"] = {"notes_sans_identite": notes, "moyenne": round(sum(notes)/3, 2)}
    return _trace(ctx, "local:decouverte-aveugle/score", str(ctx["aveugle"]["moyenne"]))

def l22_meilleur_agent(ctx):  # routage agent par capacité
    agents = {"calcul": 9, "video": 4, "preuve": 8}
    ctx["routage"] = {"choisi": max(agents, key=agents.get), "scores": agents}
    return _trace(ctx, "local:meilleur-agent/routage", ctx["routage"]["choisi"])

def l23_objet100(ctx):  # échelle: log10 de l'ambition vs prouvé
    ctx["echelle"] = {"ambition_log10": 11, "prouve_eur": 0,
                      "note": "ambition dite, valeur prouvée séparée"}
    return _trace(ctx, "local:objet-100-milliards/echelle", "log10=11")

def l24_apprentissage(ctx):  # apprentissage: avant/après/ablation
    ctx["apprentissage"] = {"avant": 68, "apres": 100, "ablation": 69, "sur": 300,
                            "gain_reel": 100-68, "source": "examen secret rapporté 22/12"}
    return _trace(ctx, "local:quitus-apprentissage/ablation", "+32/300")

def l25_contradicteur(ctx):  # mutation adversariale: entrée mutée change la chaîne
    a = hashlib.sha256(str(ctx.get("input", "")).encode()).hexdigest()
    b = hashlib.sha256((str(ctx.get("input", "")) + "!").encode()).hexdigest()
    ctx["mutation"] = {"detectee": a != b}
    return _trace(ctx, "local:la-pur-puissance-contradicteur/mutation", str(a != b))

def l26_depots_extreme(ctx):  # audit: score avant/après
    ctx["audit_depots"] = {"avant": 44, "apres": 71, "delta": 27, "source": "rapport dépôts extrême 22/12"}
    return _trace(ctx, "local:depots-extreme/audit", "+27")

def l27_always_free(ctx):  # quota gratuit: usage vs limite
    ctx["quota"] = {"utilise": 80, "limite": 100, "reste": 20, "sans_carte": True}
    return _trace(ctx, "local:always-free/quota", "reste 20")

def l28_argent_reel(ctx):  # filtre encaissé seulement
    entrees = [("promis", 500), ("encaisse", 0), ("declare", 99999)]
    ctx["argent_reel"] = {"retenu": sum(v for k, v in entrees if k == "encaisse")}
    return _trace(ctx, "local:argent-reel/filtre", "0 retenu")

def l29_cinq_projets(ctx):  # portefeuille: poids normalisés
    poids = [5, 3, 2, 1, 1]; total = sum(poids)
    ctx["portefeuille"] = [round(p/total, 4) for p in poids]
    return _trace(ctx, "local:cinq-projets/poids", f"somme={round(sum(ctx['portefeuille']),4)}")

def l30_ilab(ctx):  # porte innovation: critères binaires
    criteres = {"nouveaute": 1, "preuve": 0, "marche": 1}
    ctx["ilab"] = {"passe": all(criteres.values()), "manquant": [k for k, v in criteres.items() if not v]}
    return _trace(ctx, "local:i-lab-2027/porte", "preuve manquante")

DEPOT_PIECES = [p01_sovereign_bench, p02_paie_juste_v3, p03_all, p04_strategie, p05_alll,
    p06_receipts, p07_animot, p08_origen, p09_ult, p10_anth, p11_mo, p12_cantique,
    p13_hive, p14_ai_crawler, p15_usdc_runway, p16_logiciel, p17_novarys, p18_paie_juste,
    p19_compta, p20_lh, p21_ref, p22_mondo, p23_prisme, p24_counterlight, p25_velyx,
    p26_trapdoor, p27_answerrank, p28_quitus_sauvegardes, p29_univers, p30_comptoir,
    p31_rail, p32_purpuissance, p33_un, p34_syntrop, p35_sovereign, p36_jeun,
    p37_artiste, p38_bot, p39_a, p40_fanalqa, p41_arg, p42_tr, p43_aura, p44_quitus,
    p45_oeil, p46_bzar, p47_agent, p48_toon, p49_clip_preuve, p50_solana_bot, p51_mcp,
    p52_point1, p53_cha, p54_rare, p55_velyx_sauvegardes]
LOCAL_PIECES = [l01_bascule, l02_carte_verdict, l03_clipclair, l04_courtage, l05_noeme,
    l06_sios, l07_superteam, l08_trace4d, l09_velyx1000, l10_cifer, l11_ensemble,
    l12_money_engine, l13_exploration, l14_prospection, l15_adresses, l16_verite,
    l17_videos, l18_aides, l19_c2p, l20_droits, l21_decouverte, l22_meilleur_agent,
    l23_objet100, l24_apprentissage, l25_contradicteur, l26_depots_extreme,
    l27_always_free, l28_argent_reel, l29_cinq_projets, l30_ilab]
PIECES = DEPOT_PIECES + LOCAL_PIECES
TOTAL_PIECES = len(PIECES)  # 55 + 30 = 85

def run_puzzle(entree="bzar"):
    ctx = {"input": entree}
    for piece in PIECES:
        ctx = piece(ctx)
    return ctx

MANIFEST_JSON='{\n  "version": "2.0.0",\n  "total": 85,\n  "pieces": [\n    {\n      "id": "p01_sovereign_bench",\n      "function": "p01_sovereign_bench",\n      "label": "sovereign-bench/epistemique",\n      "provenance": "sovereign-bench",\n      "capability": "étiquette épistémique",\n      "requires": [],\n      "provides": [\n        "verdict",\n        "epistemique"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "verdict": "string",\n        "epistemique": "object"\n      }\n    },\n    {\n      "id": "p02_paie_juste_v3",\n      "function": "p02_paie_juste_v3",\n      "label": "paie-juste-v3/argent-exact",\n      "provenance": "paie-juste-v3",\n      "capability": "argent exact centimes",\n      "requires": [\n        "pow"\n      ],\n      "provides": [\n        "argent",\n        "scene"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {\n        "pow": "object"\n      },\n      "output_types": {\n        "scene": "array",\n        "argent": "object"\n      }\n    },\n    {\n      "id": "p03_all",\n      "function": "p03_all",\n      "label": "All/protocole-etapes",\n      "provenance": "All",\n      "capability": "protocoles par étapes: machine à états",\n      "requires": [],\n      "provides": [\n        "protocole"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "protocole": "object"\n      }\n    },\n    {\n      "id": "p04_strategie",\n      "function": "p04_strategie",\n      "label": "Strat-ge-business/preuves",\n      "provenance": "Strat-ge-business",\n      "capability": "preuves de stratégie: ratio preuves/affirmations",\n      "requires": [],\n      "provides": [\n        "strategie"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "strategie": "object"\n      }\n    },\n    {\n      "id": "p05_alll",\n      "function": "p05_alll",\n      "label": "Alll/atlas",\n      "provenance": "Alll",\n      "capability": "atlas: points -> cellules de grille 8x8",\n      "requires": [\n        "pow"\n      ],\n      "provides": [\n        "atlas",\n        "scene"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {\n        "pow": "object"\n      },\n      "output_types": {\n        "scene": "array",\n        "atlas": "object"\n      }\n    },\n    {\n      "id": "p06_receipts",\n      "function": "p06_receipts",\n      "label": "receipts/recu",\n      "provenance": "receipts",\n      "capability": "reçus: lignes + total + empreinte",\n      "requires": [],\n      "provides": [\n        "recu"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "recu": "object"\n      }\n    },\n    {\n      "id": "p07_animot",\n      "function": "p07_animot",\n      "label": "Animot-/scene",\n      "provenance": "Animot-",\n      "capability": "scène 72 points (force régénération depuis pow si présent)",\n      "requires": [\n        "pow"\n      ],\n      "provides": [\n        "scene_info",\n        "scene"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {\n        "pow": "object"\n      },\n      "output_types": {\n        "scene": "array",\n        "scene_info": "object"\n      }\n    },\n    {\n      "id": "p08_origen",\n      "function": "p08_origen",\n      "label": "origen/contre-exemple",\n      "provenance": "origen",\n      "capability": "contre-exemple fini",\n      "requires": [\n        "pow"\n      ],\n      "provides": [\n        "contre_exemple",\n        "scene"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {\n        "pow": "object"\n      },\n      "output_types": {\n        "scene": "array",\n        "contre_exemple": "null"\n      }\n    },\n    {\n      "id": "p09_ult",\n      "function": "p09_ult",\n      "label": "Ult/registre",\n      "provenance": "Ult",\n      "capability": "moteur+registre: insertion puis requête",\n      "requires": [],\n      "provides": [\n        "ult"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "ult": "object"\n      }\n    },\n    {\n      "id": "p10_anth",\n      "function": "p10_anth",\n      "label": "Anth/crawler",\n      "provenance": "Anth",\n      "capability": "crawler: extraction/normalisation de liens",\n      "requires": [],\n      "provides": [\n        "crawler"\n      ],\n      "reads_required": [],\n      "optional_requires": [\n        "html"\n      ],\n      "input_types": {},\n      "output_types": {\n        "crawler": "object"\n      }\n    },\n    {\n      "id": "p11_mo",\n      "function": "p11_mo",\n      "label": "Mo/jeu",\n      "provenance": "Mo",\n      "capability": "jeu: dés déterministes LCG, score",\n      "requires": [],\n      "provides": [\n        "jeu"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "jeu": "object"\n      }\n    },\n    {\n      "id": "p12_cantique",\n      "function": "p12_cantique",\n      "label": "Cantique/registre-quantique",\n      "provenance": "Cantique",\n      "capability": "registre quantique: amplitudes normalisées (simulation dite)",\n      "requires": [],\n      "provides": [\n        "quantique"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "quantique": "object"\n      }\n    },\n    {\n      "id": "p13_hive",\n      "function": "p13_hive",\n      "label": "Hive/ruche",\n      "provenance": "Hive",\n      "capability": "ruche: quorum de votes des pièces déjà passées",\n      "requires": [],\n      "provides": [\n        "hive"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "hive": "object"\n      }\n    },\n    {\n      "id": "p14_ai_crawler",\n      "function": "p14_ai_crawler",\n      "label": "ai-crawler-check/robots",\n      "provenance": "ai-crawler-check",\n      "capability": "robots",\n      "requires": [],\n      "provides": [\n        "robots"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "robots": "object"\n      }\n    },\n    {\n      "id": "p15_usdc_runway",\n      "function": "p15_usdc_runway",\n      "label": "usdc-runway/runway",\n      "provenance": "usdc-runway",\n      "capability": "runway local-first: mois exacts",\n      "requires": [],\n      "provides": [\n        "runway"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "runway": "object"\n      }\n    },\n    {\n      "id": "p16_logiciel",\n      "function": "p16_logiciel",\n      "label": "Logiciel-/seed-exemples",\n      "provenance": "Logiciel-",\n      "capability": "seed + exemples reproductibles",\n      "requires": [],\n      "provides": [\n        "exemples"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "exemples": "array"\n      }\n    },\n    {\n      "id": "p17_novarys",\n      "function": "p17_novarys",\n      "label": "NOVARYS/capacites",\n      "provenance": "NOVARYS",\n      "capability": "registre de capacités: appariement requis/disponible",\n      "requires": [],\n      "provides": [\n        "capacites"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "capacites": "object"\n      }\n    },\n    {\n      "id": "p18_paie_juste",\n      "function": "p18_paie_juste",\n      "label": "Paie-juste/regles-paie",\n      "provenance": "Paie-juste",\n      "capability": "règles de paie: heures sup exactes",\n      "requires": [],\n      "provides": [\n        "paie"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "paie": "object"\n      }\n    },\n    {\n      "id": "p19_compta",\n      "function": "p19_compta",\n      "label": "compta-juste/partie-double",\n      "provenance": "compta-juste",\n      "capability": "comptabilité partie double équilibrée",\n      "requires": [],\n      "provides": [\n        "compta"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "compta": "object"\n      }\n    },\n    {\n      "id": "p20_lh",\n      "function": "p20_lh",\n      "label": "Lh/histoire",\n      "provenance": "Lh",\n      "capability": "histoires: beats depuis les mots de l\'entrée",\n      "requires": [],\n      "provides": [\n        "histoire"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "histoire": "object"\n      }\n    },\n    {\n      "id": "p21_ref",\n      "function": "p21_ref",\n      "label": "Ref/reproductible",\n      "provenance": "Ref",\n      "capability": "étude reproductible: double exécution comparée",\n      "requires": [],\n      "provides": [\n        "reproductible"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "reproductible": "object"\n      }\n    },\n    {\n      "id": "p22_mondo",\n      "function": "p22_mondo",\n      "label": "MONDO/documentation",\n      "provenance": "MONDO",\n      "capability": "documentation: plan + comptage",\n      "requires": [],\n      "provides": [\n        "doc"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "doc": "object"\n      }\n    },\n    {\n      "id": "p23_prisme",\n      "function": "p23_prisme",\n      "label": "PRISME/projection-4d",\n      "provenance": "PRISME",\n      "capability": "projection 4D",\n      "requires": [\n        "pow"\n      ],\n      "provides": [\n        "prisme",\n        "scene"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {\n        "pow": "object"\n      },\n      "output_types": {\n        "scene": "array",\n        "prisme": "array"\n      }\n    },\n    {\n      "id": "p24_counterlight",\n      "function": "p24_counterlight",\n      "label": "counterlight/hypothese",\n      "provenance": "counterlight",\n      "capability": "test d\'hypothèse chi2 quadrants",\n      "requires": [\n        "pow"\n      ],\n      "provides": [\n        "hypothese",\n        "scene"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {\n        "pow": "object"\n      },\n      "output_types": {\n        "scene": "array",\n        "hypothese": "object"\n      }\n    },\n    {\n      "id": "p25_velyx",\n      "function": "p25_velyx",\n      "label": "velyx-site/statut",\n      "provenance": "velyx-site",\n      "capability": "statut depuis registre fourni",\n      "requires": [],\n      "provides": [\n        "velyx"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "velyx": "object"\n      }\n    },\n    {\n      "id": "p26_trapdoor",\n      "function": "p26_trapdoor",\n      "label": "trapdoor-check/trappe",\n      "provenance": "trapdoor-check",\n      "capability": "détection de trappe: motifs suspects",\n      "requires": [],\n      "provides": [\n        "trappe"\n      ],\n      "reads_required": [],\n      "optional_requires": [\n        "code_a_verifier"\n      ],\n      "input_types": {},\n      "output_types": {\n        "trappe": "object"\n      }\n    },\n    {\n      "id": "p27_answerrank",\n      "function": "p27_answerrank",\n      "label": "answerrank/classement",\n      "provenance": "answerrank",\n      "capability": "classement de réponses par score explicite",\n      "requires": [],\n      "provides": [\n        "classement"\n      ],\n      "reads_required": [],\n      "optional_requires": [\n        "reponses"\n      ],\n      "input_types": {},\n      "output_types": {\n        "classement": "object"\n      }\n    },\n    {\n      "id": "p28_quitus_sauvegardes",\n      "function": "p28_quitus_sauvegardes",\n      "label": "quitus-sauvegardes/sauvegarde",\n      "provenance": "quitus-sauvegardes",\n      "capability": "sauvegarde: instantané chaîné",\n      "requires": [],\n      "provides": [\n        "sauvegarde1"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "sauvegarde1": "object"\n      }\n    },\n    {\n      "id": "p29_univers",\n      "function": "p29_univers",\n      "label": "L-univers-inexploitable/pipeline",\n      "provenance": "L-univers-inexploitable",\n      "capability": "pipeline: densité de mots-clés (aucun conseil santé)",\n      "requires": [],\n      "provides": [\n        "pipeline"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "pipeline": "object"\n      }\n    },\n    {\n      "id": "p30_comptoir",\n      "function": "p30_comptoir",\n      "label": "Comptoir/ticket",\n      "provenance": "Comptoir",\n      "capability": "interface comptoir: ticket texte largeur fixe",\n      "requires": [\n        "verdict"\n      ],\n      "provides": [\n        "ticket"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {\n        "verdict": "string"\n      },\n      "output_types": {\n        "ticket": "array"\n      }\n    },\n    {\n      "id": "p31_rail",\n      "function": "p31_rail",\n      "label": "RAIL-/dijkstra",\n      "provenance": "RAIL-",\n      "capability": "recherche rails: Dijkstra petit graphe",\n      "requires": [],\n      "provides": [\n        "rail"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "rail": "object"\n      }\n    },\n    {\n      "id": "p32_purpuissance",\n      "function": "p32_purpuissance",\n      "label": "Purpuissance/SAT-DPLL",\n      "provenance": "Purpuissance",\n      "capability": "SAT DPLL exact",\n      "requires": [\n        "anomalies",\n        "contre_exemple"\n      ],\n      "provides": [\n        "sat"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {\n        "anomalies": "array",\n        "contre_exemple": "null"\n      },\n      "output_types": {\n        "sat": "object"\n      }\n    },\n    {\n      "id": "p33_un",\n      "function": "p33_un",\n      "label": "1/pre-enregistrement",\n      "provenance": "1",\n      "capability": "pré-enregistrement d\'expérience avant résultat",\n      "requires": [],\n      "provides": [\n        "pre_enregistrement"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "pre_enregistrement": "object"\n      }\n    },\n    {\n      "id": "p34_syntrop",\n      "function": "p34_syntrop",\n      "label": "SYNTROP/prediction",\n      "provenance": "SYNTROP",\n      "capability": "prédiction + MAE honnête",\n      "requires": [\n        "prisme"\n      ],\n      "provides": [\n        "prediction"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {\n        "prisme": "array"\n      },\n      "output_types": {\n        "prediction": "object"\n      }\n    },\n    {\n      "id": "p35_sovereign",\n      "function": "p35_sovereign",\n      "label": "SOVEREIGN/noyau",\n      "provenance": "SOVEREIGN",\n      "capability": "noyau souverain: invariants + verdict final",\n      "requires": [\n        "sat",\n        "prediction"\n      ],\n      "provides": [\n        "verdict",\n        "noyau"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {\n        "sat": "object",\n        "prediction": "object"\n      },\n      "output_types": {\n        "verdict": "string",\n        "noyau": "object"\n      }\n    },\n    {\n      "id": "p36_jeun",\n      "function": "p36_jeun",\n      "label": "Jeun/multivers",\n      "provenance": "Jeun",\n      "capability": "multivers d\'opportunités: espérances de branches",\n      "requires": [],\n      "provides": [\n        "multivers"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "multivers": "object"\n      }\n    },\n    {\n      "id": "p37_artiste",\n      "function": "p37_artiste",\n      "label": "Artiste-/palette",\n      "provenance": "Artiste-",\n      "capability": "registre d\'artiste: palette depuis empreinte",\n      "requires": [],\n      "provides": [\n        "palette"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "palette": "array"\n      }\n    },\n    {\n      "id": "p38_bot",\n      "function": "p38_bot",\n      "label": "Bot/temoin",\n      "provenance": "Bot",\n      "capability": "témoin d\'agent",\n      "requires": [],\n      "provides": [\n        "temoin"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "temoin": "object"\n      }\n    },\n    {\n      "id": "p39_a",\n      "function": "p39_a",\n      "label": "A/mesure",\n      "provenance": "A",\n      "capability": "protocoles de mesure: moyenne/variance",\n      "requires": [\n        "prisme"\n      ],\n      "provides": [\n        "mesure"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {\n        "prisme": "array"\n      },\n      "output_types": {\n        "mesure": "object"\n      }\n    },\n    {\n      "id": "p40_fanalqa",\n      "function": "p40_fanalqa",\n      "label": "fanalqa/QA",\n      "provenance": "fanalqa",\n      "capability": "contrôles QA",\n      "requires": [\n        "verdict",\n        "prediction",\n        "pow"\n      ],\n      "provides": [\n        "qa",\n        "scene"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {\n        "verdict": "string",\n        "prediction": "object",\n        "pow": "object"\n      },\n      "output_types": {\n        "scene": "array",\n        "qa": "object"\n      }\n    },\n    {\n      "id": "p41_arg",\n      "function": "p41_arg",\n      "label": "Arg/planificateur",\n      "provenance": "Arg",\n      "capability": "planificateur: tri topologique",\n      "requires": [],\n      "provides": [\n        "plan"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "plan": "array"\n      }\n    },\n    {\n      "id": "p42_tr",\n      "function": "p42_tr",\n      "label": "Tr/gardien",\n      "provenance": "Tr",\n      "capability": "gardien: porte selon invariants",\n      "requires": [\n        "robots",\n        "trappe"\n      ],\n      "provides": [\n        "gardien"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {\n        "robots": "object",\n        "trappe": "object"\n      },\n      "output_types": {\n        "gardien": "object"\n      }\n    },\n    {\n      "id": "p43_aura",\n      "function": "p43_aura",\n      "label": "Aura/manifest-PWA",\n      "provenance": "Aura",\n      "capability": "moteur PWA: manifest + liste cache hachée",\n      "requires": [],\n      "provides": [\n        "aura"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "aura": "object"\n      }\n    },\n    {\n      "id": "p44_quitus",\n      "function": "p44_quitus",\n      "label": "quitus/attestation",\n      "provenance": "quitus",\n      "capability": "attestation chaînée",\n      "requires": [],\n      "provides": [\n        "attestation"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "attestation": "object"\n      }\n    },\n    {\n      "id": "p45_oeil",\n      "function": "p45_oeil",\n      "label": "oeil/anomalie",\n      "provenance": "oeil",\n      "capability": "anomalies médiane/MAD",\n      "requires": [\n        "prisme",\n        "pow"\n      ],\n      "provides": [\n        "anomalies",\n        "scene"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {\n        "prisme": "array",\n        "pow": "object"\n      },\n      "output_types": {\n        "scene": "array",\n        "anomalies": "array"\n      }\n    },\n    {\n      "id": "p46_bzar",\n      "function": "p46_bzar",\n      "label": "Bzar/puzzle",\n      "provenance": "Bzar",\n      "capability": "le puzzle lui-même: compte des pièces connectées",\n      "requires": [],\n      "provides": [\n        "puzzle"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "puzzle": "object"\n      }\n    },\n    {\n      "id": "p47_agent",\n      "function": "p47_agent",\n      "label": "Agent-/storyboard",\n      "provenance": "Agent-",\n      "capability": "vidéos d\'agent: storyboard horodaté",\n      "requires": [\n        "pow"\n      ],\n      "provides": [\n        "storyboard",\n        "scene"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {\n        "pow": "object"\n      },\n      "output_types": {\n        "scene": "array",\n        "storyboard": "array"\n      }\n    },\n    {\n      "id": "p48_toon",\n      "function": "p48_toon",\n      "label": "Toon-o-Matic/animation",\n      "provenance": "Toon-o-Matic",\n      "capability": "séries animées: interpolation entre images clés",\n      "requires": [\n        "pow"\n      ],\n      "provides": [\n        "animation",\n        "scene"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {\n        "pow": "object"\n      },\n      "output_types": {\n        "scene": "array",\n        "animation": "array"\n      }\n    },\n    {\n      "id": "p49_clip_preuve",\n      "function": "p49_clip_preuve",\n      "label": "Clip-preuve/merkle",\n      "provenance": "Clip-preuve",\n      "capability": "preuve de clip: racine Merkle des images",\n      "requires": [\n        "animation",\n        "pow"\n      ],\n      "provides": [\n        "clip",\n        "scene"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {\n        "animation": "array",\n        "pow": "object"\n      },\n      "output_types": {\n        "scene": "array",\n        "clip": "object"\n      }\n    },\n    {\n      "id": "p50_solana_bot",\n      "function": "p50_solana_bot",\n      "label": "Solana-bot/calcul-local",\n      "provenance": "Solana-bot",\n      "capability": "bot chaîne: calcul local dit, aucun réseau",\n      "requires": [],\n      "provides": [\n        "solana"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "solana": "object"\n      }\n    },\n    {\n      "id": "p51_mcp",\n      "function": "p51_mcp",\n      "label": "MCP/routeur",\n      "provenance": "MCP",\n      "capability": "routeur MCP: outils exposés du bus",\n      "requires": [],\n      "provides": [\n        "mcp"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "mcp": "object"\n      }\n    },\n    {\n      "id": "p52_point1",\n      "function": "p52_point1",\n      "label": ".1/entropie",\n      "provenance": ".1",\n      "capability": "compartiment inconnu: entropie de l\'entrée, dit honnêtement",\n      "requires": [],\n      "provides": [\n        "inconnu_1"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "inconnu_1": "object"\n      }\n    },\n    {\n      "id": "p53_cha",\n      "function": "p53_cha",\n      "label": "Cha/bigrammes",\n      "provenance": "Cha",\n      "capability": "compartiment inconnu: bigrammes",\n      "requires": [],\n      "provides": [\n        "cha"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "cha": "object"\n      }\n    },\n    {\n      "id": "p54_rare",\n      "function": "p54_rare",\n      "label": "Rare-/preuve-travail",\n      "provenance": "Rare-",\n      "capability": "preuve de travail SHA-256",\n      "requires": [],\n      "provides": [\n        "pow"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "pow": "object"\n      }\n    },\n    {\n      "id": "p55_velyx_sauvegardes",\n      "function": "p55_velyx_sauvegardes",\n      "label": "velyx-sauvegardes/manifeste",\n      "provenance": "velyx-sauvegardes",\n      "capability": "sauvegarde finale: manifeste de l\'objet",\n      "requires": [],\n      "provides": [\n        "sauvegarde_finale"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "sauvegarde_finale": "object"\n      }\n    },\n    {\n      "id": "l01_bascule",\n      "function": "l01_bascule",\n      "label": "local:bascule-test-30j/conversion",\n      "provenance": "local:bascule-test-30j",\n      "capability": "conversion CSV -> JSON typé",\n      "requires": [],\n      "provides": [\n        "bascule"\n      ],\n      "reads_required": [],\n      "optional_requires": [\n        "csv"\n      ],\n      "input_types": {},\n      "output_types": {\n        "bascule": "array"\n      }\n    },\n    {\n      "id": "l02_carte_verdict",\n      "function": "l02_carte_verdict",\n      "label": "local:carte-verdict/statuts",\n      "provenance": "local:carte-verdict",\n      "capability": "carte verdict: statuts comptés",\n      "requires": [],\n      "provides": [\n        "carte_verdict"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "carte_verdict": "object"\n      }\n    },\n    {\n      "id": "l03_clipclair",\n      "function": "l03_clipclair",\n      "label": "local:clipclair/segment",\n      "provenance": "local:clipclair",\n      "capability": "découpage clip: segments début/fin",\n      "requires": [],\n      "provides": [\n        "clipclair"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "clipclair": "object"\n      }\n    },\n    {\n      "id": "l04_courtage",\n      "function": "l04_courtage",\n      "label": "local:courtage-b2b/commission",\n      "provenance": "local:courtage-b2b",\n      "capability": "commission 7% sur encaissé, exacte",\n      "requires": [],\n      "provides": [\n        "courtage"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "courtage": "object"\n      }\n    },\n    {\n      "id": "l05_noeme",\n      "function": "l05_noeme",\n      "label": "local:noeme/gestes",\n      "provenance": "local:noeme",\n      "capability": "galet: séquence de gestes -> état",\n      "requires": [],\n      "provides": [\n        "noeme"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "noeme": "object"\n      }\n    },\n    {\n      "id": "l06_sios",\n      "function": "l06_sios",\n      "label": "local:sios/deduplication",\n      "provenance": "local:sios",\n      "capability": "jeu de données: déduplication + stats",\n      "requires": [],\n      "provides": [\n        "sios"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "sios": "object"\n      }\n    },\n    {\n      "id": "l07_superteam",\n      "function": "l07_superteam",\n      "label": "local:superteam-transit/checklist",\n      "provenance": "local:superteam-transit",\n      "capability": "soumission: checklist pondérée",\n      "requires": [],\n      "provides": [\n        "superteam"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "superteam": "object"\n      }\n    },\n    {\n      "id": "l08_trace4d",\n      "function": "l08_trace4d",\n      "label": "local:trace4d/boite",\n      "provenance": "local:trace4d",\n      "capability": "nuage de points: boîte englobante + tranche temps",\n      "requires": [\n        "prisme",\n        "pow"\n      ],\n      "provides": [\n        "trace4d",\n        "scene"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {\n        "prisme": "array",\n        "pow": "object"\n      },\n      "output_types": {\n        "scene": "array",\n        "trace4d": "object"\n      }\n    },\n    {\n      "id": "l09_velyx1000",\n      "function": "l09_velyx1000",\n      "label": "local:velyx-1000-clients/lots",\n      "provenance": "local:velyx-1000-clients",\n      "capability": "file 1000: lots plafonnés 3/jour",\n      "requires": [],\n      "provides": [\n        "file1000"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "file1000": "object"\n      }\n    },\n    {\n      "id": "l10_cifer",\n      "function": "l10_cifer",\n      "label": "local:cifer-video/parrainage",\n      "provenance": "local:cifer-video",\n      "capability": "parrainage: commission 30% exacte (conditions dites)",\n      "requires": [],\n      "provides": [\n        "cifer"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "cifer": "object"\n      }\n    },\n    {\n      "id": "l11_ensemble",\n      "function": "l11_ensemble",\n      "label": "local:test-ensemble/consensus",\n      "provenance": "local:test-ensemble",\n      "capability": "coopération: décisif seulement si concordance sans discordance",\n      "requires": [],\n      "provides": [\n        "ensemble"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "ensemble": "object"\n      }\n    },\n    {\n      "id": "l12_money_engine",\n      "function": "l12_money_engine",\n      "label": "local:money-engine-omega/encaisse",\n      "provenance": "local:money-engine-omega",\n      "capability": "argent: déclaré différent d\'encaissé",\n      "requires": [],\n      "provides": [\n        "money"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "money": "object"\n      }\n    },\n    {\n      "id": "l13_exploration",\n      "function": "l13_exploration",\n      "label": "local:exploration-absolue/payeur-declencheur",\n      "provenance": "local:exploration-absolue",\n      "capability": "payeur après déclencheur: score",\n      "requires": [],\n      "provides": [\n        "exploration"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "exploration": "object"\n      }\n    },\n    {\n      "id": "l14_prospection",\n      "function": "l14_prospection",\n      "label": "local:outil-prospection-conforme/plafonds",\n      "provenance": "local:outil-prospection-conforme",\n      "capability": "conformité: plafonds + stop définitif",\n      "requires": [],\n      "provides": [\n        "conformite"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "conformite": "object"\n      }\n    },\n    {\n      "id": "l15_adresses",\n      "function": "l15_adresses",\n      "label": "local:systeme-adresses/normalisation",\n      "provenance": "local:systeme-adresses",\n      "capability": "normalisation d\'adresse fictive",\n      "requires": [],\n      "provides": [\n        "adresse_norm"\n      ],\n      "reads_required": [],\n      "optional_requires": [\n        "adresse"\n      ],\n      "input_types": {},\n      "output_types": {\n        "adresse_norm": "string"\n      }\n    },\n    {\n      "id": "l16_verite",\n      "function": "l16_verite",\n      "label": "local:verite-vivante/fraicheur",\n      "provenance": "local:verite-vivante",\n      "capability": "fraîcheur de preuve: décroissance",\n      "requires": [],\n      "provides": [\n        "fraicheur"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "fraicheur": "object"\n      }\n    },\n    {\n      "id": "l17_videos",\n      "function": "l17_videos",\n      "label": "local:videos-ia-buzz/accroche",\n      "provenance": "local:videos-ia-buzz",\n      "capability": "accroche vidéo: mots lisibles en 1 seconde",\n      "requires": [],\n      "provides": [\n        "accroche"\n      ],\n      "reads_required": [],\n      "optional_requires": [\n        "titre_video"\n      ],\n      "input_types": {},\n      "output_types": {\n        "accroche": "object"\n      }\n    },\n    {\n      "id": "l18_aides",\n      "function": "l18_aides",\n      "label": "local:aides-argent/echeances",\n      "provenance": "local:aides-argent",\n      "capability": "échéances: jours restants depuis dates fixes du contexte",\n      "requires": [],\n      "provides": [\n        "echeances"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "echeances": "object"\n      }\n    },\n    {\n      "id": "l19_c2p",\n      "function": "l19_c2p",\n      "label": "local:c2p-lhassan/facteurs",\n      "provenance": "local:c2p-lhassan",\n      "capability": "exposition: facteurs additionnés (générique, pas un avis)",\n      "requires": [],\n      "provides": [\n        "c2p"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "c2p": "object"\n      }\n    },\n    {\n      "id": "l20_droits",\n      "function": "l20_droits",\n      "label": "local:droits-lhassan/delai",\n      "provenance": "local:droits-lhassan",\n      "capability": "droits: compte à rebours délai",\n      "requires": [],\n      "provides": [\n        "droits"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "droits": "object"\n      }\n    },\n    {\n      "id": "l21_decouverte",\n      "function": "l21_decouverte",\n      "label": "local:decouverte-aveugle/score",\n      "provenance": "local:decouverte-aveugle",\n      "capability": "découverte aveugle: score sans identité",\n      "requires": [],\n      "provides": [\n        "aveugle"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "aveugle": "object"\n      }\n    },\n    {\n      "id": "l22_meilleur_agent",\n      "function": "l22_meilleur_agent",\n      "label": "local:meilleur-agent/routage",\n      "provenance": "local:meilleur-agent",\n      "capability": "routage agent par capacité",\n      "requires": [],\n      "provides": [\n        "routage"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "routage": "object"\n      }\n    },\n    {\n      "id": "l23_objet100",\n      "function": "l23_objet100",\n      "label": "local:objet-100-milliards/echelle",\n      "provenance": "local:objet-100-milliards",\n      "capability": "échelle: log10 de l\'ambition vs prouvé",\n      "requires": [],\n      "provides": [\n        "echelle"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "echelle": "object"\n      }\n    },\n    {\n      "id": "l24_apprentissage",\n      "function": "l24_apprentissage",\n      "label": "local:quitus-apprentissage/ablation",\n      "provenance": "local:quitus-apprentissage",\n      "capability": "apprentissage: avant/après/ablation",\n      "requires": [],\n      "provides": [\n        "apprentissage"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "apprentissage": "object"\n      }\n    },\n    {\n      "id": "l25_contradicteur",\n      "function": "l25_contradicteur",\n      "label": "local:la-pur-puissance-contradicteur/mutation",\n      "provenance": "local:la-pur-puissance-contradicteur",\n      "capability": "mutation adversariale: entrée mutée change la chaîne",\n      "requires": [],\n      "provides": [\n        "mutation"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "mutation": "object"\n      }\n    },\n    {\n      "id": "l26_depots_extreme",\n      "function": "l26_depots_extreme",\n      "label": "local:depots-extreme/audit",\n      "provenance": "local:depots-extreme",\n      "capability": "audit: score avant/après",\n      "requires": [],\n      "provides": [\n        "audit_depots"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "audit_depots": "object"\n      }\n    },\n    {\n      "id": "l27_always_free",\n      "function": "l27_always_free",\n      "label": "local:always-free/quota",\n      "provenance": "local:always-free",\n      "capability": "quota gratuit: usage vs limite",\n      "requires": [],\n      "provides": [\n        "quota"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "quota": "object"\n      }\n    },\n    {\n      "id": "l28_argent_reel",\n      "function": "l28_argent_reel",\n      "label": "local:argent-reel/filtre",\n      "provenance": "local:argent-reel",\n      "capability": "filtre encaissé seulement",\n      "requires": [],\n      "provides": [\n        "argent_reel"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "argent_reel": "object"\n      }\n    },\n    {\n      "id": "l29_cinq_projets",\n      "function": "l29_cinq_projets",\n      "label": "local:cinq-projets/poids",\n      "provenance": "local:cinq-projets",\n      "capability": "portefeuille: poids normalisés",\n      "requires": [],\n      "provides": [\n        "portefeuille"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "portefeuille": "array"\n      }\n    },\n    {\n      "id": "l30_ilab",\n      "function": "l30_ilab",\n      "label": "local:i-lab-2027/porte",\n      "provenance": "local:i-lab-2027",\n      "capability": "porte innovation: critères binaires",\n      "requires": [],\n      "provides": [\n        "ilab"\n      ],\n      "reads_required": [],\n      "optional_requires": [],\n      "input_types": {},\n      "output_types": {\n        "ilab": "object"\n      }\n    }\n  ]\n}\n'

# ---- contrats depuis manifest embarqué ----
import json as _json
MANIFEST = _json.loads(MANIFEST_JSON)
class PieceSpec:
    def __init__(self, d):
        self.id=d["id"]; self.function=globals()[d["function"]]; self.label=d.get("label","")
        self.provenance=d.get("provenance",""); self.capability=d.get("capability","")
        self.requires=tuple(d.get("requires",[])); self.provides=tuple(d.get("provides",[]))
        self.reads_required=tuple(d.get("reads_required",[])); self.optional_requires=tuple(d.get("optional_requires",[]))
        self.input_types=d.get("input_types",{}); self.output_types=d.get("output_types",{})
    def to_dict(self):
        return {"id":self.id,"function":self.id,"label":self.label,"provenance":self.provenance,"capability":self.capability,"requires":list(self.requires),"provides":list(self.provides),"reads_required":list(self.reads_required),"optional_requires":list(self.optional_requires),"input_types":self.input_types,"output_types":self.output_types}
def build_specs():
    return [PieceSpec(d) for d in MANIFEST["pieces"]]
def manifest_dict():
    return MANIFEST

"""BZAR v2 — moteur DAG déterministe sur les 85 pièces.

- Arête fournisseur -> consommateur si ``requires ∩ provides`` ;
  fournisseur canonique = premier dans l'ordre PIECES *avant* le
  consommateur. Si le seul fournisseur est après (arête vers
  l'arrière), l'arête est cassée et notée dans ``stats`` — les pièces
  concernées lisent alors leur défaut ``ctx.get``. Les arêtes retenues
  vont toujours d'un indice bas vers un indice haut : pas de cycle ;
  un garde-fou casse et note tout cycle résiduel éventuel.
- Niveaux topologiques ; dans un niveau, chaque pièce tourne sur un
  snapshot ``deepcopy`` de l'état (parallèle ou séquentiel, même
  sémantique), delta = clés nouvelles/modifiées/supprimées hors
  ``_trace``/``_chain``, fusion en ordre canonique PIECES : le
  résultat est identique quel que soit l'ordre d'achèvement.
- Panne isolée : exception (ou ``fail_ids``, pour test) -> statut
  ``error``, détail ``Type: message`` tronqué, l'objet continue.
  ``skipped`` seulement si une clé de ``reads_required`` (lecture
  directe ``ctx["x"]`` non gardée) est absente de l'état.
- Journal canonique chaîné SHA-256 ; ``fingerprint`` = dernière chaîne.
  L'état interne porte ``_trace``/``_chain`` (alimentés par le moteur
  en ordre canonique, pour les pièces qui les lisent) ; l'état rendu
  les exclut, le journal en tient lieu.
"""

import copy
import hashlib
import json
import time


_GENESIS = "0" * 64
_DETAIL_MAX = 200


def _canonical_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), default=str)


def _delta_hash(delta: dict, deletions: list) -> str:
    payload = _canonical_json({"set": delta, "del": sorted(deletions)})
    return hashlib.sha256(payload.encode()).hexdigest()


def _select(specs, piece_ids):
    if piece_ids is None:
        return list(specs)
    wanted = list(dict.fromkeys(piece_ids))
    known = {s.id for s in specs}
    unknown = [p for p in wanted if p not in known]
    if unknown:
        raise ValueError(f"pièces inconnues: {unknown}")
    chosen = set(wanted)
    return [s for s in specs if s.id in chosen]  # ordre canonique PIECES


def _levels(selected):
    """Niveaux topologiques + arêtes cassées (vers l'arrière / cycle)."""
    index = {s.id: i for i, s in enumerate(selected)}
    providers = {}
    for s in selected:
        for key in s.provides:
            providers.setdefault(key, []).append(s.id)

    deps = {s.id: set() for s in selected}
    broken = []
    for s in selected:
        for key in s.requires:
            cands = [p for p in providers.get(key, []) if p != s.id]
            before = [p for p in cands if index[p] < index[s.id]]
            if before:
                deps[s.id].add(before[0])  # canonique : premier avant
            elif cands:
                broken.append({
                    "fournisseur": cands[0],
                    "consommateur": s.id,
                    "cle": key,
                    "raison": "fournisseur après le consommateur, arête cassée",
                })

    level_of = {}
    remaining = [s.id for s in selected]
    while remaining:
        progressed = False
        for pid in list(remaining):
            if deps[pid] <= set(level_of):
                level_of[pid] = 1 + max((level_of[d] for d in deps[pid]), default=-1)
                remaining.remove(pid)
                progressed = True
        if not progressed:  # cycle résiduel : casser les arêtes arrière
            pid = remaining[0]
            for dep in sorted(deps[pid] - set(level_of)):
                broken.append({
                    "fournisseur": dep, "consommateur": pid, "cle": None,
                    "raison": "cycle résiduel, arête cassée",
                })
            deps[pid] &= set(level_of)
    levels = []
    for s in selected:
        while len(levels) <= level_of[s.id]:
            levels.append([])
        levels[level_of[s.id]].append(s)
    return levels, broken


def _run_one(spec, snapshot, fail_ids):
    """Exécute une pièce sur son snapshot ; ne lève jamais."""
    if spec.id in fail_ids:
        return spec, "error", f"panne injectée (fail_ids): {spec.id}", {}, []
    missing = [k for k in spec.reads_required if k not in snapshot]
    if missing:
        return spec, "skipped", f"requires absent: {', '.join(missing)}", {}, []
    ctx = copy.deepcopy(snapshot)
    trace_before = len(ctx.get("_trace", []))
    try:
        result = spec.function(ctx)
    except Exception as exc:  # isolation de panne, détail honnête
        detail = f"{type(exc).__name__}: {exc}"[:_DETAIL_MAX]
        return spec, "error", detail, {}, []
    if not isinstance(result, dict):
        result = ctx
    delta, deletions = {}, []
    for key, value in result.items():
        if key in ("_trace", "_chain"):
            continue
        if key not in snapshot or _canonical_json(snapshot[key]) != _canonical_json(value):
            delta[key] = copy.deepcopy(value)
    for key in snapshot:
        if key not in ("_trace", "_chain") and key not in result:
            deletions.append(key)
    new_traces = result.get("_trace", [])[trace_before:]
    detail = str(new_traces[-1].get("detail", "")) if new_traces else ""
    return spec, "ok", detail, delta, deletions


def run_dag(entree, piece_ids=None, parallel=True, workers=8, fail_ids=frozenset()) -> dict:
    started = time.perf_counter()
    specs = build_specs()
    selected = _select(specs, piece_ids)
    fail_ids = frozenset(fail_ids or ())
    levels, broken = _levels(selected)

    state = {"input": entree}
    trace = []
    journal = []
    prev = _GENESIS
    counts = {"ok": 0, "error": 0, "skipped": 0}
    conflicts = []

    for level in levels:
        snapshot = copy.deepcopy(state)
        snapshot["_trace"] = copy.deepcopy(trace)
        snapshot["_chain"] = prev
        results = [_run_one(s, snapshot, fail_ids) for s in level]
        # Fusion + journal en ordre canonique, quel que soit l'achèvement.
        written_in_level = {}
        for spec, status, detail, delta, deletions in results:
            counts[status] += 1
            if status == "ok":
                for key in deletions:
                    state.pop(key, None)
                for key, value in delta.items():
                    if key in written_in_level and written_in_level[key] != spec.id \
                            and _canonical_json(state.get(key)) != _canonical_json(value):
                        conflicts.append({
                            "cle": key,
                            "ecrase": written_in_level[key],
                            "gagnant": spec.id,
                        })
                    state[key] = copy.deepcopy(value)
                    written_in_level[key] = spec.id
            d_hash = _delta_hash(delta if status == "ok" else {},
                                 deletions if status == "ok" else [])
            seq = len(journal)
            chain = hashlib.sha256(
                f"{prev}|{seq}|{spec.id}|{status}|{detail}|{d_hash}".encode()
            ).hexdigest()
            journal.append({
                "seq": seq,
                "piece": spec.id,
                "status": status,
                "detail": detail,
                "delta_hash": d_hash,
                "prev": prev,
                "chain": chain,
            })
            if status == "ok":
                trace.append({"piece": spec.label, "detail": detail,
                              "chain": chain[:16]})
            prev = chain

    return {
        "input": entree,
        "state": state,
        "journal": journal,
        "fingerprint": prev,
        "stats": {
            "total": len(selected),
            "ok": counts["ok"],
            "error": counts["error"],
            "skipped": counts["skipped"],
            "niveaux": [[s.id for s in level] for level in levels],
            "nb_niveaux": len(levels),
            "aretes_cassees": broken,
            "conflits": conflicts,
            "durée_ms": round((time.perf_counter() - started) * 1000, 3),
        },
    }


def replay(entree, journal) -> dict:
    """Ré-exécute les pièces du journal et compare chaînes + fingerprint."""
    piece_ids = [entry["piece"] for entry in journal]
    result = run_dag(entree, piece_ids=piece_ids)
    expected = journal[-1]["chain"] if journal else _GENESIS
    chains_match = [e["chain"] for e in journal] == \
        [e["chain"] for e in result["journal"]]
    return {
        "identique": chains_match and result["fingerprint"] == expected,
        "fingerprint_attendu": expected,
        "fingerprint_obtenu": result["fingerprint"],
        "chaines_identiques": chains_match,
    }

"""BZAR v2 — composition de chaînes de pièces.

Interface consommée (chantier parallèle ``bzar/contracts.py``) :
``PieceSpec(id, function, provenance, capability, requires, provides,
input_types, output_types)`` et ``build_specs()`` (liste de PieceSpec ou
dict id -> PieceSpec). Le chargement des specs est paresseux : ce module
s'importe même si ``contracts`` n'est pas encore là, et toutes les
fonctions acceptent un paramètre optionnel ``specs`` (liste, dict ou
objets PieceSpec) pour être testables sans le package complet.

Règle des connecteurs : une pièce peut suivre les précédentes si
``requires ⊆ {"input"} ∪ provides cumulés des pièces précédentes``.
Une chaîne valide n'utilise chaque pièce qu'une fois (ids réels des
specs uniquement, aucune pièce factice).
"""

import random

__all__ = ["compatible", "validate_chain", "generate_chain", "evolve", "fitness"]


# ---------------------------------------------------------------- specs
def _champ(spec, nom, defaut=None):
    if isinstance(spec, dict):
        return spec.get(nom, defaut)
    return getattr(spec, nom, defaut)


def _ensemble(valeur):
    if valeur is None:
        return set()
    if isinstance(valeur, str):
        return {valeur}
    return set(valeur)


def _types(valeur):
    """Types distincts : contracts donne un dict {clé: type_json},
    on retient les valeurs ; liste/set/str acceptés aussi."""
    if isinstance(valeur, dict):
        return set(valeur.values())
    return _ensemble(valeur)


def _normaliser(specs):
    """-> dict id -> {id, provenance, capability, requires, provides,
    input_types, output_types} avec ensembles. Idempotent."""
    if specs is None:
        specs = _charger_specs()
    if isinstance(specs, dict):
        paires = list(specs.items())
    else:
        paires = [(_champ(s, "id"), s) for s in specs]
    norm = {}
    for cle, spec in paires:
        pid = _champ(spec, "id", cle)
        if pid is None:
            pid = cle
        norm[pid] = {
            "id": pid,
            "provenance": _champ(spec, "provenance", ""),
            "capability": _champ(spec, "capability", ""),
            "requires": _ensemble(_champ(spec, "requires")),
            "provides": _ensemble(_champ(spec, "provides")),
            "input_types": _types(_champ(spec, "input_types")),
            "output_types": _types(_champ(spec, "output_types")),
        }
    return norm


def _charger_specs():
    return build_specs()


def _resoudre(x, norm):
    """Id, PieceSpec ou dict normalisé -> dict normalisé (ou None)."""
    if isinstance(x, str):
        return norm.get(x)
    pid = _champ(x, "id")
    if pid is not None and pid in norm:
        return norm[pid]
    if pid is not None:  # spec hors registre : normaliser à la volée
        return _normaliser([x])[pid]
    return None


# ---------------------------------------------------------- connecteurs
def compatible(a, b, specs=None):
    """``b`` peut-il suivre ``a`` ?

    ``a`` : id, PieceSpec, ou chaîne (liste/tuple/set d'ids ou de specs)
    déjà placée — ses ``provides`` cumulés comptent. ``a=None`` : début
    de chaîne. ``b`` : id ou PieceSpec. ``specs`` : registre (liste ou
    dict) ; un set de chaînes y est lu comme provides cumulés en plus.

    Vrai ssi ``b.requires ⊆ {"input"} ∪ provides cumulés``.
    """
    cumules = set()
    if isinstance(specs, (set, frozenset)):
        cumules |= {s for s in specs if isinstance(s, str)}
        specs = None
    # Registre nécessaire seulement si a/b sont des ids.
    besoin_registre = isinstance(b, str) or isinstance(a, str) or (
        isinstance(a, (list, tuple, set, frozenset))
        and any(isinstance(x, str) for x in a)
    )
    norm = _normaliser(specs) if (specs is not None or besoin_registre) else {}

    spec_b = _resoudre(b, norm)
    if spec_b is None:
        return False
    if a is None:
        pass
    elif isinstance(a, (list, tuple, set, frozenset)):
        for x in a:
            spec_x = _resoudre(x, norm) if not (
                isinstance(x, str) and x not in norm
            ) else None
            if spec_x is not None:
                cumules |= spec_x["provides"]
            elif isinstance(x, str):
                cumules.add(x)  # jeton provides déjà acquis
    else:
        spec_a = _resoudre(a, norm)
        if spec_a is None:
            return False
        cumules |= spec_a["provides"]
    return spec_b["requires"] <= ({"input"} | cumules)


def _valider(ids, norm):
    erreurs = []
    ids = list(ids)
    if not ids:
        erreurs.append("chaîne vide")
    vus = set()
    for pid in ids:
        if pid in vus:
            erreurs.append(f"pièce en double : {pid!r}")
        vus.add(pid)
        if pid not in norm:
            erreurs.append(f"pièce inconnue : {pid!r}")
    disponibles = {"input"}
    provides_final = set()
    for position, pid in enumerate(ids):
        spec = norm.get(pid)
        if spec is None:
            continue
        manquants = spec["requires"] - disponibles
        if manquants:
            erreurs.append(
                f"position {position} ({pid!r}) : requires non satisfaits "
                f"{sorted(manquants)}"
            )
        disponibles |= spec["provides"]
        provides_final |= spec["provides"]
    return {
        "valide": not erreurs,
        "erreurs": erreurs,
        "provides_final": sorted(provides_final),
        "longueur": len(ids),
        "provenances": sorted({norm[p]["provenance"] for p in ids if p in norm}),
    }


def validate_chain(ids, specs=None):
    """Valide une chaîne d'ids -> {valide, erreurs, provides_final, ...}.

    ``provides_final`` : liste triée des provides cumulés de la chaîne
    (``"input"`` exclu, ce n'est le provides d'aucune pièce).
    """
    return _valider(ids, _normaliser(specs))


# ------------------------------------------------------------- fitness
def _fitness(ids, norm):
    types, provenances, provides = set(), set(), set()
    disponibles, connexions = {"input"}, 0
    for pid in ids:
        spec = norm[pid]
        # Connexions réelles: requires satisfaits par les pièces avant.
        connexions += len((spec["requires"] & disponibles) - {"input"})
        disponibles |= spec["provides"]
        types |= spec["output_types"]
        provenances.add(spec["provenance"])
        provides |= spec["provides"]
    return (2 * len(types) + 3 * len(provenances) + len(provides)
            + 2 * connexions)


def fitness(ids, specs=None):
    """2*types distincts + 3*provenances distinctes + provides
    distincts + 2*connexions réelles entre pièces de la chaîne."""
    return _fitness(list(ids), _normaliser(specs))


# ----------------------------------------------------------- génération
def _score_candidat(spec, disponibles, provenances_vues, provides_vus,
                   types_vus, restants, norm):
    nouveaux_provides = spec["provides"] - provides_vus
    score = 0.0
    if spec["provenance"] not in provenances_vues:
        score += 3.0  # diversité de provenance d'abord
    score += 1.5 * len(nouveaux_provides)
    score += 1.0 * len(spec["output_types"] - types_vus)
    # Déblocage : pièces restantes rendues éligibles par ce choix.
    apres = disponibles | spec["provides"]
    score += 0.3 * sum(
        1 for pid in restants
        if pid != spec["id"]
        and not norm[pid]["requires"] <= disponibles
        and norm[pid]["requires"] <= apres
    )
    return score


def _glouton(longueur, rng, norm, jitter):
    chaine, utilises = [], set()
    disponibles = {"input"}
    provenances_vues, provides_vus, types_vus = set(), set(), set()
    tous = list(norm)
    while len(chaine) < longueur:
        eligibles = [
            norm[pid] for pid in tous
            if pid not in utilises and norm[pid]["requires"] <= disponibles
        ]
        if not eligibles:
            return None
        restants = [pid for pid in tous if pid not in utilises]
        choix = max(
            eligibles,
            key=lambda s: (
                _score_candidat(s, disponibles, provenances_vues,
                                provides_vus, types_vus, restants, norm)
                + rng.random() * jitter,
                str(s["id"]),  # départage déterministe
            ),
        )
        chaine.append(choix["id"])
        utilises.add(choix["id"])
        disponibles |= choix["provides"]
        provides_vus |= choix["provides"]
        types_vus |= choix["output_types"]
        provenances_vues.add(choix["provenance"])
    return chaine


def _backtracking(longueur, rng, norm, budget=60000):
    """DFS déterministe (ordre des candidats scoré + jitter seedé)."""
    tous = list(norm)
    chaine, utilises = [], set()
    noeuds = [0]

    def dfs(disponibles, provenances_vues, provides_vus, types_vus):
        if len(chaine) == longueur:
            return True
        noeuds[0] += 1
        if noeuds[0] > budget:
            return False
        eligibles = [
            norm[pid] for pid in tous
            if pid not in utilises and norm[pid]["requires"] <= disponibles
        ]
        restants = [pid for pid in tous if pid not in utilises]
        eligibles.sort(
            key=lambda s: (
                _score_candidat(s, disponibles, provenances_vues,
                                provides_vus, types_vus, restants, norm)
                + rng.random() * 0.5,
                str(s["id"]),
            ),
            reverse=True,
        )
        for spec in eligibles:
            chaine.append(spec["id"])
            utilises.add(spec["id"])
            if dfs(disponibles | spec["provides"],
                   provenances_vues | {spec["provenance"]},
                   provides_vus | spec["provides"],
                   types_vus | spec["output_types"]):
                return True
            chaine.pop()
            utilises.discard(spec["id"])
            if noeuds[0] > budget:
                return False
        return False

    return list(chaine) if dfs({"input"}, set(), set(), set()) else None


def _atteignables(norm):
    """Pièces plaçables un jour : fermeture des requires satisfaisables
    depuis {"input"}. Une pièce dont un require n'a aucun fournisseur
    (lecture optionnelle ctx.get dans contracts) est inatteignable."""
    disponibles = {"input"}
    atteintes = set()
    progres = True
    while progres:
        progres = False
        for pid, spec in norm.items():
            if pid not in atteintes and spec["requires"] <= disponibles:
                atteintes.add(pid)
                disponibles |= spec["provides"]
                progres = True
    return atteintes


def _generer(longueur, seed, norm):
    if longueur < 0:
        raise ValueError("longueur négative")
    if longueur == 0:
        return []
    if longueur > len(norm):
        raise ValueError(
            f"longueur {longueur} > nombre de pièces réelles {len(norm)}"
        )
    atteignables = _atteignables(norm)
    if longueur > len(atteignables):
        inatteignables = sorted(set(norm) - atteignables, key=str)
        raise ValueError(
            f"longueur {longueur} > pièces atteignables "
            f"{len(atteignables)}/{len(norm)} ; requires sans "
            f"fournisseur pour {inatteignables}"
        )
    # Glouton randomisé déterministe, jitter croissant entre relances :
    # la première relance vise le succès, les suivantes la diversité.
    for tentative in range(300):
        rng = random.Random(f"bzar-compose:{seed}:{tentative}")
        chaine = _glouton(longueur, rng, norm, jitter=0.5 + tentative * 0.05)
        if chaine is not None and _valider(chaine, norm)["valide"]:
            return chaine
    rng = random.Random(f"bzar-compose:{seed}:backtracking")
    chaine = _backtracking(longueur, rng, norm)
    if chaine is not None and _valider(chaine, norm)["valide"]:
        return chaine
    raise ValueError(
        f"aucune chaîne valide de longueur {longueur} trouvée "
        f"({len(norm)} pièces, connecteurs trop contraignants)"
    )


def generate_chain(longueur, seed=0, specs=None):
    """Liste d'ids réels formant une chaîne valide de ``longueur``
    pièces, déterministe à ``seed`` fixe, provenance diversifiée."""
    return _generer(longueur, seed, _normaliser(specs))


# ------------------------------------------------------------ évolution
def _muter(chaine, rng, norm):
    """Une mutation swap / insert / remove, longueur conservée.

    Retourne un candidat valide différent, ou None après essais.
    - swap : échange de deux positions, ou remplacement d'une pièce
      par une pièce réelle inutilisée ;
    - insert+remove : insertion d'une inutilisée, retrait d'une autre ;
    - remove+insert : retrait puis réinsertion ailleurs (déplacement)
      ou d'une inutilisée.
    """
    longueur = len(chaine)
    inutilisees = [pid for pid in norm if pid not in chaine]
    for _ in range(40):
        candidat = list(chaine)
        operation = rng.choice(("swap", "remplace", "insert", "remove"))
        if operation == "swap" and longueur >= 2:
            i, j = rng.sample(range(longueur), 2)
            candidat[i], candidat[j] = candidat[j], candidat[i]
        elif operation == "remplace" and inutilisees:
            candidat[rng.randrange(longueur)] = rng.choice(inutilisees)
        elif operation == "insert" and inutilisees:
            candidat.insert(rng.randrange(longueur + 1),
                            rng.choice(inutilisees))
            candidat.pop(rng.randrange(len(candidat)))
        elif operation == "remove":
            retiree = candidat.pop(rng.randrange(longueur))
            candidat.insert(rng.randrange(longueur),
                            rng.choice(inutilisees) if inutilisees
                            and rng.random() < 0.5 else retiree)
        else:
            continue
        if candidat != chaine and len(candidat) == longueur \
                and _valider(candidat, norm)["valide"]:
            return candidat
    return None


def evolve(longueur=12, generations=30, population=40, seed=0, specs=None):
    """Évolution élitiste déterministe à ``seed`` fixe.

    -> {meilleure_chaine, score_initial, score_final,
    historique_scores} ; ``historique_scores`` contient le meilleur
    score initial puis celui après chaque génération
    (``generations + 1`` valeurs, non décroissantes par élitisme).
    Fitness : voir ``fitness``.
    """
    if longueur < 1:
        raise ValueError("longueur >= 1 requise")
    if generations < 0 or population < 1:
        raise ValueError("generations >= 0 et population >= 1 requis")
    norm = _normaliser(specs)
    rng = random.Random(f"bzar-evolve:{seed}")

    pop = [_generer(longueur, f"{seed}:{i}", norm) for i in range(population)]

    def trier(population_):
        return sorted(population_,
                      key=lambda c: (-_fitness(c, norm), [str(x) for x in c]))

    pop = trier(pop)
    score_initial = _fitness(pop[0], norm)
    historique = [score_initial]
    elites = max(1, population // 10)
    parents = max(elites, population // 2)

    for _ in range(generations):
        suivante = [list(c) for c in pop[:elites]]  # élitisme strict
        while len(suivante) < population:
            parent = pop[rng.randrange(parents)]
            enfant = _muter(parent, rng, norm)
            suivante.append(enfant if enfant is not None else list(parent))
        pop = trier(suivante)
        historique.append(_fitness(pop[0], norm))

    return {
        "meilleure_chaine": list(pop[0]),
        "score_initial": score_initial,
        "score_final": historique[-1],
        "historique_scores": historique,
        "longueur": longueur,
        "generations": generations,
        "population": population,
        "seed": seed,
    }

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



PAGE_HTML = '<!doctype html>\n<html lang="fr">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n<meta name="theme-color" content="#07070c">\n<title>BZAR</title>\n<!-- BZAR dynamique: la page appelle POST /api/run, moteur Python Worker 85 pièces, empreinte chaînée réelle. -->\n<style>\n  * { box-sizing: border-box; }\n  html, body { margin: 0; padding: 0; }\n  body {\n    min-height: 100vh;\n    min-height: 100dvh;\n    max-width: 560px;\n    margin: 0 auto;\n    display: flex;\n    flex-direction: column;\n    overflow-x: hidden;\n    background:\n      radial-gradient(130% 80% at 50% -10%, #171423 0%, #0a0912 48%, #07070c 100%)\n      #07070c;\n    color: #f3ecdd;\n    font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;\n    -webkit-tap-highlight-color: transparent;\n  }\n  header { padding: 22px 16px 2px; text-align: center; }\n  h1 {\n    margin: 0;\n    padding-left: 0.55em;\n    font-family: Georgia, "Times New Roman", serif;\n    font-size: 20px;\n    font-weight: 500;\n    letter-spacing: 0.55em;\n    color: #e8c15a;\n  }\n  h1::after {\n    content: "";\n    display: block;\n    width: 44px;\n    height: 1px;\n    margin: 12px auto 0;\n    background: linear-gradient(90deg, transparent, rgba(232,193,90,.65), transparent);\n  }\n  main {\n    flex: 1;\n    min-height: 0;\n    display: flex;\n    flex-direction: column;\n    padding: 0 16px;\n  }\n  /* Compteur et nom de la pièce en cours : invisibles au départ, centre vide. */\n  #status {\n    height: 78px;\n    padding-top: 10px;\n    text-align: center;\n    opacity: 0;\n    transition: opacity .45s ease;\n  }\n  #status.on { opacity: 1; }\n  #counter { font-size: 34px; font-weight: 200; line-height: 1.1; letter-spacing: .04em; }\n  #counter .sur { font-size: 18px; color: #8f8772; }\n  #name {\n    min-height: 21px;\n    margin-top: 3px;\n    font-size: 15px;\n    color: #d9cfb2;\n    white-space: nowrap;\n    overflow: hidden;\n    text-overflow: ellipsis;\n  }\n  #stage { flex: 1; min-height: 0; display: grid; place-items: center; }\n  #scene { display: block; }\n  #result {\n    min-height: 142px;\n    padding: 8px 2px 4px;\n    text-align: center;\n    opacity: 0;\n    transform: translateY(8px);\n    transition: opacity .65s ease, transform .65s ease;\n  }\n  #result.show { opacity: 1; transform: none; }\n  #verdict {\n    margin: 0;\n    font-family: Georgia, "Times New Roman", serif;\n    font-size: 21px;\n    font-weight: 500;\n    color: #f6efdb;\n  }\n  #detail, #provenance {\n    margin: 4px 0 0;\n    font-size: 13.5px;\n    color: #a79d84;\n    white-space: nowrap;\n    overflow: hidden;\n    text-overflow: ellipsis;\n  }\n  #fpLabel {\n    margin: 13px 0 3px;\n    font-size: 11px;\n    letter-spacing: .3em;\n    text-transform: uppercase;\n    color: rgba(232,193,90,.75);\n  }\n  #fingerprint {\n    margin: 0 auto;\n    max-width: 348px;\n    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;\n    font-size: 12.5px;\n    line-height: 1.75;\n    color: #d8d0ba;\n    overflow-wrap: anywhere;\n  }\n  form#bar {\n    display: flex;\n    gap: 10px;\n    padding: 12px 16px calc(14px + env(safe-area-inset-bottom));\n    border-top: 1px solid rgba(232,193,90,.14);\n    background: rgba(9,9,15,.88);\n  }\n  #entry {\n    flex: 1;\n    min-width: 0;\n    min-height: 56px;\n    padding: 0 18px;\n    border: 1px solid rgba(232,193,90,.28);\n    border-radius: 16px;\n    background: #0e0d16;\n    color: #f3ecdd;\n    font-size: 16px;\n    outline: none;\n  }\n  #entry::placeholder { color: #6f6855; }\n  #entry:focus { border-color: rgba(232,193,90,.75); box-shadow: 0 0 0 3px rgba(232,193,90,.15); }\n  #go {\n    min-height: 56px;\n    padding: 0 24px;\n    border: 0;\n    border-radius: 16px;\n    background: linear-gradient(180deg, #f0cd72, #dfae3f);\n    color: #1a1204;\n    font-size: 16px;\n    font-weight: 700;\n    letter-spacing: .02em;\n    cursor: pointer;\n  }\n  #go:active { transform: scale(.98); }\n  #go:disabled { opacity: .6; cursor: default; }\n  #go:focus-visible, #entry:focus-visible { outline: 2px solid #e8c15a; outline-offset: 2px; }\n  @media (prefers-reduced-motion: reduce) {\n    * { transition: none !important; }\n    #go:active { transform: none; }\n  }\n</style>\n</head>\n<body>\n<header><h1>BZAR</h1></header>\n\n<main>\n  <section id="status" aria-hidden="true">\n    <div id="counter"><span id="count">0</span><span class="sur"> / 85</span></div>\n    <div id="name"></div>\n  </section>\n\n  <div id="stage">\n    <canvas id="scene" role="img" aria-label="Le centre est vide. Écris un mot, puis touche Assembler."></canvas>\n  </div>\n\n  <section id="result" aria-live="polite">\n    <p id="verdict"></p>\n    <p id="detail"></p>\n    <p id="provenance"></p>\n    <p id="fpLabel" hidden>Empreinte de l’objet</p>\n    <p id="fingerprint"></p>\n  </section>\n</main>\n\n<form id="bar">\n  <input id="entry" type="text" maxlength="80" autocomplete="off"\n         autocapitalize="off" spellcheck="false" enterkeyhint="go"\n         placeholder="Un mot, une phrase…" aria-label="Ton mot">\n  <button id="go" type="submit">Assembler</button>\n</form>\n\n<script>\n\'use strict\';\n\n/* Les 85 labels exacts, dans l’ordre du moteur Python :\n   55 pièces dépôts, puis 30 pièces projets locaux. */\nconst LABELS = [\n  "sovereign-bench/epistemique",\n  "paie-juste-v3/argent-exact",\n  "All/protocole-etapes",\n  "Strat-ge-business/preuves",\n  "Alll/atlas",\n  "receipts/recu",\n  "Animot-/scene",\n  "origen/contre-exemple",\n  "Ult/registre",\n  "Anth/crawler",\n  "Mo/jeu",\n  "Cantique/registre-quantique",\n  "Hive/ruche",\n  "ai-crawler-check/robots",\n  "usdc-runway/runway",\n  "Logiciel-/seed-exemples",\n  "NOVARYS/capacites",\n  "Paie-juste/regles-paie",\n  "compta-juste/partie-double",\n  "Lh/histoire",\n  "Ref/reproductible",\n  "MONDO/documentation",\n  "PRISME/projection-4d",\n  "counterlight/hypothese",\n  "velyx-site/statut",\n  "trapdoor-check/trappe",\n  "answerrank/classement",\n  "quitus-sauvegardes/sauvegarde",\n  "L-univers-inexploitable/pipeline",\n  "Comptoir/ticket",\n  "RAIL-/dijkstra",\n  "Purpuissance/SAT-DPLL",\n  "1/pre-enregistrement",\n  "SYNTROP/prediction",\n  "SOVEREIGN/noyau",\n  "Jeun/multivers",\n  "Artiste-/palette",\n  "Bot/temoin",\n  "A/mesure",\n  "fanalqa/QA",\n  "Arg/planificateur",\n  "Tr/gardien",\n  "Aura/manifest-PWA",\n  "quitus/attestation",\n  "oeil/anomalie",\n  "Bzar/puzzle",\n  "Agent-/storyboard",\n  "Toon-o-Matic/animation",\n  "Clip-preuve/merkle",\n  "Solana-bot/calcul-local",\n  "MCP/routeur",\n  ".1/entropie",\n  "Cha/bigrammes",\n  "Rare-/preuve-travail",\n  "velyx-sauvegardes/manifeste",\n  "local:bascule-test-30j/conversion",\n  "local:carte-verdict/statuts",\n  "local:clipclair/segment",\n  "local:courtage-b2b/commission",\n  "local:noeme/gestes",\n  "local:sios/deduplication",\n  "local:superteam-transit/checklist",\n  "local:trace4d/boite",\n  "local:velyx-1000-clients/lots",\n  "local:cifer-video/parrainage",\n  "local:test-ensemble/consensus",\n  "local:money-engine-omega/encaisse",\n  "local:exploration-absolue/payeur-declencheur",\n  "local:outil-prospection-conforme/plafonds",\n  "local:systeme-adresses/normalisation",\n  "local:verite-vivante/fraicheur",\n  "local:videos-ia-buzz/accroche",\n  "local:aides-argent/echeances",\n  "local:c2p-lhassan/facteurs",\n  "local:droits-lhassan/delai",\n  "local:decouverte-aveugle/score",\n  "local:meilleur-agent/routage",\n  "local:objet-100-milliards/echelle",\n  "local:quitus-apprentissage/ablation",\n  "local:la-pur-puissance-contradicteur/mutation",\n  "local:depots-extreme/audit",\n  "local:always-free/quota",\n  "local:argent-reel/filtre",\n  "local:cinq-projets/poids",\n  "local:i-lab-2027/porte"\n];\n\nconst SLOT_MS = 58;              /* une pièce toutes les 58 ms : 85 × 58 ≈ 4,9 s */\nconst FINALE_MS = 650;           /* onde finale, total ≈ 5,6 s */\nconst GOLDEN_ANGLE = 2.399963229728653;\n\nconst form = document.getElementById(\'bar\');\nconst entryInput = document.getElementById(\'entry\');\nconst goButton = document.getElementById(\'go\');\nconst statusBox = document.getElementById(\'status\');\nconst countEl = document.getElementById(\'count\');\nconst nameEl = document.getElementById(\'name\');\nconst stage = document.getElementById(\'stage\');\nconst canvas = document.getElementById(\'scene\');\nconst ctx = canvas.getContext(\'2d\');\nconst resultBox = document.getElementById(\'result\');\nconst verdictEl = document.getElementById(\'verdict\');\nconst detailEl = document.getElementById(\'detail\');\nconst provenanceEl = document.getElementById(\'provenance\');\nconst fpLabelEl = document.getElementById(\'fpLabel\');\nconst fingerprintEl = document.getElementById(\'fingerprint\');\n\nlet viewSize = 0;                /* côté du canvas, en pixels CSS */\nlet nodes = [];                  /* positions unitaires dérivées de l’empreinte */\nlet assembling = false;\nlet lastFrame = null;            /* pour redessiner après un redimensionnement */\nlet shownCount = -1;\nlet shownName = -1;\n\n/* ---------- empreinte ---------- */\nasync function sha256Hex(text) {\n  if (!window.crypto || !crypto.subtle) {\n    throw new Error(\'crypto.subtle indisponible\');\n  }\n  const digest = await crypto.subtle.digest(\'SHA-256\', new TextEncoder().encode(text));\n  return Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, \'0\')).join(\'\');\n}\n\n/* ---------- forme de l’objet, dérivée de l’empreinte ---------- */\nfunction mulberry32(seed) {\n  let a = seed >>> 0;\n  return function () {\n    a = (a + 0x6D2B79F5) >>> 0;\n    let t = a;\n    t = Math.imul(t ^ (t >>> 15), t | 1);\n    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);\n    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;\n  };\n}\n\nfunction lerpColor(c1, c2, t) {\n  return [\n    Math.round(c1[0] + (c2[0] - c1[0]) * t),\n    Math.round(c1[1] + (c2[1] - c1[1]) * t),\n    Math.round(c1[2] + (c2[2] - c1[2]) * t)\n  ];\n}\n\nfunction nodeColor(i) {\n  /* 55 dépôts : or vers pêche. 30 projets locaux : menthe vers violet. */\n  if (i < 55) return lerpColor([232, 193, 90], [232, 150, 96], i / 54);\n  return lerpColor([125, 216, 195], [154, 140, 255], (i - 55) / 29);\n}\n\nfunction buildNodes(fingerprint) {\n  const rand = mulberry32(parseInt(fingerprint.slice(0, 8), 16));\n  const rotation = rand() * Math.PI * 2;\n  nodes = LABELS.map((label, i) => {\n    const radius = Math.sqrt((i + 0.5) / LABELS.length) * 0.96\n      + (rand() - 0.5) * 0.03;\n    const angle = i * GOLDEN_ANGLE + rotation + (rand() - 0.5) * 0.05;\n    return {\n      x: Math.cos(angle) * radius,\n      y: Math.sin(angle) * radius * 0.94,\n      r: 2.1 + rand() * 1.6,\n      color: nodeColor(i)\n    };\n  });\n}\n\n/* ---------- dessin ---------- */\nfunction resize() {\n  const size = Math.max(0, Math.min(stage.clientWidth, stage.clientHeight));\n  if (!size) return;\n  viewSize = size;\n  const dpr = Math.min(window.devicePixelRatio || 1, 2);\n  canvas.width = Math.round(size * dpr);\n  canvas.height = Math.round(size * dpr);\n  canvas.style.width = size + \'px\';\n  canvas.style.height = size + \'px\';\n  if (lastFrame) draw(lastFrame.current, lastFrame.frac, lastFrame.finale);\n}\n\nfunction point(node) {\n  const c = viewSize / 2;\n  const R = viewSize / 2 - 16;\n  return [c + node.x * R, c + node.y * R];\n}\n\nfunction rgba(color, alpha) {\n  return \'rgba(\' + color[0] + \',\' + color[1] + \',\' + color[2] + \',\' + alpha + \')\';\n}\n\nfunction drawEdge(from, to, alpha, width) {\n  ctx.strokeStyle = \'rgba(232,193,90,\' + alpha + \')\';\n  ctx.lineWidth = width;\n  ctx.beginPath();\n  ctx.moveTo(from[0], from[1]);\n  ctx.lineTo(to[0], to[1]);\n  ctx.stroke();\n}\n\nfunction drawNode(i, scale, glow) {\n  const node = nodes[i];\n  const p = point(node);\n  const unit = Math.max(0.7, viewSize / 360);\n  if (glow > 0) {\n    const halo = ctx.createRadialGradient(p[0], p[1], 0, p[0], p[1], 26 * unit);\n    halo.addColorStop(0, rgba(node.color, 0.35 * glow));\n    halo.addColorStop(1, rgba(node.color, 0));\n    ctx.fillStyle = halo;\n    ctx.beginPath();\n    ctx.arc(p[0], p[1], 26 * unit, 0, Math.PI * 2);\n    ctx.fill();\n  }\n  ctx.fillStyle = rgba(node.color, 0.96);\n  ctx.beginPath();\n  ctx.arc(p[0], p[1], Math.max(0.6, node.r * unit * scale), 0, Math.PI * 2);\n  ctx.fill();\n}\n\nfunction easeOutCubic(t) { return 1 - Math.pow(1 - t, 3); }\nfunction easeOutBack(t) {\n  const c = 1.70158;\n  return 1 + (c + 1) * Math.pow(t - 1, 3) + c * Math.pow(t - 1, 2);\n}\n\n/* current = pièce en train de se connecter, frac = avancement de son arrivée.\n   finale = null pendant l’assemblage, sinon avancement de l’onde finale (0 à 1,\n   1 = objet au repos). */\nfunction draw(current, frac, finale) {\n  lastFrame = { current: current, frac: frac, finale: finale };\n  if (!viewSize || !nodes.length) return;\n  const dpr = Math.min(window.devicePixelRatio || 1, 2);\n  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);\n  ctx.clearRect(0, 0, viewSize, viewSize);\n  const unit = Math.max(0.7, viewSize / 360);\n  const landed = finale === null ? current : LABELS.length;\n\n  /* Arêtes des pièces déjà connectées : chaîne vers la précédente,\n     plus une corde vers la pièce d’il y a huit pas. */\n  for (let k = 1; k < landed; k++) {\n    drawEdge(point(nodes[k - 1]), point(nodes[k]), 0.20, 1 * unit);\n    if (k >= 8) drawEdge(point(nodes[k - 8]), point(nodes[k]), 0.09, 1 * unit);\n  }\n\n  if (finale === null && current >= 1 && current < LABELS.length) {\n    /* L’arête en train de naître, tête lumineuse en avance. */\n    const head = easeOutCubic(frac);\n    const from = point(nodes[current - 1]);\n    const to = point(nodes[current]);\n    const tip = [from[0] + (to[0] - from[0]) * head,\n                 from[1] + (to[1] - from[1]) * head];\n    drawEdge(from, tip, 0.85, 1.6 * unit);\n    if (current >= 8) {\n      const chordFrom = point(nodes[current - 8]);\n      drawEdge(chordFrom,\n               [chordFrom[0] + (to[0] - chordFrom[0]) * head,\n                chordFrom[1] + (to[1] - chordFrom[1]) * head],\n               0.35, 1 * unit);\n    }\n    ctx.fillStyle = \'rgba(255,236,190,.95)\';\n    ctx.beginPath();\n    ctx.arc(tip[0], tip[1], 2.4 * unit, 0, Math.PI * 2);\n    ctx.fill();\n  }\n\n  for (let k = 0; k < landed; k++) {\n    let glow = 0;\n    if (finale !== null && finale < 1) {\n      const p = point(nodes[k]);\n      const dist = Math.hypot(p[0] - viewSize / 2, p[1] - viewSize / 2);\n      const wave = finale * (viewSize / 2);\n      glow = Math.max(0, 1 - Math.abs(dist - wave) / (30 * unit));\n    }\n    drawNode(k, 1, glow);\n  }\n\n  if (finale === null && current < LABELS.length) {\n    /* La pièce qui arrive : elle grandit, un anneau s’ouvre autour d’elle. */\n    const p = point(nodes[current]);\n    ctx.strokeStyle = rgba(nodes[current].color, 0.55 * (1 - frac));\n    ctx.lineWidth = 1.2 * unit;\n    ctx.beginPath();\n    ctx.arc(p[0], p[1], (4 + frac * 17) * unit, 0, Math.PI * 2);\n    ctx.stroke();\n    drawNode(current, Math.max(0.15, easeOutBack(Math.min(1, frac * 1.4))), 1 - frac * 0.5);\n  }\n\n  if (finale !== null) {\n    /* Cercle fin autour de l’objet terminé. */\n    ctx.strokeStyle = \'rgba(232,193,90,\' + (0.16 * Math.min(1, finale * 1.6)) + \')\';\n    ctx.lineWidth = 1 * unit;\n    ctx.beginPath();\n    ctx.arc(viewSize / 2, viewSize / 2, viewSize / 2 - 7, 0, Math.PI * 2);\n    ctx.stroke();\n  }\n}\n\n/* ---------- assemblage ---------- */\nfunction setCount(n) {\n  if (n !== shownCount) { shownCount = n; countEl.textContent = String(n); }\n}\nfunction setName(i) {\n  if (i !== shownName) { shownName = i; nameEl.textContent = i >= 0 ? LABELS[i] : \'\'; }\n}\n\nfunction finish(entry, fingerprint) {\n  setCount(LABELS.length);\n  setName(-1);\n  verdictEl.textContent = \'Objet assemblé\';\n  detailEl.textContent = \'« \' + entry + \' » — \' + ((window.__bzar&&window.__bzar.stats)?window.__bzar.stats.ok:85) + \'/85 pièces exécutées en direct\';\n  provenanceEl.textContent = \'55 dépôts · 30 projets locaux\';\n  fpLabelEl.hidden = false;\n  fingerprintEl.textContent = fingerprint.match(/.{1,8}/g).join(\' \');\n  canvas.setAttribute(\'aria-label\',\n    \'Objet assemblé : 85 pièces connectées pour « \' + entry + \' ».\');\n  resultBox.classList.add(\'show\');\n  goButton.disabled = false;\n  entryInput.disabled = false;\n  goButton.textContent = \'Assembler\';\n  assembling = false;\n}\n\nasync function assemble() {\n  if (assembling) return;\n  const entry = entryInput.value.trim() || \'bzar\';\n  assembling = true;\n  entryInput.blur();               /* le clavier se replie, la scène respire */\n  entryInput.disabled = true;\n  goButton.disabled = true;\n  goButton.textContent = \'Assemblage…\';\n  resultBox.classList.remove(\'show\');\n  statusBox.classList.add(\'on\');\n  setCount(0);\n  setName(-1);\n  shownName = -1;\n\n  let fingerprint;\n  try {\n    const resp = await fetch(\'/api/run\', {method:\'POST\', headers:{\'content-type\':\'application/json\'}, body: JSON.stringify({input: entry})});\n    if (!resp.ok) throw new Error(\'API BZAR \' + resp.status);\n    const data = await resp.json();\n    fingerprint = data.fingerprint;\n    window.__bzar = data;\n  } catch (err) {\n    verdictEl.textContent = \'Empreinte indisponible sur ce navigateur\';\n    detailEl.textContent = \'Essaie un navigateur récent, puis touche Assembler.\';\n    provenanceEl.textContent = \'\';\n    fpLabelEl.hidden = true;\n    fingerprintEl.textContent = \'\';\n    resultBox.classList.add(\'show\');\n    goButton.disabled = false;\n    entryInput.disabled = false;\n    goButton.textContent = \'Assembler\';\n    assembling = false;\n    return;\n  }\n\n  buildNodes(fingerprint);\n  resize();\n\n  if (window.matchMedia(\'(prefers-reduced-motion: reduce)\').matches) {\n    draw(LABELS.length, 1, 1);     /* assemblage instantané, objet au repos */\n    finish(entry, fingerprint);\n    return;\n  }\n\n  const total = SLOT_MS * LABELS.length;\n  const start = performance.now();\n  function frame(now) {\n    const elapsed = now - start;\n    if (elapsed < total) {\n      const i = Math.floor(elapsed / SLOT_MS);\n      setCount(i);\n      setName(i);\n      draw(i, (elapsed - i * SLOT_MS) / SLOT_MS, null);\n      requestAnimationFrame(frame);\n    } else if (elapsed < total + FINALE_MS) {\n      setCount(LABELS.length);\n      setName(LABELS.length - 1);\n      draw(LABELS.length, 1, (elapsed - total) / FINALE_MS);\n      requestAnimationFrame(frame);\n    } else {\n      draw(LABELS.length, 1, 1);\n      finish(entry, fingerprint);\n    }\n  }\n  requestAnimationFrame(frame);\n}\n\nform.addEventListener(\'submit\', event => {\n  event.preventDefault();\n  assemble();\n});\n\nif (\'ResizeObserver\' in window) {\n  new ResizeObserver(resize).observe(stage);\n} else {\n  window.addEventListener(\'resize\', resize);\n}\nresize();\n</script>\n</body>\n</html>\n'
def _json_resp(obj, status=200):
    return Response.json(obj, status=status, headers={"access-control-allow-origin":"*","cache-control":"no-store"})
class Default(WorkerEntrypoint):
    async def fetch(self, request):
        parsed=urlparse(request.url); path=parsed.path.rstrip("/") or "/"; method=request.method
        if method=="OPTIONS":
            return Response("", status=204, headers={"access-control-allow-origin":"*","access-control-allow-methods":"GET,POST,OPTIONS","access-control-allow-headers":"content-type"})
        try:
            if path=="/" and method=="GET":
                return Response(PAGE_HTML, headers={"content-type":"text/html; charset=utf-8","cache-control":"no-store"})
            if path=="/api/health":
                return _json_resp({"ok":True,"service":"BZAR","pieces":TOTAL_PIECES,"dynamic":True})
            if path=="/api/manifest" and method=="GET":
                return _json_resp(MANIFEST)
            body={}
            if method=="POST":
                raw=await request.text()
                body=json.loads(raw) if raw else {}
                if not isinstance(body,dict): raise ValueError("objet JSON attendu")
            if path=="/api/run" and method in ("GET","POST"):
                entree=str(body.get("input", parse_qs(parsed.query).get("input",["bzar"])[0]))[:5000]
                ids=body.get("pieces") or body.get("piece_ids")
                result=run_dag(entree, piece_ids=ids, parallel=False)
                result["verification"]=verify_journal(result)
                return _json_resp(result)
            if path=="/api/compose" and method=="POST":
                longueur=int(body.get("length",12)); seed=int(body.get("seed",0))
                if not 1<=longueur<=85: raise ValueError("length 1..85")
                if body.get("evolve"):
                    gens=min(int(body.get("generations",10)),30); pop=min(int(body.get("population",20)),40)
                    return _json_resp(evolve(longueur, generations=gens, population=pop, seed=seed))
                chaine=generate_chain(longueur, seed=seed)
                return _json_resp({"chaine":chaine,"validation":validate_chain(chaine),"fitness":fitness(chaine),"length":longueur,"seed":seed})
            if path=="/api/verify" and method=="POST":
                return _json_resp(verify_journal(body))
            if path=="/api/replay" and method=="POST":
                return _json_resp(replay(str(body.get("input","bzar"))[:5000], body.get("journal",[])))
            return _json_resp({"error":"route inconnue","routes":["GET /","GET /api/health","GET /api/manifest","POST /api/run","POST /api/compose","POST /api/verify","POST /api/replay"]},404)
        except Exception as exc:
            return _json_resp({"error":f"{type(exc).__name__}: {exc}"},400)

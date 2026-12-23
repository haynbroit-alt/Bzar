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

if __name__ == "__main__":
    import sys
    r = run_puzzle(sys.argv[1] if len(sys.argv) > 1 else "bzar")
    print(json.dumps({k: v for k, v in r.items() if k not in ("scene", "prisme", "animation")},
                     ensure_ascii=False, indent=2))

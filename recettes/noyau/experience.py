#!/usr/bin/env python3
import sys, json, os, random, time, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import taches, noyau

ICI = os.path.dirname(os.path.abspath(__file__))
cert = open(os.path.join(ICI, "../ingredients/certificat-test.pem")).read()
cat = noyau.catalogue()

def groupes(ts):
    g = {}
    for t in ts: g.setdefault(t["famille"], []).append(t)
    return g

def completer_glb(ts):
    fixes = json.load(open(os.path.join(ICI, "recettes_fixes.json")))
    glb = [t for t in ts if t["famille"] == "taille_glb"]
    if glb:
        r = noyau.executer({"f": fixes["taille_glb"]}, glb)["f"]
        for t in glb: t["attendu"] = r[t["id"]]["sortie"]
    return ts

def evaluer(recettes, ts):
    res = noyau.executer({f: r for f, r in recettes.items() if r is not None}, ts)
    detail = {}; ok = 0
    for t in ts:
        r = res.get(t["famille"], {}).get(t["id"])
        j = noyau.juste(r, t); ok += j
        detail[t["id"]] = {"juste": j, "sortie": (r or {}).get("sortie"), "erreur": (r or {}).get("erreur"), "attendu": t["attendu"]}
    return ok, detail

def resoudre_familles(bras, gs, cpt, config=None, graine=1, biblio_init=None, journal=None):
    recettes = {}
    biblio = list(biblio_init or [])
    rng = random.Random(graine)
    ops = [l.split(" : ")[0] for l in cat.split("\n")]
    for fam, dev in gs.items():
        if bras == "appel_unique":
            recettes[fam] = noyau.proposer(dev[0], cat, cpt, 0.2, graine * 1000 + len(recettes))
        elif bras == "noyau":
            r, s, u = noyau.noyau_famille(dev, cat, ops, cpt, config, biblio, rng, journal)
            recettes[fam] = r
            if r is not None and s > 0:
                biblio.append({"famille": fam, "consigne": dev[0]["consigne"], "recette": r, "score": s / len(dev)})
    return recettes, biblio

def main():
    sortie = {"criteres_sha256": hashlib.sha256(open(os.path.join(ICI, "criteres_geles.json"), "rb").read()).hexdigest()}
    dev_all = completer_glb(taches.generer(taches.FAMILLES_ENTRAINEMENT, 3, 101, cert))
    gdev = groupes(dev_all)
    # 1. méta-boucle sur les familles de développement
    meta = []
    for v in noyau.VARIANTES_META:
        cpt = noyau.Compteur(); journal = []
        t0 = time.time()
        recettes, bib = resoudre_familles("noyau", gdev, cpt, v, graine=7, journal=journal)
        ok, _ = evaluer(recettes, dev_all)
        meta.append({"variante": v, "dev_ok": ok, "sur": len(dev_all), "temps_s": round(time.time() - t0, 1), **cpt.stats(), "recettes": recettes})
        print("meta", v["nom"], ok, "/", len(dev_all), cpt.stats(), flush=True)
    sortie["meta"] = meta
    meilleur = max(meta, key=lambda m: (m["dev_ok"], -m["appels_llm"]))
    config = meilleur["variante"]
    sortie["variante_choisie"] = config["nom"]
    # bibliothèque issue du développement avec la variante choisie
    cpt = noyau.Compteur(); journal_dev = []
    _, biblio_dev = resoudre_familles("noyau", gdev, cpt, config, graine=7, journal=journal_dev)
    sortie["bibliotheque_dev"] = biblio_dev
    # bras appel unique et fixe sur dev
    cpt_u = noyau.Compteur()
    ru, _ = resoudre_familles("appel_unique", gdev, cpt_u, graine=7)
    ok_u, _ = evaluer(ru, dev_all)
    fixes = json.load(open(os.path.join(ICI, "recettes_fixes.json")))
    ok_f, _ = evaluer(fixes, dev_all)
    sortie["dev"] = {"noyau": meilleur["dev_ok"], "appel_unique": ok_u, "recette_fixe": ok_f, "sur": len(dev_all), "appel_unique_stats": cpt_u.stats(), "appel_unique_recettes": ru}
    print("dev", sortie["dev"]["noyau"], ok_u, ok_f, flush=True)
    # 2. familles jamais vues
    test_all = completer_glb(taches.generer(taches.FAMILLES_TEST, 6, 303, cert))
    gt = groupes(test_all)
    adapt = {f: ts[:3] for f, ts in gt.items()}
    final = [t for f, ts in gt.items() for t in ts[3:]]
    res_final = {}
    cpt_u = noyau.Compteur()
    ru, _ = resoudre_familles("appel_unique", adapt, cpt_u, graine=11)
    ok, det = evaluer(ru, final)
    res_final["appel_unique"] = {"ok": ok, "sur": len(final), "recettes": ru, "detail": det, **cpt_u.stats()}
    print("test appel_unique", ok, "/", len(final), cpt_u.stats(), flush=True)
    ok, det = evaluer(fixes, final)
    res_final["recette_fixe"] = {"ok": ok, "sur": len(final), "detail": det}
    print("test recette_fixe", ok, "/", len(final), flush=True)
    for nom, bib in (("noyau", biblio_dev), ("noyau_sans_bibliotheque_initiale", [])):
        cpt_n = noyau.Compteur(); journal = []
        rn, bib2 = resoudre_familles("noyau", adapt, cpt_n, config, graine=11, biblio_init=bib, journal=journal)
        ok, det = evaluer(rn, final)
        res_final[nom] = {"ok": ok, "sur": len(final), "recettes": rn, "detail": det, "journal": journal, **cpt_n.stats()}
        print("test", nom, ok, "/", len(final), cpt_n.stats(), flush=True)
    sortie["test"] = res_final
    # par famille
    par_fam = {}
    for bras, r in res_final.items():
        par_fam[bras] = {}
        for tid, d in r["detail"].items():
            fam = tid.rsplit("-", 1)[0]
            par_fam[bras][fam] = par_fam[bras].get(fam, 0) + int(d["juste"])
    sortie["par_famille"] = par_fam
    json.dump(sortie, open(os.path.join(ICI, "resultats_ab.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps(par_fam, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()

"""BZAR v3 — pièces réelles : la meilleure technologie complète de chaque dépôt.

Chaque pièce est un adaptateur mince autour d'un module VENDORED (copié tel quel
depuis le dépôt d'origine, voir SOURCES.json) qui tourne dans son langage
d'origine : Python (import), JavaScript (Node), Go (binaire origen), Rust
(binaire knolo_verify), HTML (script extrait de la page puis exécuté par Node).

Les adaptateurs ne réimplémentent pas la technologie : ils préparent une entrée
dérivée du mot d'entrée (et des sorties des pièces précédentes), appellent la
technologie, et rangent un résultat JSON strict dans le bus.

Contrats : lus par AST comme en v2 (lectures ctx.get("x"), écritures ctx["x"] =).
Le label _trace(ctx, "dépôt/capacité", détail) donne provenance et capacité.
Aucune logique métier : l'objet assemble et prouve que chaque pièce fonctionne.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from . import runtime as RT

V = RT.VENDOR


def _trace(ctx, piece, detail):
    ctx.setdefault("_trace", []).append({"piece": piece, "detail": str(detail)[:200]})
    return ctx


def _texte(ctx):
    return str(ctx.get("input", "bzar"))


def _graine(ctx, sel=""):
    base = ctx.get("socle", {}).get("sha256") or hashlib.sha256(_texte(ctx).encode()).hexdigest()
    return hashlib.sha256(f"{base}:{sel}".encode()).hexdigest()


def _octets(ctx, n, sel=""):
    out = []
    i = 0
    while len(out) < n:
        out.extend(hashlib.sha256(f"{_graine(ctx, sel)}:{i}".encode()).digest())
        i += 1
    return out[:n]


def _json_strict(obj):
    """Convertit en JSON strict (tuples -> listes, NaN refusé, clés str)."""
    return json.loads(json.dumps(obj, ensure_ascii=False, allow_nan=False, default=_defaut))


def _defaut(o):
    if isinstance(o, (set, frozenset, tuple)):
        return list(o)
    if hasattr(o, "to_dict"):
        return o.to_dict()
    if hasattr(o, "__dict__"):
        return dict(o.__dict__)
    return str(o)


def _muet():
    return contextlib.redirect_stdout(io.StringIO())


# =============================================================== niveau 0 : socle
def v3_socle(ctx):  # empreinte SHA-256 du mot d'entrée, racine commune des graines
    t = _texte(ctx)
    ctx["socle"] = {"texte_nfc_octets": len(t.encode("utf-8")),
                    "sha256": hashlib.sha256(t.encode("utf-8")).hexdigest()}
    return _trace(ctx, "Bzar/socle-empreinte", ctx["socle"]["sha256"][:16])


# =============================================================== dépôts
def v3_rare(ctx):  # preuve de travail SHA-256 vérifiée par verifier.py d'origine
    d = V / "rare"
    proc = subprocess.run([sys.executable, "-B", "verifier.py"], cwd=d, capture_output=True,
                          text=True, timeout=60)
    sortie = proc.stdout.strip()
    if proc.returncode != 0 or not sortie.startswith("OK"):
        raise RT.PieceErreur(f"Rare verifier: {sortie or proc.stderr.strip()}"[:200])
    cert = json.loads((d / "certificat.json").read_text(encoding="utf-8"))
    preuve = sortie.split()[1]
    bits = 256 - int(preuve, 16).bit_length()
    ctx["rare_pow"] = {"preuve": preuve, "bits_zero": bits, "nonce": cert["nonce"],
                      "payload_sha256": cert["payload_sha256"],
                      "verifier_sha256": RT.sha256_file(d / "verifier.py")}
    return _trace(ctx, "Rare-/preuve-de-travail-sha256", f"{bits} bits zéro, {preuve[:16]}")


def v3_purpuissance(ctx):  # solveur SAT CDCL maison : modèle témoin revérifié
    sat = RT.load_py_file("purpuissance/pur_puissance", "sat_cdcl.py", "bzar_v3_pur_sat_cdcl")
    b = _octets(ctx, 48, "sat")
    n = 6
    clauses = []
    for i in range(14):
        c = []
        for j in range(3):
            v = b[(i * 3 + j) % 48] % n + 1
            c.append(v if b[(i + j) % 48] & 1 else -v)
        clauses.append(c)
    modele = sat.cdcl_solve(clauses)
    if modele is None:
        res = {"statut": "UNSAT", "clauses": len(clauses), "verifie": True}
    else:
        val = {int(k): bool(v) for k, v in modele.items()} if isinstance(modele, dict) else None
        if val is None:  # modèle sous forme de liste de littéraux
            val = {abs(int(l)): int(l) > 0 for l in modele}
        ok = all(any(val.get(abs(l), False) == (l > 0) for l in c) for c in clauses)
        res = {"statut": "SAT", "clauses": len(clauses), "verifie": ok,
               "modele": {str(k): val[k] for k in sorted(val)}}
        if not ok:
            raise RT.PieceErreur("modèle SAT non revérifié")
    ctx["sat"] = res
    return _trace(ctx, "Purpuissance/sat-cdcl", f"{res['statut']} sur {len(clauses)} clauses")


def v3_origen(ctx):  # recherche exhaustive de contre-exemple fini (Go)
    b = _octets(ctx, 4, "origen")
    k = b[0] % 3  # 0..2 : y négatif autorisé ou non
    ys = [-2, 0, 2] if k != 2 else [0, 1, 2]
    manifeste = {
        "version": 1, "claim": "Adding y never reduces x",
        "variables": [{"name": "x", "values": [0, 1, 2, 3]}, {"name": "y", "values": ys}],
        "assertion": {"op": "gte", "args": [
            {"op": "add", "args": [{"op": "var", "name": "x"}, {"op": "var", "name": "y"}]},
            {"op": "var", "name": "x"}]},
        "budget": 12,
    }
    r = RT.run_origen("check", manifeste)
    verif = RT.run_origen("verify", manifeste, r)
    ctx["origen"] = {"statut": r.get("status"), "temoin": r.get("witness"),
                     "evalues": r.get("evaluated"), "manifest_sha256": r.get("manifest_sha256"),
                     "verification_code": verif["code"], "resultat_complet": r,
                     "manifeste": manifeste}
    return _trace(ctx, "origen/contre-exemple-fini-go", f"{r.get('status')}, verify={verif['code']}")


def v3_univers(ctx):  # filtre vie privée : personnes physiques et courriels retirés
    p = RT.load_py_file("univers", "privacy.py", "bzar_v3_univers_privacy")
    noms = ["Jean Dupont", "ACME SAS", "Marie Martin", "NOVARYS", "Pierre Durand SARL"]
    b = _octets(ctx, len(noms), "univers")
    echantillon = [n for n, x in zip(noms, b) if x % 3 != 0] or noms[:2]
    personnes = [n for n in echantillon if p.is_natural_person(n)]
    texte = f"écrire à test.bzar@example.org ou à {_graine(ctx, 'mail')[:6]}@example.org merci"
    nettoye = p.strip_emails(texte)
    ctx["univers_prive"] = {"examines": echantillon, "personnes_physiques": personnes,
                            "texte_nettoye": nettoye,
                            "courriels_restants": len(re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", nettoye))}
    return _trace(ctx, "L-univers-inexploitable/filtre-vie-privee",
                  f"{len(personnes)} personne(s) détectée(s)")


def v3_animot(ctx):  # choix des meilleurs moments de clip selon l'énergie sonore
    c = RT.load_py_file("animot", "clips.py", "bzar_v3_animot_clips")
    b = _octets(ctx, 60, "animot")
    energie = [round(x / 255, 3) if x > 90 else 0.0 for x in b]
    scenes = [i for i in range(1, 60) if b[i] > 230]
    moments = c.meilleurs_moments(energie, scenes, 60, 12, 3)
    verdicts = [c.verdict_bornes(energie, m[1], 12)[0] for m in moments]
    ctx["animot_moments"] = {"moments": _json_strict(moments), "verdicts_bornes": verdicts,
                             "changements_scene": scenes}
    return _trace(ctx, "Animot-/meilleurs-moments-clip", f"{len(moments)} moment(s)")


def v3_anth(ctx):  # lecture de sitemap et classement d'URL du crawler
    a = RT.load_py_file("anth", "atlas.py", "bzar_v3_anth_atlas")
    g = _graine(ctx, "anth")
    urls = [f"https://exemple.test/docs/{g[:6]}", f"https://exemple.test/blog/{g[6:12]}",
            f"https://exemple.test/research/{g[12:18]}"]
    xml = "<urlset>" + "".join(
        f"<url><loc>{u}</loc><lastmod>2026-12-{10 + i:02d}</lastmod></url>" for i, u in enumerate(urls)
    ) + "<sitemap><loc>https://exemple.test/sitemap-2.xml</loc></sitemap></urlset>"
    pages, sous = a.parse_sitemap(xml)
    classes = [list(a.classify(u)) for u, _ in pages]
    ctx["anth_sitemap"] = {"pages": [list(p) for p in pages], "sous_sitemaps": sous, "classes": classes}
    return _trace(ctx, "Anth/lecture-sitemap-crawler", f"{len(pages)} pages, {len(sous)} sous-sitemap")


def v3_comptoir(ctx):  # validation d'adresse Solana base58 (script de la page HTML)
    g = _graine(ctx, "comptoir")
    alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    derivee = "".join(alphabet[int(g[i:i + 2], 16) % 58] for i in range(0, 64, 2)) + g[:12]
    adresses = ["EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", derivee[:44], "0OIl" + g[:30], "abc"]
    r = RT.run_js({"piece": "comptoir", "adresses": adresses})
    ctx["comptoir_adresses"] = r["adresses"]
    n = sum(1 for x in r["adresses"] if x["valide"])
    return _trace(ctx, "Comptoir/validation-adresse-base58-html", f"{n}/{len(adresses)} valides")


def v3_oeil(ctx):  # comparaison référence/inspection : anomalies candidates
    import numpy as np
    o = RT.load_py_file("oeil", "oeil_pair_baseline.py", "bzar_v3_oeil_baseline")
    y, x = np.mgrid[0:96, 0:96]
    b = _octets(ctx, 4, "oeil")
    ref = np.clip(128 + 60 * np.sin(x / (5.0 + b[0] % 3)) + 40 * np.cos(y / 9.0), 0, 255).astype(np.uint8)
    ins = ref.copy()
    if b[1] % 2 == 0:
        l0 = 20 + b[2] % 40
        ins[l0:l0 + 12, 40:52] = 20
    kw = dict(score_threshold=36, min_registration_correlation=0.80, min_area_px=8,
              min_valid_coverage=0.80, max_translation_px=12, max_linear_deviation=0.10)
    r = o.compare(ref, ins, **kw)[0]
    ctx["oeil_anomalies"] = {"statut": r["status"], "candidats": int(r.get("candidate_count", 0)),
                             "correlation": round(float(r["registration_correlation"]), 6),
                             "defaut_injecte": b[1] % 2 == 0}
    return _trace(ctx, "oeil/anomalies-reference-inspection", f"{r['status']}")


def v3_syntrop(ctx):  # vérification du registre chaîné SHA-256 (ionosphère)
    o = RT.load_py("syntrop", "syntrop.oracle")
    ok, n, tete, erreurs = o.verify_chain(str(V / "syntrop" / "live_ledger.jsonl"))
    lignes = [l for l in (V / "syntrop" / "live_ledger.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    altere = [json.loads(l) for l in lignes]
    altere[len(altere) // 2]["prev_hash"] = "f" * 64
    with tempfile.TemporaryDirectory(dir=RT.cache_dir()) as d:
        p = Path(d) / "altere.jsonl"
        p.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in altere) + "\n", encoding="utf-8")
        ok2, _, _, err2 = o.verify_chain(str(p))
    ctx["syntrop_registre"] = {"valide": bool(ok), "entrees": n, "tete": tete,
                               "alteration_detectee": not ok2, "erreurs_alteration": len(err2)}
    if not ok:
        raise RT.PieceErreur(f"registre SYNTROP invalide: {erreurs[:2]}")
    return _trace(ctx, "SYNTROP/registre-chaine-sha256", f"{n} entrées, tête {tete[:12]}")


def v3_novarys(ctx):  # registre de preuves chaîné (canonicalisation, sceau)
    r = RT.load_py("novarys", "novarys_omega.registry")
    recs = r.read(V / "novarys" / "preuves.jsonl")
    erreurs = r.chain_errors(recs)
    ctx["novarys_preuves"] = {"entrees": len(recs), "chaine_valide": not erreurs,
                              "erreurs": list(erreurs)[:5]}
    if erreurs:
        raise RT.PieceErreur(f"registre NOVARYS: {erreurs[:2]}")
    return _trace(ctx, "NOVARYS/registre-preuves-chaine", f"{len(recs)} preuves, chaîne valide")


def v3_counterlight(ctx):  # analyse d'hypothèses sur instantané fourni, hors ligne
    e = RT.load_py("counterlight", "counterlight_core.engine")
    snap = json.loads((V / "counterlight" / "synthetic_multi_domain.json").read_text(encoding="utf-8"))
    with _muet():
        rap = e.analyze(snap)
    ctx["counterlight"] = {"candidats": rap.get("candidate_count"),
                            "rapport_valide": rap.get("report_valid"),
                            "empreinte_rapport": rap.get("normalized_report_hash"),
                            "strategie": _json_strict(rap.get("selected_strategy")),
                            "empreinte_recalculee_identique": e.normalized_report_hash(rap) == rap.get("normalized_report_hash")}
    return _trace(ctx, "counterlight-core/analyse-hypotheses", f"{rap.get('candidate_count')} candidats")


def v3_alll(ctx):  # delta chiffré exact (Decimal) entre deux textes officiels
    d = RT.load_py("alll", "trait_rouge.delta")
    b = _octets(ctx, 2, "alll")
    avant = 1000 + b[0] * 4
    apres = avant + (b[1] % 200) - 100
    fmt = lambda c: f"{c // 100},{c % 100:02d}"
    ancien = [f"Prix : {fmt(avant)} € par mois"]
    nouveau = [f"Prix : {fmt(apres)} € par mois"]
    res = d.delta(ancien, nouveau)
    ctx["alll_delta"] = {"avant": ancien[0], "apres": nouveau[0], "delta": _json_strict(res),
                         "ecart_centimes": apres - avant}
    return _trace(ctx, "Alll/delta-exact-decimal", f"écart {apres - avant} centimes")


def v3_rail(ctx):  # commission de place de marché exacte (Decimal)
    from decimal import Decimal
    rb = RT.load_py_file("rail", "rail_bench.py", "bzar_v3_rail_bench")
    b = _octets(ctx, 3, "rail")
    montant = Decimal(100 + b[0] * 10) + Decimal(b[1]) / Decimal(100)
    taux = Decimal(b[2] % 30 + 1) / Decimal(100)
    ventes = 1 + b[0] % 20
    plan = rb.marketplace_commission(rb.Money(montant, "EUR"), taux, ventes)
    ctx["rail_commission"] = {"montant": str(montant), "taux": str(taux), "ventes": ventes, "plan": _json_strict(plan)}
    return _trace(ctx, "RAIL-/commission-exacte-decimal", f"{montant} EUR à {taux}")


def v3_solana(ctx):  # intervalle de confiance bootstrap par grappes, déterministe
    ex = RT.load_py("solana_bot", "memebot_core.expectancy")
    b = _octets(ctx, 40, "solana")
    valeurs = [round((x - 120) / 100, 3) for x in b]
    grappes = [f"pool{i % 8}" for i in range(len(b))]
    lo, hi = ex.bootstrap_ci(valeurs, grappes, n_boot=500, seed=int(_graine(ctx, "boot")[:8], 16))
    ctx["solana_ic"] = {"n": len(valeurs), "grappes": 8, "ic95": [lo, hi],
                        "moyenne": round(sum(valeurs) / len(valeurs), 6)}
    return _trace(ctx, "Solana-bot/bootstrap-grappes", f"IC95 [{lo:.3f}, {hi:.3f}]")


def v3_ref(ctx):  # compilation d'une politique robots.txt (générateur Ref)
    c = RT.load_py("ref", "novarys.compiler")
    pol = c.Policy.from_dict({"site": "https://exemple.test", "rightsholder": "NOVARYS"})
    txt = c.compile_robots(pol)
    lignes = [l for l in txt.splitlines() if not l.startswith("# robots.txt generated")]
    ctx["ref_robots"] = {"robots_txt": "\n".join(lignes), "lignes": len(lignes),
                         "date_retiree": len(lignes) != len(txt.splitlines())}
    return _trace(ctx, "Ref/compilation-politique-robots", f"{len(lignes)} lignes")


def v3_cantique(ctx):  # validation du registre d'affirmations contre son schéma
    d = V / "cantique" / "registre-quantique"
    proc = subprocess.run([sys.executable, "-B", "valider.py", "--aujourdhui", "2026-12-23"], cwd=d,
                          capture_output=True, text=True, timeout=60)
    m = re.search(r"Entrées lues : (\d+)", proc.stdout)
    res = re.search(r"Résultat : (.*)", proc.stdout)
    ctx["cantique_registre"] = {"code": proc.returncode, "entrees": int(m.group(1)) if m else None,
                                "resultat": res.group(1).strip() if res else None}
    if proc.returncode != 0:
        raise RT.PieceErreur("registre Cantique invalide")
    return _trace(ctx, "Cantique/validation-registre", ctx["cantique_registre"]["resultat"])


def v3_hive(ctx):  # registre d'événements SQLite chaîné SHA-256, horloge fixe
    L = RT.load_py("hive", "hive.core.ledger")
    b = _octets(ctx, 3, "hive")
    with tempfile.TemporaryDirectory(dir=RT.cache_dir()) as d:
        p = Path(d) / "ledger.sqlite"
        led = L.Ledger(p, clock=lambda: 0.0)
        for i, x in enumerate(b):
            led.append(f"evenement{i}", "bzar", {"valeur": x})
        ok, _ = led.verify()
        n = led.count()
        led.close()
        import sqlite3
        # Le registre est append-only par déclencheur SQL : une modification directe doit être refusée.
        con = sqlite3.connect(p)
        try:
            con.execute("UPDATE events SET payload = ? WHERE seq = 2", (json.dumps({"valeur": -1}),))
            con.commit()
            refusee = False
        except sqlite3.DatabaseError:
            refusee = True
        con.close()
        led2 = L.Ledger(p, clock=lambda: 0.0)
        intacte = bool(led2.verify()[0])
        led2.close()
    ctx["hive_registre"] = {"evenements": n, "chaine_valide": bool(ok),
                            "modification_refusee": refusee,
                            "chaine_intacte_apres": intacte}
    return _trace(ctx, "Hive/registre-evenements-chaine", f"{n} événements, modification refusée={refusee}")


def v3_bot(ctx):  # tirage vérifiable d'un témoin + juge statistique robot/témoin
    c = RT.load_py("bot", "temoin.core")
    tete = _graine(ctx, "bot")
    eligibles = [f"t{i}" for i in range(10)]
    fiche = c.fiche_tirage(tete, 1, eligibles)
    b = _octets(ctx, 60, "botjuge")
    paires = [(f"2026-12-{1 + i % 28:02d}", round((b[i] - 100) / 200, 3), round((b[59 - i] - 128) / 200, 3))
              for i in range(60)]
    verdict = c.juge(paires)
    ctx["bot_temoin"] = {"tirage": _json_strict(fiche), "juge": _json_strict(verdict)}
    return _trace(ctx, "Bot/temoin-tirage-et-juge", f"tirage {fiche.get('choisi', fiche.get('tire'))}")


def v3_mcp(ctx):  # journal de transparence : arbre de Merkle RFC 6962, inclusion et cohérence
    z = RT.load_py("mcp", "zyon_transparence")
    feuilles = [z.leaf_hash(f"{_graine(ctx, 'mcp')}:{i}".encode()) for i in range(9)]
    racine = z.mth(feuilles)
    chemin = z.inclusion_path(4, feuilles)
    incl = z.verify_inclusion(4, 9, feuilles[4], chemin, racine)
    faux = z.verify_inclusion(4, 9, z.leaf_hash(b"autre"), chemin, racine)
    cons = z.consistency_proof(5, feuilles)
    coh = z.verify_consistency(5, 9, z.mth(feuilles[:5]), racine, cons)
    ctx["mcp_transparence"] = {"racine": racine.hex(), "inclusion_valide": bool(incl),
                               "fausse_feuille_rejetee": not faux, "coherence_valide": bool(coh)}
    if not incl or faux or not coh:
        raise RT.PieceErreur("preuve de transparence incohérente")
    return _trace(ctx, "MCP/journal-transparence-merkle", f"racine {racine.hex()[:12]}")


def v3_clip_preuve(ctx):  # export EDL/FCPXML d'une liste de clips
    e = RT.load_py("clip_preuve", "agents.edl")
    moments = (ctx.get("animot_moments") or {}).get("moments") or [[0, 0, 5]]
    _ = ctx["animot_moments"]  # dépendance requise : absente -> pièce sautée par le moteur
    clips = []
    for i, m in enumerate(moments):
        debut = float(m[1]) if len(m) > 1 else 0.0
        clips.append({"debut_s": debut, "fin_s": debut + 5.0, "nom": f"moment{i}"})
    edl = e.edl(clips)
    xml = e.fcpxml(clips)
    ctx["clip_edl"] = {"clips": len(clips), "edl": edl,
                      "edl_sha256": hashlib.sha256(edl.encode()).hexdigest(),
                      "fcpxml_sha256": hashlib.sha256(xml.encode()).hexdigest()}
    return _trace(ctx, "Clip-preuve/export-edl-fcpxml", f"{len(clips)} clips")


def v3_sovereign(ctx):  # argent exact en Decimal/centimes, jamais de float
    m = RT.load_py("sovereign", "sovereign.core.money")
    b = _octets(ctx, 3, "sovereign")
    montants = [f"{b[0]}.{b[1]:02d}", "0.125", f"-{b[2]}.005"]
    ctx["sovereign_argent"] = {"centimes": [m.to_cents(x) for x in montants],
                               "decimal": [str(m.to_decimal(x)) for x in montants],
                               "formate": m.fmt(m.from_cents(m.to_cents(montants[0])))}
    return _trace(ctx, "SOVEREIGN/argent-exact-centimes", f"{montants[0]} -> {m.to_cents(montants[0])} centimes")


def v3_toon(ctx):  # mémoire de continuité de série (faits établis, épisodes diffusés)
    cfg_mod = RT.load_py("toon", "toonomatic.config")
    c = RT.load_py("toon", "toonomatic.continuity")
    with tempfile.TemporaryDirectory(dir=RT.cache_dir()) as d:
        racine = Path(d)
        cfg = cfg_mod.Config(data={}, cast={}, root=racine,
                             series={"memory": {"continuity_file": "memory/continuity.jsonl"}})
        p = racine / "memory" / "continuity.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        g = _graine(ctx, "toon")
        faits = [{"fact": f"fait {g[i:i + 4]}", "characters": [], "kind": "event", "episode": f"e{i}"}
                 for i in range(0, 12, 4)]
        p.write_text("".join(json.dumps(f, ensure_ascii=False) + "\n" for f in faits), encoding="utf-8")
        lus = c.load_facts(cfg)
        diffuses = c.aired(cfg)
    ctx["toon_continuite"] = {"faits_ecrits": len(faits), "faits_lus": len(lus),
                              "identiques": [f["fact"] for f in lus] == [f["fact"] for f in faits],
                              "episodes_diffuses": len(diffuses)}
    return _trace(ctx, "Toon-o-Matic/memoire-continuite", f"{len(lus)} faits relus")


def v3_arg(ctx):  # génération de planners PDF par code (reportlab, mode invariant)
    import reportlab.rl_config as rl
    ancien = rl.invariant
    rl.invariant = 1
    try:
        with tempfile.TemporaryDirectory(dir=RT.cache_dir()) as d:
            # le script écrit les PDF à côté de lui : on l'exécute depuis une copie temporaire
            src = Path(d) / "build_planners.py"
            src.write_bytes((V / "arg" / "build_planners.py").read_bytes())
            code = src.read_text(encoding="utf-8")
            cwd = os.getcwd()
            os.chdir(d)
            try:
                with _muet():
                    exec(compile(code, str(src), "exec"), {"__name__": "__main__", "__file__": str(src)})
            finally:
                os.chdir(cwd)
            pdfs = sorted(Path(d).glob("*.pdf"))
            infos = [{"nom": p.name, "octets": p.stat().st_size,
                      "sha256": RT.sha256_file(p), "pdf": p.read_bytes()[:5] == b"%PDF-"} for p in pdfs]
    finally:
        rl.invariant = ancien
    if not infos or not all(i["pdf"] for i in infos):
        raise RT.PieceErreur("aucun PDF valide généré")
    ctx["arg_pdf"] = {"fichiers": infos, "nombre": len(infos)}
    return _trace(ctx, "Arg/generation-pdf-planners", f"{len(infos)} PDF")


def v3_knolo(ctx):  # vérificateur Rust d'image de connaissance (fourche Apache-2.0)
    img = V / "knolo" / "demo.v5"
    r = RT.run_knolo(img)
    altere = bytearray(img.read_bytes())
    altere[len(altere) // 2] ^= 0x01
    with tempfile.TemporaryDirectory(dir=RT.cache_dir()) as d:
        p = Path(d) / "altere.v5"
        p.write_bytes(bytes(altere))
        r2 = RT.run_knolo(p)
    ctx["knolo_image"] = {"valide": bool(r.get("valide")), "mode": r.get("mode"),
                          "state_root": r.get("state_root"), "octets": r.get("octets"),
                          "alteration_rejetee": not r2.get("valide")}
    if not r.get("valide"):
        raise RT.PieceErreur(f"image knolo invalide: {r.get('erreur')}")
    return _trace(ctx, "knolo-core/verification-image-rust", f"state_root {str(r.get('state_root'))[:19]}")


def v3_paie_juste(ctx):  # pointages scellés en chaîne SHA-256 puis calcul de période
    b = _octets(ctx, 2, "paie")
    h1, h2 = 7 + b[0] % 3, 13 + b[1] % 4
    q = {"piece": "paie_juste", "contrat": {"type": "cdi", "taux": 10 + b[0] % 5},
         "pointages": [{"action": "debut", "at": f"2026-11-09T{h1:02d}:00:00+01:00"},
                       {"action": "pause", "at": "2026-11-09T12:00:00+01:00"},
                       {"action": "reprise", "at": "2026-11-09T13:00:00+01:00"},
                       {"action": "fin", "at": f"2026-11-09T{h2 + 4:02d}:00:00+01:00"}],
         "periode": "2026-11"}
    r = RT.run_js(q)
    ctx["paie_periode"] = r
    return _trace(ctx, "Paie-juste/pointages-scelles-calcul-periode",
                  f"chaîne valide={r['chaine_valide']}, falsification détectée={r['falsification_detectee']}")


def v3_paie_v3(ctx):  # moteur exact du bulletin de paie (centimes)
    b = _octets(ctx, 1, "paiev3")
    mensuel = round(1867.02 + (b[0] % 50) * 10, 2)
    r = RT.run_js({"piece": "paie_juste_v3", "entree": {"type": "cdi", "mode": "mensuel",
                  "mensuel": mensuel, "hebdo": 35, "semaines": [35, 35, 35, 35], "periode": "2026-07"}})
    if not r.get("ok"):
        raise RT.PieceErreur(f"bulletin refusé: {r.get('erreurs')}")
    rr = r["r"]
    ctx["paie_bulletin"] = {"mensuel": mensuel, "brut_centimes": rr.get("brut"),
                            "taux_horaire": rr.get("tauxHoraire"), "sous_smic": rr.get("sousSmic"),
                            "lignes": len(rr.get("lignes", []))}
    return _trace(ctx, "paie-juste-v3/bulletin-exact", f"brut {rr.get('brut')} centimes")


def v3_compta(ctx):  # bilan micro-entreprise en centimes
    mv = (ctx.get("logiciel_csv") or {}).get("items")
    _ = ctx["logiciel_csv"]  # dépendance requise
    b = _octets(ctx, 2, "compta")
    mouvements = []
    if mv:
        for i, it in enumerate(mv):
            mouvements.append({"date": it["date"], "montant": int(round(it["amount"] * 100)),
                               "libelle": it["label"], "id": f"m{i}"})
    donnees = {"pieces": [], "mouvements": [], "saisies": [
        {"date": "2026-11-05", "montant": 100000 + b[0] * 100, "sens": 1, "libelle": "recette A"},
        {"date": "2026-11-20", "montant": 50000 + b[1] * 100, "sens": 1, "libelle": "recette B"}]}
    r = RT.run_js({"piece": "compta_juste", "donnees": donnees,
                   "profil": {"activite": "vente"}, "aujourdhui": "2026-12-23"})
    ctx["compta_bilan"] = r
    return _trace(ctx, "compta-juste/bilan-centimes", f"CA {r.get('caHT')} centimes")


def v3_crawler(ctx):  # analyse robots.txt et verdict par robot d'IA
    robots = (ctx.get("ref_robots") or {}).get("robots_txt") or "User-agent: *\nAllow: /\n"
    _ = ctx["ref_robots"]  # dépendance requise
    r = RT.run_js({"piece": "ai_crawler_check", "robots": robots,
                   "robots_ia": ["GPTBot", "ClaudeBot", "Googlebot"], "chemin": "/"})
    ctx["crawler_robots"] = r
    return _trace(ctx, "ai-crawler-check/analyse-robots-txt",
                  ", ".join(f"{k}:{'ok' if v.get('allowed') else 'bloqué'}" for k, v in r["verdicts"].items()))


def v3_runway(ctx):  # runway en micro-USDC, entiers exacts
    b = _octets(ctx, 3, "runway")
    solde = (500 + b[0] * 10) * 1_000_000
    depense = (100 + b[1]) * 1_000_000
    reserve = (b[2] % 50) * 1_000_000
    r = RT.run_js({"piece": "usdc_runway", "solde_micro": str(solde),
                   "reserve_micro": str(reserve), "depense_micro": str(depense)})
    ctx["runway"] = r
    return _trace(ctx, "usdc-runway/runway-micro-usdc", f"{r.get('runwayDaysTenths')} dixièmes de jour")


def v3_all(ctx):  # expressions symboliques : évaluation exacte
    b = _octets(ctx, 2, "all")
    expr = {"t": "b", "op": "*", "a": {"t": "b", "op": "+", "a": {"t": "v", "i": 0},
            "b": {"t": "c", "v": b[0] % 7}}, "b": {"t": "c", "v": 1 + b[1] % 3}}
    pts = [[float(i)] for i in range(5)]
    r = RT.run_js({"piece": "all", "expression": expr, "points": pts})
    ctx["all_expression"] = {"expression": expr, **r}
    return _trace(ctx, "All/expressions-symboliques", f"valeurs {r['valeurs']}")


def v3_a(ctx):  # bilan de matière sur monde généré, évalué contre la vérité
    graine = 1 + _octets(ctx, 1, "a")[0] % 50
    r = RT.run_js({"piece": "a", "graine": graine})
    ctx["a_bilan"] = {"graine": graine, **r}
    return _trace(ctx, "A/bilan-de-matiere", f"{r['lignes_journal']} lignes, F={r['mesure'].get('F')}")


def v3_un(ctx):  # algèbre linéaire : Cholesky et résolution de système
    b = _octets(ctx, 3, "un")
    m = [[4 + b[0] % 3, 1, 0], [1, 3 + b[1] % 3, 1], [0, 1, 2 + b[2] % 3]]
    rhs = [1.0, 2.0, 3.0]
    r = RT.run_js({"piece": "un", "matrice": m, "second_membre": rhs})
    if not r.get("definie_positive"):
        raise RT.PieceErreur("matrice générée non définie positive")
    resid = None
    if r.get("definie_positive"):
        x = r["solution"]
        resid = max(abs(sum(m[i][j] * x[j] for j in range(3)) - rhs[i]) for i in range(3))
    ctx["un_cholesky"] = {"matrice": m, **r, "residu_max": resid}
    return _trace(ctx, "1/cholesky", f"résidu {resid}")


def v3_jeun(ctx):  # logique pure multivers : URL de VOD et horloge commune
    g = _graine(ctx, "jeun")
    urls = [f"https://www.twitch.tv/videos/{int(g[:8], 16) % 10**9}",
            f"https://youtu.be/{g[8:19]}", "pas une url"]
    r = RT.run_js({"piece": "jeun", "urls": urls, "ms": int(g[20:26], 16) % 86400000, "duree": "2:30"})
    ctx["jeun_sync"] = {"urls": urls, **r}
    return _trace(ctx, "Jeun/synchronisation-vod", f"horloge {r['horloge']}")


def v3_tr(ctx):  # contrôle qualité d'un journal : copies exactes, montants x10
    b = _octets(ctx, 24, "tr")
    journal = []
    for i in range(24):
        journal.append({"id": f"j{i}", "jour": i % 30, "source": "s", "libelle": f"l{i}",
                        "montant": float(10 + b[i] % 5), "quantite": 1, "objet": "o",
                        "contrepartie": "c", "auteur": "a", "reference": None})
    journal.append({**journal[3], "id": "copie"})
    journal[7]["montant"] = journal[7]["montant"] * 10
    r = RT.run_js({"piece": "tr", "observe": {"jours": 365, "journal": journal, "releves": []}})
    ctx["tr_controle"] = r["rapport"]
    return _trace(ctx, "Tr/controle-qualite-journal",
                  f"copies retirées {r['rapport'].get('copies_retirees')}, montants corrigés {r['rapport'].get('montants_corriges')}")


def v3_aura(ctx):  # décision sous incertitude : Monte-Carlo à graine fixe
    b = _octets(ctx, 2, "aura")
    modele = {"formula": "a*b - c", "threshold": "0", "vars": [
        {"name": "a", "low": str(1 + b[0] % 3), "high": str(5 + b[0] % 3)},
        {"name": "b", "low": "2", "high": "6"}, {"name": "c", "low": "3", "high": "9"}]}
    r = RT.run_js({"piece": "aura", "modele": modele})
    ctx["aura_simulation"] = {"stats": r["stats"], "p_succes": r["pSuccess"], "ic": r["pCI"],
                              "graine": r["meta"]["seed"], "tirages": r["meta"]["n"]}
    return _trace(ctx, "Aura/monte-carlo-incertitude", f"p(succès)={r['pSuccess']}")


def v3_trapdoor(ctx):  # lecture X.509 : famille de signature et exposition quantique
    import base64
    import ssl
    der = ssl.PEM_cert_to_DER_cert((V / "trapdoor_check" / "certificat-test-bzar.pem").read_text())
    r = RT.run_js({"piece": "trapdoor_check", "der_base64": base64.b64encode(der).decode()})
    ctx["trapdoor_x509"] = {"sujet": r.get("subject"), "cle_publique": r.get("publicKey"),
                            "signature": r.get("signature")}
    return _trace(ctx, "trapdoor-check/lecture-x509", f"{r.get('publicKey', {}).get('algorithm')}")


def v3_logiciel(ctx):  # lecture d'un relevé CSV (dates, montants, lignes ignorées)
    b = _octets(ctx, 3, "logiciel")
    csv = ("date;libelle;montant\n"
           f"02/01/2026;Vente;{100 + b[0]},50\n"
           f"2026-01-03;Achat;-{10 + b[1]}\n"
           "pas-une-date;Erreur;12\n"
           f"05/01/2026;Vente;{b[2]},25\n")
    r = RT.run_js({"piece": "logiciel", "csv": csv})
    ctx["logiciel_csv"] = r
    return _trace(ctx, "Logiciel-/lecture-csv", f"{len(r['items'])} opérations, {len(r['skipped'])} ignorée(s)")


def v3_prisme(ctx):  # export glTF binaire de gaussian splatting (KHR_gaussian_splatting) et validation
    b = _octets(ctx, 64, "prisme")
    points = [[(b[i * 8 + j] - 128) / 64 for j in range(3)] + [b[i * 8 + 3 + j] / 255 for j in range(3)]
              + [b[i * 8 + 6] / 255] for i in range(8)]
    r = RT.run_js({"piece": "prisme", "points": points})
    if not (r["validation"] and r["validation"].get("ok") and r["alteration_rejetee"] and r["vide_refuse"]):
        raise RT.PieceErreur(f"export GLB non conforme: {r}")
    ctx["prisme_glb"] = r
    return _trace(ctx, "PRISME/export-glb-gaussian-splatting",
                  f"{r['points']} points, {r['octets']} octets, altération rejetée={r['alteration_rejetee']}")


# =============================================================== niveau 1 : consommateurs
def v3_quitus(ctx):  # ATTEST v2 : verdicts prouvés (membre / absence) sur les pièces exécutées
    a = RT.load_py_file("quitus/attest", "attest.py", "bzar_v3_quitus_attest")
    # lectures explicites : déclarent au contrat (AST) les sorties consommées
    _ = (
    ctx["socle"], ctx["rare_pow"], ctx["sat"], ctx["origen"], ctx["univers_prive"], ctx["animot_moments"],
    ctx["anth_sitemap"], ctx["comptoir_adresses"], ctx["oeil_anomalies"], ctx["syntrop_registre"], ctx["novarys_preuves"], ctx["counterlight"],
    ctx["alll_delta"], ctx["rail_commission"], ctx["solana_ic"], ctx["ref_robots"], ctx["cantique_registre"], ctx["hive_registre"],
    ctx["bot_temoin"], ctx["mcp_transparence"], ctx["clip_edl"], ctx["sovereign_argent"], ctx["toon_continuite"], ctx["arg_pdf"],
    ctx["knolo_image"], ctx["paie_periode"], ctx["paie_bulletin"], ctx["compta_bilan"], ctx["crawler_robots"], ctx["runway"],
    ctx["all_expression"], ctx["a_bilan"], ctx["un_cholesky"], ctx["jeun_sync"], ctx["tr_controle"], ctx["aura_simulation"],
    ctx["trapdoor_x509"], ctx["logiciel_csv"], ctx["prisme_glb"],
    )
    presentes = sorted(k for k in PIECES_CLES if k in ctx)
    reg = a.RegistreTrie(presentes)
    crit = "piece executee dans objet bzar v3"
    an = a.ancres(crit, reg)
    verdicts = []
    for k in presentes[:3]:
        verdicts.append({"cle": k, "etat": "CONCORDE", "preuve": reg.preuve_membre(k)})
    absente = "piece_inexistante"
    verdicts.append({"cle": absente, "etat": "INTROUVABLE", "preuve": reg.preuve_absent(absente)})
    texte = a.emettre(crit, reg.racine, verdicts)
    verif = a.verifier_texte(texte, racine_attendue=an["racine_attendue"],
                             engagement_attendu=an["engagement_attendu"])
    falsifie = a.verifier_texte(texte.replace("INTROUVABLE", "CONCORDE", 1),
                                racine_attendue=an["racine_attendue"],
                                engagement_attendu=an["engagement_attendu"])
    sans_ancre = a.verifier_texte(texte)
    ctx["quitus_attest"] = {"registre": len(presentes), "valide": bool(verif.get("valide")),
                            "falsification_rejetee": not falsifie.get("valide"),
                            "sans_ancre_rejete": not sans_ancre.get("valide"),
                            "texte_sha256": hashlib.sha256(texte.encode()).hexdigest()}
    if not verif.get("valide"):
        raise RT.PieceErreur(f"ATTEST invalide: {verif.get('raison')}")
    return _trace(ctx, "quitus/attest-verdicts-prouves", f"{len(verdicts)} verdicts prouvés")


def v3_fanalqa(ctx):  # notation de traces d'agents contre une suite de régression
    f = RT.load_py("fanalqa", "fanalqa.core")
    base = V / "fanalqa" / "examples"
    cas = f.load_jsonl(str(base / "cases.jsonl"), "case")
    rb = f.grade(cas, f.load_jsonl(str(base / "runs-baseline.jsonl"), "run"))
    rr = f.grade(cas, f.load_jsonl(str(base / "runs-regressed.jsonl"), "run"))
    cmp_ = f.compare_reports(rb, rr)
    ctx["fanalqa"] = {"cas": len(cas), "baseline": _json_strict(rb.get("summary", rb)),
                      "regression": _json_strict(rr.get("summary", rr)),
                      "comparaison": _json_strict(cmp_)}
    return _trace(ctx, "fanalqa/notation-regression-agents", f"{len(cas)} cas notés")


# =============================================================== niveau 2 : scellement
def v3_scellement(ctx):  # bilan des sorties produites : clés présentes, empreinte d'assemblage
    # lectures explicites : déclarent au contrat (AST) les sorties consommées
    _ = (
    ctx["socle"], ctx["rare_pow"], ctx["sat"], ctx["origen"], ctx["univers_prive"], ctx["animot_moments"],
    ctx["anth_sitemap"], ctx["comptoir_adresses"], ctx["oeil_anomalies"], ctx["syntrop_registre"], ctx["novarys_preuves"], ctx["counterlight"],
    ctx["alll_delta"], ctx["rail_commission"], ctx["solana_ic"], ctx["ref_robots"], ctx["cantique_registre"], ctx["hive_registre"],
    ctx["bot_temoin"], ctx["mcp_transparence"], ctx["clip_edl"], ctx["sovereign_argent"], ctx["toon_continuite"], ctx["arg_pdf"],
    ctx["knolo_image"], ctx["paie_periode"], ctx["paie_bulletin"], ctx["compta_bilan"], ctx["crawler_robots"], ctx["runway"],
    ctx["all_expression"], ctx["a_bilan"], ctx["un_cholesky"], ctx["jeun_sync"], ctx["tr_controle"], ctx["aura_simulation"],
    ctx["trapdoor_x509"], ctx["logiciel_csv"], ctx["prisme_glb"], ctx["quitus_attest"], ctx["fanalqa"],
    )
    presentes = sorted(k for k in PIECES_CLES if k in ctx)
    empreinte = hashlib.sha256(json.dumps({k: ctx[k] for k in presentes}, sort_keys=True,
                                          ensure_ascii=False, allow_nan=False).encode()).hexdigest()
    ctx["scellement"] = {"sorties_presentes": len(presentes), "sorties_attendues": len(PIECES_CLES),
                         "manquantes": sorted(set(PIECES_CLES) - set(presentes)),
                         "empreinte_assemblage": empreinte}
    return _trace(ctx, "Bzar/scellement-assemblage",
                  f"{len(presentes)}/{len(PIECES_CLES)} sorties, {empreinte[:16]}")


PIECES_V3 = [
    v3_socle,
    v3_rare, v3_purpuissance, v3_origen, v3_univers, v3_animot, v3_anth, v3_comptoir,
    v3_oeil, v3_syntrop, v3_novarys, v3_counterlight, v3_alll, v3_rail, v3_solana,
    v3_ref, v3_cantique, v3_hive, v3_bot, v3_mcp, v3_sovereign, v3_toon, v3_arg, v3_knolo,
    v3_paie_juste, v3_paie_v3, v3_runway, v3_all, v3_a, v3_un, v3_jeun, v3_tr, v3_aura,
    v3_trapdoor, v3_logiciel, v3_prisme,
    # consommateurs (lisent des sorties précédentes)
    v3_clip_preuve, v3_compta, v3_crawler, v3_quitus, v3_fanalqa,
    v3_scellement,
]

PIECES_CLES = [
    "socle", "rare_pow", "sat", "origen", "univers_prive", "animot_moments", "anth_sitemap",
    "comptoir_adresses", "oeil_anomalies", "syntrop_registre", "novarys_preuves", "counterlight",
    "alll_delta", "rail_commission", "solana_ic", "ref_robots", "cantique_registre",
    "hive_registre", "bot_temoin", "mcp_transparence", "clip_edl", "sovereign_argent",
    "toon_continuite", "arg_pdf", "knolo_image", "paie_periode", "paie_bulletin",
    "compta_bilan", "crawler_robots", "runway", "all_expression", "a_bilan", "un_cholesky",
    "jeun_sync", "tr_controle", "aura_simulation", "trapdoor_x509", "logiciel_csv", "prisme_glb",
    "quitus_attest", "fanalqa",
]

"""BZAR v3 — tests de l'objet puzzle (technologies réelles vendored).

Lancer : python -m unittest discover -s tests
Dépendances Python des pièces : numpy, opencv-python-headless, reportlab,
requests, PyYAML, cryptography >= 42 avec ML-DSA (voir requirements-v3.txt).
Outils externes : node (JS/HTML), go (origen), cargo (knolo, Rust).
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bzar.engine import replay, run_dag  # noqa: E402
from bzar.verifier import verify_journal  # noqa: E402
from bzar.v3 import runtime as RT  # noqa: E402
from bzar.v3.contracts_v3 import build_specs_v3, manifest_v3  # noqa: E402
from bzar.v3.pieces_v3 import PIECES_CLES, PIECES_V3  # noqa: E402

SPECS = build_specs_v3()
BY_ID = {s.id: s for s in SPECS}
VENDOR = ROOT / "bzar" / "v3" / "vendor"


def run(mot="bzar", **kw):
    return run_dag(mot, specs=SPECS, **kw)


def canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False)


BASE = run("bzar")


def statuses(result):
    return {e["piece"]: e["status"] for e in result["journal"]}


class TestStructure(unittest.TestCase):
    def test_42_pieces_uniques(self):
        ids = [fn.__name__ for fn in PIECES_V3]
        self.assertEqual(len(ids), 42)
        self.assertEqual(len(set(ids)), 42)
        self.assertEqual(sorted(ids), sorted(BY_ID))

    def test_40_depots_plus_2_pieces_bzar(self):
        depots = {s.provenance for s in SPECS}
        self.assertEqual(len(depots), 41)  # 40 dépôts + Bzar
        self.assertIn("Bzar", depots)

    def test_cles_de_sortie_uniques_et_couvertes(self):
        produites = [k for s in SPECS for k in s.provides if k != "scellement"]
        self.assertEqual(len(produites), len(set(produites)), "deux pièces écrivent la même clé")
        self.assertEqual(sorted(produites), sorted(PIECES_CLES))

    def test_ordre_des_consommateurs(self):
        niveaux = BASE["stats"]["niveaux"]
        pos = {pid: i for i, niv in enumerate(niveaux) for pid in niv}
        for consommateur in ("v3_clip_preuve", "v3_compta", "v3_crawler"):
            for req in BY_ID[consommateur].requires:
                producteur = next(s.id for s in SPECS if req in s.provides)
                self.assertLess(pos[producteur], pos[consommateur], (producteur, consommateur))
        self.assertEqual(niveaux[-1], ["v3_scellement"])
        self.assertEqual(niveaux[-2], ["v3_quitus"])
        self.assertEqual(sorted(BY_ID["v3_scellement"].reads_required), sorted(PIECES_CLES))
        self.assertEqual(len(BY_ID["v3_quitus"].reads_required), len(PIECES_CLES) - 2)

    def test_aucun_cycle_ni_conflit(self):
        self.assertEqual(BASE["stats"]["aretes_cassees"], [])
        self.assertEqual(BASE["stats"]["conflits"], [])


class TestObjetComplet(unittest.TestCase):
    def test_toutes_les_pieces_ok(self):
        st = BASE["stats"]
        self.assertEqual((st["total"], st["ok"], st["error"], st["skipped"]), (42, 42, 0, 0),
                         [(e["piece"], e["status"], e["detail"]) for e in BASE["journal"] if e["status"] != "ok"])

    def test_journal_valide_par_verificateur_independant(self):
        v = verify_journal(BASE)
        self.assertTrue(v["valide"], v["erreurs"])
        self.assertEqual(v["pieces"], 42)
        self.assertEqual(v["fingerprint"], BASE["fingerprint"])

    def test_scellement_complet(self):
        sc = BASE["state"]["scellement"]
        self.assertEqual(sc["sorties_presentes"], 41)
        self.assertEqual(sc["manquantes"], [])
        attendu = hashlib.sha256(json.dumps({k: BASE["state"][k] for k in sorted(PIECES_CLES)},
                                            sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()
        self.assertEqual(sc["empreinte_assemblage"], attendu)

    def test_etat_json_strict(self):
        canon(BASE["state"])

    def test_journal_chaine(self):
        prev = BASE["journal"][0]["prev"]
        for e in BASE["journal"]:
            self.assertEqual(e["prev"], prev)
            prev = e["chain"]
        self.assertEqual(prev, BASE["fingerprint"])


# Propriétés sémantiques propres à chaque technologie : la pièce ne doit pas
# seulement « tourner », elle doit produire le résultat que sa technologie garantit.
def _rail_ok(v):
    from decimal import Decimal
    lignes = v["plan"].split("accrual_lines=")[1].split("), linear")[0]
    montants = re.findall(r"Decimal\('([0-9.]+)'\)", lignes)
    total = sum(Decimal(x) for x in montants)
    attendu = Decimal(v["montant"]) * Decimal(v["taux"]) * v["ventes"]
    return len(montants) == v["ventes"] and abs(total - attendu) < Decimal("0.0001")


PROPRIETES = {
    "socle": lambda v: v["sha256"] == hashlib.sha256(b"bzar").hexdigest(),
    "rare_pow": lambda v: v["preuve"].startswith("0" * (v["bits_zero"] // 4)) and v["bits_zero"] >= 20,
    "sat": lambda v: v["statut"] == "SAT" and v["verifie"] is True,
    "origen": lambda v: v["statut"] == "COUNTEREXAMPLE_FOUND" and v["verification_code"] == 0,
    "univers_prive": lambda v: v["courriels_restants"] == 0 and "@" not in v["texte_nettoye"],
    "animot_moments": lambda v: len(v["moments"]) == 3,
    "anth_sitemap": lambda v: len(v["pages"]) == 3,
    "comptoir_adresses": lambda v: v[0]["valide"] is True and v[2]["valide"] is False and v[3]["valide"] is False,
    "oeil_anomalies": lambda v: (v["defaut_injecte"] and v["statut"] == "CANDIDATE_ANOMALY" and v["candidats"] >= 1)
                       or (not v["defaut_injecte"] and v["statut"] == "ABSTAIN_NO_CANDIDATE" and v["candidats"] == 0),
    "syntrop_registre": lambda v: v["valide"] and v["alteration_detectee"] and v["entrees"] == 21,
    "novarys_preuves": lambda v: v["chaine_valide"] and v["entrees"] == 41 and v["erreurs"] == [],
    "counterlight": lambda v: v["candidats"] == 3 and v["empreinte_recalculee_identique"] and len(v["empreinte_rapport"]) == 64,
    "alll_delta": lambda v: v["ecart_centimes"] == -79,
    "rail_commission": _rail_ok,
    "solana_ic": lambda v: v["n"] == 40 and v["ic95"][0] <= v["moyenne"] <= v["ic95"][1],
    "ref_robots": lambda v: "User-agent" in v["robots_txt"] and v["lignes"] > 0,
    "cantique_registre": lambda v: v["code"] == 0 and v["entrees"] == 158 and v["resultat"].startswith("OK"),
    "hive_registre": lambda v: v["chaine_valide"] and v["modification_refusee"] and v["chaine_intacte_apres"],
    "bot_temoin": lambda v: v["tirage"]["tire"] in v["tirage"]["eligibles"] and v["juge"]["etat"] in ("EN COURS", "CLOS"),
    "mcp_transparence": lambda v: v["inclusion_valide"] and v["fausse_feuille_rejetee"] and v["coherence_valide"],
    "clip_edl": lambda v: v["clips"] == 3 and v["edl"].startswith("TITLE:"),
    "sovereign_argent": lambda v: v["centimes"][1] == 13 and all(isinstance(c, int) for c in v["centimes"]),
    "toon_continuite": lambda v: v["identiques"] and v["faits_lus"] == v["faits_ecrits"] == 3,
    "arg_pdf": lambda v: v["nombre"] == len(v["fichiers"]) > 0 and all(f["pdf"] for f in v["fichiers"]),
    "knolo_image": lambda v: v["valide"] and v["alteration_rejetee"] and v["state_root"].startswith("sha256-"),
    "paie_periode": lambda v: v["chaine_valide"] and v["falsification_detectee"],
    "paie_bulletin": lambda v: v["brut_centimes"] == round(v["mensuel"] * 100),
    "compta_bilan": lambda v: v["caHT"] == v["encaisse"] and isinstance(v["caHT"], int),
    "crawler_robots": lambda v: set(v["verdicts"]) == {"GPTBot", "ClaudeBot", "Googlebot"},
    "runway": lambda v: v["state"] == "complete" and int(v["runwayDaysTenths"]) > 0,
    "all_expression": lambda v: v["valeurs"] == [v["valeurs"][0] * (i + 1) for i in range(5)],
    "a_bilan": lambda v: v["lignes_journal"] == v["enregistrements"] > 0,
    "un_cholesky": lambda v: v["definie_positive"] and v["residu_max"] < 1e-9,
    "jeun_sync": lambda v: v["urls"][0]["platform"] == "twitch" and v["duree"] == 9000,
    "tr_controle": lambda v: v["copies_retirees"] == 1 and v["montants_corriges"] == 1,
    "aura_simulation": lambda v: v["stats"]["min"] <= v["stats"]["p50"] <= v["stats"]["max"],
    "trapdoor_x509": lambda v: v["cle_publique"]["family"] == "RSA" and v["cle_publique"]["bits"] == 2048,
    "logiciel_csv": lambda v: len(v["items"]) >= 3,
    "prisme_glb": lambda v: v["validation"]["ok"] and v["alteration_rejetee"] and v["vide_refuse"] and v["octets"] == 1968,
    "quitus_attest": lambda v: v["valide"] and v["falsification_rejetee"] and v["sans_ancre_rejete"],
    "fanalqa": lambda v: v["cas"] == 2 and v["baseline"]["status"] == "PASS" and v["regression"]["status"] == "FAIL"
                         and v["comparaison"]["status"] == "REGRESSION",
    "scellement": lambda v: v["sorties_presentes"] == v["sorties_attendues"] == 41,
}


def _test_piece(cle):
    def test(self):
        producteur = next(s for s in SPECS if cle in s.provides)
        r = run("bzar", piece_ids=None)
        self.assertEqual(statuses(r)[producteur.id], "ok")
        self.assertIn(cle, r["state"])
        self.assertTrue(PROPRIETES[cle](r["state"][cle]), canon(r["state"][cle])[:400])
    return test


class TestChaquePiece(unittest.TestCase):
    """Un test par pièce : elle s'exécute et sa propriété sémantique tient."""


for _cle in PIECES_CLES + ["scellement"]:
    setattr(TestChaquePiece, "test_" + _cle, _test_piece(_cle))


class TestDeterminisme(unittest.TestCase):
    def test_deux_executions_identiques(self):
        a, b = run("bzar"), run("bzar")
        self.assertEqual(a["fingerprint"], b["fingerprint"])
        self.assertEqual(canon(a["state"]), canon(b["state"]))
        self.assertEqual(canon(a["journal"]), canon(b["journal"]))

    def test_parallele_egale_sequentiel(self):
        a, b = run("bzar", parallel=True), run("bzar", parallel=False)
        self.assertEqual(a["fingerprint"], b["fingerprint"])
        self.assertEqual(canon(a["journal"]), canon(b["journal"]))
        self.assertEqual(canon(a["state"]), canon(b["state"]))

    def test_nombre_de_fils_sans_effet(self):
        a, b = run("bzar", workers=1), run("bzar", workers=16)
        self.assertEqual(a["fingerprint"], b["fingerprint"])

    def test_graine_de_hachage_python_sans_effet(self):
        code = ("import sys, json; sys.path.insert(0, %r)\n"
                "from bzar.v3.contracts_v3 import build_specs_v3\n"
                "from bzar.engine import run_dag\n"
                "r = run_dag('bzar', specs=build_specs_v3())\n"
                "print(r['fingerprint'])\n") % str(ROOT)
        fps = set()
        for seed in ("0", "1", "4242"):
            env = {**os.environ, "PYTHONHASHSEED": seed, "PYTHONDONTWRITEBYTECODE": "1"}
            p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, timeout=300)
            self.assertEqual(p.returncode, 0, p.stderr[-500:])
            fps.add(p.stdout.strip().splitlines()[-1])
        self.assertEqual(fps, {BASE["fingerprint"]})

    def test_fuseau_horaire_sans_effet(self):
        code = ("import sys; sys.path.insert(0, %r)\n"
                "from bzar.v3.contracts_v3 import build_specs_v3\n"
                "from bzar.engine import run_dag\n"
                "print(run_dag('bzar', specs=build_specs_v3())['fingerprint'])\n") % str(ROOT)
        fps = set()
        for tz in ("UTC", "Pacific/Kiritimati", "America/Los_Angeles"):
            p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                               env={**os.environ, "TZ": tz, "PYTHONDONTWRITEBYTECODE": "1"}, timeout=300)
            self.assertEqual(p.returncode, 0, p.stderr[-500:])
            fps.add(p.stdout.strip().splitlines()[-1])
        self.assertEqual(fps, {BASE["fingerprint"]})

    def test_entrees_differentes_donnent_empreintes_differentes(self):
        fps = {run(m)["fingerprint"] for m in ("bzar", "autre", "bzar ")}
        self.assertEqual(len(fps), 3)


ENTREES_LIMITES = ["", " ", "é", "🧩✨", "a" * 10000, "\n\t", "null", "{\"json\": true}",
                   "../../etc/passwd", "'; DROP TABLE x; --", "Ω≈ç√∫˜µ", "\u202eabc"]


class TestEntreesLimites(unittest.TestCase):
    def test_entrees_limites(self):
        for mot in ENTREES_LIMITES:
            with self.subTest(mot=repr(mot)[:30]):
                r = run(mot)
                st = r["stats"]
                self.assertEqual((st["ok"], st["error"], st["skipped"]), (42, 0, 0),
                                 [(e["piece"], e["detail"]) for e in r["journal"] if e["status"] != "ok"])
                self.assertTrue(verify_journal(r)["valide"])
                canon(r["state"])

    def test_entree_non_texte(self):
        for mot in (None, 12, ["a"]):
            with self.subTest(mot=mot):
                r = run(mot)
                self.assertEqual(r["stats"]["total"], 42)
                self.assertTrue(verify_journal(r)["valide"])


# producteur en panne -> consommateurs directs sautés (jamais de faux succès)
PROPAGATION = {
    "v3_animot": {"v3_clip_preuve"},
    "v3_logiciel": {"v3_compta"},
    "v3_ref": {"v3_crawler"},
}


class TestIsolationDesPannes(unittest.TestCase):
    def test_chaque_piece_en_panne_est_isolee(self):
        for spec in SPECS:
            with self.subTest(piece=spec.id):
                r = run("bzar", fail_ids={spec.id})
                st = statuses(r)
                self.assertEqual(st[spec.id], "error")
                attendus_sautes = set(PROPAGATION.get(spec.id, set()))
                if spec.id not in ("v3_quitus", "v3_scellement", "v3_fanalqa"):
                    attendus_sautes |= {"v3_quitus", "v3_scellement"}
                elif spec.id in ("v3_quitus", "v3_fanalqa"):
                    attendus_sautes |= {"v3_scellement"}
                non_ok = {p for p, s in st.items() if s != "ok"}
                self.assertEqual(non_ok, {spec.id} | attendus_sautes)
                for p in attendus_sautes:
                    self.assertEqual(st[p], "skipped")
                self.assertTrue(verify_journal(r)["valide"])

    def test_deux_pannes_simultanees(self):
        r = run("bzar", fail_ids={"v3_animot", "v3_ref"})
        st = statuses(r)
        self.assertEqual({p for p, s in st.items() if s != "ok"},
                         {"v3_animot", "v3_ref", "v3_clip_preuve", "v3_crawler", "v3_quitus", "v3_scellement"})
        self.assertTrue(verify_journal(r)["valide"])

    def test_outil_node_absent(self):
        ancien = os.environ.get("PATH", "")
        try:
            os.environ["PATH"] = "/nonexistent"
            r = run("bzar")
        finally:
            os.environ["PATH"] = ancien
        st = statuses(r)
        erreurs = {p for p, s in st.items() if s == "error"}
        self.assertIn("v3_paie_juste", erreurs)
        self.assertIn("v3_prisme", erreurs)
        self.assertIn("v3_comptoir", erreurs)
        self.assertEqual(st["v3_socle"], "ok")
        self.assertEqual(st["v3_sat"] if "v3_sat" in st else st["v3_purpuissance"], "ok")
        self.assertEqual(st["v3_scellement"], "skipped")
        self.assertTrue(verify_journal(r)["valide"])
        self.assertEqual(run("bzar")["fingerprint"], BASE["fingerprint"])


class TestRejeu(unittest.TestCase):
    def test_rejeu_identique(self):
        r = replay("bzar", BASE["journal"], specs=SPECS)
        self.assertTrue(r["identique"], r)
        self.assertEqual(r["fingerprint_obtenu"], BASE["fingerprint"])

    def test_rejeu_autre_entree_different(self):
        r = replay("autre", BASE["journal"], specs=SPECS)
        self.assertFalse(r["identique"])

    def test_rejeu_journal_avec_panne(self):
        r0 = run("bzar", fail_ids={"v3_animot"})
        # le rejeu ré-exécute sans injection de panne : il doit signaler la différence
        r = replay("bzar", r0["journal"], specs=SPECS)
        self.assertFalse(r["identique"])


class TestJournalFalsifie(unittest.TestCase):
    def _copie(self):
        return copy.deepcopy({"journal": BASE["journal"], "fingerprint": BASE["fingerprint"]})

    def test_detail_modifie(self):
        d = self._copie()
        d["journal"][5]["detail"] += "x"
        self.assertFalse(verify_journal(d)["valide"])

    def test_statut_modifie(self):
        d = self._copie()
        i = next(i for i, e in enumerate(d["journal"]) if e["piece"] == "v3_scellement")
        d["journal"][i]["status"] = "error"
        self.assertFalse(verify_journal(d)["valide"])

    def test_delta_hash_modifie(self):
        d = self._copie()
        d["journal"][3]["delta_hash"] = "0" * 64
        self.assertFalse(verify_journal(d)["valide"])

    def test_entree_supprimee(self):
        d = self._copie()
        del d["journal"][10]
        self.assertFalse(verify_journal(d)["valide"])

    def test_ordre_inverse(self):
        d = self._copie()
        d["journal"][4], d["journal"][5] = d["journal"][5], d["journal"][4]
        self.assertFalse(verify_journal(d)["valide"])

    def test_entree_dupliquee(self):
        d = self._copie()
        d["journal"].insert(2, copy.deepcopy(d["journal"][2]))
        self.assertFalse(verify_journal(d)["valide"])

    def test_fingerprint_modifie(self):
        d = self._copie()
        d["fingerprint"] = "f" * 64
        self.assertFalse(verify_journal(d)["valide"])

    def test_journal_vide(self):
        self.assertFalse(verify_journal({"journal": [], "fingerprint": BASE["fingerprint"]})["valide"])

    def test_rechainage_complet_detecte_par_fingerprint_seulement_si_fourni(self):
        # Un attaquant qui recalcule toute la chaîne produit un journal cohérent :
        # le vérificateur contrôle la cohérence, pas l'exécution. On le documente.
        d = self._copie()
        self.assertTrue(verify_journal(d)["valide"])


class TestProvenance(unittest.TestCase):
    def setUp(self):
        self.src = json.loads((ROOT / "bzar" / "v3" / "SOURCES.json").read_text(encoding="utf-8"))

    def test_chaque_piece_a_une_source(self):
        self.assertEqual(sorted(self.src["pieces"]), sorted(BY_ID))

    def test_fichiers_vendored_intacts(self):
        listes = set()
        for pid, info in self.src["pieces"].items():
            for f in info.get("fichiers", []):
                listes.add(f["fichier"])
                p = VENDOR / f["fichier"]
                self.assertTrue(p.is_file(), f["fichier"])
                self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(), f["sha256"], f["fichier"])
                if "identique_origine" in f:
                    self.assertTrue(f["identique_origine"], f["fichier"])
        disque = {str(p.relative_to(VENDOR)) for p in VENDOR.rglob("*")
                  if p.is_file() and "target" not in p.parts and "__pycache__" not in p.parts}
        self.assertEqual(disque, listes)

    def test_licence_knolo_apache(self):
        self.assertIn("Apache License", (VENDOR / "knolo" / "LICENSE").read_text(encoding="utf-8"))
        self.assertIn("Apache-2.0", self.src["pieces"]["v3_knolo"]["licence"])

    def test_manifeste(self):
        m = manifest_v3()
        self.assertEqual(m["total"], 42)
        self.assertEqual(sum(m["langages"].values()), 42)
        self.assertTrue(all(p["source"] for p in m["pieces"]))

    def test_pas_de_cache_dans_le_depot(self):
        self.assertEqual([str(p) for p in VENDOR.rglob("__pycache__")], [])


class TestLigneDeCommande(unittest.TestCase):
    def _cli(self, *args):
        return subprocess.run([sys.executable, "-B", "-m", "bzar.v3", *args], cwd=ROOT,
                              capture_output=True, text=True, timeout=300,
                              env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})

    def test_run_verify_replay(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "run.json"
            p = self._cli("run", "bzar", "--sortie", str(out))
            self.assertEqual(p.returncode, 0, p.stderr[-500:])
            resume = json.loads(p.stdout)
            self.assertEqual(resume["ok"], 42)
            self.assertTrue(resume["journal_valide"])
            self.assertEqual(resume["fingerprint"], BASE["fingerprint"])
            self.assertEqual(self._cli("verify", str(out)).returncode, 0)
            self.assertEqual(self._cli("replay", str(out)).returncode, 0)
            data = json.loads(out.read_text(encoding="utf-8"))
            data["journal"][1]["detail"] += "!"
            out.write_text(json.dumps(data), encoding="utf-8")
            self.assertEqual(self._cli("verify", str(out)).returncode, 1)

    def test_manifest(self):
        p = self._cli("manifest")
        self.assertEqual(p.returncode, 0, p.stderr[-500:])
        self.assertEqual(json.loads(p.stdout)["total"], 42)

    def test_arguments_invalides(self):
        self.assertEqual(self._cli("verify", "/inexistant-bzar").returncode, 2)
        self.assertEqual(self._cli("inconnu").returncode, 2)


class TestPontsEnErreur(unittest.TestCase):
    def test_piece_js_inconnue(self):
        with self.assertRaises(RT.PieceErreur):
            RT.run_js({"piece": "inexistante"})

    def test_entree_js_invalide_remontee(self):
        for m in ([[-1, 0], [0, -1]], [[1, 2], [2, 1]], [[0, 0], [0, 0]]):
            r = RT.run_js({"piece": "un", "matrice": m, "second_membre": [1, 1]})
            self.assertFalse(r["definie_positive"], m)
        for m, rhs in (("x", [1]), ([[1, 2], [3, 4]], [1, 1]), ([[1, 0], [0, 1]], [1]), ([[1, float("nan")], [0, 1]], [1, 1]) ):
            with self.assertRaises(RT.PieceErreur, msg=str(m)):
                RT.run_js({"piece": "un", "matrice": m, "second_membre": rhs})
        with self.assertRaises(RT.PieceErreur):
            RT.run_js({"piece": "trapdoor_check", "der_base64": "AAAA"})

    def test_prisme_scene_vide_refusee_par_la_piece(self):
        with self.assertRaises(RT.PieceErreur):
            RT.run_js({"piece": "prisme", "points": []})


if __name__ == "__main__":
    unittest.main()

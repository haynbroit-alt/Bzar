"""Preuves BZAR v2: contrats, DAG déterministe, isolation, rejeu,
composition automatique, vérificateur indépendant, fuzz."""
import copy, json, random, string, sys, unittest
sys.path.insert(0, ".")
from bzar.contracts import build_specs, manifest_dict
from bzar.engine import run_dag, replay
from bzar.compose import validate_chain, generate_chain, evolve
from bzar.verifier import verify_journal

SPECS = build_specs()
IDS = [s.id for s in SPECS]

class TestContrats(unittest.TestCase):
    def test_85_specs_typed(self):
        self.assertEqual(len(SPECS), 85)
        self.assertEqual(len(set(IDS)), 85)
        for s in SPECS:
            self.assertTrue(s.provenance, s.id)
            self.assertTrue(s.provides, s.id)
            for k in s.provides:
                self.assertIn(k, s.output_types, s.id)
    def test_manifest_machine(self):
        m = manifest_dict()
        self.assertEqual(m["total"], 85)
        json.dumps(m)  # sérialisable
        self.assertTrue(all("requires" in p and "provides" in p for p in m["pieces"]))

class TestMoteur(unittest.TestCase):
    def test_parcours_85(self):
        r = run_dag("bzar-v2")
        self.assertEqual(len(r["journal"]), 85)
        self.assertEqual(len(r["fingerprint"]), 64)
        self.assertGreaterEqual(r["stats"]["ok"], 80)
    def test_determinisme_parallele_vs_sequentiel(self):
        a = run_dag("meme-entree", parallel=True, workers=8)
        b = run_dag("meme-entree", parallel=False)
        c = run_dag("meme-entree", parallel=True, workers=3)
        self.assertEqual(a["fingerprint"], b["fingerprint"])
        self.assertEqual(a["fingerprint"], c["fingerprint"])
    def test_isolation_panne(self):
        victime = IDS[10]
        r = run_dag("panne", fail_ids=frozenset({victime}))
        statuts = {e["piece"]: e["status"] for e in r["journal"]}
        self.assertEqual(statuts[victime], "error")
        self.assertEqual(len(r["journal"]), 85)  # l'objet n'est pas écrasé
        self.assertGreaterEqual(r["stats"]["ok"], 75)
        self.assertTrue(verify_journal(r)["valide"])
    def test_rejeu_exact(self):
        r = run_dag("rejeu")
        rep = replay("rejeu", r["journal"])
        self.assertTrue(rep["identique"])
        self.assertEqual(rep["fingerprint_obtenu"], r["fingerprint"])
    def test_sous_puzzle(self):
        sous = IDS[:12]
        r = run_dag("sous", piece_ids=sous)
        self.assertEqual([e["piece"] for e in r["journal"]], sous)

class TestVerificateur(unittest.TestCase):
    def test_journal_valide_et_falsifie(self):
        r = run_dag("verif")
        self.assertTrue(verify_journal(r)["valide"])
        faux = copy.deepcopy(r)
        faux["journal"][5]["detail"] = "mensonge"
        self.assertFalse(verify_journal(faux)["valide"])
        faux2 = copy.deepcopy(r)
        faux2["fingerprint"] = "0" * 64
        self.assertFalse(verify_journal(faux2)["valide"])

class TestComposition(unittest.TestCase):
    def test_chaine_generee_valide(self):
        for longueur in (5, 12, 30):
            chaine = generate_chain(longueur, seed=7)
            self.assertEqual(len(chaine), longueur)
            self.assertEqual(len(set(chaine)), longueur)
            self.assertTrue(validate_chain(chaine)["valide"], chaine)
    def test_chaine_invalide_detectee(self):
        v = validate_chain(["piece-inexistante"])
        self.assertFalse(v["valide"])
    def test_evolution_mesuree_deterministe(self):
        a = evolve(longueur=12, generations=20, population=30, seed=3)
        b = evolve(longueur=12, generations=20, population=30, seed=3)
        self.assertEqual(a["meilleure_chaine"], b["meilleure_chaine"])
        self.assertGreaterEqual(a["score_final"], a["score_initial"])
        self.assertTrue(validate_chain(a["meilleure_chaine"])["valide"])
    def test_chaine_composee_s_execute(self):
        chaine = generate_chain(15, seed=11)
        r = run_dag("composee", piece_ids=chaine)
        self.assertEqual(len(r["journal"]), 15)
        self.assertTrue(verify_journal(r)["valide"])

class TestFuzz(unittest.TestCase):
    def test_entrees_limites(self):
        rng = random.Random(42)
        entrees = ["", " ", "éè 🚀🧩", "x" * 5000, "\n\t\r", "{}", "null",
                   "".join(rng.choice(string.printable) for _ in range(500)),
                   "a" * 100 + "🚀" * 50]
        for e in entrees:
            r = run_dag(e)
            self.assertEqual(len(r["journal"]), 85, repr(e[:20]))
            self.assertTrue(verify_journal(r)["valide"], repr(e[:20]))
            self.assertEqual(run_dag(e)["fingerprint"], r["fingerprint"])

if __name__ == "__main__":
    unittest.main()

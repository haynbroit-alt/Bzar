import hashlib, sys, unittest
sys.path.insert(0, "bzar")
from pieces import run_puzzle, PIECES, DEPOT_PIECES, LOCAL_PIECES, piece_robots, _dpll

class TestBzar(unittest.TestCase):
    def test_comptes_exacts(self):
        self.assertEqual(len(DEPOT_PIECES), 55)
        self.assertEqual(len(LOCAL_PIECES), 30)
        self.assertEqual(len(PIECES), 85)
        noms = [p.__name__ for p in PIECES]
        self.assertEqual(len(set(noms)), 85)
    def test_parcours_complet_85(self):
        r = run_puzzle("bzar-test")
        self.assertEqual(len(r["_trace"]), 85)
        pieces_trace = [t["piece"] for t in r["_trace"]]
        self.assertEqual(len(set(pieces_trace)), 85)
        self.assertEqual(r["verdict"], "PROUVE")
        self.assertEqual(len(r["scene"]), 72)
        self.assertTrue(r["sat"]["satisfiable"])
        self.assertEqual(r["puzzle"]["total_vise"], 85)
    def test_chaque_piece_individuellement(self):
        for piece in PIECES:
            ctx = piece({"input": "test-individuel"})
            self.assertEqual(len(ctx["_trace"]), 1, piece.__name__)
            self.assertEqual(len(ctx["_chain"]), 64, piece.__name__)
            self.assertTrue(any(not k.startswith("_") and k != "input" for k in ctx), piece.__name__)
    def test_preuve_travail_verifiable(self):
        r = run_puzzle("abc")
        h = hashlib.sha256(f"abc:{r['pow']['nonce']}".encode()).hexdigest()
        self.assertEqual(h, r["pow"]["hash"])
        self.assertEqual(int(h, 16) >> (256 - r["pow"]["bits"]), 0)
    def test_deterministe(self):
        a, b = run_puzzle("meme"), run_puzzle("meme")
        self.assertEqual(a["_chain"], b["_chain"])
        self.assertNotEqual(a["_chain"], run_puzzle("autre")["_chain"])
    def test_sat_insatisfiable(self):
        self.assertIsNone(_dpll([[1], [-1]], {}))
        self.assertIsNotNone(_dpll([[1, 2], [-1]], {}))
    def test_robots(self):
        self.assertFalse(piece_robots({}, path="/prive/x")["robots"]["autorise"])
        self.assertTrue(piece_robots({}, path="/public")["robots"]["autorise"])
    def test_calculs_distincts(self):
        r = run_puzzle("calculs")
        self.assertEqual(r["compta"]["debit"], r["compta"]["credit"])
        self.assertEqual(r["rail"]["plus_court_A_D"], 4)
        self.assertEqual(r["courtage"]["commission_7pct"], "210")
        self.assertEqual(r["file1000"]["jours"], 10)
        self.assertEqual(r["sios"]["doublons"], 1)
        self.assertTrue(r["mutation"]["detectee"])
    def test_entrees_limites(self):
        for e in ["", "éè 🚀", "x" * 5000]:
            r = run_puzzle(e)
            self.assertEqual(r["verdict"], "PROUVE")
            self.assertEqual(len(r["_trace"]), 85)

if __name__ == "__main__":
    unittest.main()

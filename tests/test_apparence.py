"""L'objet decide de son apparence : preuves.

- meme entree = meme apparence (spec_hash identique)
- deux entrees = deux apparences differentes
- 85 pieces, composition de 85, journal verifie, aucune forme imposee
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "worker" / "modules"))
from apparence import generer_apparence  # noqa: E402


class TestApparence(unittest.TestCase):
    def test_meme_entree_meme_apparence(self):
        a = generer_apparence("bzar")
        b = generer_apparence("bzar")
        self.assertEqual(a["spec_hash"], b["spec_hash"])
        self.assertEqual(a["empreinte"], b["empreinte"])
        self.assertEqual(a["global"], b["global"])
        self.assertEqual(a["pieces"], b["pieces"])

    def test_deux_entrees_deux_apparences(self):
        a = generer_apparence("bzar")
        c = generer_apparence("qui")
        self.assertNotEqual(a["spec_hash"], c["spec_hash"])
        self.assertNotEqual(a["empreinte"], c["empreinte"])
        different = (
            a["global"]["fond_teinte"] != c["global"]["fond_teinte"]
            or a["pieces"][0]["teinte"] != c["pieces"][0]["teinte"]
            or a["pieces"][0]["sommets"] != c["pieces"][0]["sommets"]
        )
        self.assertTrue(different)

    def test_objet_complet(self):
        s = generer_apparence("bzar")
        self.assertEqual(len(s["pieces"]), 85)
        self.assertEqual(len(s["composition"]["chaine"]), 85)
        # Aucune forme imposee : ni forme nommee, ni topologie, ni matiere.
        for piece in s["pieces"]:
            self.assertNotIn("forme", piece)
            self.assertNotIn("matiere", piece)
            self.assertGreaterEqual(len(piece["sommets"]), 3)
        self.assertNotIn("topologie", s["global"])
        self.assertTrue(s["verification"]["valide"])
        self.assertIn("mecanisme", s["regle"])


if __name__ == "__main__":
    unittest.main()

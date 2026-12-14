import json
from pathlib import Path
import unittest
from ecosystem_contract import review_offer

class EcosystemContractTests(unittest.TestCase):
    def test_shared_golden_vectors(self):
        contract = json.loads((Path(__file__).resolve().parents[1] / "contracts" / "ecosystem-v0.1.json").read_text(encoding="utf-8"))
        for vector in contract["golden_vectors"]:
            with self.subTest(name=vector["name"]):
                self.assertEqual(review_offer(vector["offer"], frozenset(vector["supported"])), vector["expected"])

if __name__ == "__main__":
    unittest.main()

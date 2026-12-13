import unittest
from frozen_build import advisory_ids,PINS
from windows_build_evidence import CANDIDATES


class FrozenBuildGateTests(unittest.TestCase):
    def test_pins_cover_all_candidates(self):
        self.assertEqual(len(PINS),len(CANDIDATES))
        for pin in PINS:
            self.assertRegex(pin,r'^[a-f0-9]{64}$')

    def test_advisories_fail_closed(self):
        with self.assertRaises(ValueError): advisory_ids({})
        self.assertEqual(advisory_ids({'vulnerabilities':[{'id':'fixture','withdrawn':None}]}),['fixture'])
        self.assertEqual(advisory_ids({'vulnerabilities':[{'id':'fixture','withdrawn':'2020-01-01'}]}),[])

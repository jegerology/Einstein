import hashlib
import json
import subprocess
import sys
import unittest

from einstein import preview, update_plan

source = {"library":"lib","item":"ITEM1","attachment":"ATT1","page":12}
installed = {"id":"adapter","version":"1.0.0","host_api":1,"platform":"windows-x64"}
candidate = {**installed,"version":"1.1.0","repository":"owner/releases","sha256":"a"*64}
pins = {"adapter/windows-x64/1.1.0":{"repository":"owner/releases","sha256":"a"*64}}


class Core(unittest.TestCase):
    def test_preview_digest(self):
        r = preview({"protocol":1,"source":source,"text":"合成 😀"})
        self.assertEqual(r["sha256"], hashlib.sha256("合成 😀".encode()).hexdigest())
        self.assertNotIn("text",r)

    def test_reject_unknown_fields(self):
        with self.assertRaises(ValueError):
            preview({"protocol":1,"source":source,"text":"x","destination":"https://example.org"})

    def test_reject_paths_and_oversize(self):
        with self.assertRaises(ValueError):
            preview({"protocol":1,"source":{**source,"item":"../notes"},"text":"x"})
        with self.assertRaises(ValueError):
            preview({"protocol":1,"source":source,"text":"字"*6000})

    def test_compatible_pinned_plan_only(self):
        self.assertEqual(update_plan(installed,[candidate],pins)["status"],"review-required")
        self.assertIsNone(update_plan(installed,[candidate],{})["candidate"])
        self.assertIsNone(update_plan(installed,[{**candidate,"host_api":2}],pins)["candidate"])
        self.assertIsNone(update_plan(installed,[{**candidate,"version":"0.9.0"}],pins)["candidate"])
        self.assertIsNone(update_plan(installed,[{**candidate,"sha256":"b"*64}],pins)["candidate"])
        with self.assertRaises(ValueError):
            update_plan(installed,[candidate,candidate],pins)

    def test_duplicate_and_bad_cli_do_not_echo_input(self):
        r = subprocess.run([sys.executable,"einstein.py","preview"],
                           input='{"secret":"private","secret":"another"}',text=True,capture_output=True)
        self.assertEqual(r.returncode,2)
        self.assertNotIn("private",r.stderr)

    def test_cli_capabilities_disables_side_effects(self):
        r = json.loads(subprocess.check_output([sys.executable,"einstein.py","capabilities"]))
        self.assertEqual([key for key, value in r["capabilities"].items() if value],["exchange.preview"])

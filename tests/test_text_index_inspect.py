import tempfile
from pathlib import Path
import unittest
import text_index


class IndexInspectionTests(unittest.TestCase):
    def test_empty_inspection_does_not_initialize(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp).resolve()
            self.assertEqual(text_index.inspect(p)['status'],'uninitialized')
            self.assertEqual(list(p.iterdir()),[])
            text_index.initialize(p,confirmed=True)
            self.assertEqual(text_index.inspect(p),{'status':'available','revision':0,'documents':0})

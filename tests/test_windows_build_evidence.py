import io
import unittest
import zipfile
from windows_build_evidence import select,wheel_metadata


class EvidenceTests(unittest.TestCase):
    def test_fixed_non_yanked_wheel(self):
        entry={'filename':'fixture.whl','packagetype':'bdist_wheel','size':10,'yanked':False,'digests':{'sha256':'a'*64}}
        metadata={'info':{'name':'fixture','version':'1.0'},'urls':[entry]}
        self.assertEqual(select(metadata,'fixture','1.0','fixture.whl'),entry)
        entry['yanked']=True
        with self.assertRaises(ValueError): select(metadata,'fixture','1.0','fixture.whl')

    def test_metadata_only_no_extraction(self):
        f=io.BytesIO()
        with zipfile.ZipFile(f,'w') as z:
            z.writestr('fixture-1.0.dist-info/METADATA','Metadata-Version: 2.1\nName: fixture\nVersion: 1.0\nRequires-Dist: other>=1\nLicense: MIT\n')
            z.writestr('fixture-1.0.dist-info/LICENSE','synthetic')
        r=wheel_metadata(f.getvalue(),'fixture','1.0')
        self.assertEqual(r['requires_dist'],['other>=1'])
        self.assertEqual(len(r['license_files']),1)
        with self.assertRaises(ValueError): wheel_metadata(f.getvalue(),'fixture','2.0')

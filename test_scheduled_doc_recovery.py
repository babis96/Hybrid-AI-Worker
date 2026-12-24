import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import scheduled_doc as s

class Store:
    def __init__(self):
        self.raw=''
    def read(self,key): return self.raw,'rev'
    def pending(self): return self.raw
    def write(self,key,rev,requests):
        self.raw=requests[0]['insertText']['text']

class RecoveryTests(unittest.TestCase):
    def test_recovery_and_conflict(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            row={'root':d,'commit':'test','cp':{'id':'CP-test','path':'a.py','test':'test_a.py','objective':'repair'}}
            store=Store()
            with patch.object(s,'inventory',return_value={'a.py':b'x=1','test_a.py':b'assert True'}), patch.object(s,'private_read',side_effect=lambda f:f.read_text()), patch.object(s,'private_write',side_effect=lambda f,v:f.write_text(v)):
                a=s.publish(store,p,row)
                arm=p/'scheduled-doc-arm.json'
                self.assertEqual(json.loads(store.raw)['nonce'],a['nonce'])
                arm.unlink()
                self.assertEqual(s.publish(store,p,row),a)
                self.assertEqual(json.loads(arm.read_text()),a)
                arm.unlink()
                store.raw=json.dumps(dict(json.loads(store.raw),source='tampered'))
                with self.assertRaises(ValueError): s.publish(store,p,row)
                self.assertFalse(arm.exists())

if __name__=='__main__': unittest.main()

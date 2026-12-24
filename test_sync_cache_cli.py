import unittest,tempfile,json,sys
from pathlib import Path
from unittest.mock import patch,Mock
from project_sync_cache import SyncCache
from qa_manifest_cli import main
from test_qa_master_import import RAW

class SyncIntegration(unittest.TestCase):
    def test_cache(self):
        now=[0]; reader=Mock(side_effect=['{}',OSError(), '{"schema":1}'])
        c=SyncCache(reader,lambda:now[0])
        args=('repo','pin','path','key')
        self.assertEqual(c.read(*args),'{}')
        now[0]=299
        self.assertEqual(c.read(*args),'{}')
        now[0]=300
        self.assertIsNone(c.read(*args))
        now[0]=329
        self.assertIsNone(c.read(*args))
        self.assertEqual(reader.call_count,2)
        now[0]=330
        self.assertEqual(c.read(*args),'{"schema":1}')
    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            for name,value in [('items','[]'),('approvals','{}')]:
                f=p/name; f.write_text(value); f.chmod(0o600)
            out=p/'WORKER_TASKS.json'
            with patch('qa_manifest_cli.read_pinned',return_value=RAW),patch.object(sys,'argv',['cli','a'*40,str(p/'items'),str(p/'approvals'),str(out)]):
                main()
                self.assertEqual(json.loads(out.read_text()),{'schema':1,'tasks':[]})
                self.assertEqual(out.stat().st_mode&0o777,0o600)
                with self.assertRaises(FileExistsError): main()

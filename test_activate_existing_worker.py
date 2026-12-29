import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import activate_existing_worker as a

ORIGINAL = "\"\"\"One-shot synthetic mailbox transport. OAuth dependencies loaded only on demand.\"\"\"\nimport os,json,stat\nfrom pathlib import Path\nfrom ledger import Ledger\nfrom bridge import ingest\nSCOPE='https://www.googleapis.com/auth/drive.file'\ndef private_dir():\n    p=Path.home()/'.config'/'hybrid-worker'\n    p.mkdir(mode=0o700,parents=True,exist_ok=True)\n    if p.is_symlink() or p.stat().st_uid!=getattr(os,getuid,lambda:None)() or stat.S_IMODE(p.stat().st_mode)!=0o700:\n        raise ValueError('unsafe config directory')\n    return p\ndef private_read(p):\n    fd=os.open(p,os.O_RDONLY|getattr(os,O_NOFOLLOW,0))\n    with os.fdopen(fd,'r') as f:\n        s=os.fstat(f.fileno())\n        if not stat.S_ISREG(s.st_mode) or s.st_uid!=getattr(os,getuid,lambda:None)() or s.st_mode&0o077:\n            raise ValueError('unsafe credential file')\n        return f.read(65537)\ndef private_write(p,value):\n    import tempfile\n    fd,name=tempfile.mkstemp(dir=p.parent)\n    try:\n        with os.fdopen(fd,'w') as f:\n            f.write(value); f.flush(); os.fsync(f.fileno())\n        os.replace(name,p)\n    finally:\n        if os.path.exists(name): os.unlink(name)\ndef service():\n    from google.oauth2.credentials import Credentials\n    from google_auth_oauthlib.flow import InstalledAppFlow\n    from google.auth.transport.requests import Request\n    from googleapiclient.discovery import build\n    p=private_dir(); token=p/'token.json'\n    if token.exists():\n        c=Credentials.from_authorized_user_info(json.loads(private_read(token)),[SCOPE])\n        if not c.valid:\n            c.refresh(Request())\n    else:\n        flow=InstalledAppFlow.from_client_config(json.loads(private_read(p/'client.json')),[SCOPE])\n        c=flow.run_local_server(host='127.0.0.1',port=0,open_browser=False)\n    if set(c.granted_scopes or c.scopes or [])!={SCOPE}: raise ValueError('unexpected scopes')\n    private_write(token,c.to_json())\n    return build('drive','v3',credentials=c,cache_discovery=False)\ndef process(raw,ledger):\n    e=json.loads(raw)\n    if e.get('scope')!='synthetic': raise ValueError('synthetic only')\n    return ingest(raw,ledger=ledger)\n\ndef mailbox_create(api):\n    return api.files().create(body={'name':'Hybrid Worker synthetic mailbox','mimeType':'application/json'},fields='id').execute()['id']\n\ndef mailbox_once(api,file_id,ledger):\n    from googleapiclient.http import MediaInMemoryUpload\n    meta=api.files().get(fileId=file_id,fields='id,mimeType,size,ownedByMe,shared,trashed').execute()\n    if meta.get('mimeType')!='application/json' or not meta.get('ownedByMe') or meta.get('shared') or meta.get('trashed') or int(meta.get('size',0))>16384:\n        raise ValueError('unsafe mailbox')\n    raw=api.files().get_media(fileId=file_id).execute()\n    if len(raw)>16384: raise ValueError('mailbox too large')\n    result=process(raw.decode('utf-8'),ledger)\n    # Separate result file: never overwrite the incoming task.\n    return api.files().create(body={'name':'Hybrid Worker synthetic result','mimeType':'application/json'},media_body=MediaInMemoryUpload(result.encode(),mimetype='application/json'),fields='id').execute()['id']\n"

class ActivationTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.home = Path(self.d.name)
        self.env = patch.dict(os.environ, {"HOME": str(self.home)})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.root = self.home / "engine"
        self.root.mkdir()
        (self.root / "orchestrator_service.py").write_text("")
        (self.root / "oauth_transport.py").write_text(ORIGINAL)
        self.cfg = self.home / ".config" / "hybrid-worker"
        self.cfg.mkdir(parents=True, mode=0o700)
        for name, value in [("service-config.json", json.dumps({"free_only": True, "billing_disabled_confirmed": True})), ("gemini.key", "synthetic")]:
            p = self.cfg / name
            p.write_text(value)
            p.chmod(0o600)
        self.unit = {"LoadState": "loaded", "ActiveState": "inactive", "MainPID": "0", "ExecStart": "{ argv[]=/usr/bin/python3 " + str(self.root / "orchestrator_service.py") + " ; }"}
        self.commands = []

    def props(self, scope):
        if not scope:
            return {"LoadState": "not-found"}
        return self.unit.copy()

    def run_command(self, args, timeout=30):
        self.commands.append(args)
        if args[0] == "git":
            return SimpleNamespace(returncode=0, stdout="fix/test\n")
        if "start" in args or "restart" in args:
            self.unit.update(ActiveState="active", MainPID="123")
        return SimpleNamespace(returncode=0, stdout="")

    def test_activation_and_repair(self):
        with patch.object(a, "properties", side_effect=self.props), patch.object(a, "run", side_effect=self.run_command):
            a.main()
        self.assertIn(["systemctl", "--user", "start", a.UNIT], self.commands)
        self.assertTrue((self.root / "oauth_transport.py.before-worker-activation.bak").exists())
        a.check_helpers((self.root / "oauth_transport.py").read_text())

    def test_billing_guard(self):
        (self.cfg / "service-config.json").write_text('{"free_only":true,"billing_disabled_confirmed":false}')
        with patch.object(a, "properties", side_effect=self.props), patch.object(a, "run", side_effect=self.run_command):
            with self.assertRaisesRegex(ValueError, "free-only"):
                a.main()
        self.assertEqual(self.commands, [])

    def test_main_not_modified(self):
        with patch.object(a, "run", return_value=SimpleNamespace(returncode=0, stdout="main\n")):
            with self.assertRaisesRegex(ValueError, "default"):
                a.repair(self.root)
        self.assertEqual((self.root / "oauth_transport.py").read_text(), ORIGINAL)

    def test_missing_unit(self):
        with patch.object(a, "properties", return_value={"LoadState": "not-found"}):
            with self.assertRaisesRegex(ValueError, "installed"):
                a.main()

if __name__ == "__main__":
    unittest.main()

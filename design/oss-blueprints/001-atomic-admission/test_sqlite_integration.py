import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from candidate import dispatch_once, AdmissionDenied
from free_ai_registry import ProviderQuota

class SQLiteIntegration(unittest.TestCase):
    def test_real_reservation_and_exhaustion(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"ledger.db"
            registry=Path(d)/"registry.json"
            registry.write_text(json.dumps({"schema_version":1,"default_policy":"deny","providers":[{"id":"groq","source":"https://example.invalid","enabled":True,"quota_hint":1,"unit":"requests/day","verification":"verified_free","authorized_paid":False}]}))
            quota=ProviderQuota(db,registry)
            transport=Mock(return_value="ok")
            self.assertEqual(dispatch_once(db,quota,"groq","a",transport,daily_limit=48,token_bound=100),"ok")
            for identity in ("a","b"):
                with self.assertRaises(AdmissionDenied):
                    dispatch_once(db,quota,"groq",identity,transport,daily_limit=48,token_bound=100)
            transport.assert_called_once()
            with sqlite3.connect(db) as c:
                for table in ("ai22","api_rate","free_reservations"):
                    self.assertEqual(c.execute("SELECT COUNT(*) FROM "+table).fetchone()[0],1)

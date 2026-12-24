import unittest
from unittest.mock import Mock, patch
from candidate import dispatch_once, AdmissionDenied

class AdmissionTests(unittest.TestCase):
    def test_denial(self):
        transport = Mock()
        with patch("candidate.reserve", return_value=False):
            with self.assertRaises(AdmissionDenied):
                dispatch_once("db", object(), "groq", "a", transport, daily_limit=48, token_bound=100)
        transport.assert_not_called()

    def test_success(self):
        transport = Mock(return_value="ok")
        with patch("candidate.reserve", return_value=True) as reserve:
            self.assertEqual(dispatch_once("db", object(), "groq", "a", transport, daily_limit=48, token_bound=100), "ok")
        reserve.assert_called_once()
        transport.assert_called_once()

    def test_ledger_failure(self):
        transport = Mock()
        with patch("candidate.reserve", side_effect=OSError):
            with self.assertRaises(AdmissionDenied):
                dispatch_once("db", object(), "groq", "a", transport, daily_limit=48, token_bound=100)
        transport.assert_not_called()

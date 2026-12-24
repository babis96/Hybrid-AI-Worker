import json
import tempfile
import unittest
import urllib.error
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
import gemini_transport as gt
from gemini_transport import generate

class GeminiTransportTests(unittest.TestCase):
    def response(self, opener, finish='STOP'):
        response = opener.return_value.open.return_value.__enter__.return_value
        response.read.return_value = json.dumps({
            'candidates': [{
                'finishReason': finish,
                'content': {'parts': [{'text': 'hidden', 'thought': True}, {'text': '{"test:list":"playwright test --list"}'}]}
            }]
        }).encode()

    @patch('gemini_transport.urllib.request.build_opener')
    def test_request(self, opener):
        self.response(opener)
        self.assertEqual(json.loads(generate('synthetic prompt', 'fake-key', free_confirmed=True)), {'test:list': 'playwright test --list'})
        call = opener.return_value.open
        call.assert_called_once()
        req = call.call_args.args[0]
        self.assertEqual(req.get_method(), 'POST')
        self.assertEqual(req.full_url, 'https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-lite:generateContent')
        self.assertEqual(req.get_header('X-goog-api-key'), 'fake-key')
        self.assertNotIn('fake-key', req.full_url)
        cfg = json.loads(req.data)['generationConfig']
        self.assertEqual(cfg['maxOutputTokens'], 2048)
        self.assertEqual(cfg['responseMimeType'], 'application/json')
        self.assertEqual(cfg['responseSchema']['required'], ['test:list'])
        self.assertEqual(cfg['responseSchema']['properties'], {'test:list': {'type': 'STRING'}})
        self.assertEqual(call.call_args.kwargs['timeout'], 90)

    @patch('gemini_transport.urllib.request.build_opener')
    def test_incomplete(self, opener):
        self.response(opener, 'MAX_TOKENS')
        with self.assertRaises(ValueError):
            generate('prompt', 'fake', free_confirmed=True)

    @patch('gemini_transport.urllib.request.build_opener')
    def test_no_retry(self, opener):
        opener.return_value.open.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            generate('prompt', 'fake', free_confirmed=True)
        opener.return_value.open.assert_called_once()

    @patch('gemini_transport.urllib.request.build_opener')
    def test_oversize(self, opener):
        opener.return_value.open.return_value.__enter__.return_value.read.return_value = b'x' * 65537
        with self.assertRaises(ValueError):
            generate('prompt', 'fake', free_confirmed=True)

    @patch('gemini_transport.urllib.request.build_opener')
    def test_custom_schema_and_tokens(self, opener):
        self.response(opener)
        schema = {'type': 'OBJECT', 'properties': {'ok': {'type': 'BOOLEAN'}}, 'required': ['ok']}
        generate('prompt', 'fake-key', free_confirmed=True, max_output_tokens=512, response_schema=schema)
        cfg = json.loads(opener.return_value.open.call_args.args[0].data)['generationConfig']
        self.assertEqual(cfg['maxOutputTokens'], 512)
        self.assertEqual(cfg['responseSchema'], schema)

    @patch('gemini_transport.urllib.request.build_opener')
    def test_http_error(self, opener):
        err = urllib.error.HTTPError(gt.MODEL_ENDPOINT, 429, 'Too Many Requests', {}, BytesIO(b'rate'))
        opener.return_value.open.side_effect = err
        with self.assertRaises(RuntimeError) as ctx:
            generate('prompt', 'fake-key', free_confirmed=True)
        self.assertIn('429', str(ctx.exception))

    @patch('gemini_transport.urllib.request.build_opener')
    def test_budget_quota_hook(self, opener):
        self.response(opener)
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / 'budget.db'
            out = generate('prompt', 'fake-key', free_confirmed=True, budget_db=db, budget_identity='g1', token_bound=100)
            self.assertIn('test:list', out)
            with patch.object(gt, 'reserve', return_value=False):
                with self.assertRaises(RuntimeError):
                    generate('prompt', 'fake-key', free_confirmed=True, budget_db=db, budget_identity='g2', token_bound=100)
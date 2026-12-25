
import unittest
from real_dispatch import failure_class

CASES = [[{'status': 'PASS'}, 'passed'], [{'status': 'SKIP'}, 'unknown'], [{'status': 'FAIL', 'exit_code': 1}, 'assertion_failure'], [{'status': 'FAIL', 'exit_code': True}, 'infrastructure_or_unknown'], [{'status': 'FAIL', 'exit_code': 1.0}, 'infrastructure_or_unknown'], [{'status': 'FAIL', 'exit_code': 2}, 'infrastructure_or_unknown'], [{'status': 'FAIL', 'checks': {}, 'exit_code': 1}, 'infrastructure_or_unknown'], [{'status': 'FAIL', 'checks': {'a': {'status': 'FAIL', 'exit_code': 1}}}, 'assertion_failure'], [{'status': 'FAIL', 'checks': {'a': {'status': 'FAIL', 'exit_code': True}}}, 'infrastructure_or_unknown'], [{'status': 'FAIL', 'checks': {'a': {'status': 'FAIL', 'exit_code': 1}, 'b': None}}, 'infrastructure_or_unknown'], [{'status': 'FAIL', 'checks': {'a': {'status': 'FAIL', 'exit_code': 1}, 'b': {'status': 'SKIP'}}}, 'infrastructure_or_unknown'], [{'status': 'FAIL', 'checks': {'a': {'status': 'FAIL', 'exit_code': 1}, 'b': {'status': 'PASS', 'exit_code': 0}}}, 'assertion_failure'], [{'status': 'FAIL', 'checks': {'a': {'status': 'FAIL', 'exit_code': 1}, 'b': {'status': 'PASS', 'exit_code': True}}}, 'infrastructure_or_unknown'], [{'status': 'FAIL', 'checks': {'a': {'status': 'PASS', 'exit_code': 0}}}, 'infrastructure_or_unknown']]

# Additional candidate-only acceptance cases are kept separate from baseline tests.
CANDIDATE_CASES = [[{'status':'FAIL','checks':None,'exit_code':1},'infrastructure_or_unknown'],[{'status':'FAIL','checks':[],'exit_code':1},'infrastructure_or_unknown'],[{'status':'FAIL','checks':'bad','exit_code':1},'infrastructure_or_unknown']]

class Live001Acceptance(unittest.TestCase):
    pass

def make_test(value, expected):
    def test(self):
        self.assertEqual(failure_class(value), expected)
    return test

for index, (value, expected) in enumerate(CASES, 1):
    setattr(
        Live001Acceptance,
        f"test_acceptance_{index:02d}",
        make_test(value, expected)
    )

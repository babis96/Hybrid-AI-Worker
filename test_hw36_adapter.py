import unittest,json,hashlib
from hw36_adapter import validate,evaluate,PATH
class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.source='if(body.byteLength>remaining){remaining=0;'
        self.t=dict(task_id='HW36-1',nonce='PRIVATE036',revision=1,commit='a'*40,path=PATH,source_sha256=hashlib.sha256(self.source.encode()).hexdigest(),source=self.source)
        self.p={k:v for k,v in self.t.items() if k!='source'}
        self.p.update(before=self.source,after=self.source+'stopped=true;')
    def raw(self): return 'HW36_PROPOSAL:'+json.dumps(self.p)
    def test_valid(self): self.assertEqual(validate(self.t,self.raw()),self.p['after'].encode())
    def test_wrong_hash(self):
        self.p['source_sha256']='0'*64
        with self.assertRaises(ValueError): validate(self.t,self.raw())
    def test_wrong_path(self):
        self.p['path']='package.json'
        with self.assertRaises(ValueError): validate(self.t,self.raw())
    def test_wrong_edit(self):
        self.p['after']='arbitrary'
        with self.assertRaises(ValueError): validate(self.t,self.raw())
    def test_duplicate(self):
        with self.assertRaises(ValueError): validate(self.t,self.raw()[:-1]+',"revision":1}')
    def test_reject_failed_gate(self):
        def runner(inv,checks,n):
            return dict(status='FAIL',exit_code=1,failed_assertions=['oversized response blocks subsequent empty response'])
        with self.assertRaisesRegex(ValueError,'candidate rejected'): evaluate(self.t,self.raw(),runner)

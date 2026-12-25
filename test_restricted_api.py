import unittest
from restricted_api import validate,admit,REPO,DISABLED
class RestrictedTests(unittest.TestCase):
    def config(self):
        return dict({k:False for k in DISABLED},restricted_api_only=True,free_only=True,billing_disabled_confirmed=True,repositories={REPO:'/fixture'},daily_limit=450)
    def test_config(self):
        validate(self.config())
        for k in DISABLED:
            c=self.config(); c[k]=True
            with self.assertRaises(ValueError): validate(c)
        for limit in (True,0,451):
            c=self.config(); c['daily_limit']=limit
            with self.assertRaises(ValueError): validate(c)
    def test_admission(self):
        row={'lane':'free-api','repository':REPO,'task':{'repository':REPO,'suite':'node-permission'},'approval':{'delivery':False}}
        admit(row)
        for k,v in [('lane','scheduled'),('cp',{}),('reuse',True),('repository','private/repo')]:
            with self.assertRaises(ValueError): admit(dict(row,**{k:v}))
        with self.assertRaises(ValueError): admit(dict(row,approval={'delivery':True}))

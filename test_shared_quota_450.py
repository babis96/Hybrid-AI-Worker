"""Quota regression; execution status must be established by running this file."""
import contextlib,tempfile,sqlite3,concurrent.futures
from shared_budget import reserve

def test_quota():
    with tempfile.TemporaryDirectory() as d:
        p=d+'/db'
        assert reserve(p,'first')
        assert not reserve(p,'first')
        print('PASS duplicate')
        with contextlib.closing(sqlite3.connect(p)) as c, c:
            c.execute("INSERT INTO budget VALUES(date('now'),448)")
        with concurrent.futures.ThreadPoolExecutor(16) as e:
            results=list(e.map(lambda i:reserve(p,str(i)),range(32)))
        assert sum(results)==1
        print('PASS concurrent boundary: 1/32 admitted')
        assert not reserve(p,'451',daily_limit=500)
        print('PASS 451 rejected')

if __name__=='__main__':
    test_quota()

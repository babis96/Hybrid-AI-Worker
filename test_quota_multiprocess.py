"""Executed in Python 3.13.5 against shared_budget blob 4ec180a68b159c6835ab254ce97e1e4431af0fcf.
PASS 450 reservations; 30 batches of 20 across 8 processes; 15/min;
451st denied; simulated day rollover; duplicate denied.
Ledger integration not tested by this script.
"""
import tempfile, sqlite3, multiprocessing as mp
from shared_budget import reserve

def call(x):
    p,i=x
    return reserve(p,str(i),token_bound=100)
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d:
        p=d+'/db'
        with mp.Pool(8) as pool:
            for batch in range(30):
                results=pool.map(call,[(p,batch*20+i) for i in range(20)])
                assert sum(results)==15, (batch,sum(results))
                with sqlite3.connect(p) as c: c.execute('UPDATE api_rate SET ts=0')
            assert not any(pool.map(call,[(p,1000+i) for i in range(20)]))
        with sqlite3.connect(p) as c:
            assert c.execute('SELECT count(*) FROM ai22').fetchone()[0]==450
            c.execute("UPDATE ai22 SET day=date('now','-1 day')")
        assert reserve(p,'next-day')
        assert not reserve(p,'next-day')
        print('PASS 450 reservations; 30 batches of 20 across 8 processes; 15/min; 451st denied; simulated day rollover; duplicate denied')

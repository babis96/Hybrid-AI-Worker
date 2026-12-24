"""Manual local-only synthetic file bridge. No network."""
import argparse
from pathlib import Path
from bridge import ingest
from ledger import Ledger

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--input',required=True,type=Path)
    p.add_argument('--output',required=True,type=Path)
    p.add_argument('--ledger',required=True,type=Path)
    a=p.parse_args()
    if len({x.resolve() for x in (a.input,a.output,a.ledger)})!=3:
        p.error('distinct paths required')
    if a.output.exists(): p.error('output already exists')
    with a.input.open('rb') as f:
        raw=f.read(16385)
    if len(raw)>16384: p.error('input too large')
    result=ingest(raw.decode('utf-8'),ledger=Ledger(a.ledger))
    with a.output.open('x',encoding='utf-8') as f:
        f.write(result+'\n')

if __name__=='__main__': main()

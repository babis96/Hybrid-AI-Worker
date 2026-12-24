import argparse
from pathlib import Path
from qa_live_review import review
from qa_eligibility import eligibility,write_private_new

def main():
    p=argparse.ArgumentParser()
    p.add_argument('directory',type=Path)
    a=p.parse_args()
    result=review()
    reason=eligibility(result['first_candidate'],[],None)
    print('FIRST_TASK:',result['first_candidate']['id'],reason)
    write_private_new(a.directory/'WORKER_TASKS.json',{'schema':1,'tasks':[]})
    print('MANIFEST_TASKS: 0 (no approved eligible tasks)')
if __name__=='__main__': main()

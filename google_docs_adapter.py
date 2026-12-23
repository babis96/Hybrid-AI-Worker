"""Private, one-shot, synthetic-only Google Docs queue."""
import json, fcntl
from oauth_transport import private_dir, private_read, service
from ledger import Ledger
from docs_cycle import document_cycle

class DocsStore:
    def __init__(self, docs, ids):
        if set(ids)!= {'pending','inbox','log'} or len(set(ids.values()))!=3:
            raise ValueError('distinct configured documents required')
        self.docs=docs; self.ids=ids
    def read(self, channel):
        d=self.docs.documents().get(documentId=self.ids[channel]).execute()
        if not d.get('revisionId'): raise ValueError('missing revision')
        parts=[]
        for p in d['body']['content']:
            if 'paragraph' not in p: 
                if 'sectionBreak' in p: continue
                raise ValueError('plain text document required')
            for e in p['paragraph']['elements']:
                if 'textRun' not in e: raise ValueError('plain text required')
                parts.append(e['textRun']['content'])
        return ''.join(parts),d['revisionId']
    def write(self,channel,rev,requests):
        self.docs.documents().batchUpdate(documentId=self.ids[channel],body={'writeControl':{'requiredRevisionId':rev},'requests':requests}).execute(num_retries=0)
    def pending(self):
        raw,_=self.read('pending')
        return raw.rstrip('\n') or None
    def ensure_line(self,channel,marker,line):
        if '\n' in line or '\r' in line: raise ValueError('single line required')
        raw,rev=self.read(channel)
        matches=[s for s in raw.splitlines() if s.startswith(marker+' ')]
        if matches:
            if matches!=[line]: raise ValueError('result conflict')
            return
        self.write(channel,rev,[{'insertText':{'endOfSegmentLocation':{},'text':'\n'+line}}])
        after,_=self.read(channel)
        if [s for s in after.splitlines() if s.startswith(marker+' ')]!=[line]:
            raise RuntimeError('write verification failed')
    def clear_if_equal(self,raw):
        current,rev=self.read('pending')
        if current.rstrip('\n')!=raw: raise ValueError('pending changed')
        end=len(current.encode('utf-16-le'))//2
        if end>1: self.write('pending',rev,[{'deleteContentRange':{'range':{'startIndex':1,'endIndex':end}}}])

def main():
    from googleapiclient.discovery import build
    p=private_dir()
    with open(p/'cycle.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        ids=json.loads(private_read(p/'docs.json'))
        drive=service()
        for i in ids.values():
            m=drive.files().get(fileId=i,fields='mimeType,ownedByMe,shared,trashed').execute()
            if m.get('mimeType')!='application/vnd.google-apps.document' or m.get('ownedByMe') is not True or m.get('shared') is not False or m.get('trashed') is not False: raise ValueError('unsafe document')
        docs=build('docs','v1',credentials=drive._http.credentials,cache_discovery=False)
        print(json.dumps(document_cycle(DocsStore(docs,ids),Ledger(p/'ledger.db'),lambda raw:None),sort_keys=True))
if __name__=='__main__': main()

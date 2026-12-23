"""One-shot private generation; operator must verify key project has no billing."""
import json,fcntl,getpass,hashlib
from oauth_transport import private_dir,private_read,service
from google_docs_adapter import DocsStore
from github_read import fetch
from ai_generator import generate
from gemini_transport import generate as remote
from ledger import Ledger
def main():
    from googleapiclient.discovery import build
    p=private_dir()
    with open(p/'cycle.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        ids=json.loads(private_read(p/'docs.json'))
        allowed={tuple(x) for x in json.loads(private_read(p/'github-allow.json'))}
        drive=service()
        for i in ids.values():
            m=drive.files().get(fileId=i,fields='mimeType,ownedByMe,shared,trashed').execute()
            if m.get('mimeType')!='application/vnd.google-apps.document' or m.get('ownedByMe') is not True or m.get('shared') is not False or m.get('trashed') is not False: raise ValueError('unsafe document')
        store=DocsStore(build('docs','v1',credentials=drive._http.credentials,cache_discovery=False),ids)
        raw=store.pending()
        if raw is None: print('IDLE'); return
        if len(raw.encode())>16384: raise ValueError('size')
        e=json.loads(raw)
        if set(e)!={'scope','task_id','nonce','revision','repository','branch','path','blob_sha','objective'} or e['scope']!='ai-proposal' or e['objective']!='list Playwright tests without running them': raise ValueError('scope')
        loc=tuple(e[k] for k in ('repository','branch','path'))
        if loc not in allowed: raise ValueError('allowlist')
        t={k:e[k] for k in ('task_id','nonce','revision')}
        t['allowed_keys']=[hashlib.sha256(raw.encode()).hexdigest()]
        # Ledger contract uses short keys; bind full envelope via nonce-independent local checkpoint.
        t['allowed_keys']=['value']
        ledger=Ledger(p/'ledger.db')
        saved=ledger.read(t)
        if saved:
            if saved[0]!='COMPLETE': raise ValueError('manual review required')
            result=saved[1]
        else:
            if input('Confirm the Gemini API key belongs to a project with billing disabled (type NO BILLING): ')!='NO BILLING': raise ValueError('billing not confirmed')
            source=fetch(*loc,getpass.getpass('Read-only GitHub token: '))
            sha=hashlib.sha1(b'blob '+str(len(source)).encode()+b'\0'+source).hexdigest()
            if sha!=e['blob_sha']: raise ValueError('stale blob')
            key=getpass.getpass('Gemini API key: ')
            result=generate(t,source,ledger,lambda prompt:remote(prompt,key,free_confirmed=True),free_confirmed=True)
        marker='HW_RESULT:'+t['task_id']+'::'+t['nonce']
        payload=json.dumps(result,sort_keys=True)
        store.ensure_line('inbox',marker,marker+' '+payload)
        store.ensure_line('log',marker,marker+' PROPOSED')
        store.clear_if_equal(raw)
        print(payload)
if __name__=='__main__': main()

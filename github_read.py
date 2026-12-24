"""Bounded GitHub GET transport; credentials remain local."""
import urllib.request,urllib.parse,json,base64,re
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
def fetch(repo,branch,path,token):
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repo) or path!='package.json' or branch.lower() in ('main','master'): raise ValueError('scope')
    url='https://api.github.com/repos/'+repo+'/contents/package.json?'+urllib.parse.urlencode({'ref':branch})
    req=urllib.request.Request(url,headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json','User-Agent':'HybridWorker'})
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=15) as response:
        data=response.read(200001)
    if len(data)>200000: raise ValueError('response size')
    obj=json.loads(data)
    if obj.get('type')!='file' or obj.get('encoding')!='base64' or obj.get('size',100001)>100000: raise ValueError('file metadata')
    raw=base64.b64decode(''.join(obj['content'].split()),validate=True)
    if len(raw)!=obj['size']: raise ValueError('size mismatch')
    return raw

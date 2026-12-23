import base64,json,re,urllib.request
from github_read import NoRedirect
class GitHubWrite:
    def __init__(self,token,allowed):
        if not token: raise ValueError('missing write credential')
        self.token=token; self.allowed=set(allowed)
    def query(self,query,variables):
        req=urllib.request.Request('https://api.github.com/graphql',data=json.dumps({'query':query,'variables':variables}).encode(),headers={'Authorization':'Bearer '+self.token,'Content-Type':'application/json','User-Agent':'HybridWorker'},method='POST')
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=30) as r: raw=r.read(1048577)
        if len(raw)>1048576: raise ValueError('response size')
        data=json.loads(raw)
        if data.get('errors'): raise ValueError('GitHub rejected request')
        return data['data']
    def repo(self,repository):
        if repository not in self.allowed or not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repository): raise ValueError('repository not allowed')
        return dict(zip(('owner','name'),repository.split('/')))
    def is_private(self,repository):
        return self.query('query($owner:String!,$name:String!){repository(owner:$owner,name:$name){isPrivate}}',self.repo(repository))['repository']['isPrivate']
    def head(self,repository,branch):
        if not re.fullmatch(r'implementation/[A-Za-z0-9_-]+',branch): raise ValueError('branch')
        return self.query('query($owner:String!,$name:String!,$ref:String!){repository(owner:$owner,name:$name){ref(qualifiedName:$ref){target{oid}}}}',{**self.repo(repository),'ref':'refs/heads/'+branch})['repository']['ref']['target']['oid']
    def compare_and_swap(self,p):
        if self.is_private(p['repository']) is not True: raise ValueError('private repository required')
        if self.head(p['repository'],p['branch'])!=p['parent']: raise ValueError('branch advanced')
        v={'branch':{'repositoryNameWithOwner':p['repository'],'branchName':p['branch']},'expectedHeadOid':p['parent'],'message':{'headline':p['message']},'fileChanges':{'additions':[{'path':k,'contents':base64.b64encode(v.encode()).decode()} for k,v in sorted(p['files'].items())]}}
        return self.query('mutation($input:CreateCommitOnBranchInput!){createCommitOnBranch(input:$input){commit{oid}}}',{'input':v})['createCommitOnBranch']['commit']['oid']
    def matches(self,p,commit):
        if not re.fullmatch(r'[0-9a-f]{40}',commit): return False
        r=self.query('query($owner:String!,$name:String!,$oid:GitObjectID!){repository(owner:$owner,name:$name){object(oid:$oid){... on Commit{messageHeadline parents(first:2){nodes{oid}}}}}}',{**self.repo(p['repository']),'oid':commit})['repository']['object']
        if not r or r['messageHeadline']!=p['message'] or r['parents']['nodes']!=[{'oid':p['parent']}]: return False
        for path,expected in p['files'].items():
            b=self.query('query($owner:String!,$name:String!,$expr:String!){repository(owner:$owner,name:$name){object(expression:$expr){... on Blob{text isTruncated}}}}',{**self.repo(p['repository']),'expr':commit+':'+path})['repository']['object']
            if not b or b['isTruncated'] or b['text']!=expected: return False
        return True

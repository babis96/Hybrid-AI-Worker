"""Single bounded Gemini request. Free-tier status must be verified externally."""
import json,urllib.request
from github_read import NoRedirect
def generate(prompt,key,*,free_confirmed=False):
    if free_confirmed is not True: raise ValueError('free tier not confirmed')
    if not key or len(prompt)>1024: raise ValueError('invalid input')
    body={'contents':[{'parts':[{'text':prompt}]}],'generationConfig':{'maxOutputTokens':2048,'responseMimeType':'application/json','responseSchema':{'type':'OBJECT','properties':{'test:list':{'type':'STRING'}},'required':['test:list']}}}
    req=urllib.request.Request('https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-lite:generateContent',data=json.dumps(body).encode(),headers={'x-goog-api-key':key,'Content-Type':'application/json'},method='POST')
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=90) as r:
        raw=r.read(65537)
    if len(raw)>65536: raise ValueError('response size')
    candidate=json.loads(raw)['candidates'][0]
    if candidate.get('finishReason')!='STOP': raise ValueError('incomplete response')
    return ''.join(p['text'] for p in candidate['content']['parts'] if not p.get('thought'))

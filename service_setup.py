import json,argparse,getpass
from pathlib import Path
from oauth_transport import private_dir,private_read,private_write
from github_write import GitHubWrite
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--confirm-free-tier',action='store_true')
    parser.add_argument('--enable-delivery',action='store_true')
    args=parser.parse_args()
    p=private_dir()
    target=p/'service-config.json'
    if target.exists():
        cfg=json.loads(private_read(target))
        if cfg.get('free_only') is not True or cfg.get('billing_disabled_confirmed') is not True: raise ValueError('unsafe existing configuration')
    else:
        if not args.confirm_free_tier: raise ValueError('explicit billing confirmation required')
        local=json.loads(private_read(p/'approval-local.json'))
        root=Path(local['checkout']).resolve()
        if not (root/'.git').exists(): raise ValueError('checkout missing')
        if not private_read(p/'gemini.key').strip(): raise ValueError('missing key')
        cfg={'free_only':True,'billing_disabled_confirmed':True,'repositories':{local['repository']:str(root)},'tasks':[]}
    if args.enable_delivery:
        keypath=p/'github-write.key'
        token=private_read(keypath).strip() if keypath.exists() else getpass.getpass('Fine-grained GitHub write token (hidden): ').strip()
        if not token.startswith('github_pat_'): raise ValueError('fine-grained token required')
        remote=GitHubWrite(token,cfg['repositories'])
        if not all(remote.is_private(repo) is True for repo in cfg['repositories']): raise ValueError('private repository required')
        private_write(keypath,token)
        cfg['github_delivery_enabled']=True
    private_write(target,json.dumps(cfg))
if __name__=='__main__':main()

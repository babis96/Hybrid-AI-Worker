import json,argparse
from pathlib import Path
from oauth_transport import private_dir,private_read,private_write
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--confirm-free-tier',action='store_true')
    args=parser.parse_args()
    p=private_dir()
    target=p/'service-config.json'
    if target.exists():
        cfg=json.loads(private_read(target))
        if cfg.get('free_only') is not True: raise ValueError('unsafe existing configuration')
        return
    if not args.confirm_free_tier: raise ValueError('explicit billing confirmation required')
    local=json.loads(private_read(p/'approval-local.json'))
    root=Path(local['checkout']).resolve()
    if not (root/'.git').exists(): raise ValueError('checkout missing')
    if not private_read(p/'gemini.key').strip(): raise ValueError('missing key')
    cfg={'free_only':True,'billing_disabled_confirmed':True,'repositories':{local['repository']:str(root)},'tasks':[]}
    private_write(target,json.dumps(cfg))
if __name__=='__main__':main()

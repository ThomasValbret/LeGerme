"""Parcours automatisés de jeu ; pas de mesures de satisfaction humaine."""
import argparse
import json
from pathlib import Path
from .game import new_game, command, digest, audit, services, invariants, DOCTRINES, body

SEEDS=('germe-2155','nacre-9','lune-17')
LABS=('1,0,0','1,0,1')

def summary(s):
    a=audit(s)
    return dict(seed=s['seed'],policy=s['doctrine'],site=s['site'],cycle=s['cycle'],stock=s['stock'],credits=s['credits'],
                modules_built=sum(m['status']=='built' for m in s['modules'].values()),
                clean_labs=sum(s['modules'][k]['status']=='built' and s['modules'][k]['dust']<=2 and k in services(s)['active'] for k in LABS),
                all_built_cycle=max((e['cycle'] for e in s['events'] if e['kind']=='built'),default=0) if all(m['status']=='built' for m in s['modules'].values()) else None,
                science=s['science'],dust=sum(m['dust'] for m in s['modules'].values()),audit=a,outcome=s['outcome'],ledger=s['ledger'],digest=digest(s))

def run():
    trace=[];s=new_game(SEEDS[0]);initial=digest(s)
    def act(kind,args=None):
        nonlocal s
        s=command(s,kind,args);assert invariants(s)
        trace.append(dict(kind=kind,args=args or {},revision=s['revision'],cycle=s['cycle'],digest=digest(s)))
    act('supply');act('launch')
    while s['phase']=='remote':act('wait')
    arrival=summary(s)
    for k in LABS:act('inspect',{'cell':k})
    act('deliver');assert s['phase']=='end' and audit(s)['all']
    reference=dict(initial_digest=initial,arrival=arrival,final=summary(s),commands=trace,events=s['events'])
    campaign=[]
    for seed in SEEDS:
        for policy in DOCTRINES:
            w=command(new_game(seed),'doctrine',{'value':policy});w=command(w,'supply');w=command(w,'launch')
            while w['phase']=='remote':w=command(w,'wait')
            campaign.append(summary(w))
    return reference,campaign

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    ref,campaign=run()
    for name,obj in [('reference_trace.json',ref),('campaign.json',campaign)]:
        (a.output/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Reference:',ref['final']['outcome'],'C'+str(ref['final']['cycle']))
    for x in campaign:print(x['seed'],x['policy'],x['modules_built'],x['clean_labs'],x['dust'],x['science'],x['stock'],x['credits'])
if __name__=='__main__':main()

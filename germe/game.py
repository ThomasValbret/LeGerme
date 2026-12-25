"""Règles de jeu v0.1. Les unités, prix, durées et seuils sont des conventions ludiques."""
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
from math import ceil
import json
import re
from .vendor import histoire, systeme
from .vendor.spatial import AXES, G, Plan3D, Cellule, Surface, add, sub, mul

ROOT = '0,0,0'
ARRIVAL, DEADLINE, LIMIT = 9, 13, 22  # cycles de cinq jours, convention de jeu
LATENCY = 2  # cycles de collecte/traitement, pas le temps de propagation lumineuse
INITIAL_STOCK, INITIAL_CREDIT = 41, 100
CATALOG = {
    'germe': dict(name='Germe / sas principal', short='GERME', material=0, credit=0, work=0, power=3, beds=0, desc='Abri de secours et alimentation initiale.'),
    'energie': dict(name='Centrale', short='ÉNERGIE', material=8, credit=12, work=3, power=7, beds=0, desc='Alimente les installations. Arrimage requis en faible pesanteur.'),
    'habitat': dict(name='Habitat', short='HABITAT', material=7, credit=10, work=3, power=-2, beds=4, desc='Quatre couchettes et récupération des travailleurs.'),
    'laboratoire': dict(name='Laboratoire', short='LABO', material=9, credit=14, work=4, power=-2, beds=0, desc='Deux postes de recherche. Les poussières gênent les travaux.'),
    'atelier': dict(name='Atelier d’extraction', short='ATELIER', material=5, credit=8, work=2, power=-1, beds=0, desc='Produit des kits depuis le gisement local, selon sa richesse.'),
    'filtre': dict(name='Filtration', short='FILTRE', material=6, credit=9, work=3, power=-1, beds=0, desc='Retire la poussière de son réseau de portes ouvertes.'),
    'salon': dict(name='Salle commune', short='SALON', material=4, credit=6, work=2, power=-1, beds=0, desc='Repos partagé et meilleure récupération morale.'),
    'passage': dict(name='Passage', short='COULOIR', material=2, credit=3, work=1, power=0, beds=0, desc='Volume libre pour distribuer les circulations ou monter un étage.'),
}
DOCTRINES = {'rapide': 'Rapide : deux unités de travail/cycle, poussières plus fortes.',
             'prudente': 'Prudente : une unité/cycle, moins de poussières.',
             'adaptative': 'Adaptative : rapide, mais protection supplémentaire dans les laboratoires.'}
CREW = [('mira','Mira Sen','cheffe de mission'),('ilya','Ilya Kovac','scientifique'),
        ('nao','Nao Silva','scientifique'),('ines','Inès Park','technicienne')]

class Refusal(ValueError):
    pass

def canonical(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)

def digest(x):
    return sha256(canonical(x).encode()).hexdigest()

def key(pos):
    return ','.join(map(str,pos))

def pos(k):
    if not isinstance(k,str): raise Refusal('Coordonnée invalide.')
    try: p=tuple(map(int,k.split(',')))
    except ValueError: raise Refusal('Coordonnée invalide.') from None
    if len(p)!=3 or key(p)!=k or not (-4<=p[0]<=4 and -4<=p[1]<=4 and 0<=p[2]<=2):
        raise Refusal('Hors de la grille du chantier.')
    return p

def adjacent(a,b):
    return sub(pos(a),pos(b)) in AXES

def edgekey(a,b):
    return '~'.join(sorted((a,b)))

def sites(seed):
    bodies=[b for b in systeme.generer(seed).values() if b.region=='Ceinture' and b.id.startswith('ce') and b.rayon>0.08]
    bodies.sort(key=lambda b:(b.gisements.get('métaux',0),b.id))
    picks=[bodies[i] for i in (0,len(bodies)//2,len(bodies)-1)]
    return [dict(id=b.id,name=b.nom,rayon=b.rayon,g=b.g,ua=b.ua,t=b.t,glace=b.glace,
                 prospect='faible' if b.gisements.get('métaux',0)<30 else 'moyenne' if b.gisements.get('métaux',0)<60 else 'riche') for b in picks]

def body(s):
    return systeme.generer(s['seed'])[s['site']]

def log(s,text,kind='info',**data):
    e={'id':len(s['events']),'cycle':s['cycle'],'kind':kind,'text':text,**data}
    s['events'].append(e)
    return e['id']

def module(s,k):
    pos(k)
    if k not in s['modules']: raise Refusal('Aucun module à cette position.')
    return s['modules'][k]

def spend(s,material=0,credit=0):
    if s['stock']<material or s['credits']<credit: raise Refusal('Matière ou crédits insuffisants.')
    s['stock']-=material; s['credits']-=credit
    s['ledger']['spent_material']+=material; s['ledger']['spent_credit']+=credit

def receive(s,n,source):
    s['stock']+=n; s['ledger']['received']+=n
    log(s,f'{source} : +{n} kits de construction.','stock',quantity=n)

def place(s,k,kind,parent,mode='open',anchor=True):
    p=pos(k); parent_module=module(s,parent)
    if not parent_module['expandable']: raise Refusal('Le module parent a ses extensions verrouillées.')
    if k in s['modules'] or kind not in CATALOG or kind=='germe' or not adjacent(k,parent): raise Refusal('Choisir un volume libre adjacent à un module.')
    if mode not in ('open','restricted','sealed') or type(anchor) is not bool: raise Refusal('Montage ou accès invalide.')
    if p[2]>0 and key((p[0],p[1],p[2]-1)) not in s['modules']: raise Refusal('Un étage nécessite un volume porteur juste dessous.')
    uid=f'M{s["next_uid"]:03d}'; s['next_uid']+=1
    s['modules'][k]={'uid':uid,'kind':kind,'anchor':anchor,'status':'plan','dust':0,'work':0,'total':0,'priority':s['next_uid'],'builder':None,'cause':None,'expandable':True,'inspected':False,'research':0}
    s['edges'][edgekey(k,parent)]=mode
    log(s,f'Plan : {CATALOG[kind]["name"]} {uid} à {k}.','plan',module=uid)

def remove(s,k):
    m=module(s,k)
    if k==ROOT or m['status']!='plan': raise Refusal('Ce volume ne peut pas être retiré.')
    p=pos(k)
    if key((p[0],p[1],p[2]+1)) in s['modules']: raise Refusal('Retirer d’abord le volume supérieur.')
    del s['modules'][k]
    s['edges']={e:v for e,v in s['edges'].items() if k not in e.split('~')}
    seen={ROOT}; pending=[ROOT]
    while pending:
        a=pending.pop()
        for b in s['modules']:
            if b not in seen and adjacent(a,b): seen.add(b); pending.append(b)
    if len(seen)!=len(s['modules']): raise Refusal('Ce retrait isolerait une partie du plan.')
    log(s,f'Plan retiré : {m["uid"]}.','plan')

def set_edge(s,a,b,mode):
    module(s,a); module(s,b)
    if not adjacent(a,b) or mode not in ('open','restricted','sealed'): raise Refusal('Deux faces voisines sont nécessaires.')
    s['edges'][edgekey(a,b)]=mode

def geometry(s,staff=True):
    """Projection du seul plan autoritatif, vers le vrai cheminement repris du Vaisseau."""
    p=Plan3D()
    for k,m in s['modules'].items():
        if m['status']=='built': p.cases[pos(k)]=Cellule(nom=CATALOG[m['kind']]['name'],surfaces=[Surface(n) for n in AXES])
    for e,mode in s['edges'].items():
        a,b=e.split('~'); pa,pb=pos(a),pos(b)
        if pa not in p.cases or pb not in p.cases: continue
        d=sub(pb,pa)
        free=mode=='open' or (staff and mode=='restricted')
        p.cases[pa].surface(mul(d,-1)).ouverture=free
        p.cases[pb].surface(d).ouverture=free
    return p

def route(p,a,b):
    try: return [key(x) for x in p.chemin(pos(a),pos(b))]
    except ValueError: return None

def compatible(s,k,m,p):
    if m['kind'] in ('germe','passage') or m['anchor']: return True
    return p.appui_naturel(pos(k),(0,0,1),(0.,0.,-body(s).g*G))

def services(s):
    p=geometry(s); candidates={k:m for k,m in s['modules'].items() if m['status']=='built' and compatible(s,k,m,p) and route(p,ROOT,k)}
    generation=sum(max(0,CATALOG[m['kind']]['power']) for m in candidates.values())
    demand=sum(-min(0,CATALOG[m['kind']]['power']) for m in candidates.values())
    left=generation; active=[]
    priorities={'habitat':0,'laboratoire':1,'filtre':2,'atelier':3,'salon':4}
    for k,m in sorted(candidates.items(),key=lambda item:(priorities.get(item[1]['kind'],-1),item[1]['priority'],item[0])):
        need=-min(0,CATALOG[m['kind']]['power'])
        if need<=left: active.append(k); left-=need
    return dict(active=active,generation=generation,demand=demand,used=generation-left,spare=left,
                beds=sum(CATALOG[s['modules'][k]['kind']]['beds'] for k in active),
                incompatible=[k for k,m in s['modules'].items() if m['status']=='built' and not compatible(s,k,m,p)])

def estimate(s):
    material=credit=0
    for k,m in s['modules'].items():
        if m['status']=='plan':
            c=CATALOG[m['kind']]; material+=c['material']+int(m['anchor'] and m['kind']!='passage'); credit+=c['credit']+2*int(m['anchor'] and m['kind']!='passage'); material+=int(s['doctrine']=='adaptative' and m['kind']=='laboratoire')
    return {'material':material,'credit':credit}

def price(s):
    return 6+ceil((100-s['world']['factions']['Ceinture']['reserve'])/15)

def snapshot(s):
    return {'cycle':s['cycle'],'modules':deepcopy(s['modules']),'edges':dict(s['edges']),'stock':s['stock'],'credits':s['credits'],
            'robots':deepcopy(s['robots']),'services':services(s),'quote':price(s),'market':s['world']['factions']['Ceinture']['reserve'],
            'doctrine':s['doctrine'],'extract':s['extract'],'events':deepcopy(s['events'][-35:]),'orders':deepcopy(s['orders']),'shipments':deepcopy(s['shipments']), 'estimate':estimate(s)}

def new_game(seed='germe-2155'):
    if not isinstance(seed,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,48}',seed): raise Refusal('Graine : lettres ASCII, chiffres, tirets ou soulignés (48 max).')
    options=sites(seed)
    s={'schema':1,'seed':seed,'cycle':0,'revision':0,'phase':'design','site':options[1]['id'],'sites':options,
       'world':histoire.nouveau(seed),'local_remaining':2*systeme.generer(seed)[options[1]['id']].gisements.get('métaux',0),'stock':INITIAL_STOCK,'credits':INITIAL_CREDIT,'deadline':DEADLINE,'extensions':0,
       'ledger':dict(initial_material=INITIAL_STOCK,initial_credit=INITIAL_CREDIT,received=0,spent_material=0,spent_credit=0,dust_created=0,dust_removed=0),
       'modules':{ROOT:dict(uid='M000',kind='germe',anchor=True,status='built',dust=0,work=0,total=0,priority=0,builder=None,cause=None,expandable=True,inspected=False,research=0)},
       'next_uid':1,'edges':{},'doctrine':'adaptative','extract':True,'robots':[{'uid':f'R{i+1}','job':None,'task':'En attente'} for i in range(3)],
       'events':[],'orders':[],'reports':[],'last_report':None,'shipments':[],'crew':[],'science':0,'outcome':None}
    log(s,'Contrat reçu : station scientifique, deux laboratoires, quatre places et accès contrôlé.','contract')
    for k,kind,parent,mode in [('-1,0,0','energie',ROOT,'open'),('0,1,0','habitat',ROOT,'open'),('1,0,0','laboratoire',ROOT,'restricted'),('0,-1,0','atelier',ROOT,'open'),('1,0,1','laboratoire','1,0,0','restricted')]:
        place(s,k,kind,parent,mode)
    return s

def clean(s,k,actor):
    m=module(s,k)
    if m['status']!='built' or m['dust']==0: raise Refusal('Aucune poussière à traiter dans un module achevé.')
    spend(s,1); q=min(4,m['dust']); m['dust']-=q; s['ledger']['dust_removed']+=q
    log(s,f'{actor} nettoie {m["uid"]} : −{q} poussières, −1 kit.','clean',module=m['uid'],quantity=q)

def purchase(s):
    cost=price(s); spend(s,credit=cost)
    if s['phase']=='design': receive(s,5,'Cargaison embarquée')
    else:
        delay=2+int(s['world']['factions']['Ceinture']['reserve']<30)
        s['shipments'].append({'due':s['cycle']+delay,'quantity':5,'paid':cost,'status':'transit'})
        log(s,f'Convoi réservé : 5 kits, {cost} crédits, arrivée prévue C{s["cycle"]+delay}.','supply')

def queue(s,kind,args):
    o={'id':len(s['orders'])+1,'sent':s['cycle'],'due':s['cycle']+LATENCY,'kind':kind,'args':deepcopy(args),'status':'sent'}
    s['orders'].append(o)
    return o

def execute_order(s,o):
    a=o['args']; k=a.get('cell'); kind=o['kind']
    if kind=='priority':
        m=module(s,k)
        if m['uid']!=a['uid'] or m['status']!='plan': raise Refusal('Périmé : construction déjà engagée ou cible remplacée.')
        m['priority']=-o['id']
    elif kind=='edge':
        x,y=a['a'],a['b']; mx,my=module(s,x),module(s,y)
        if mx['status']==my['status']=='built': raise Refusal('Périmé : les deux volumes sont construits ; un technicien devra intervenir.')
        set_edge(s,x,y,a['mode'])
    elif kind=='doctrine': s['doctrine']=a['value']
    elif kind=='clean':
        m=module(s,k)
        if m['uid']!=a['uid'] or m['status']!='built' or not m['dust']: raise Refusal('Cible absente ou déjà propre.')
        o['status']='engaged'; o['result']='En attente d’un robot disponible.'
        log(s,f'Ordre #{o["id"]} : nettoyage en file de maintenance.','order',order=o['id']); return
    elif kind=='supply': purchase(s)
    else: raise Refusal('Ordre inconnu.')
    o['status']='executed'; o['result']='Ordre exécuté.'
    log(s,f'Ordre #{o["id"]} exécuté : {kind}.','order',order=o['id'])

def build(s):
    # Robots nommés, un engagement par robot. Réservation avant consommation.
    active=services(s)['active']
    if s['extract'] and any(s['modules'][k]['kind']=='atelier' for k in active):
        richness=body(s).gisements.get('métaux',0)
        if richness and s['local_remaining']:
            q=min(s['local_remaining'],1+richness//35); s['local_remaining']-=q; receive(s,q,'Atelier local')
            if not s['local_remaining']: log(s,'Le petit filon prospecté est épuisé.','stock')
    for robot in s['robots']:
        k=robot['job']
        if k is None:
            maintenance=next((o for o in s['orders'] if o['kind']=='clean' and o['status']=='engaged'),None)
            if maintenance:
                try:
                    clean(s,maintenance['args']['cell'],robot['uid']); maintenance['status']='executed'; maintenance['result']='Nettoyage accompli.'; robot['task']='Maintenance accomplie'
                except Refusal as e:
                    maintenance['status']='refused'; maintenance['result']=str(e); robot['task']='Maintenance refusée'
                log(s,f'Ordre #{maintenance["id"]} : {maintenance["result"]}','order',order=maintenance['id']); continue
            available=[]
            for k,m in s['modules'].items():
                if m['status']!='plan': continue
                x,y,z=pos(k)
                if z and s['modules'][key((x,y,z-1))]['status']!='built': continue
                if any(n['status']=='built' and adjacent(k,b) for b,n in s['modules'].items()): available.append((k,m))
            available.sort(key=lambda x:(x[1]['priority'],x[0]))
            robot['task']='Attente : aucun volume accessible ou stock insuffisant'
            for k,m in available:
                c=CATALOG[m['kind']]; anchor=int(m['anchor'] and m['kind']!='passage'); extra=int(s['doctrine']=='adaptative' and m['kind']=='laboratoire')
                material=c['material']+anchor+extra; credit=c['credit']+2*anchor
                if material>s['stock'] or credit>s['credits']: continue
                spend(s,material,credit); m['status']='work'; m['total']=c['work']+int(pos(k)[2]>0); m['work']=0
                m['builder']=robot['uid']; m['policy']=s['doctrine']; robot['job']=k
                m['cause']=log(s,f'{robot["uid"]} engage {m["uid"]} ({c["name"]}) : −{material} kits, −{credit} crédits ; doctrine {m["policy"]}.','start',module=m['uid'],material=material,credit=credit)
                break
        k=robot['job']
        if k is None: continue
        m=s['modules'][k]; rate=1 if m['policy']=='prudente' else 2
        m['work']=min(m['total'],m['work']+rate); robot['task']=f'{m["uid"]} : {m["work"]}/{m["total"]}'
        if m['work']==m['total']:
            m['status']='built'; robot['job']=None; robot['task']=f'{m["uid"]} achevé'
            dust=2+(100-body(s).glace)//25
            if m['policy']=='rapide': dust+=2
            elif m['policy']=='prudente': dust=max(0,dust-4)
            elif m['kind']=='laboratoire': dust=max(0,dust-4)
            else: dust=max(0,dust-1)
            m['dust']=dust; s['ledger']['dust_created']+=dust
            log(s,f'{robot["uid"]} termine {m["uid"]} : poussières {dust} ({m["policy"]}).','built',module=m['uid'],parent=m['cause'],quantity=dust)

def dust_step(s):
    p=geometry(s,staff=False); amounts={k:m['dust'] for k,m in s['modules'].items() if m['status']=='built'}
    moved={k:0 for k in amounts}; outgoing={k:0 for k in amounts}
    for a in sorted(amounts):
        for b in sorted(amounts):
            if a>=b or not p.libre(pos(a),pos(b)): continue
            src,dst=(a,b) if amounts[a]>amounts[b] else (b,a)
            if amounts[src]-amounts[dst]>=2 and outgoing[src]<amounts[src]:
                moved[src]-=1; moved[dst]+=1; outgoing[src]+=1
                log(s,f'Poussières : {s["modules"][src]["uid"]} → {s["modules"][dst]["uid"]} par porte ouverte.','spread',source=src,target=dst,quantity=1)
    for k,n in moved.items(): s['modules'][k]['dust']+=n
    for k in services(s)['active']:
        if s['modules'][k]['kind']!='filtre': continue
        targets=[a for a in amounts if route(p,k,a)]
        for _ in range(2):
            a=max(targets,key=lambda x:(s['modules'][x]['dust'],x))
            if not s['modules'][a]['dust']: break
            s['modules'][a]['dust']-=1; s['ledger']['dust_removed']+=1
            log(s,f'Filtre {s["modules"][k]["uid"]} : −1 poussière de {s["modules"][a]["uid"]}.','filter')

def crew_arrive(s):
    s['phase']='crew'
    s['crew']=[dict(uid=i,name=n,role=r,cell=ROOT,fatigue=0,morale=6,exposure=0,activity='Arrivée au sas',done=0) for i,n,r in CREW]
    log(s,'Mira, Ilya, Nao et Inès arrivent. Le chantier devient leur lieu de vie.','arrival')

def actor(s): return next(p for p in s['crew'] if p['uid']=='mira')

def go(s,k):
    a=actor(s); module(s,k); path=route(geometry(s),a['cell'],k)
    if path is None: raise Refusal('Mira ne peut pas atteindre ce volume : vérifier les accès et travaux.')
    a['cell']=k
    return path

def crew_step(s,player_action=None):
    p=geometry(s); active=services(s)['active']; remaining={k:CATALOG[s['modules'][k]['kind']]['beds'] for k in active}
    labs={k:2 for k in active if s['modules'][k]['kind']=='laboratoire' and s['modules'][k]['dust']<=2}
    lounges=[k for k in active if s['modules'][k]['kind']=='salon' and s['modules'][k]['dust']<=2]
    for person in s['crew']:
        k=person['cell']; label=''; resting=False
        def reachable(x): return route(p,k,x) is not None
        if person['uid']=='mira' and player_action:
            label=player_action
            if label=='Repos choisi':
                resting=True
                if k in remaining: remaining[k]-=1
        elif person['fatigue']>=3 or (s['cycle']+CREW.index(next(c for c in CREW if c[0]==person['uid'])))%3==0:
            beds=[a for a,n in remaining.items() if n>0 and s['modules'][a]['dust']<=3 and reachable(a)]
            if beds: k=beds[0]; remaining[k]-=1; label='Repos en habitat'; resting=True
            else: k=ROOT if reachable(ROOT) else k; label='Pas de couchette propre accessible'
        elif person['role']=='scientifique':
            targets=[a for a,n in labs.items() if n and reachable(a)]
            if targets:
                k=min(targets,key=lambda x:(s['modules'][x]['research'],x)); labs[k]-=1; person['done']+=1; s['science']+=1; s['modules'][k]['research']+=1; label='Recherche réalisée'
            else: label='Recherche impossible : laboratoire inaccessible, sale ou hors service'
        elif lounges and any(reachable(a) for a in lounges) and person['morale']<=4:
            k=next(a for a in lounges if reachable(a)); label='Pause avec l’équipe'; resting=True
        else: label='Vérification du matériel' if person['uid']=='ines' else 'Supervision locale'
        person['cell']=k; person['activity']=label; q=s['modules'][k]['dust']; person['exposure']+=q
        person['fatigue']=max(0,min(8,person['fatigue']+(-3 if resting else 1)+int(q>3)))
        person['morale']=max(0,min(8,person['morale']+(1 if resting and q<=2 else -1 if q>3 or 'impossible' in label or 'Pas de' in label else 0)))
        log(s,f'{person["name"]} : {label} ({s["modules"][k]["uid"]}).','life',person=person['uid'],module=s['modules'][k]['uid'])

def audit(s):
    v=services(s); staff=geometry(s); public=geometry(s,False)
    clean_labs=[k for k in v['active'] if s['modules'][k]['kind']=='laboratoire' and s['modules'][k]['dust']<=2]
    restricted=[k for k in clean_labs if route(staff,ROOT,k) and not route(public,ROOT,k)]
    beds=sum(CATALOG[s['modules'][k]['kind']]['beds'] for k in v['active'] if s['modules'][k]['dust']<=3)
    rows=[('Deux laboratoires fonctionnels et propres',len(clean_labs)>=2,f'{len(clean_labs)}/2'),
          ('Au moins un laboratoire à accès contrôlé',bool(restricted),f'{len(restricted)}'),
          ('Quatre couchettes propres et accessibles',beds>=4,f'{beds}/4'),
          ('Alimentation suffisante des modules raccordés',v['generation']>=v['demand'],f'{v["generation"]} / {v["demand"]}'),
          ('Recherche sur deux laboratoires',sum(s['modules'][k]['research']>=1 for k in clean_labs)>=2 and s['science']>=4,f'{s["science"]}/4 sessions'),
          ('Inspection locale des deux laboratoires',sum(s['modules'][k]['inspected'] for k in clean_labs)>=2,f'{sum(s["modules"][k]["inspected"] for k in clean_labs)}/2'),
          ('Équipe encore en état de travailler',all(x['fatigue']<=6 for x in s['crew']) and bool(s['crew']),'fatigue maximale '+str(max((x['fatigue'] for x in s['crew']),default=0))),
          ('Délai contractuel',s['cycle']<=s['deadline'],f'C{s["cycle"]} / C{s["deadline"]}')]
    return {'rows':[dict(name=n,ok=ok,detail=d) for n,ok,d in rows], 'safe':bool(restricted) and beds>=4 and v['generation']>=v['demand'], 'all':all(r[1] for r in rows)}

def tick(s,player_action=None):
    s['cycle']+=1
    if s['cycle']%6==0:
        histoire.avancer(s['world'])
        log(s,f'Bulletin extérieur : {histoire.date(s["world"]["mois"])} ; indice de réserve de la Ceinture {s["world"]["factions"]["Ceinture"]["reserve"]}.','world')
    for o in s['orders']:
        if o['status']=='sent' and o['due']<=s['cycle']:
            try: execute_order(s,o)
            except Refusal as e:
                o['status']='refused'; o['result']=str(e); log(s,f'Ordre #{o["id"]} refusé : {e}','order',order=o['id'])
    for sh in s['shipments']:
        if sh['status']=='transit' and sh['due']<=s['cycle']:
            sh['status']='arrived'; receive(s,sh['quantity'],'Convoi arrivé')
    build(s); dust_step(s)
    if s['phase']=='remote' and s['cycle']==ARRIVAL: crew_arrive(s)
    if s['phase']=='crew': crew_step(s,player_action)
    s['reports'].append({'due':s['cycle']+LATENCY,'data':snapshot(s)})
    ready=[r for r in s['reports'] if r['due']<=s['cycle']]
    if ready: s['last_report']=ready[-1]['data']
    s['reports']=[r for r in s['reports'] if r['due']>s['cycle']]
    if s['cycle']>=LIMIT:
        s['phase']='end'; s['outcome']='Contrat expiré — rapatriement de l’équipe.'; log(s,s['outcome'],'end')

def apply(s,kind,a):
    phase=s['phase']
    if phase=='end': raise Refusal('Cette mission est terminée.')
    if kind=='wait' and phase!='design': tick(s); return
    if phase=='design':
        if kind=='site':
            if a['id'] not in {x['id'] for x in s['sites']}: raise Refusal('Site inconnu.')
            s['site']=a['id']; s['local_remaining']=2*body(s).gisements.get('métaux',0)
        elif kind=='place': place(s,a['cell'],a['kind'],a['parent'],a['mode'],a['anchor'])
        elif kind=='remove': remove(s,a['cell'])
        elif kind=='edge': set_edge(s,a['a'],a['b'],a['mode'])
        elif kind=='anchor':
            m=module(s,a['cell'])
            if m['status']!='plan' or type(a['value']) is not bool: raise Refusal('Montage non modifiable.')
            m['anchor']=a['value']
        elif kind=='lock':
            m=module(s,a['cell'])
            if type(a['value']) is not bool: raise Refusal('Choix invalide.')
            m['expandable']=a['value']
        elif kind=='priority': module(s,a['cell'])['priority']=-s['revision']-1
        elif kind=='doctrine':
            if a['value'] not in DOCTRINES: raise Refusal('Doctrine inconnue.')
            s['doctrine']=a['value']
        elif kind=='extract':
            if type(a['value']) is not bool: raise Refusal('Choix invalide.')
            s['extract']=a['value']
        elif kind=='supply': purchase(s)
        elif kind=='launch':
            if len(s['modules'])<=1: raise Refusal('Le plan doit comporter des modules.')
            s['phase']='remote'; log(s,f'Germe expédié. Doctrine {s["doctrine"]}. Rapports différés.','launch'); s['last_report']=snapshot(s)
        else: raise Refusal('Commande indisponible en conception.')
    elif phase=='remote':
        if kind=='priority' or kind=='clean':
            k=a['cell']; pos(k); seen=s['last_report']['modules'].get(k)
            if not seen: raise Refusal('Cible absente du dernier rapport.')
            if kind=='priority' and seen['status']!='plan': raise Refusal('Le rapport indique déjà un engagement.')
            if kind=='clean' and seen['status']!='built': raise Refusal('Le rapport ne confirme pas son achèvement.')
            queue(s,kind,dict(cell=k,uid=seen['uid']))
        elif kind=='edge':
            if not adjacent(a['a'],a['b']) or a['mode'] not in ('open','restricted','sealed') or any(k not in s['last_report']['modules'] for k in (a['a'],a['b'])): raise Refusal('Accès inconnu du rapport.')
            queue(s,kind,dict(a=a['a'],b=a['b'],mode=a['mode']))
        elif kind=='doctrine':
            if a['value'] not in DOCTRINES: raise Refusal('Doctrine inconnue.')
            queue(s,kind,dict(value=a['value']))
        elif kind=='supply': queue(s,kind,{})
        else: raise Refusal('Cette action attend l’arrivée de Mira.')
    elif phase=='crew':
        if kind=='place': place(s,a['cell'],a['kind'],a['parent'],a['mode'],a['anchor']); tick(s,'Extension planifiée')
        elif kind=='clean': go(s,a['cell']); clean(s,a['cell'],'Mira'); tick(s,'Nettoyage')
        elif kind=='anchor':
            m=module(s,a['cell']); go(s,a['cell'])
            if m['anchor'] or m['kind'] in ('germe','passage'): raise Refusal('Arrimage déjà adapté.')
            spend(s,2,3); m['anchor']=True; log(s,f'Mira arrime {m["uid"]}.','repair'); tick(s,'Arrimage')
        elif kind=='edge':
            go(s,a['a']); m=module(s,a['b'])
            if m['status']!='built': raise Refusal('Le second volume doit être achevé.')
            spend(s,1,1); set_edge(s,a['a'],a['b'],a['mode']); log(s,'Mira modifie une cloison : −1 kit et −1 crédit.','repair'); tick(s,'Travail sur cloison')
        elif kind=='inspect':
            k=a['cell']; m=module(s,k); go(s,k)
            if m['kind']!='laboratoire': raise Refusal('Choisir un laboratoire.')
            if k not in services(s)['active'] or m['dust']>2: raise Refusal('Inspection non concluante : énergie, accès, arrimage ou poussières.')
            m['inspected']=True; log(s,f'Mira valide localement {m["uid"]} : accès, alimentation et pureté constatés.','inspection'); tick(s,'Inspection scientifique')
        elif kind=='rest':
            k=a['cell']; m=module(s,k); go(s,k)
            if m['kind'] not in ('habitat','salon') or k not in services(s)['active'] or m['dust']>3: raise Refusal('Aucun repos convenable ici.')
            tick(s,'Repos choisi')
        elif kind=='lock':
            m=module(s,a['cell'])
            if type(a['value']) is not bool: raise Refusal('Choix invalide.')
            m['expandable']=a['value']
        elif kind=='move':
            path=go(s,a['cell']); log(s,'Mira parcourt '+' → '.join(path)+'.','move'); tick(s,'Déplacement')
        elif kind=='supply': purchase(s)
        elif kind=='doctrine':
            if a['value'] not in DOCTRINES: raise Refusal('Doctrine inconnue.')
            s['doctrine']=a['value']
        elif kind=='priority':
            m=module(s,a['cell'])
            if m['status']!='plan': raise Refusal('Construction déjà engagée.')
            m['priority']=-s['revision']-1
        elif kind=='extend':
            if s['extensions']>=2 or s['deadline']+2>=LIMIT: raise Refusal('Aucune prolongation disponible.')
            spend(s,credit=10); s['deadline']+=2; s['extensions']+=1; log(s,'Avenant : deux cycles supplémentaires, −10 crédits.','contract')
        elif kind=='deliver':
            v=audit(s)
            if v['all']: s['outcome']='Laboratoire livré — contrat et fonctionnement démontrés.'
            elif v['safe'] and s['science']>=1 and a.get('conditional') is True: s['outcome']='Livraison sous réserves — écarts déclarés au client.'
            else: log(s,'Audit refusé : consulter les critères non remplis. Livraison sous réserves possible seulement avec les conditions minimales et une recherche réalisée.','audit',checks=v); return
            s['phase']='end'; log(s,s['outcome'],'end',checks=v)
        elif kind=='abort': s['phase']='end'; s['outcome']='Mission abandonnée ; équipe rapatriée.'; log(s,s['outcome'],'end')
        else: raise Refusal('Commande inconnue.')

def invariants(s):
    l=s['ledger']; assert s['stock']==l['initial_material']+l['received']-l['spent_material']>=0
    assert s['credits']==l['initial_credit']-l['spent_credit']>=0
    assert 0<=s['local_remaining']<=2*body(s).gisements.get('métaux',0)
    assert sum(m['dust'] for m in s['modules'].values())==l['dust_created']-l['dust_removed']>=0
    assert len({m['uid'] for m in s['modules'].values()})==len(s['modules'])
    assert ROOT in s['modules'] and s['modules'][ROOT]['status']=='built'
    for k,m in s['modules'].items():
        x,y,z=pos(k); assert m['dust']>=0 and 0<=m['work']<=m['total']
        if z: assert key((x,y,z-1)) in s['modules']
    for e,mode in s['edges'].items():
        a,b=e.split('~'); assert a in s['modules'] and b in s['modules'] and adjacent(a,b) and mode in ('open','restricted','sealed')
    jobs=[r['job'] for r in s['robots'] if r['job'] is not None]
    assert len(jobs)==len(set(jobs)) and set(jobs)=={k for k,m in s['modules'].items() if m['status']=='work'}
    assert all(p['cell'] in s['modules'] and s['modules'][p['cell']]['status']=='built' for p in s['crew'])
    assert [e['id'] for e in s['events']]==list(range(len(s['events'])))
    assert s['world']['mois']==120+s['cycle']//6
    return True

def command(s,kind,args=None):
    if not isinstance(kind,str) or not isinstance(args if args is not None else {},dict): raise Refusal('Commande mal formée.')
    result=deepcopy(s)
    try: apply(result,kind,args or {})
    except (KeyError,TypeError) as e: raise Refusal('Paramètres de commande invalides.') from e
    result['revision']+=1; invariants(result); return result

def view(s):
    # En phase distante, aucune télémétrie de l'état réel au-delà du dernier rapport livré.
    info=deepcopy(s['last_report']) if s['phase']=='remote' else snapshot(s)
    if s['phase']=='remote':
        known={o['id']:o for o in info['orders']}
        info['orders']=[deepcopy(known.get(o['id'],{k:o[k] for k in ('id','sent','due','kind','args')}|{'status':'sent'})) for o in s['orders']]
    return dict(seed=s['seed'],revision=s['revision'],phase=s['phase'],cycle=s['cycle'],deadline=s['deadline'],arrival=ARRIVAL,limit=LIMIT,latency=LATENCY,
                site=deepcopy(next(x for x in s['sites'] if x['id']==s['site'])),sites=deepcopy(s['sites']),catalog=deepcopy(CATALOG),doctrines=DOCTRINES.copy(),
                doctrine=s['doctrine'] if s['phase']!='remote' else None,extract=s['extract'],info=info,
                crew=deepcopy(s['crew']),science=s['science'],audit=audit(s) if s['phase'] in ('crew','end') else None,outcome=s['outcome'])

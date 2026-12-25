import copy
import json
from pathlib import Path
import tempfile
import unittest
from germe.game import (new_game,command,digest,view,geometry,route,services,audit,invariants,estimate,ROOT,Refusal,dust_step,body)
from germe.__main__ import Store

LAB1,LAB2='1,0,0','1,0,1'

def to_crew(seed='germe-2155',policy='adaptative',supply=True):
    s=new_game(seed);s=command(s,'doctrine',{'value':policy})
    if supply:s=command(s,'supply')
    s=command(s,'launch')
    while s['phase']=='remote':s=command(s,'wait')
    return s

class GameTests(unittest.TestCase):
    def test_seed_and_replay(self):
        a=new_game();b=new_game();self.assertEqual(digest(a),digest(b))
        self.assertNotEqual(view(a)['sites'],view(new_game('autre'))['sites'])
        for kind,args in [('supply',{}),('launch',{}),*[("wait",{})]*9]:
            a=command(a,kind,args);b=command(b,kind,args)
        self.assertEqual(digest(a),digest(b))
    def test_ledger(self):
        s=to_crew();self.assertTrue(invariants(s));self.assertLess(s['stock'],41)
        self.assertTrue(all(x['builder'] for k,x in s['modules'].items() if k!=ROOT and x['status']=='built'))
    def test_legacy_sources(self):
        from hashlib import sha1
        expected={'spatial.py':'6c85c7372ca8df02854f92a7a9f5586c19f03578','histoire.py':'7f8702bd7ce03a4cb991f70dd97bc8d6a51f694a','systeme.py':'945494af06b2c7b7cbea46094a0f1de7545f6dca'}
        for name,value in expected.items():
            raw=(Path(__file__).parents[1]/'germe'/'vendor'/name).read_bytes();self.assertEqual(sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest(),value)
    def test_site_changes_resource(self):
        s=new_game();a=s['sites'][0]['id'];b=s['sites'][-1]['id'];s=command(s,'site',{'id':a});r=s['local_remaining'];s=command(s,'site',{'id':b});self.assertGreater(s['local_remaining'],r)
    def test_design_estimate(self):
        s=new_game();self.assertEqual(estimate(s)['material'],45);s=command(s,'doctrine',{'value':'prudente'});self.assertEqual(estimate(s)['material'],43)
    def test_support_refusal(self):
        s=new_game();before=digest(s)
        with self.assertRaises(Refusal):command(s,'place',dict(cell='0,1,1',kind='salon',parent='0,1,0',mode='open',anchor=False)|{'cell':'0,0,2','parent':'0,0,0'})
        self.assertEqual(digest(s),before)
        with self.assertRaises(Refusal):command(s,'remove',{'cell':LAB1})
    def test_extension_lock(self):
        s=command(new_game(),'lock',{'cell':ROOT,'value':False})
        with self.assertRaises(Refusal):command(s,'place',dict(cell='0,0,1',kind='salon',parent=ROOT,mode='open',anchor=True))
        s=command(s,'lock',{'cell':ROOT,'value':True});s=command(s,'place',dict(cell='0,0,1',kind='salon',parent=ROOT,mode='open',anchor=True))
        self.assertIn('0,0,1',s['modules']);self.assertTrue(invariants(s))
    def test_expanded_geometry(self):
        s=command(new_game(),'place',dict(cell='0,0,1',kind='passage',parent=ROOT,mode='open',anchor=False));s=command(s,'supply');s=command(s,'supply');s=command(s,'launch')
        for _ in range(9):s=command(s,'wait')
        self.assertEqual(route(geometry(s),ROOT,'0,0,1'),[ROOT,'0,0,1'])
    def test_restricted_vertical(self):
        s=to_crew();self.assertEqual(route(geometry(s),ROOT,LAB2),[ROOT,LAB1,LAB2]);self.assertIsNone(route(geometry(s,False),ROOT,LAB1))
    def test_closed_access(self):
        s=to_crew();s=command(s,'edge',{'a':ROOT,'b':LAB1,'mode':'sealed'});self.assertIsNone(route(geometry(s),ROOT,LAB1));self.assertNotIn(LAB1,services(s)['active'])
        self.assertFalse(audit(s)['safe'])
    def test_mount_is_not_decorative(self):
        s=command(new_game(),'anchor',{'cell':LAB1,'value':False});s=command(s,'supply');s=command(s,'launch')
        for _ in range(9):s=command(s,'wait')
        self.assertIn(LAB1,services(s)['incompatible']);self.assertNotIn(LAB1,services(s)['active'])
        s=command(s,'anchor',{'cell':LAB1});self.assertNotIn(LAB1,services(s)['incompatible']);self.assertIn(LAB1,services(s)['active'])
    def test_report_and_view_passive(self):
        s=command(new_game(),'launch');s=command(s,'wait');self.assertEqual(view(s)['info']['cycle'],0);self.assertTrue(any(x['status']=='work' for x in s['modules'].values()));self.assertFalse(any(x['status']=='work' for x in view(s)['info']['modules'].values()))
        before=digest(s);view(s);view(s);self.assertEqual(digest(s),before)
        s=command(s,'wait');s=command(s,'wait');self.assertEqual(view(s)['info']['cycle'],1)
    def test_obsolete_command_and_report(self):
        s=command(new_game(),'launch');s=command(s,'priority',{'cell':LAB1});s=command(s,'wait');s=command(s,'wait');self.assertEqual(s['orders'][0]['status'],'refused');self.assertEqual(view(s)['info']['orders'][0]['status'],'sent')
        s=command(s,'wait');s=command(s,'wait');self.assertEqual(view(s)['info']['orders'][0]['status'],'refused')
    def test_supply_delay(self):
        s=command(new_game(),'launch');s=command(s,'supply');self.assertEqual(s['ledger']['received'],0)
        for _ in range(2):s=command(s,'wait')
        self.assertEqual(s['shipments'][0]['status'],'transit')
        while s['cycle']<s['shipments'][0]['due']:s=command(s,'wait')
        self.assertEqual(s['shipments'][0]['status'],'arrived');self.assertGreaterEqual(s['ledger']['received'],5)
    def test_dust_conservation_and_sas(self):
        s=to_crew();s['modules'][LAB1]['dust']+=8;s['ledger']['dust_created']+=8
        a=copy.deepcopy(s);b=copy.deepcopy(s);b['edges']['0,0,0~1,0,0']='open'
        dust_step(a);dust_step(b);self.assertTrue(invariants(a));self.assertTrue(invariants(b));self.assertGreater(b['modules'][ROOT]['dust'],a['modules'][ROOT]['dust'])
    def test_research_not_just_construction(self):
        s=to_crew();self.assertFalse(audit(s)['all']);s=command(s,'deliver');self.assertEqual(s['phase'],'crew')
        for k in [LAB1,LAB2]:s=command(s,'inspect',{'cell':k})
        self.assertTrue(audit(s)['all']);s=command(s,'deliver');self.assertEqual(s['phase'],'end');self.assertIn('démontrés',s['outcome'])
    def test_conditional_is_explicit(self):
        s=to_crew();self.assertTrue(audit(s)['safe']);s=command(s,'deliver',{'conditional':True});self.assertIn('sous réserves',s['outcome'])
    def test_world_ticks(self):
        s=command(new_game(),'launch');self.assertEqual(s['world']['mois'],120)
        for _ in range(6):s=command(s,'wait')
        self.assertEqual(s['world']['mois'],121);self.assertTrue(any(e['kind']=='world' for e in s['events']))
    def test_bad_command_atomic(self):
        s=new_game();h=digest(s)
        for kind,args in [('site',{'id':'x'}),('place',{}),('wait',{}),('edge',{'a':ROOT,'b':'4,4,0','mode':'open'})]:
            with self.assertRaises(Refusal):command(s,kind,args)
            self.assertEqual(digest(s),h)
    def test_save_resume_and_stale(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'partie.sqlite';store=Store(path,'germe-2155');store.apply(0,'supply',{});h=digest(store.read());store.close()
            store=Store(path,'nouvelle-graine');self.assertEqual(digest(store.read()),h)
            with self.assertRaises(Refusal):store.apply(0,'supply',{})
            self.assertEqual(digest(store.read()),h);store.apply(1,'launch',{});store.close()

if __name__=='__main__':unittest.main()

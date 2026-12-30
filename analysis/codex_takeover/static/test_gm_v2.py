"""Additional GM operations and interrupted offline level write recovery."""
from pathlib import Path
from collections import Counter
from dataclasses import replace
import copy,json,struct,sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gm_core import execute,validate_command,snapshot,WALLETS,GM_VERSION
from gm_levels import execute_level
from native_items import NormalItem,EquipmentItem
from native_purchase_store import PurchaseError
from native_role_store import load_roles,save_roles
from native_role_protocol import read_actor_info
from native_roles import wire_role
from build_create_role_probe import Reader,records_from_file
from career_profiles import load_profiles
from skill_protocol import decode_learn_all
from test_gm_tool import GMTests,ACTOR,ROLE,PROFILE,HERE

class ExpandedGMTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile=load_profiles(110)[5]
        packet=next(p for m,d,p in records_from_file(HERE/'player_speed_candidate.dat') if m==0x303 and not d)
        r=Reader(packet[16:-8]);role=read_actor_info(r);r.end()
        cls.role=dict(role,actor_id=ACTOR,career=5,level=110,name='GM测试',model=role['model'].hex())
    def setUp(self):
        self.base=GMTests();self.base.setUp();self.mall=self.base.mall;self.bus=self.base.bus;self.root=self.base.root
        save_roles(self.root/'offline_roles.json',[dict(self.role)])
    def tearDown(self):self.base.tearDown()
    def test_batch_is_all_or_nothing_and_retry_once(self):
        self.mall.persist();before=self.mall.store.path.read_bytes()
        bad={'action':'grant_batch','items':[{'template_id':100,'count':5,'bound':0},{'template_id':200,'count':33,'bound':1}]}
        with self.assertRaises(PurchaseError):execute(self.mall,bad,'a'*32)
        self.assertEqual(before,self.mall.store.path.read_bytes())
        good=copy.deepcopy(bad);good['items'][1]['count']=2
        execute(self.mall,good,'b'*32);old=copy.deepcopy(self.mall.store.state)
        execute(self.mall,good,'b'*32);self.assertEqual(old,self.mall.store.state)
        self.assertEqual(sum(i.count for i in old.items if type(i) is NormalItem and i.template_id==100),5)
        self.assertEqual(sum(type(i) is EquipmentItem for i in old.items),2)
    def test_resource_refill_after_commit_and_duplicate_never_refills_twice(self):
        effect=self.mall.items.bag.effect_handler;effect.powers.update({3:(0,100),9:(7,3613)})
        command={'action':'restore_resources','scope':'dingli'}
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk')):
            with self.assertRaises(OSError):execute(self.mall,command,'a'*32)
        self.assertEqual(effect.powers[3],(0,100))
        execute(self.mall,command,'a'*32);self.assertEqual(effect.powers[3],(100,100));self.assertEqual(effect.powers[9],(7,3613))
        effect.powers[3]=(10,100);execute(self.mall,command,'a'*32);self.assertEqual(effect.powers[3],(10,100))
        execute(self.mall,{'action':'restore_resources','scope':'all'},'b'*32)
        self.assertEqual(effect.powers[0],(280,280));self.assertEqual(effect.powers[3],(100,100));self.assertEqual(effect.powers[9],(3613,3613))
    def test_all_six_wallets_and_tiankui_native_slot9(self):
        for index,currency in enumerate(WALLETS):execute(self.mall,{'action':'wallet','currency':currency,'amount':7},f'{index:032x}')
        self.assertEqual(self.mall.store.state.wallets['silver'],7);self.assertEqual(self.mall.store.state.wallets['tiankui'],7)
        packet=self.mall.money();self.assertEqual(int.from_bytes(packet[20+9*8:28+9*8],'big'),7)
        self.assertEqual(int.from_bytes(packet[20:28],'big'),7)
        self.assertEqual(int.from_bytes(packet[20+2*8:28+2*8],'big'),1000007)
    def test_sort_conserves_items_binding_extensions_equipment_and_other_state(self):
        rows=[NormalItem(100,10,6,1),NormalItem(100,11,7,2),NormalItem(100,12,5,3,flags=1),
              NormalItem(100,13,2,4,subtype=1),EquipmentItem(200,20,0,900,flags=1),NormalItem(2220250,8,4,17)]
        state=self.mall.store.state;self.mall.store.commit_inventory(rows,state.powers,state.ready_at);self.mall._restore()
        before=copy.deepcopy(self.mall.store.state)
        def counts(items):
            c=Counter()
            for i in items:c[(type(i).__name__,i.template_id,i.flags,getattr(i,'subtype',None))]+=getattr(i,'count',1)
            return c
        execute(self.mall,{'action':'sort_bag'},'c'*32);after=self.mall.store.state
        self.assertEqual(counts(before.items),counts(after.items));self.assertEqual(len(after.items),6)
        self.assertEqual(sorted(i.position for i in after.items),[0,1,2,3,4,32]) # food remains in its original special region
        self.assertEqual(next(i for i in after.items if i.guid==20).durability,900)
        self.assertEqual(next(i for i in after.items if i.guid==13).count,2)
        for field in vars(before):
            if field not in ('items','gm_history'):self.assertEqual(getattr(before,field),getattr(after,field),field)
    def test_skill_sync_contains_current_career_and_no_bar_packet(self):
        result,packets=execute(self.mall,{'action':'resync_skills'},'a'*32,profile=self.profile)
        actor,entries=decode_learn_all(packets[0]);self.assertEqual(actor,ACTOR)
        self.assertEqual([s.skill_id for s in entries],self.profile['skills'])
        self.assertEqual([int.from_bytes(p[4:8],'big') for p in packets],[0x187])
    def test_level_waits_online_while_other_commands_execute(self):
        rid=self.bus.submit(ACTOR,{'action':'set_level','level':150});self.bus.submit(ACTOR,{'action':'wallet','currency':'silver','amount':20})
        with self.assertRaises(ValueError):self.bus.submit(ACTOR,{'action':'set_level','level':160})
        self.bus.process(self.mall,self.role,self.profile,True)
        self.assertEqual(load_roles(self.root/'offline_roles.json')[0]['level'],110)
        self.assertNotIn(rid,self.mall.store.state.gm_history);self.assertEqual(self.bus.get(rid)['state'],'pending')
        self.assertEqual(self.mall.store.state.wallets['silver'],20)
        self.bus.process(self.mall,self.role,self.profile,False)
        self.assertEqual(load_roles(self.root/'offline_roles.json')[0]['level'],150);self.assertEqual(self.bus.get(rid)['state'],'applied')
        from native_growth_profile import compose_profile
        self.assertEqual(self.mall.store.state.powers[0][1],compose_profile(load_profiles(150)[5],self.mall.store.state)['powers'][0])
    def test_level_role_write_failure_recovers_and_preserves_inventory(self):
        rid=self.bus.submit(ACTOR,{'action':'set_level','level':150});old=list(self.mall.store.state.items)
        with patch('gm_levels.save_roles',side_effect=OSError('blocked')):self.bus.process(self.mall,self.role,self.profile,False)
        self.assertEqual(self.bus.get(rid)['state'],'pending');self.assertTrue(self.mall.store.state.gm_history[rid]['result']['_pending_role_write'])
        self.assertEqual(load_roles(self.root/'offline_roles.json')[0]['level'],110)
        loaded=self.base.make_mall();self.bus.process(loaded,self.role,self.profile,False)
        self.assertEqual(self.bus.get(rid)['state'],'applied');self.assertEqual(loaded.store.state.items,old)
        raw=loaded.store.path.read_bytes();execute_level(loaded,self.role,{'action':'set_level','level':150},rid)
        self.assertEqual(raw,loaded.store.path.read_bytes())
    def test_level_final_commit_failure_recovers_after_role_is_saved(self):
        rid=self.bus.submit(ACTOR,{'action':'set_level','level':150});real=self.mall.store._commit;calls=[0]
        def interrupted(state):
            calls[0]+=1
            if calls[0]==2:raise OSError('final save blocked')
            return real(state)
        with patch.object(self.mall.store,'_commit',side_effect=interrupted):self.bus.process(self.mall,self.role,self.profile,False)
        self.assertEqual(load_roles(self.root/'offline_roles.json')[0]['level'],150);self.assertEqual(self.bus.get(rid)['state'],'pending')
        loaded=self.base.make_mall()
        with patch('gm_levels.save_roles',side_effect=AssertionError('must not rewrite')):self.bus.process(loaded,dict(self.role,level=150),self.profile,False)
        self.assertEqual(self.bus.get(rid)['state'],'applied');self.assertFalse(loaded.store.state.gm_history[rid]['result']['_pending_role_write'])
    def test_interrupted_level_does_not_overwrite_a_newer_external_change(self):
        rid=self.bus.submit(ACTOR,{'action':'set_level','level':150})
        with patch('gm_levels.save_roles',side_effect=OSError('blocked')):self.bus.process(self.mall,self.role,self.profile,False)
        save_roles(self.root/'offline_roles.json',[dict(self.role,level=160)])
        self.bus.process(self.mall,dict(self.role,level=160),self.profile,False)
        self.assertEqual(load_roles(self.root/'offline_roles.json')[0]['level'],160);self.assertEqual(self.bus.get(rid)['state'],'error')
    def test_validation_and_snapshot_expose_only_supported_controls(self):
        for command in ({'action':'set_level','level':201},{'action':'set_level','level':True},{'action':'grant_batch','items':[]},
            {'action':'restore_resources','scope':'xp'},{'action':'wallet','currency':'unknown','amount':1}):
            with self.subTest(command=command),self.assertRaises(ValueError):validate_command(command,self.mall.catalog.policies)
        self.mall.items.bag.effect_handler.powers[3]=(100,100)
        data=snapshot(self.mall,self.role,self.profile,True)
        self.assertEqual(data['gm_version'],GM_VERSION);self.assertEqual(data['powers']['3'],[100,100])
        self.assertEqual(data['presets']['starter_gear'],
                         [dict(template_id=row['template_id'], count=1, bound=1,
                               name=self.mall.catalog.items.get(str(row['template_id']), {}).get('name', str(row['template_id'])))
                          for row in self.profile['equipment']])

if __name__=='__main__':unittest.main()

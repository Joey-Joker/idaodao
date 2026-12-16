"""Real native fixed boxes, temporary saves, atomicity and route regression."""
from pathlib import Path
from types import SimpleNamespace
from dataclasses import replace
import copy,json,struct,sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gift_catalog import load_catalog,parse_fixed,compile_row
from native_gifts import Gifts
from native_items import NormalItem,EquipmentItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from gm_core import execute

ACTOR=281475032260659
ROLE={'actor_id':ACTOR,'name':'test','career':5,'level':1}
def request(tick=1,slot=7,actor=ACTOR,action=3,batch=0,reward=0):
    body=struct.pack('>BBHBIHHHi',action,2,slot,0,0,batch,reward,0,0)
    return struct.pack('>IIIIQI',28+len(body),0x3e80,0,tick,actor,0x3e80)+body
def error(packets):return struct.unpack_from('>i',packets[-1],13)[0]
def op(p):return int.from_bytes(p[4:8],'big')

class GiftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.catalog=MallCatalog();cls.gifts=load_catalog()
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.now=[100.];self.events=[]
        self.mall=self.attach();self.handler=self.handler_for(self.mall)
    def tearDown(self):self.tmp.cleanup()
    def attach(self,initial=None,actor=ACTOR):
        effect=SimpleNamespace(powers={0:(100,280),1:(100,500)},ready_at={},clock=lambda:self.now[0])
        initial=[NormalItem(1410008,5,32,7)] if initial is None else initial
        bag=SimpleNamespace(items={(i.container,i.position):i for i in initial},effect_handler=effect)
        items=SimpleNamespace(actor=actor,save_path=self.root/f'{actor}.json',bag=bag,transfers=SimpleNamespace(stack_limits={}))
        return Mall(items,'test',lambda *a,**k:None,catalog=self.catalog)
    def handler_for(self,mall,role=ROLE):return Gifts(mall,role,'test-session',lambda event,**kw:self.events.append((event,kw)),catalog=copy.deepcopy(self.gifts),clock=lambda:self.now[0])
    def test_actual_1410008_request_binds_stone_and_persists(self):
        actual=bytes.fromhex('0000002f00003e8000000000000070a000010000034fa03300003e8003020007000000000000000000000000000000')
        packets=self.handler.handle_request(0x3e80,actual)
        self.assertEqual([op(p) for p in packets],[0x6f5,0x3e82,0x3e84,0x3e81]);self.assertEqual(error(packets),0)
        saved=self.attach().store.state
        box=next(i for i in saved.items if i.template_id==1410008);stone=next(i for i in saved.items if i.template_id==180932)
        self.assertEqual((box.count,box.position),(31,7));self.assertEqual((stone.count,stone.flags),(1,1))
        self.assertEqual(saved.wallets,{'points':1000000,'bound_points':1000000,'score':1000000})
    def test_duplicate_and_distinct_click_with_same_body(self):
        first=request();self.handler.handle_request(0x3e80,first);before=self.mall.store.path.read_bytes()
        self.handler.handle_request(0x3e80,first);self.assertEqual(before,self.mall.store.path.read_bytes())
        self.now[0]+=1;self.handler.handle_request(0x3e80,request(2))
        self.assertEqual(sum(i.count for i in self.mall.store.state.items if i.template_id==180932),2)
        loaded=self.attach();handler=self.handler_for(loaded);handler.handle_request(0x3e80,first)
        self.assertEqual(sum(i.count for i in loaded.store.state.items if i.template_id==180932),2)
    def test_full_bag_rolls_back_and_last_box_frees_own_slot(self):
        rows=[NormalItem(2002018,i+10,9999,i) for i in range(32) if i!=7]
        self.mall=self.attach([*rows,NormalItem(1410008,5,2,7)]);self.handler=self.handler_for(self.mall);self.mall.persist()
        before=self.mall.store.path.read_bytes();packets=self.handler.handle_request(0x3e80,request())
        self.assertLess(error(packets),0);self.assertEqual(before,self.mall.store.path.read_bytes())
        source=self.mall.items.bag.items[(2,7)];self.mall.items.bag.items[(2,7)]=replace(source,count=1);self.mall.persist()
        packets=self.handler.handle_request(0x3e80,request(2));self.assertEqual(error(packets),0)
        self.assertEqual(self.mall.items.bag.items[(2,7)].template_id,180932)
    def test_multi_reward_partial_fit_rolls_back_all(self):
        self.handler.catalog['items']['1410008']['grants'].append({'template_id':2002018,'count':1,'bound':True,'binding':0})
        rows=[NormalItem(2002018,i+10,9999,i) for i in range(32) if i!=7]
        self.mall.items.bag.items={(2,i.position):i for i in [*rows,NormalItem(1410008,5,1,7)]};self.mall.persist()
        before=self.mall.store.path.read_bytes();self.assertLess(error(self.handler.handle_request(0x3e80,request())),0)
        self.assertEqual(before,self.mall.store.path.read_bytes())
    def test_fenli_career_rewards_and_replay(self):
        expected={0:(8112039,8112040),1:(8112035,8112036),2:(8112045,8112046),
            3:(8112047,8112048),4:(8112050,8105706),5:(8112041,8112042),
            6:(8112054,8112053),7:(8112043,8112044),8:(8112037,8112038),
            9:(8112052,8112051),10:(8112058,8112057),11:(8112056,8112055),
            12:(8112101,8112102),13:(8112115,8112116)}
        root=self.root
        for career,ids in expected.items():
            with self.subTest(career=career):
                self.root=root/str(career);self.root.mkdir()
                mall=self.attach([NormalItem(2491070,5,1,7,flags=1)])
                handler=self.handler_for(mall,dict(ROLE,career=career))
                packet=request()
                self.assertEqual(error(handler.handle_request(0x3e80,packet)),0)
                self.assertEqual({i.template_id for i in mall.store.state.items},set(ids))
                self.assertTrue(all(isinstance(i,EquipmentItem) and i.flags==1 for i in mall.store.state.items))
                before=mall.store.path.read_bytes()
                self.assertEqual(error(handler.handle_request(0x3e80,packet)),0)
                self.assertEqual(before,mall.store.path.read_bytes())
                self.assertEqual({i.template_id for i in self.attach().store.state.items},set(ids))
        self.root=root
    def test_fenli_insufficient_space_keeps_box(self):
        rows=[NormalItem(2002018,i+10,9999,i) for i in range(32) if i!=7]
        self.mall=self.attach([*rows,NormalItem(2491070,5,1,7,flags=1)])
        self.handler=self.handler_for(self.mall);self.mall.persist()
        before=self.mall.store.path.read_bytes()
        self.assertLess(error(self.handler.handle_request(0x3e80,request())),0)
        self.assertEqual(before,self.mall.store.path.read_bytes())
        self.assertEqual(self.mall.items.bag.items[(2,7)].template_id,2491070)
    def test_fenli_unknown_target_binding_does_not_unbind(self):
        self.mall=self.attach([NormalItem(2491070,5,1,7,flags=0)])
        self.handler=self.handler_for(self.mall);self.mall.persist()
        before=self.mall.store.path.read_bytes()
        self.assertLess(error(self.handler.handle_request(0x3e80,request())),0)
        self.assertEqual(before,self.mall.store.path.read_bytes())
    def test_career_gift_catalog_all_branches_commit_and_reload(self):
        rules=[row for row in self.gifts['items'].values() if row.get('mode')=='native_career']
        self.assertGreaterEqual(len(rules),48)
        root=self.root
        for row in rules:
            for career,grants in row['career_grants'].items():
                with self.subTest(box=row['id'],career=career):
                    self.root=root/f"{row['id']}_{career}";self.root.mkdir()
                    mall=self.attach([NormalItem(row['id'],5,1,7,flags=1)])
                    handler=self.handler_for(mall,dict(ROLE,career=career,level=200))
                    self.assertEqual(error(handler.handle_request(0x3e80,request())),0)
                    expected={}
                    for grant in grants:
                        expected[grant['template_id']]=expected.get(grant['template_id'],0)+grant['count']
                    actual={}
                    for item in self.attach().store.state.items:
                        actual[item.template_id]=actual.get(item.template_id,0)+getattr(item,'count',1)
                    self.assertEqual(actual,expected)
        self.root=root
    def test_career_gift_unsupported_career_keeps_item(self):
        self.mall=self.attach([NormalItem(1001952,5,1,7,flags=1)])
        self.handler=self.handler_for(self.mall,dict(ROLE,career=5,level=200));self.mall.persist()
        before=self.mall.store.path.read_bytes()
        self.assertLess(error(self.handler.handle_request(0x3e80,request())),0)
        self.assertEqual(before,self.mall.store.path.read_bytes())
    def test_merge_respects_binding_and_stack_limit(self):
        self.mall.items.bag.items[(2,0)]=NormalItem(180932,6,9998,0,flags=1)
        self.mall.items.bag.items[(2,1)]=NormalItem(180932,7,2,1,flags=0);self.mall.persist()
        self.handler.handle_request(0x3e80,request())
        self.assertEqual(self.mall.items.bag.items[(2,0)].count,9999)
        self.assertEqual(self.mall.items.bag.items[(2,1)].count,2)
    def test_unbound_box_level_and_bound_inheritance(self):
        box=NormalItem(1410005,5,2,7);mall=self.attach([box]);handler=self.handler_for(mall)
        self.assertLess(error(handler.handle_request(0x3e80,request())),0)
        handler.role=dict(ROLE,level=90);self.assertEqual(error(handler.handle_request(0x3e80,request(2))),0)
        self.assertEqual(next(i for i in mall.store.state.items if i.template_id==180932).flags,0)
    def test_disk_failure_does_not_consume_or_emit_success(self):
        self.mall.persist();before=self.mall.store.path.read_bytes();old=copy.deepcopy(self.mall.store.state)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failed')):
            with self.assertRaises(OSError):self.handler.handle_request(0x3e80,request())
        self.assertEqual(self.mall.store.state,old);self.assertEqual(before,self.mall.store.path.read_bytes())
        self.assertEqual(self.mall.items.bag.items[(2,7)].count,32)
    def test_batch_choice_foreign_owner_and_cooldown(self):
        for packet in (request(action=7),request(batch=2),request(reward=1)):
            self.assertLess(error(self.handler.handle_request(0x3e80,packet)),0)
        with self.assertRaises(ValueError):self.handler.handle_request(0x3e80,request(actor=ACTOR+1))
        self.handler.handle_request(0x3e80,request(2))
        self.assertLess(error(self.handler.handle_request(0x3e80,request(3))),0)
        self.now[0]+=.21;self.assertEqual(error(self.handler.handle_request(0x3e80,request(3))),0)
    def test_gm_mall_wardrobe_state_survives_open(self):
        from fashion_protocol import build_set_wire
        self.mall.store.commit_inventory(self.mall.store.state.items,self.mall.store.state.powers,{},
            fashion_owned={8047:0},fashion_sets={1:build_set_wire(name='look').hex()},fashion_active=1)
        self.mall._restore();execute(self.mall,{'action':'wallet','currency':'points','amount':123},'a'*32)
        self.handler.handle_request(0x3e80,request());loaded=self.attach().store.state
        self.assertEqual(loaded.fashion_owned,{8047:0});self.assertEqual(loaded.fashion_active,1)
        self.assertEqual(loaded.wallets['points'],1000123);self.assertIn('a'*32,loaded.gm_history)
    def test_original_catalog_all_recipes_are_resolved_literal_items(self):
        self.assertGreaterEqual(len(self.gifts['items']),1000)
        for row in self.gifts['items'].values():
            if row.get('mode')=='offline_equal_choice':
                self.assertGreaterEqual(len(row['random_choices']),2)
                if row['id']==2220165:self.assertEqual([g[0]['template_id'] for g in row['random_choices']],[2220166,2220167])
                grants=[g for choice in row['random_choices'] for g in choice]
            elif row.get('mode')=='native_select':
                self.assertEqual(row['choose_num'],1)
                self.assertEqual([choice['index'] for choice in row['choices']],list(range(len(row['choices']))))
                grants=[g for choice in row['choices'] for g in choice['grants']]
            elif row.get('mode')=='native_career':
                grants=[g for choice in row['career_grants'].values() for g in choice]
            elif row.get('mode')=='native_gender':
                self.assertEqual(set(row['gender_grants']),{0,1,2})
                grants=[g for choice in row['gender_grants'].values()for g in choice]
            elif row.get('mode')=='native_simple_rewards':
                self.assertTrue(row['grants']or row['wallet_grants'])
                grants=row['grants']
            elif row.get('mode')=='native_equipment':
                self.assertGreater(row['required_free_slots'],0)
                grants=row['grants']
            elif row.get('mode')=='native_weighted_normal':
                grants=[*row['grants'],*[g for d in row['weighted_draws']for c in d['choices']for g in c['grants']]]
            elif row.get('mode')=='native_cached_random':
                grants=[*row['grants'],*[g for p in row['cached_pools']for d in p['groups']for c in d['choices']for g in c['grants']]]
            else:
                self.assertEqual(len(parse_fixed(row['script'])),len(row['grants']))
                grants=row['grants']
            for grant in grants:self.assertIn(grant['template_id'],self.catalog.policies)
        for script in ('AddGoods(180932,1);evil()','if x then AddGoods(180932,1) end','AddGoods(1,-1)','AddGoods(x,1)','AddGoods(1,1+1)'):
            with self.subTest(script=script),self.assertRaises(ValueError):parse_fixed(script)
    def test_coordinator_dispatches_real_use_before_legacy_inventory(self):
        from test_career_session_integration import CareerSessionTests
        case=CareerSessionTests();case.setUp()
        try:
            role=case.session.roles.roles[0];case.select(case.session,role)
            mall=case.session.active[2]
            execute(mall,{'action':'grant','template_id':1410008,'count':2,'bound':0},'b'*32)
            item=next(i for i in mall.store.state.items if i.template_id==1410008)
            packets=case.session.handle_request(0x3e80,request(slot=item.position,actor=role['actor_id']))
            self.assertEqual(error(packets),0)
            self.assertTrue(any(i.template_id==180932 for i in mall.store.state.items))
        finally:case.tearDown()

    def test_approved_random_both_choices_then_native_equipment_boxes(self):
        self.mall.items.bag.items={(2,7):NormalItem(2220165,5,2,7,flags=1)};self.mall.persist()
        choices=iter((0,1));self.handler.randbelow=lambda n:next(choices)
        for tick,target in ((1,2220166),(2,2220167)):
            self.now[0]+=1
            self.assertEqual(error(self.handler.handle_request(0x3e80,request(tick))),0)
            self.assertTrue(any(i.template_id==target for i in self.mall.store.state.items))
        self.assertFalse(any(i.template_id==2220165 for i in self.mall.store.state.items))
        self.assertEqual(sum(i.count for i in self.mall.store.state.items),2)
        for tick,box_id,target_id in ((3,2220166,4017424),(4,2220167,4017427)):
            box=next(i for i in self.mall.store.state.items if i.template_id==box_id)
            self.assertEqual(error(self.handler.handle_request(0x3e80,request(tick,slot=box.position))),0)
            gear=next(i for i in self.mall.store.state.items if i.template_id==target_id)
            self.assertIs(type(gear),EquipmentItem);self.assertEqual(gear.flags,1)
        loaded=self.attach().store.state
        self.assertEqual({i.template_id for i in loaded.items},{4017424,4017427})
        self.assertEqual(loaded.wallets,self.mall.store.state.wallets)

    def test_random_receipt_retries_do_not_redraw_or_consume_again(self):
        self.mall.items.bag.items={(2,7):NormalItem(2220165,5,2,7)};self.mall.persist()
        draws=[];self.handler.randbelow=lambda n:(draws.append(n) or 1)
        packet=request();self.handler.handle_request(0x3e80,packet)
        before=self.mall.store.path.read_bytes()
        self.handler.handle_request(0x3e80,packet)
        loaded=self.attach();handler=self.handler_for(loaded)
        handler.randbelow=lambda n:self.fail('committed retry must not draw')
        self.assertEqual(error(handler.handle_request(0x3e80,packet)),0)
        self.assertEqual(draws,[2]);self.assertEqual(before,loaded.store.path.read_bytes())
        self.assertEqual(next(i for i in loaded.store.state.items if i.template_id==2220167).count,1)

    def test_opened_mount_materials_can_collect_and_persist_in_wardrobe(self):
        from native_fashion import Fashion
        from fashion_protocol import build_set_wire
        self.mall.items.bag.items={(2,7):NormalItem(2220166,5,1,7),(2,8):NormalItem(2220167,6,1,8)};self.mall.persist()
        for tick,slot in ((1,7),(2,8)):
            self.assertEqual(error(self.handler.handle_request(0x3e80,request(tick,slot=slot))),0)
        fashion=Fashion(self.mall,ROLE,lambda *a,**kw:None)
        for tick,tid in ((3,4017424),(4,4017427)):
            item=next(i for i in self.mall.store.state.items if i.template_id==tid)
            body=struct.pack('>BBHi',1,2,item.position,0)
            packet=struct.pack('>IIIIQI',28+len(body),0x48a,0,tick,ACTOR,0x48a)+body
            result=fashion.handle_request(0x48a,packet)
            self.assertEqual(struct.unpack_from('>i',result[-1],12)[0],0)
        self.assertEqual(self.mall.store.state.fashion_owned,{3983:0,3986:0})
        ids=[0]*35;ids[13]=3986;self.assertIsNone(fashion.validate_outfit(ids))
        wire=build_set_wire(ids,name='mount')
        fashion.commit(sets={1:wire.hex()},active=1)
        loaded=self.attach().store.state
        self.assertEqual(loaded.fashion_owned,{3983:0,3986:0})
        self.assertEqual(loaded.fashion_sets[1],wire.hex())

    def test_random_full_bag_and_disk_error_keep_box_and_wallet(self):
        rows=[NormalItem(2002018,10+i,9999,i) for i in range(32) if i!=7]
        self.mall.items.bag.items={(2,i.position):i for i in [*rows,NormalItem(2220165,5,2,7)]};self.mall.persist()
        self.handler.randbelow=lambda n:0;before=self.mall.store.path.read_bytes()
        self.assertLess(error(self.handler.handle_request(0x3e80,request())),0)
        self.assertEqual(before,self.mall.store.path.read_bytes())
        self.mall.items.bag.items={(2,7):NormalItem(2220165,5,2,7)};self.mall.persist();before=self.mall.store.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failure')):
            with self.assertRaises(OSError):self.handler.handle_request(0x3e80,request(2))
        self.assertEqual(before,self.mall.store.path.read_bytes())
        self.assertEqual(self.mall.items.bag.items[(2,7)].count,2)

    def test_equipment_compiler_keeps_unknown_unbound_templates_rejected(self):
        source=json.loads((Path(__file__).parent/'gifts/item_gift_rows.json').read_text(encoding='utf-8'))['items']['2220166']
        bindings={2220166:2}
        compiled=compile_row(source,self.catalog.items,bindings)
        self.assertIsNone(compiled['grants'][0]['binding'])
        with self.assertRaisesRegex(ValueError,'unknown_reward_binding'):
            compile_row(source,self.catalog.items,{2220166:0})
        explicit=dict(source,other_effect='AddGoods(4017424,1,true)')
        self.assertTrue(compile_row(explicit,self.catalog.items,{2220166:0})['grants'][0]['bound'])
        explicit=dict(source,other_effect='AddGoods(4017424,1,false)')
        with self.assertRaisesRegex(ValueError,'unknown_reward_binding'):
            compile_row(explicit,self.catalog.items,bindings)

if __name__=='__main__':unittest.main()

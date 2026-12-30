"""Real native fixed boxes, temporary saves, atomicity and route regression."""
from pathlib import Path
from types import SimpleNamespace
from dataclasses import replace
import copy,json,struct,sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gift_catalog import load_catalog,parse_fixed,compile_row,reward_grants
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
    def test_20261094_wash_face_bundle_opens_99_and_reloads_198_pills(self):
        self.mall=self.attach([NormalItem(20261094,501,99,7,flags=1)])
        self.handler=self.handler_for(self.mall)
        packets=self.handler.handle_request(0x3e80,request(batch=99))
        self.assertEqual(error(packets),0)
        used,=[p for p in packets if op(p)==0x3e84]
        self.assertEqual(struct.unpack_from('>iiB',used,12),(20261094,99,1))
        self.assertEqual([(i.template_id,i.count,i.flags) for i in self.mall.store.state.items],[(150300,198,1)])
        restored=self.attach().store.state
        self.assertEqual([(i.template_id,i.count,i.flags) for i in restored.items],[(150300,198,1)])

    def test_mid_autumn_bundle_grants_the_declared_rewards_once(self):
        from native_item_lifetime import initial_fields, rules

        source = NormalItem(2410139, 5, 1, 7, flags=1, expire_time=200)
        mall = self.attach([source])
        store = mall.store
        store.wall_clock = lambda: self.now[0]
        mall.persist()
        before = store.path.read_bytes()
        underlevel = self.handler_for(mall, dict(ROLE, level=29))
        self.assertEqual(error(underlevel.handle_request(0x3e80, request(tick=701))), -120008)
        self.assertEqual(store.path.read_bytes(), before)

        handler = self.handler_for(mall, dict(ROLE, level=30))
        self.now[0] = 200
        self.assertEqual(error(handler.handle_request(0x3e80, request(tick=702))), -120008)
        self.assertEqual(store.path.read_bytes(), before)
        self.now[0] = 100
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated write failure')):
            self.assertEqual(error(handler.handle_request(0x3e80, request(tick=703))), -120008)
        self.assertEqual(store.path.read_bytes(), before)

        opening = request(tick=703)
        self.assertEqual(error(handler.handle_request(0x3e80, opening)), 0)
        saved = store.path.read_bytes()
        self.assertEqual(error(handler.handle_request(0x3e80, opening)), 0)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(rules()['2410139']['expire_type'], 1)
        self.assertEqual(initial_fields(2410139, self.now[0]), (0, 0))
        restored = self.attach().store.state
        self.assertEqual(restored.wallets['bound_silver'], 500000)
        self.assertEqual({i.template_id: (i.count, i.flags) for i in restored.items},
                         {150020: (2, 1), 2400020: (20, 1), 3000008: (4, 1)})

    def test_bulk_fixed_bundle_batch_opens_match_rewards_wallets_and_cold_reload(self):
        ids=(1001847,1801034,1801043,2490269,2490658,2490659,2491135,2491181,
             2491407,2491408,2491409,3000353,20271056,20271057,20271058,20271059,
             40103322,40103333,40103334,1001118,1001376,1001408,1001409,1001415,
             1001837,1001838,1001839,1001840,1001848,1801435,2400221,2490982,
             3000137,3000344)
        root=self.root
        for tid in ids:
            for source_flags in (0,1):
                with self.subTest(bundle=tid,source_flags=source_flags):
                    self.root=root/f'{tid}-{source_flags}';self.root.mkdir()
                    row=self.gifts['items'][str(tid)]
                    mall=self.attach([NormalItem(tid,5,1,7,flags=source_flags)])
                    level=max(1,row['min_level'])
                    handler=self.handler_for(mall,dict(ROLE,level=level))
                    starting_wallets=dict(mall.store.state.wallets)
                    self.assertEqual(error(handler.handle_request(0x3e80,request())),0)
                    expected_items={}
                    for grant in row['grants']:
                        bound=grant['bound']
                        if bound is None:bound=bool(source_flags&1) or row['binding'] in (1,2)
                        bound=bool(bound) or grant['binding']==2
                        key=(grant['template_id'],int(bound))
                        expected_items[key]=expected_items.get(key,0)+grant['count']
                    actual_items={}
                    for item in mall.store.state.items:
                        key=(item.template_id,item.flags)
                        actual_items[key]=actual_items.get(key,0)+getattr(item,'count',1)
                    self.assertEqual(actual_items,expected_items)
                    expected_wallets=starting_wallets
                    for grant in row['wallet_grants']:
                        currency=grant['currency']
                        expected_wallets[currency]=expected_wallets.get(currency,0)+grant['count']
                    self.assertEqual(mall.store.state.wallets,expected_wallets)
                    restored=self.attach().store.state
                    reloaded_items={}
                    for item in restored.items:
                        key=(item.template_id,item.flags)
                        reloaded_items[key]=reloaded_items.get(key,0)+getattr(item,'count',1)
                    self.assertEqual(reloaded_items,expected_items)
                    self.assertEqual(restored.wallets,expected_wallets)
        self.root=root
    def test_phase163_extra_fixed_bundle_batch_opens_all_sources_and_reloads(self):
        ids=(1001010,1001038,1001039,1001040,1001136,1001164,1001165,1001208,
             1001262,1001414,1001418,1001552,1001570,1001607,1400024,1400025,
             1801044,1801045,1801068,1801070,1801078,1801084,1801092,1801116,
             1801182,2400178,2400186,2400220,2490112,2490180,2490184,2490185,
             2490282,2490283,2490321,2490322,2490549,2490550,2490621,2490668,
             2490725,2490727,20261092,20261093,20271048,20271051,20271060,
             40103072,40103302)
        root=self.root
        for tid in ids:
            for source_flags in (0,1):
                with self.subTest(bundle=tid,source_flags=source_flags):
                    self.root=root/f'{tid}-{source_flags}';self.root.mkdir()
                    row=self.gifts['items'][str(tid)]
                    mall=self.attach([NormalItem(tid,5,1,7,flags=source_flags)])
                    handler=self.handler_for(mall,dict(ROLE,level=max(1,row['min_level'])))
                    starting_wallets=dict(mall.store.state.wallets)
                    self.assertEqual(error(handler.handle_request(0x3e80,request())),0)
                    expected_items={}
                    for grant in row['grants']:
                        bound=grant['bound']
                        if bound is None:bound=bool(source_flags&1) or row['binding'] in (1,2)
                        bound=bool(bound) or grant['binding']==2
                        key=(grant['template_id'],int(bound))
                        expected_items[key]=expected_items.get(key,0)+grant['count']
                    actual_items={}
                    for item in mall.store.state.items:
                        key=(item.template_id,item.flags)
                        actual_items[key]=actual_items.get(key,0)+getattr(item,'count',1)
                    self.assertEqual(actual_items,expected_items)
                    expected_wallets=starting_wallets
                    for grant in row['wallet_grants']:
                        currency=grant['currency']
                        expected_wallets[currency]=expected_wallets.get(currency,0)+grant['count']
                    self.assertEqual(mall.store.state.wallets,expected_wallets)
                    restored=self.attach().store.state
                    reloaded_items={}
                    for item in restored.items:
                        key=(item.template_id,item.flags)
                        reloaded_items[key]=reloaded_items.get(key,0)+getattr(item,'count',1)
                    self.assertEqual(reloaded_items,expected_items)
                    self.assertEqual(restored.wallets,expected_wallets)
        self.root=root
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
            io_failed = self.handler.handle_request(0x3e80,request())
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(self.mall.store.state,old);self.assertEqual(before,self.mall.store.path.read_bytes())
        self.assertEqual(self.mall.items.bag.items[(2,7)].count,32)
    def test_tingxia_box_preserves_can_learn_condition_rewards_and_replay(self):
        source=NormalItem(2020124,501,1,7,flags=1)
        self.mall=self.attach([source]);role=dict(ROLE,level=30)
        self.handler=self.handler_for(self.mall,role)
        packet=request()
        before=self.mall.store.path.read_bytes() if self.mall.store.path.exists() else None
        self.assertEqual(error(self.handler.handle_request(0x3e80,packet)),0)
        state=self.mall.store.state
        rewards={item.template_id:item for item in state.items}
        self.assertEqual(set(rewards),{2020125,8106665})
        self.assertEqual((rewards[2020125].flags,rewards[8106665].flags),(1,1))
        self.assertEqual(state.skill_books.get('literal',dict(items=[],receipts={}))['items'],[])
        after=self.mall.store.path.read_bytes()
        self.assertNotEqual(before,after)
        self.assertEqual(error(self.handler.handle_request(0x3e80,packet)),0)
        self.assertEqual(after,self.mall.store.path.read_bytes())
        restored=self.attach().store.state
        self.assertEqual({item.template_id for item in restored.items},{2020125,8106665})

        self.root=self.root/'already-learned';self.root.mkdir()
        rejected=self.attach([NormalItem(2020124,502,1,7,flags=1)])
        learned=copy.deepcopy(rejected.store.state)
        learned.skill_books['literal']=dict(items=[2020125],receipts={})
        rejected.store._commit(learned);rejected._restore()
        rejected=self.attach()
        handler=self.handler_for(rejected,role)
        rejected.persist();disk=rejected.store.path.read_bytes();old=copy.deepcopy(rejected.store.state)
        replies=handler.handle_request(0x3e80,request(tick=2))
        self.assertLess(error(replies),0)
        self.assertEqual(rejected.store.state,old)
        self.assertEqual(rejected.store.path.read_bytes(),disk)
        self.assertEqual(rejected.items.bag.items[(2,7)],NormalItem(2020124,502,1,7,flags=1))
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
        from gift_xinfa_trade_rules import trade_rules
        dunwu=trade_rules()
        original_rows=json.loads((Path(__file__).resolve().parent/'gifts/item_gift_rows.json').read_bytes())['items']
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
            elif row.get('mode')in('native_simple_rewards','native_reusable_wallet_rewards'):
                self.assertTrue(row['grants']or row['wallet_grants'])
                grants=row['grants']
            elif row.get('mode')=='native_equipment':
                if row['id'] in range(17012,17032):
                    self.assertEqual((row['condition'],row['required_free_slots']),('',0))
                else:
                    self.assertGreater(row['required_free_slots'],0)
                grants=row['grants']
            elif row.get('mode')=='native_head_print':
                if row['head_print'] not in (9001,9170):
                    from native_head_print import EVENT_TIMED_PRINTS
                    if row['id'] in EVENT_TIMED_PRINTS:
                        style,seconds,notice=EVENT_TIMED_PRINTS[row['id']]
                        self.assertEqual((row['head_print'],row['script']),
                            (style,f"LuaActorAddHeadPrint({style},{seconds}) LuaSendNotice('{notice}')"))
                    else:
                        from charm_catalog import reward_uses
                        source=reward_uses()
                        self.assertIn(str(row['head_print']),source['head_prints'])
                        self.assertEqual(row['script'],source['items'][str(row['id'])]['other_effect'])
                else:
                    self.assertIn(row['head_print'],(9001,9170))
                self.assertEqual(row['grants'],[])
                grants=row['grants']
            elif row.get('mode')=='native_avatar_frame':
                self.assertEqual(row['script'],
                    f"LuaActorAddPersonaliseData({row['avatar_frame']},{row['avatar_frame_seconds']}) "
                    f"LuaSendNotice('{row['avatar_frame_notice']}')")
                self.assertIn('头像框',row['avatar_frame_notice'])
                self.assertEqual(row['grants'],[])
                grants=row['grants']
            elif row.get('mode')=='native_card_background':
                self.assertEqual(row['script'],
                    f"LuaActorAddPersonaliseData({row['card_background']},{row['card_background_seconds']}) "
                    f"LuaSendNotice('{row['card_background_notice']}')")
                self.assertIn('背景',row['card_background_notice'])
                self.assertEqual(row['grants'],[])
                grants=row['grants']
            elif row.get('mode')=='native_head_image':
                self.assertEqual(row['script'],
                    f"LuaActorAddPersonaliseData({row['head_image']},{row['head_image_seconds']}) LuaSendNotice('{row['head_image_notice']}')")
                self.assertIn('头像',row['head_image_notice'])
                self.assertNotIn('头像框',row['head_image_notice'])
                self.assertIn('头像',row['head_image_duplicate'])
                self.assertEqual(row['grants'],[])
                grants=row['grants']
            elif row.get('mode')=='native_wallpaper':
                self.assertEqual(row['id'],240000+row['wallpaper'])
                self.assertEqual(row['grants'],[])
                grants=row['grants']
            elif row.get('mode')=='native_child_skill_book':
                if isinstance(row['child_skill'],dict):
                    from child_skill_books import combined_book
                    self.assertEqual(row['script'],combined_book()['book']['item']['other_effect'])
                    self.assertEqual(set(row['child_skill']),set(map(str,range(14))))
                else:
                    self.assertEqual(row['script'],f"LearnChildSkill({row['child_skill']})")
                self.assertEqual(row['grants'],[])
                grants=row['grants']
            elif row.get('mode')=='native_medal_unlock':
                self.assertIn(row['medal']['tier'],(2,3))
                self.assertEqual(row['grants'],[])
                grants=row['grants']
            elif row.get('mode')=='native_charm_reward':
                original=original_rows[str(row['id'])]
                self.assertEqual(row['script'],original['other_effect'])
                self.assertEqual(len(set(row['charm_unlock'])&{'background','title','fashions'}),1)
                self.assertEqual(row['grants'],[])
                grants=row['grants']
            elif row.get('mode')=='native_footprint':
                from native_footprints import BUFFS, DURATION, WEEK_BUFFS, WEEK_DURATION
                buff,duration=(BUFFS[row['id']],DURATION) if row['id'] in BUFFS else (
                    WEEK_BUFFS[row['id']],WEEK_DURATION)
                self.assertEqual((row['footprint'],row['footprint_duration'],row['script'],row['grants']),
                    (buff,duration,f'ActorAddBuff({buff},{duration})',[]))
                grants=row['grants']
            elif row.get('mode')=='native_villa_template_book':
                self.assertTrue(row['script'].startswith(f"LuaVillaUnlockTemplate({row['villa_template']})"))
                self.assertTrue(all(g['count']==1 and g['bound'] for g in row['grants']))
                grants=row['grants']
            elif row.get('mode')=='native_villa_furniture_book':
                self.assertTrue(row['villa_furniture'])
                self.assertFalse(row['grants'])
                grants=row['grants']
            elif row.get('mode')=='native_hair_palette':
                from native_hair_palette import boards
                first,second,_=boards()[row['hair_palette']]
                original=original_rows[str(row['id'])]
                self.assertEqual(row['script'],original['other_effect'])
                self.assertIn(row['script'],(f'LuaFashionAddPalette({first},{second})',f'LuaFashionAddPalette({second},{first})'))
                self.assertEqual(row['grants'],[])
                grants=row['grants']
            elif row.get('mode')=='native_tie_dye_pattern':
                from native_fashion_tie_dye import catalog
                pattern=row['tie_dye_pattern']
                self.assertEqual(catalog()['patterns'][str(pattern)]['item'],row['id'])
                self.assertEqual(row['script'],f"UnlockTieDyePattern({pattern});LuaSendNotice('{row['pattern_notice']}');")
                self.assertFalse(row['grants'])
                grants=row['grants']
            elif row.get('mode')=='native_bliss_flower':
                from native_bliss_flower import ITEM, SCRIPT
                self.assertEqual((row['id'],row['script'],row['grants']),(ITEM,SCRIPT,[]))
                grants=row['grants']
            elif row.get('mode') in ('native_firework_ash', 'native_timed_appearance'):
                from native_bliss_flower import FRAGRANCE, FRAGRANCE_ITEM, FRAGRANCE_SECONDS
                from native_firework_ashes import ITEMS
                buff, duration, binding = ((FRAGRANCE, FRAGRANCE_SECONDS, 2) if row['id'] == FRAGRANCE_ITEM
                                           else ITEMS[row['id']])
                self.assertEqual((row['script'],row['timed_appearance'],row['binding'],row['grants']),
                                 (f'ActorAddBuff({buff},{duration})',(buff,duration),binding,[]))
                grants=row['grants']
            elif row.get('mode')=='native_photo_weather':
                self.assertEqual((row['id'],row['photo_weather'],row['grants']),(1083961,37,[]))
                grants=row['grants']
            elif row.get('mode')=='offline_original_drop_pool':
                grants=reward_grants(row)
            elif row.get('mode')in('native_weighted_normal','native_weighted_refreshing','native_weighted_pity','native_weighted_generic',
                                  'native_nonrepeat_fashion','native_nonrepeat_reward','native_league_victory'):
                grants=[*row['grants'],*[g for d in row['weighted_draws']for c in d['choices']for g in c['grants']]]
            elif row.get('mode')=='offline_progressive_pity':
                from offline_gift_probability import ENABLED,COUNTER_KEYS
                self.assertIn(row['id'],ENABLED)
                self.assertEqual(row['progress_key'],COUNTER_KEYS[row['id']])
                self.assertEqual({choice['rare'] for choice in row['progressive_choices']}, {False,True})
                grants=reward_grants(row)
            elif row.get('mode')=='native_cached_random':
                grants=[*row['grants'],*[g for p in row['cached_pools']for d in p['groups']for c in d['choices']for g in c['grants']]]
            elif str(row['id'])in dunwu:
                self.assertEqual(row,dunwu[str(row['id'])])
                grants=row['grants']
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
            reply=next(p for p in result if op(p)==0x48b)
            self.assertEqual(struct.unpack_from('>i',reply,12)[0],0)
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
            io_failed = self.handler.handle_request(0x3e80,request(2))
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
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

    def test_villa_furniture_book_keeps_placed_counts_on_award_replay_and_reload(self):
        import housing_villa_catalog as villa
        from housing_placement_protocol import EntityCreate, pack_create_entity
        from static.mall.test_housing_placement_protocol import native_decode

        book = next(row for row in self.gifts['items'].values()
                    if 'villa_furniture' in row and any(len(op) == 2 for op in row['villa_furniture']))
        tid, amount = next(op for op in book['villa_furniture'] if len(op) == 2)
        mall = self.attach([NormalItem(book['id'], 5, 1, 7, flags=1)])
        handler = self.handler_for(mall, dict(ROLE, level=200))
        handler.housing = SimpleNamespace(is_sumeru=lambda: False)
        land = next(iter(villa.local_lands()))
        placed = EntityCreate(0x70000000000000aa, tid, land, (86400., 316800., 50117.375),
                              (0., 0., 0., 1.), 0, 10, 0, 0, 0, bytes(4))
        draft = copy.deepcopy(mall.store.state)
        draft.furniture = {tid: 2}
        draft.villa_furniture = dict(land=land, version=1,
                                    entities=[pack_create_entity(placed).hex()], receipts={})
        mall.store._commit(draft)
        mall._restore()
        command = request()
        packets = handler.handle_request(0x3e80, command)
        self.assertEqual(error(packets), 0)
        delta, = [packet for packet in packets if op(packet) == 0x72C1]
        self.assertEqual(native_decode(0x72C1, delta[12:]), (0, len(delta)-12))
        rows = {row[0]: row[1:] for row in struct.iter_unpack('>HBII', delta[17:])}
        self.assertEqual(rows[tid], (0, 2+amount, 1))
        reloaded = self.attach()
        self.assertEqual(reloaded.store.state.villa_furniture, draft.villa_furniture)
        saved = mall.store.path.read_bytes()
        replay = handler.handle_request(0x3e80, command)
        full, = [packet for packet in replay if op(packet) == 0x72C0]
        self.assertEqual(native_decode(0x72C0, full[12:]), (0, len(full)-12))
        rows = {row[0]: row[1:] for row in struct.iter_unpack('>HBII', full[17:])}
        self.assertEqual(rows[tid], (0, 2+amount, 1))
        self.assertEqual(mall.store.path.read_bytes(), saved)

if __name__=='__main__':unittest.main()

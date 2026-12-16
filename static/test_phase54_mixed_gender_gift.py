"""阅文极礼：原14件实体及双货币、全部奖励消费者和原子事务。"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import shutil
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from gift_gender_rules import compile_gender
from money_protocol import build_money_sync
from native_mall_catalog import MallCatalog
from native_items import NormalItem
from native_purchase_store import MAX_MONEY,PurchaseStore
from static import test_phase51_gender_gifts as gender_fixture
from static.test_phase49_original_fixed_bindings import request,result

ROOT=Path(__file__).resolve().parents[1]
WALL=1796011200.
BOX=1001156


class MixedGenderGiftTests(unittest.TestCase):
    connect=gender_fixture.GenderGiftCompletionTests.connect

    @classmethod
    def setUpClass(cls):
        cls.baseline=json.loads((ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase54_mixed_gender_gift_baseline_20261130.json').read_bytes())
        cls.rules=load_catalog();cls.mall_catalog=MallCatalog()
        cls.rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies=json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def setUp(self):
        temp=TemporaryDirectory(prefix='phase54_mixed_gender_');self.addCleanup(temp.cleanup)
        self.root=Path(temp.name);self.wall=[WALL];self.mono=[100.];self.events=[]

    def test_exact_original_three_branches_two_wallets_and_every_old_rule(self):
        rule=self.rules['items'][str(BOX)]
        self.assertEqual(rule['mode'],'native_gender');self.assertEqual(rule['script'],self.rows[str(BOX)]['other_effect'])
        self.assertEqual((rule['binding'],rule['min_level'],rule['max_level'],rule['cooldown_ms'],rule['batch_max']),(2,30,0,200,1))
        self.assertEqual(rule['wallet_grants'],self.baseline['wallet_grants'])
        self.assertEqual(rule['wallet_capacity_checks'],[dict(currency='bound_silver',required=0,maximum=500000000000,min_level=1,max_level=200)])
        self.assertEqual(rule['gender_grants'],{int(k):v for k,v in self.baseline['expected_gender_grants'].items()})
        for key,value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),value,key)

    def test_twelve_gender_binding_default_batch_cases_credit_complete_wire_and_cold_replay(self):
        cases=0
        for gender in range(3):
            for flags in (0,1):
                for batch in (0,1):
                    with self.subTest(gender=gender,flags=flags,batch=batch):
                        label=f'{gender}-{flags}-{batch}';mall,gifts,_=self.connect(BOX,gender,flags,label=label)
                        mall.money_template=build_money_sync(mall.actor,range(1000,1038),negative=range(38),
                            weekly=[(i,i+1,i+2,i+3,i+4,i+5) for i in range(38)],
                            accumulated=[(i,i+6,0,i+7,0) for i in range(38)])
                        before=deepcopy(mall.store.state);expected=bytearray(mall.money());raw=request(batch=batch)
                        packets=gifts.handle_request(0x3E80,raw);self.assertEqual(result(packets),0,self.events[-1:])
                        self.assertEqual(Counter(i.template_id for i in mall.store.state.items),
                                         Counter(g['template_id'] for g in self.baseline['expected_gender_grants'][str(gender)]))
                        self.assertEqual(len(mall.store.state.items),14)
                        self.assertTrue(all(i.flags==1 and (i.expire_time,i.expire_duration)==(0,0) for i in mall.store.state.items))
                        balances={**before.wallets,'bound_silver':before.wallets.get('bound_silver',0)+10000000,
                                  'bound_points':before.wallets['bound_points']+200000}
                        self.assertEqual(mall.store.state.wallets,balances)
                        for slot,key in ((1,'bound_silver'),(2,'bound_points')):struct.pack_into('>Q',expected,20+slot*8,balances[key])
                        self.assertEqual(next(p for p in packets if int.from_bytes(p[4:8],'big')==0x6CD),bytes(expected))
                        for name,value in vars(before).items():
                            if name not in {'items','wallets','receipts','gift_ready_at','next_guid'}:
                                self.assertEqual(getattr(mall.store.state,name),value,name)
                        saved=mall.store.path.read_bytes();self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
                        self.assertEqual(mall.store.path.read_bytes(),saved)
                        cold,handler,_=self.connect(BOX,gender,flags,label=label)
                        self.assertEqual(cold.store.state,mall.store.state)
                        self.assertEqual(result(handler.handle_request(0x3E80,raw)),0);self.assertEqual(cold.store.path.read_bytes(),saved);cases+=1
        self.assertEqual(cases,12)

    def test_every_gender_disk_failure_rolls_back_both_wallets_all_items_and_receipt(self):
        for gender in range(3):
            mall,gifts,_=self.connect(BOX,gender,label=str(gender));mall.persist()
            before=deepcopy(mall.store.state);saved=mall.store.path.read_bytes();raw=request()
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase54 isolated gift write failure')):
                self.assertLess(result(packets:=gifts.handle_request(0x3E80,raw)),0)
                self.assertEqual([int.from_bytes(p[4:8],'big') for p in packets],[0x3E81])
            self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
            self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0);self.assertEqual(len(mall.store.state.items),14)
            self.assertEqual(mall.store.state.wallets['bound_points'],before.wallets['bound_points']+200000)

    def test_twelve_silver_and_points_exact_capacity_boundaries_are_atomic(self):
        for gender in range(3):
            for currency,credit,maximum in [('bound_silver',10000000,500000000000),('bound_points',200000,MAX_MONEY)]:
                for extra in (0,1):
                    with self.subTest(gender=gender,currency=currency,extra=extra):
                        mall,gifts,_=self.connect(BOX,gender,label=f'{gender}-{currency}-{extra}')
                        state=deepcopy(mall.store.state);state.wallets[currency]=maximum-credit+extra
                        mall.store._commit(state);mall._restore();saved=mall.store.path.read_bytes();before=deepcopy(mall.store.state)
                        err=result(gifts.handle_request(0x3E80,request()))
                        if extra:
                            self.assertLess(err,0);self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
                        else:
                            self.assertEqual(err,0);self.assertEqual(mall.store.state.wallets[currency],maximum);self.assertEqual(len(mall.store.state.items),14)

    def test_fourteen_slots_level_batch_gender_and_exact_cooldown_gates(self):
        for free_count in (12,13):
            free=[slot for slot in range(32) if slot!=7][:free_count]
            mall,gifts,_=self.connect(BOX,label=f'capacity-{free_count}',free=free);mall.persist()
            before=deepcopy(mall.store.state);saved=mall.store.path.read_bytes()
            err=result(gifts.handle_request(0x3E80,request()))
            if free_count==12:
                self.assertLess(err,0);self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
            else:self.assertEqual(err,0);self.assertEqual(len(mall.store.state.items),32)
        for label,gender,level,batch in [('level',0,29,1),('batch',0,150,2),('gender',3,150,1)]:
            mall,gifts,_=self.connect(BOX,gender,label=label,count=2,level=level);mall.persist()
            before=deepcopy(mall.store.state);saved=mall.store.path.read_bytes()
            self.assertLess(result(gifts.handle_request(0x3E80,request(batch=batch))),0)
            self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
        mall,gifts,_=self.connect(BOX,label='cooldown',count=2,level=30)
        self.assertEqual(result(gifts.handle_request(0x3E80,request())),0)
        self.mono[0]=100.199;saved=mall.store.path.read_bytes()
        self.assertLess(result(gifts.handle_request(0x3E80,request(tick=2))),0);self.assertEqual(mall.store.path.read_bytes(),saved)
        self.mono[0]=100.2;self.assertEqual(result(gifts.handle_request(0x3E80,request(tick=2))),0)

    def test_compiler_exact_source_suffix_and_unrecovered_effects_stay_rejected(self):
        row=self.rows[str(BOX)];suffix=self.baseline['original_currency_suffix']
        changes=[dict(other_effect=row['other_effect']+'evil()'),dict(other_effect=row['other_effect'].replace('200000);','200001);')),
            dict(other_effect=row['other_effect'].removesuffix(suffix)),dict(condition='return IsVIP()'),dict(cost_item=1),
            dict(other_effect=row['other_effect'].replace('AddGoods(6000095,1,true)','LuaActorUseRandomBox(9704)'))]
        for change in changes:
            with self.assertRaises(ValueError):compile_gender(dict(row,**change),self.mall_catalog.items,self.policies,money_limits=self.limits)
        with self.assertRaises(ValueError):compile_gender(row,self.mall_catalog.items,self.policies)
        for key in ('2490114','2490548','2400150','182447'):
            self.assertIn(key,self.rules['unsupported'])
        for key in ('1001029','2490079','2490100'):
            self.assertIn(key,self.rules['items'])
        for key in (str(BOX),'6007072','30101161'):
            policy=deepcopy(self.policies);policy[key]['expire_duration']=1
            with self.assertRaises(ValueError):compile_gender(row,self.mall_catalog.items,policy,money_limits=self.limits)


class MixedGenderConsumers(unittest.TestCase):
    def setUp(self):
        from static.test_career_session_integration import CareerSessionTests
        self.case=CareerSessionTests();self.case.setUp();self.addCleanup(self.case.tearDown)
        shutil.copyfile(ROOT/'offline_identity_rules.json',self.case.root/'offline_identity_rules.json')
        self.wall=[WALL];self.mono=[100.];self.tick=3000
        self.role=dict(self.case.session.roles.roles[0],career=5,level=160,map_id=10010,map_x=126214,map_y=92477)
        self.actor=self.role['actor_id']

    def enter(self):
        from native_identity import Identity
        from native_role_store import save_roles
        from static.test_career_session_integration import partner_request
        save_roles(self.case.root/'offline_roles.json',[self.role])
        with (patch('native_mall.PurchaseStore',side_effect=lambda *a,**kw:PurchaseStore(*a,**(kw|dict(wall_clock=lambda:self.wall[0],mono_clock=lambda:self.mono[0])))),
              patch('native_identity.Identity',side_effect=lambda *a,**kw:Identity(*a,clock=lambda:self.wall[0],**kw))):
            session=self.case.fresh();self.case.login(session);self.case.select(session,self.role)
        session.gifts.clock=lambda:self.mono[0]
        session.handle_request(0xD47,partner_request(0xD47,self.actor,struct.pack('>III',10010,0,0)))
        return session,session.active[2]

    def use(self,session,mall,tid):
        from static.test_native_select_gifts import request as use
        item=next(i for i in mall.store.state.items if i.template_id==tid);self.tick+=1
        raw=use(tick=self.tick,slot=item.position,actor=self.actor,indices=(),amounts=())
        packets=session.handle_request(0x3E80,raw);self.assertEqual(result(packets),0,self.case.events[-2:]);return raw

    def test_three_bodies_collect_wear_upgrade_saddle_adopt_pet_learn_action_and_cold_load(self):
        from fashion_protocol import UPGRADE,build_set_wire
        from gm_core import execute
        from literal_skill_books import unlocked
        from role_fashion_projection import project_role_fashion
        from static.test_native_fashion_advance import collect,wardrobe_request
        base_actor=self.actor
        for gender in range(3):
            with self.subTest(gender=gender):
                self.actor=base_actor+gender;self.role['actor_id']=self.actor
                model=bytes.fromhex(self.role['model']);self.role['model']=(struct.pack('>I',gender)+model[4:]).hex()
                session,mall=self.enter()
                initial_items=deepcopy(mall.store.state.items)
                # Each body uses a separate temporary role save and original full gift.
                self.assertFalse(any(i.template_id==BOX for i in mall.store.state.items))
                execute(mall,dict(action='grant',template_id=BOX,count=1,bound=1),f'{5400+gender:032x}')
                self.use(session,mall,BOX)
                ids=[0]*35;expected_projection={}
                for item in [i for i in mall.store.state.items if i.template_id in {4013010,4017310,6000095,6000096,6000097,6000098,6007037,6007042,6007047,6007072,6007073}]:
                    self.tick+=1;ack=collect(session.handle_request,self.actor,item,self.tick)
                    self.assertEqual(ack[0],0);fid=ack[2]
                    definition=session.fashion.definitions[fid];slot=definition['allowed_set_slots'][0]
                    ids[slot]=fid;expected_projection[slot+16]=item.template_id
                self.assertEqual(sum(bool(x) for x in ids),10)
                self.tick+=1;packets=session.handle_request(0x48A,wardrobe_request(self.actor,2,bytes([1])+build_set_wire(ids)+struct.pack('>i',88),self.tick))
                self.assertEqual(struct.unpack_from('>i',next(p for p in packets if int.from_bytes(p[4:8],'big')==0x48B),12)[0],0)
                self.tick+=1;packets=session.handle_request(0x48A,wardrobe_request(self.actor,3,struct.pack('>Bi',1,89),self.tick))
                self.assertEqual(struct.unpack_from('>i',next(p for p in packets if int.from_bytes(p[4:8],'big')==0x48B),12)[0],0)
                projection=project_role_fashion(mall.store.state,now=self.wall[0])['equipment']
                self.assertEqual({slot:projection[slot] for slot in expected_projection},expected_projection)
                self.tick+=1;session.handle_request(0x48A,wardrobe_request(self.actor,3,struct.pack('>Bi',0,90),self.tick))
                self.tick+=1;raw=wardrobe_request(self.actor,UPGRADE,struct.pack('>ii',2608,91),self.tick)
                packets=session.handle_request(0x48A,raw)
                self.assertEqual(struct.unpack_from('>i',next(p for p in packets if int.from_bytes(p[4:8],'big')==0x48B),12)[0],0)
                self.assertEqual(mall.store.state.fashion_owned[2609],0);self.assertEqual(mall.store.state.fashion_owned[2608],0)
                self.assertFalse(any(i.template_id==20160003 for i in mall.store.state.items))
                self.use(session,mall,30101161);self.use(session,mall,88009)
                pets=mall.store.state.identity['activities']['pets']['owned']
                self.assertEqual(len(pets),1);self.assertEqual(next(iter(pets.values()))['type_id'],30101161)
                self.assertIn(900111,unlocked(mall.store.state.skill_books))
                saved=deepcopy(mall.store.state);session.close();session,cold=self.enter()
                self.assertEqual(cold.store.state,saved);self.assertIn(900111,unlocked(cold.store.state.skill_books))
                self.assertEqual(cold.store.state.items[:-1],initial_items)
                self.assertEqual(cold.store.state.items[-1].template_id,570005)
                session.close()

    def test_gift_blueprint_builds_all_five_original_large_house_phases_on_owned_land(self):
        from gm_core import execute
        import housing_construction as construction
        import housing_land_auction as auction
        import housing_land_directory as directory
        import housing_legacy_protocol as wire
        from housing_deed_placement import HOUSE_SIZE
        from static.test_career_session_integration import partner_request
        session,mall=self.enter();execute(mall,dict(action='grant',template_id=BOX,count=1,bound=1),'54'*16)
        self.use(session,mall,BOX);store=mall.store
        parcel=next(key for key,row in directory.parcels().items() if row==(10010,0,HOUSE_SIZE['E_HOUSE_TYPE_LARGE']))
        price,_,duration=auction.terms()[0][parcel];stamp=int(self.wall[0])
        estate=dict(epoch=stamp-180000,lots={str(parcel):[self.actor,price,stamp-duration,stamp,True]},refunds={},houses={})
        (store.path.parent/auction.WORLD_FILE).write_bytes(auction.encode_world(estate))
        execute(mall,dict(action='grant_batch',items=[dict(template_id=550001,count=850,bound=1),
            dict(template_id=550011,count=1250,bound=1)]),'55'*16)
        no_fs=bytes(21);rid=None
        for index,phase in enumerate(construction.rows()[1010]['phases']):
            proposed=deepcopy(store.state);proposed.identity['vitality']['current']=proposed.identity['vitality']['maximum']
            self.assertGreaterEqual(proposed.identity['vitality']['current'],2500);store._commit(proposed);mall._restore()
            before=Counter({i.template_id:i.count if isinstance(i,NormalItem) else 1 for i in store.state.items})
            mid=wire.HOUSE_BUILD_REQ if index==0 else wire.HOUSE_UPGRADE_REQ
            body=(struct.pack('>iQ',1010,parcel) if index==0 else struct.pack('>Q',rid))+no_fs
            packets=session.handle_request(mid,partner_request(mid,self.actor,body));ack=next(p for p in packets if int.from_bytes(p[4:8],'big')==mid+1)
            self.assertEqual(struct.unpack_from('>i',ack,12)[0],0,self.case.events[-2:])
            rid=store.state.legacy_house['active']['rid']
            after=Counter({i.template_id:i.count if isinstance(i,NormalItem) else 1 for i in store.state.items})
            self.assertEqual(before-after,Counter({int(k):v for k,v in phase['materials'].items()}))
            deadline=construction.due(store.state.legacy_house['active']);self.wall[0]=deadline-1
            self.assertFalse(any(int.from_bytes(p[4:8],'big')==construction.HOUSE_DONE for p in session.poll_replies()))
            self.wall[0]=deadline;packets=session.poll_replies()
        self.assertIsNone(store.state.legacy_house['active'])
        self.assertEqual(auction.world_state(store)['houses'][str(parcel)][:2],[rid,1010])
        self.assertFalse(any(i.template_id in (570005,550001,550011) for i in store.state.items))
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==construction.HOUSE_DONE for p in packets))
        session.close();session,cold=self.enter()
        self.assertEqual(auction.world_state(cold.store)['houses'][str(parcel)][:2],[rid,1010])
        self.assertIsNone(cold.store.state.legacy_house['active'])


if __name__=='__main__':unittest.main()

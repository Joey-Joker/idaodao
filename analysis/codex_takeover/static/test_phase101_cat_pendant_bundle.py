from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest

from gift_catalog import load_catalog
from gm_core import execute
from native_gifts import Gifts
from native_items import EquipmentItem
from native_mall_catalog import MallCatalog
from fashion_protocol import build_set_wire
from role_fashion_projection import project_role_fashion
from role_appearance_protocol import encode_avatar,decode_avatar
from static import test_phase58_growth_bundles as growth
from static import test_phase99_affix_fashion_bundles as previous
from static.test_native_fashion_advance import wardrobe_request
from static.test_phase49_original_fixed_bindings import request,result

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT/'phase101_cat_pendant_bundle_baseline_20261202.json'
BOX,ITEM,FASHION = 1801519,8103254,4640

class CatPendantRules(unittest.TestCase):
    setUp = growth.GrowthBundleTests.setUp
    connect = growth.GrowthBundleTests.connect
    test_both_source_flags_default_single_exact_bound_equipment_no_money_and_cold = growth.GrowthBundleTests.test_every_flag_default_single_and_original_max_batch_items_all_money_metadata_and_cold_replay
    test_source_failed_saves_same_bytes_retry = previous.AffixFashionRules.test_both_source_failed_saves_same_bytes_retry
    test_strict_scripts_both_source_reward_lifetime_guards = previous.AffixFashionRules.test_strict_scripts_all_nine_source_reward_lifetimes

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules,cls.mall_catalog = load_catalog(),MallCatalog()
        cls.rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_exact_one_addition_all3819_rules_original_numeric2_and_deferred_behavior(self):
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(3820,2633))
        self.assertEqual(set(self.rules['items'])-set(self.baseline['existing_rule_sha256']),{str(BOX)})
        self.assertEqual(set(self.rules['unsupported']),set(self.baseline['prior_unsupported_ids'])-{str(BOX)})
        self.assertEqual(self.rules['items'][str(BOX)],self.baseline['expected_rules'][str(BOX)])
        for k,v in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][k],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),v,k)
        rule = self.rules['items'][str(BOX)]
        self.assertEqual((rule['binding'],rule['script'],rule['wallet_grants']),(0,'AddGoods(8103254,1,2)',[]))
        self.assertEqual(rule['binding_token_normalization'],'numeric_bind_get_2_to_true')
        self.assertEqual(rule['grants'],[dict(template_id=ITEM,count=1,bound=True,binding=1)])
        self.assertEqual(self.baseline['original_fashions'][str(ITEM)]['allowed_set_slots'],[4,22])
        self.assertIn('1801566',self.rules['unsupported'])

    def test_original_level_batch_full_bag_stack_freed_slot_same_bytes_and_exact200ms(self):
        for label,level,batch in (('level',0,1),('batch',150,2)):
            mall,gifts,_ = self.connect(BOX,label=label,level=level);mall.persist()
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            self.assertLess(result(gifts.handle_request(0x3E80,request(batch=batch))),0)
            self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(before,saved))
        mall,gifts,_ = self.connect(BOX,label='full-bag',count=2,free=[]);mall.persist()
        raw = request();before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        self.assertEqual(len(before.items),before.bag_slots)
        self.assertLess(result(gifts.handle_request(0x3E80,raw)),0)
        self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(before,saved))
        state = deepcopy(before);state.items = [i for i in state.items if i.position!=3]
        mall.store._commit(state);mall._restore()
        self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
        self.assertEqual(len(mall.store.state.items),before.bag_slots)
        self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id==BOX),1)
        self.assertEqual(sum(i.template_id==ITEM for i in mall.store.state.items),1)
        after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
        self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(after,saved))
        self.mono[0] = 100.199;second = request(tick=2)
        self.assertLess(result(gifts.handle_request(0x3E80,second)),0)
        self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(after,saved))
        self.mono[0] = 100.2
        self.assertEqual(result(gifts.handle_request(0x3E80,second)),0)
        self.assertFalse(any(i.template_id==BOX for i in mall.store.state.items))
        self.assertEqual(sum(i.template_id==ITEM for i in mall.store.state.items),2)
        self.assertEqual(len(mall.store.state.items),before.bag_slots)

class CatPendantSessions(unittest.TestCase):
    enter = previous.AffixFashionSessions.enter
    make_fixture = growth.GrowthBundleSessionTests.make_fixture
    packet = previous.AffixFashionSessions.packet
    cold = previous.AffixFashionSessions.cold
    unchanged = previous.AffixFashionSessions.unchanged
    advance = previous.AffixFashionSessions.advance
    fashion_action = previous.AffixFashionSessions.fashion_action

    @classmethod
    def setUpClass(cls):cls.baseline = json.loads(BASELINE.read_bytes())

    def open_source(self,fixture,session,mall,flags,token):
        execute(mall,dict(action='grant',template_id=BOX,count=1,bound=flags),token)
        source, = [i for i in mall.store.state.items if i.template_id==BOX]
        self.assertEqual(source.flags,flags);self.advance(fixture)
        before = deepcopy(mall.store.state);raw = fixture.use(session,mall,BOX)
        item, = [i for i in mall.store.state.items if i.template_id==ITEM]
        self.assertIs(type(item),EquipmentItem);self.assertEqual((item.flags,item.expire_time,item.expire_duration),(1,0,0))
        self.assertEqual(mall.store.state.wallets,before.wallets)
        return item,session.gifts.nonce,raw

    def test_both_flags_actual_equipment_collect_both_original_waist_slots_avatar_io_replay_and_full_cold(self):
        fixture,session,mall,base = self.make_fixture()
        for flags in (0,1):
            mall.store._commit(deepcopy(base));mall._restore()
            item,nonce,opening = self.open_source(fixture,session,mall,flags,f'{10100+flags:032x}')
            session,mall = self.cold(fixture,session,mall)
            self.fashion_action(fixture,session,mall,3,struct.pack('>Bi',0,1010))
            self.fashion_action(fixture,session,mall,1,struct.pack('>BHi',2,item.position,1011),failure=bool(flags))
            self.assertEqual(mall.store.state.fashion_owned[FASHION],0)
            self.assertFalse(any(i.guid==item.guid for i in mall.store.state.items))
            for slot in (4,22):
                self.fashion_action(fixture,session,mall,3,struct.pack('>Bi',0,1012),failure=bool(flags) and slot==22)
                ids = [0]*35;ids[slot] = FASHION
                self.fashion_action(fixture,session,mall,2,bytes([1])+build_set_wire(ids)+struct.pack('>i',1013+slot),failure=bool(flags))
                self.fashion_action(fixture,session,mall,3,struct.pack('>Bi',1,1014+slot),failure=bool(flags))
                projection = project_role_fashion(mall.store.state,now=fixture.wall[0])
                self.assertEqual(projection['equipment'][16+slot],ITEM)
                self.assertEqual(projection['equipment'][16+(22 if slot==4 else 4)],0)
                self.assertEqual(decode_avatar(encode_avatar(projection['equipment']))['equipment'],tuple(projection['equipment']))
                session,mall = self.cold(fixture,session,mall)
                self.assertEqual(project_role_fashion(mall.store.state,now=fixture.wall[0])['equipment'],projection['equipment'])
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            original = Gifts(mall,session.gifts.role,nonce,lambda *a,**kw:None,catalog=session.gifts.catalog)
            self.assertEqual(result(original.handle_request(0x3E80,opening)),0);self.unchanged(mall,before,saved)
        session.close()

    def test_actual_second_source_duplicate_collection_wrong_container_and_wrong_part_keep_equipment(self):
        fixture,session,mall,_ = self.make_fixture()
        item,_,_ = self.open_source(fixture,session,mall,0,f'{10110:032x}')
        self.fashion_action(fixture,session,mall,1,struct.pack('>BHi',2,item.position,1020))
        duplicate,_,_ = self.open_source(fixture,session,mall,1,f'{10111:032x}')
        for container in (1,2):
            fixture.tick += 1;raw = wardrobe_request(fixture.actor,1,struct.pack('>BHi',container,duplicate.position,1021),fixture.tick)
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            replies = session.handle_request(0x48A,raw)
            ack, = [p for p in replies if int.from_bytes(p[4:8],'big')==0x48B]
            self.assertLess(struct.unpack_from('>i',ack,12)[0],0);self.unchanged(mall,before,saved)
        ids = [0]*35;ids[0] = FASHION
        fixture.tick += 1;raw = wardrobe_request(fixture.actor,2,bytes([1])+build_set_wire(ids)+struct.pack('>i',1022),fixture.tick)
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        replies = session.handle_request(0x48A,raw);ack, = [p for p in replies if int.from_bytes(p[4:8],'big')==0x48B]
        self.assertLess(struct.unpack_from('>i',ack,12)[0],0);self.unchanged(mall,before,saved)
        self.assertIn(duplicate,mall.store.state.items);session,mall = self.cold(fixture,session,mall)
        self.assertIn(duplicate,mall.store.state.items);session.close()

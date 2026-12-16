"""原沐月30天/23小时/每次200绑点，及礼盒跨重登冷却。仅临时档。"""
from pathlib import Path
import copy,json,math,struct,sys,unittest
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parent),str(Path(__file__).resolve().parents[1])]
import test_native_gifts as fixtures
from native_gifts import Gifts
from native_purchase_store import Offer,PurchaseStore,PurchaseError,VERSION
from native_items import NormalItem,build_used
from gift_cooldowns import decode,encode,limits
from gift_catalog import compile_row

class ReusableGiftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixtures.GiftTests.setUpClass()
    def setUp(self):
        self.fixture=fixtures.GiftTests();self.fixture.setUp();self.addCleanup(self.fixture.tearDown)
        self.mall=self.fixture.mall;self.wall=1700000000.;self.mall.store.wall_clock=lambda:self.wall
        self.mall.store.purchase(Offer('monthly.acquire',2490019,1,'points',1,1),1,'monthly.purchase');self.mall._restore()
        self.source=next(i for i in self.mall.store.state.items if i.template_id==2490019)
        self.events=[];self.attach_handler()
    def attach_handler(self,nonce='monthly'):
        self.handler=Gifts(self.mall,fixtures.ROLE,nonce,lambda e,**kw:self.events.append((e,kw)),catalog=fixtures.GiftTests.gifts)
    def advance(self,seconds):self.wall+=seconds;self.fixture.now[0]+=seconds
    def reload(self,*,nonce='relogin',mono=None):
        if mono is not None:self.fixture.now[0]=mono
        factory=lambda *a,**kw:PurchaseStore(*a,**kw,wall_clock=lambda:self.wall)
        with patch('native_mall.PurchaseStore',side_effect=factory):self.mall=self.fixture.attach()
        self.attach_handler(nonce)
    def use(self,tick=1,*,batch=0,slot=None):
        packet=fixtures.request(tick,slot=self.source.position if slot is None else slot,batch=batch)
        return self.handler.handle_request(0x3e80,packet)
    def test_original_rule_grants_200_bound_points_without_consuming_source(self):
        row=self.handler.catalog['items']['2490019'];self.assertFalse(row['consume_source'])
        self.assertEqual((row['cooldown_ms'],row['original_use_num']),(82800000,-1))
        before=copy.deepcopy(self.mall.store.state);packets=self.use()
        self.assertEqual(fixtures.error(packets),0);self.assertEqual(self.mall.store.state.items,before.items)
        self.assertEqual(self.mall.store.state.wallets['bound_points'],1000200)
        self.assertEqual(self.mall.store.state.wallets['points'],999999)
        self.assertEqual(self.mall.store.state.wallets['score'],1000000)
        self.assertIn(build_used(2490019,1,1),packets)
        money=next(p for p in packets if fixtures.op(p)==0x6cd)
        self.assertEqual(struct.unpack_from('>Q',money,36)[0],1000200)
        self.assertEqual(self.events[-1][1]['consumed'],0)
        self.assertEqual((self.source.expire_time,self.source.expire_duration),(int(self.wall)+2592000,0))
        doc=json.loads(self.mall.store.path.read_bytes());self.assertEqual(doc['version'],41)
        self.assertEqual(doc['gift_cooldowns'],{'2490019':self.wall+82800})
    def test_cooldown_rejects_new_click_and_relogin_until_exact_23_hours(self):
        self.use();disk=self.mall.store.path.read_bytes()
        self.assertLess(fixtures.error(self.use(2)),0);self.assertEqual(self.mall.store.path.read_bytes(),disk)
        self.advance(82799.9);self.reload(mono=7)
        self.assertLess(fixtures.error(self.use(3)),0);self.assertEqual(self.mall.store.state.wallets['bound_points'],1000200)
        self.advance(.1);self.assertEqual(fixtures.error(self.use(4)),0)
        self.assertEqual(self.mall.store.state.wallets['bound_points'],1000400)
        self.assertEqual(next(i for i in self.mall.store.state.items if i.template_id==2490019),self.source)
    def test_exact_replay_does_not_regrant_or_extend_cooldown_even_after_restart(self):
        self.use();before=copy.deepcopy(self.mall.store.state);disk=self.mall.store.path.read_bytes()
        self.advance(1);self.assertEqual(fixtures.error(self.use()),0)
        self.assertEqual(self.mall.store.state,before);self.assertEqual(self.mall.store.path.read_bytes(),disk)
        self.reload(nonce='monthly',mono=17)
        deadline=self.handler.ready_at[2490019];disk=self.mall.store.path.read_bytes()
        self.assertEqual(fixtures.error(self.use()),0)
        self.assertEqual(self.mall.store.state.wallets['bound_points'],1000200)
        self.assertEqual(self.handler.ready_at[2490019],deadline);self.assertEqual(self.mall.store.path.read_bytes(),disk)
    def test_all_32_eligible_claims_with_cold_reload_then_source_expiry_rejects(self):
        for index in range(32):
            if index:self.advance(82800);self.reload(mono=3)
            self.assertEqual(fixtures.error(self.use(index+1)),0)
            self.assertEqual(self.mall.store.state.wallets['bound_points'],1000000+(index+1)*200)
        self.advance(82800);self.reload(mono=3);disk=self.mall.store.path.read_bytes()
        self.assertLess(fixtures.error(self.use(33)),0)
        self.assertEqual(self.events[-1][1]['reason'],'item_expired')
        self.assertEqual(self.mall.store.path.read_bytes(),disk)
    def test_stack_move_another_copy_and_batch_cannot_bypass_template_cooldown(self):
        self.use();self.mall.store.purchase(Offer('monthly.second',2490019,1,'points',1,1),1,'second.purchase');self.mall._restore()
        source=next(i for i in self.mall.store.state.items if i.template_id==2490019)
        from dataclasses import replace
        self.mall.items.bag.items.pop((2,source.position));self.mall.items.bag.items[(2,23)]=replace(source,position=23)
        self.mall.persist();disk=self.mall.store.path.read_bytes()
        self.assertLess(fixtures.error(self.use(3,slot=23)),0)
        self.assertLess(fixtures.error(self.use(4,batch=2,slot=23)),0)
        self.reload(mono=7);self.assertLess(fixtures.error(self.use(5,slot=23)),0)
        self.assertEqual(self.mall.store.path.read_bytes(),disk)
    def test_disk_failure_rolls_back_reward_cooldown_receipt_and_source(self):
        disk=self.mall.store.path.read_bytes();before=copy.deepcopy(self.mall.store.state)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk full')):
            io_failed = self.use()
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(self.mall.store.state,before);self.assertEqual(self.mall.store.path.read_bytes(),disk)
        self.assertEqual(self.handler.ready_at,{})
        self.assertEqual(fixtures.error(self.use()),0)
    def test_full_bag_currency_overflow_and_expired_source_never_consume_or_start_cooldown(self):
        from dataclasses import replace
        state=copy.deepcopy(self.mall.store.state);occupied={i.position for i in state.items}
        state.items.extend(NormalItem(2002018,1000+p,9999,p)for p in range(state.bag_slots)if p not in occupied)
        self.mall.store._commit(state);self.mall._restore();self.assertEqual(fixtures.error(self.use()),0)
        self.advance(82800);state=copy.deepcopy(self.mall.store.state);state.wallets['bound_points']=2**63-2
        self.mall.store._commit(state);self.mall._restore();disk=self.mall.store.path.read_bytes()
        self.assertLess(fixtures.error(self.use(2)),0);self.assertEqual(self.mall.store.path.read_bytes(),disk)
        self.assertEqual(self.mall.store.state.gift_ready_at,state.gift_ready_at)
    def test_ordinary_200ms_box_cooldown_survives_new_handler_and_store_reload(self):
        self.assertEqual(fixtures.error(self.use(slot=7)),0);self.reload(mono=7)
        self.assertLess(fixtures.error(self.use(2,slot=7)),0)
        self.advance(.2);self.assertEqual(fixtures.error(self.use(3,slot=7)),0)
    def test_expired_other_box_cooldowns_are_pruned_in_successful_reward_transaction(self):
        self.use(slot=7);self.advance(1);self.use(2)
        self.assertEqual(set(self.handler.ready_at),{2490019})
        before=copy.deepcopy(self.mall.store.state);before.items.sort(key=lambda item:(item.container,item.position));self.reload(nonce='monthly')
        self.assertEqual(self.mall.store.state,before)
    def test_legacy_v40_keeps_state_and_has_no_fabricated_prior_cooldown(self):
        doc=json.loads(self.mall.store.path.read_bytes());doc.pop('gift_cooldowns');doc['version']=40
        self.mall.store.path.write_text(json.dumps(doc),encoding='utf-8');disk=self.mall.store.path.read_bytes()
        self.reload();self.assertEqual(self.handler.ready_at,{})
        self.assertEqual(self.mall.store.path.read_bytes(),disk);self.assertIn(self.source,self.mall.store.state.items)
        self.assertEqual(fixtures.error(self.use()),0)
    def test_cooldown_codec_original_bounds_corruption_and_backwards_wall_clock(self):
        ready={2490019:100+82800,1410008:100+.2};wire=encode(ready,1000,100)
        loaded=decode(wire,1000,1000,7);self.assertEqual(loaded[2490019],82807)
        self.assertEqual(decode(wire,1000,900,7),loaded)
        self.assertEqual(decode(wire,1000,1000+82800,7),{})
        for bad in ({'2490019':1000+82801},{'2490019':999},{'02490019':1100},{'0':1100},{'2490019':float('nan')},{'2490019':True},[]):
            with self.subTest(saved=bad),self.assertRaises(ValueError):decode(bad,1000,1000,100)
        for bad in ({2490019:82901},{2490019:float('inf')},{True:101},{'2490019':101}):
            with self.subTest(runtime=bad),self.assertRaises(ValueError):encode(bad,1000,100)
    def test_other_negative_use_num_items_are_not_enabled_by_reusable_rule(self):
        row=json.loads((Path(__file__).resolve().parents[1]/'static/gifts/item_gift_rows.json').read_bytes())['items']['2490019']
        row=dict(row,id=1410008,other_effect='AddGoods(180932,1,true)')
        with self.assertRaisesRegex(ValueError,'unsupported_consumption_count'):
            compile_row(row,{'1410008':dict(kind='normal'),'180932':dict(kind='normal')},{1410008:2,180932:2})

if __name__=='__main__':unittest.main()

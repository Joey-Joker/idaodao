"""真实礼包/统一事务的GET、USE与到期；仅临时档，时钟明确注入。"""
from dataclasses import replace
from pathlib import Path
import copy,json,sys,unittest
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_native_gifts as gifts_fixture
from native_items import NormalItem,EquipmentItem
from native_purchase_store import Offer,PurchaseError,PurchaseStore
from native_cultivation import Cultivation
from native_item_lifetime import rules,initial_fields,activate,epoch_seconds,MAX_TIME

class ItemLifetimeRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):gifts_fixture.GiftTests.setUpClass()

    def setUp(self):
        self.fixture=gifts_fixture.GiftTests();self.fixture.setUp();self.addCleanup(self.fixture.tearDown)
        self.mall=self.fixture.mall;self.now=1000
        self.mall.store.wall_clock=lambda:self.now

    def manager(self,mall=None,**kwargs):
        return Cultivation(mall or self.mall,dict(gifts_fixture.ROLE,level=130),'lifetime',lambda *a,**k:None,**kwargs)

    def test_all_328_get_use_templates_deliver_exact_original_duration_and_16_date_rules_rollback(self):
        store=self.mall.store;baseline=copy.deepcopy(store.state);supported=0;rejected=0
        for key,rule in rules().items():
            with self.subTest(template=key):
                store.state=copy.deepcopy(baseline)
                offer=Offer('lifetime.'+key,int(key),1,'points',1)
                if rule['expire_type']not in(2,3):
                    before=store.state;raw=store.path.read_bytes()if store.path.exists()else None
                    with self.assertRaisesRegex(PurchaseError,'not_recovered'):store.purchase(offer,1,'clock')
                    self.assertIs(store.state,before);self.assertEqual(store.path.read_bytes()if store.path.exists()else None,raw);rejected+=1
                    continue
                self.assertTrue(store.purchase(offer,1,'clock'))
                item=next(i for i in store.state.items if i.template_id==int(key))
                expected=(self.now+rule['expire_duration'],0)if rule['expire_type']==2 else(0,rule['expire_duration'])
                self.assertEqual((item.expire_time,item.expire_duration),expected)
                self.assertEqual(store.state.wallets['points'],baseline.wallets['points']-1)
                self.assertFalse(store.purchase(offer,1,'clock'))
                loaded=PurchaseStore(store.path,store.actor,store.policies,wall_clock=lambda:self.now)
                self.assertIn(item,loaded.state.items);supported+=1
        self.assertEqual((supported,rejected),(328,16))

    def test_real_career_box_get_clock_different_acquisitions_and_retry_survive_cold_load(self):
        mall=self.fixture.attach([NormalItem(18062501,5,2,7)])
        mall.store.wall_clock=lambda:self.now
        handler=self.fixture.handler_for(mall,dict(gifts_fixture.ROLE,level=130))
        first=gifts_fixture.request();self.assertEqual(gifts_fixture.error(handler.handle_request(0x3e80,first)),0)
        saved=mall.store.path.read_bytes();initial=next(i for i in mall.store.state.items if i.template_id==180956)
        self.assertEqual((initial.expire_time,initial.expire_duration),(2593000,0))
        self.now=2000
        self.assertEqual(gifts_fixture.error(handler.handle_request(0x3e80,first)),0)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        self.fixture.now[0]+=1
        self.assertEqual(gifts_fixture.error(handler.handle_request(0x3e80,gifts_fixture.request(2))),0)
        rewards=[i for i in mall.store.state.items if i.template_id==180956]
        self.assertEqual(sorted(i.expire_time for i in rewards),[2593000,2594000])
        loaded=self.fixture.attach();loaded.store.wall_clock=lambda:self.now
        self.assertEqual(sorted(i.expire_time for i in loaded.store.state.items if i.template_id==180956),[2593000,2594000])
        self.now=2593000;manager=self.manager(loaded)
        self.assertTrue(manager.expire_items())
        self.assertEqual([i.expire_time for i in loaded.store.state.items if i.template_id==180956],[2594000])

    def test_use_starts_once_and_continues_after_unequip_and_cold_load(self):
        base=EquipmentItem(6100967,1,0,0,expire_duration=2592000)
        self.assertEqual(activate(base,1000),replace(base,expire_time=2593000,expire_duration=0))
        active=activate(base,1000)
        self.assertEqual(activate(replace(active,container=2,position=3),2000).expire_time,2593000)
        with self.assertRaisesRegex(ValueError,'item_expired'):activate(active,2593000)
        # Earlier builds could deliver these legacy items but could not wear them.
        legacy=replace(base,expire_duration=0)
        self.assertEqual(activate(legacy,1000),active)
        with self.assertRaisesRegex(ValueError,'exceeds original'):activate(replace(base,expire_duration=2592001),1000)

    def test_legacy_get_clock_is_not_invented(self):
        legacy=NormalItem(180956,5,1,0)
        with self.assertRaisesRegex(ValueError,'birth_time_missing'):activate(legacy,self.now)
        self.assertEqual((legacy.expire_time,legacy.expire_duration),(0,0))

    def test_unsupported_random_branch_rejects_before_rng_and_without_consuming_source(self):
        self.mall.store._commit(self.mall.store.state);saved=self.mall.store.path.read_bytes();before=copy.deepcopy(self.mall.store.state)
        row=dict(self.fixture.gifts['items']['1410008'],grants=[],mode='offline_equal_choice',random_choices=[
            [dict(template_id=2220250,count=1,bound=True,binding=0)],
            [dict(template_id=2491218,count=1,bound=True,binding=2)]])
        handler=self.fixture.handler_for(self.mall)
        handler.catalog['items']['1410008']=row;handler.randbelow=Mock(side_effect=AssertionError('must not draw'))
        result=handler.handle_request(0x3e80,gifts_fixture.request())
        self.assertEqual(gifts_fixture.error(result),-120008);handler.randbelow.assert_not_called()
        self.assertEqual(self.mall.store.state,before);self.assertEqual(self.mall.store.path.read_bytes(),saved)

    def test_real_xingxia_ticket_box_retries_failed_save_with_bound_ticket(self):
        mall=self.fixture.attach([NormalItem(3000375,5,1,7)]);mall.store.wall_clock=lambda:self.now
        mall.store._commit(mall.store.state);saved=mall.store.path.read_bytes();before=copy.deepcopy(mall.store.state)
        rule=self.fixture.gifts['items']['3000375']
        handler=self.fixture.handler_for(mall,dict(gifts_fixture.ROLE,level=rule['min_level']))
        request=gifts_fixture.request()
        with patch('native_inventory_store.atomic_replace',side_effect=OSError('disk failure')):
            result=handler.handle_request(0x3e80,request)
            self.assertEqual(gifts_fixture.error(result),-120008)
        self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
        result=handler.handle_request(0x3e80,request)
        self.assertEqual(gifts_fixture.error(result),0)
        ticket,=[item for item in mall.store.state.items if item.template_id==3330300]
        self.assertEqual((ticket.count,ticket.flags),(1,1))
        self.assertGreater(ticket.expire_time,self.now)
        self.assertFalse(any(item.template_id==3000375 for item in mall.store.state.items))

    def test_bag_expiry_boundary_no_reset_receipts_and_disk_failure_atomicity(self):
        store=self.mall.store;store.purchase(Offer('get',180956,1,'points',1),1,'clock')
        manager=self.manager();deadline=1000+2592000
        self.now=deadline-1;self.assertEqual(manager.expire_items(),[])
        before=store.state;saved=store.path.read_bytes();bag=dict(self.mall.items.bag.items)
        self.now=deadline
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failure')):
            with self.assertRaises(OSError):manager.expire_items()
        self.assertIs(store.state,before);self.assertEqual(store.path.read_bytes(),saved);self.assertEqual(self.mall.items.bag.items,bag)
        result=manager.expire_items();self.assertEqual(len(result),1)
        self.assertFalse(any(i.template_id==180956 for i in store.state.items))
        self.assertIn('clock',store.state.receipts);self.assertEqual(store.state.wallets['points'],999999)
        self.assertEqual(manager.expire_items(),[])
        self.assertFalse(store.purchase(Offer('get',180956,1,'points',1),1,'clock'))
        self.assertFalse(any(i.template_id==180956 for i in store.state.items))

    def test_worn_expiry_recalculates_before_commit_and_publishes_after_commit(self):
        store=self.mall.store;proposed=copy.deepcopy(store.state)
        proposed.equipped=[EquipmentItem(6100967,999,18,0,container=1,flags=1,expire_time=1000)]
        store._commit(proposed);self.mall._restore();events=[]
        def prepare(progress,*,equipped):
            self.assertEqual(equipped,[]);events.append('prepare')
            return dict(expired=True),{0:(50,100),1:(100,500)}
        def publish(profile):
            self.assertEqual(store.state.equipped,[]);self.assertEqual(profile,dict(expired=True));events.append('publish');return []
        manager=self.manager(prepare_profile=prepare,post_commit=publish)
        before=store.state;saved=store.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failure')):
            with self.assertRaises(OSError):manager.expire_items()
        self.assertEqual(events,['prepare']);self.assertIs(store.state,before);self.assertEqual(store.path.read_bytes(),saved)
        events.clear();self.assertTrue(manager.expire_items());self.assertEqual(events,['prepare','publish'])
        self.assertEqual(store.state.powers[0],(50,100))
        self.assertEqual(self.mall.items.equipment,())

    def test_652_simultaneous_expiries_use_bounded_native_updates_and_keep_installed_bags(self):
        store=self.mall.store;state=copy.deepcopy(store.state)
        state.installed_bags=[NormalItem(9554077,10000+i,1,i,container=3,flags=1)for i in range(8)];state.bag_slots=352
        state.items=[NormalItem(2002018,1000+i,1,i,expire_time=1000)for i in range(352)]
        state.items.extend(NormalItem(2220250,2000+i,1,352+i,expire_time=1000)for i in range(300))
        store._commit(state);self.mall._restore()
        result=self.manager().expire_items()
        self.assertEqual([int.from_bytes(p[13:17],'big')for p in result],[600,52])
        self.assertEqual(store.state.items,[]);self.assertEqual(store.state.bag_slots,352)
        self.assertEqual(len(store.state.installed_bags),8)

    def test_clock_bounds_and_overflow_never_create_an_invalid_deadline(self):
        for value in(-1,True,float('nan'),float('inf'),MAX_TIME+1,10**400):
            with self.assertRaises(ValueError):epoch_seconds(value)
        self.assertEqual(epoch_seconds(1000.99),1000)
        with self.assertRaisesRegex(ValueError,'U32'):initial_fields(180956,MAX_TIME)
        with self.assertRaisesRegex(ValueError,'U32'):activate(EquipmentItem(6100967,1,0,0),MAX_TIME)

if __name__=='__main__':unittest.main()

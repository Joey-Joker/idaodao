"""原宠物用品协议与完整临时角色事务；不访问真实角色或游戏进程。"""
from pathlib import Path
from unittest.mock import patch
import copy,json,struct,sys,tempfile,unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'static/mall')]
from static.identity import test_native_identity_pets as fixtures
from static.identity.test_native_identity_contracts import request,ACTOR
from native_identity_pets import NativePets
from native_items import NormalItem
from native_purchase_store import PurchaseStore
from identity_pet_management_protocol import info_sync
from identity_hunting_pet_catalog import catalog
from identity_pet_propagation_catalog import life_fraction
from identity_pet_item_protocol import decode_request,reply
import pet_lifetime
from emulate_empty_actor import CPU,OUTPUT,STREAM
import native_inventory_store as store_io

FOOD=30105002;LIFE=30105003;MONTH=2592000

def item_request(tag,rid,tid,*,count=1,flow=600,actor=ACTOR):
    body=struct.pack('>BQi',tag,rid,tid)+(struct.pack('>i',count)if tag==10 else b'')
    return struct.pack('>IIQQI',28+len(body),0x48db,flow,actor,0x48db)+body

class PetItemProtocolTests(unittest.TestCase):
    def native(self,body,mid):
        cpu=CPU(body);cpu.reg.update(rdx=mid,r8=STREAM)
        self.assertEqual(cpu.run(0x39a39b0),(0,len(body)));return cpu
    def test_actual_native_food_and_life_request_decoders(self):
        rid=0x6000123456789abc
        for tag,tid in ((10,FOOD),(11,LIFE)):
            raw=item_request(tag,rid,tid);body=raw[28:];cpu=self.native(body,0x48db)
            self.assertEqual(cpu.read(OUTPUT,1),tag);self.assertEqual(cpu.read(OUTPUT+1,8),rid)
            self.assertEqual(cpu.read(OUTPUT+9,4),tid)
            if tag==10:self.assertEqual(cpu.read(OUTPUT+13,4),1)
            self.assertEqual(decode_request(0x48db,raw,ACTOR)['count'],1)
            for changed in (raw[:-1],raw+b'\0'):
                with self.assertRaises(ValueError):decode_request(0x48db,changed,ACTOR)
        with self.assertRaises(ValueError):decode_request(0x48db,raw,ACTOR+1)
    def test_actual_native_reply_requires_rid_for_both_tags(self):
        for tag in (10,11):
            for error in (0,-120008):
                raw=reply(tag,0x6000123456789abc,error=error);body=raw[12:]
                self.assertEqual(len(body),13);self.native(body,0x48dc)
                self.assertEqual(body[4],tag)

class PetItemTests(unittest.TestCase):
    def setUp(self):
        writer=store_io.atomic_replace;temp_root=Path(tempfile.gettempdir()).resolve()
        def guarded(source,target):
            self.assertTrue(Path(target).resolve().is_relative_to(temp_root))
            return writer(source,target)
        guard=patch.object(store_io,'atomic_replace',side_effect=guarded);guard.start();self.addCleanup(guard.stop)
        self.case=fixtures.Pets();self.case.setUp();self.addCleanup(self.case.doCleanups)
        self.f=self.case.f;self.f.clock.now=1700000100.
        self.pet,_=self.case.adopt();self.rid=self.pet['rid'];self.rt=self.case.rt
    def row(self):return self.rt.state['owned'][str(self.rid)]
    def seed(self,*,current=0,age=0,tid=FOOD,count=2,bound=1):
        state=copy.deepcopy(self.f.store.state);row=state.identity['activities']['pets']['owned'][str(self.rid)]
        row['birth_time']=int(self.f.clock())-age;row['frozen_time']=int(self.f.clock());row['status_mask']&=~32
        row['vitality'].update(current=current,last_update=int(self.f.clock()),next_restore=2**32-1)
        state.items=[i for i in state.items if i.template_id not in(FOOD,LIFE)]
        state.items.append(NormalItem(tid,73333331,count,3,flags=bound));self.f.store._commit(state)
    def use(self,tag=10,tid=FOOD,**kwargs):return self.rt.handle_request(0x48db,item_request(tag,self.rid,tid,**kwargs))
    def ack(self,packets):
        return next(p for p in packets if int.from_bytes(p[4:8],'big')==0x48dc)
    def error(self,packets):return int.from_bytes(self.ack(packets)[12:16],'big',signed=True)
    def reload(self):
        loaded=PurchaseStore(self.f.path,ACTOR,self.f.policies,wall_clock=self.f.clock,mono_clock=self.f.store.mono_clock)
        expected=copy.deepcopy(self.f.store.state);expected.items.sort(key=lambda i:(i.container,i.position))
        self.assertEqual(loaded.state,expected)
        self.f.store.state=loaded.state;self.rt=NativePets(self.f.host)
    def test_food_bound_first_exact300_clamped_full_and_no_player_vitality(self):
        self.seed(count=1,bound=1)
        state=copy.deepcopy(self.f.store.state);state.items.append(NormalItem(FOOD,73333332,2,4,flags=0));self.f.store._commit(state)
        player=copy.deepcopy(state.identity['vitality']);wallets=dict(state.wallets)
        self.assertEqual(self.error(self.use()),0);self.assertEqual(self.row()['vitality']['current'],300)
        self.assertFalse(any(i.guid==73333331 for i in self.f.store.state.items))
        self.assertEqual(self.error(self.use(flow=601)),0);self.assertEqual(self.row()['vitality']['current'],360)
        self.assertEqual(next(i.count for i in self.f.store.state.items if i.guid==73333332),1)
        saved=self.f.path.read_bytes();self.assertLess(self.error(self.use(flow=602)),0);self.assertEqual(self.f.path.read_bytes(),saved)
        self.assertEqual(self.f.store.state.identity['vitality'],player);self.assertEqual(self.f.store.state.wallets,wallets)
    def test_food_unbound_reload_and_replay_returns_current_pet_snapshot(self):
        self.seed(bound=0);raw=item_request(10,self.rid,FOOD)
        self.assertEqual(self.error(self.rt.handle_request(0x48db,raw)),0);self.reload()
        state=copy.deepcopy(self.f.store.state);state.identity['activities']['pets']['owned'][str(self.rid)]['vitality']['current']=12
        self.f.store._commit(state);saved=self.f.path.read_bytes()
        out=self.rt.handle_request(0x48db,raw)
        self.assertEqual(self.error(out),0);self.assertIn(info_sync(self.row()),out);self.assertEqual(self.f.path.read_bytes(),saved)
        self.assertEqual(self.row()['vitality']['current'],12)
    def test_invalid_count_template_unowned_foreign_or_missing_does_not_consume(self):
        self.seed();saved=self.f.path.read_bytes()
        for kwargs in (dict(count=0),dict(count=2),dict(count=-1)):
            self.assertLess(self.error(self.use(**kwargs)),0);self.assertEqual(self.f.path.read_bytes(),saved)
        for raw in (item_request(10,self.rid,LIFE),item_request(10,self.rid+1,FOOD)):
            self.assertLess(self.error(self.rt.handle_request(0x48db,raw)),0);self.assertEqual(self.f.path.read_bytes(),saved)
        self.assertEqual(self.rt.handle_request(0x48db,item_request(10,self.rid,FOOD,actor=ACTOR+1)),[])
        state=copy.deepcopy(self.f.store.state);state.items=[i for i in state.items if i.template_id!=FOOD];self.f.store._commit(state);saved=self.f.path.read_bytes()
        self.assertLess(self.error(self.use()),0);self.assertEqual(self.f.path.read_bytes(),saved)
    def test_life_exact30day_boundary_and_paused_cold_reload(self):
        for age in (0,MONTH-1,MONTH):
            for bound in (0,1):
                with self.subTest(age=age,bound=bound):
                    self.seed(age=age,tid=LIFE,bound=bound);before=copy.deepcopy(self.f.store.state);saved=self.f.path.read_bytes()
                    out=self.use(11,LIFE,flow=age+bound+700)
                    if age<MONTH:
                        self.assertLess(self.error(out),0);self.assertEqual(self.f.path.read_bytes(),saved)
                    else:
                        self.assertEqual(self.error(out),0);self.assertEqual(pet_lifetime.elapsed(self.row(),int(self.f.clock())),0)
                        self.assertEqual(self.row()['birth_time'],before.identity['activities']['pets']['owned'][str(self.rid)]['birth_time']+MONTH)
                        self.assertEqual(next(i.count for i in self.f.store.state.items if i.template_id==LIFE),1)
                        self.reload();self.f.clock.now+=MONTH
                        self.assertEqual(pet_lifetime.elapsed(self.row(),int(self.f.clock())),0)
    def test_dead_pet_and_clock_rollback_leave_both_items_untouched(self):
        lifespan=int(catalog()[self.pet['type_id']]['original']['iLifeTime'])
        for tag,tid in ((10,FOOD),(11,LIFE)):
            self.seed(age=lifespan,tid=tid);saved=self.f.path.read_bytes()
            self.assertLess(self.error(self.use(tag,tid)),0);self.assertEqual(self.f.path.read_bytes(),saved)
        self.seed();self.f.clock.now-=1;saved=self.f.path.read_bytes()
        self.assertLess(self.error(self.use()),0);self.assertEqual(self.f.path.read_bytes(),saved)
    def test_both_disk_failures_preserve_item_pet_clock_receipt_then_retry(self):
        for tag,tid,age in ((10,FOOD,0),(11,LIFE,MONTH)):
            with self.subTest(tag=tag):
                self.seed(age=age,tid=tid);before=copy.deepcopy(self.f.store.state);saved=self.f.path.read_bytes()
                raw=item_request(tag,self.rid,tid,flow=1000+tag)
                with patch('native_purchase_store.os.replace',side_effect=OSError('fixture disk full')):
                    packets=self.rt.handle_request(0x48db,raw)
                self.assertEqual(packets,[reply(tag,self.rid,error=-120008)])
                self.assertEqual(self.f.store.state,before);self.assertEqual(self.f.path.read_bytes(),saved)
                self.assertEqual(self.error(self.rt.handle_request(0x48db,raw)),0)
    def test_follow_pause_resume_clock_no_offline_age_or_player_debit(self):
        self.f.clock.now+=MONTH*3
        self.assertEqual(pet_lifetime.elapsed(self.row(),int(self.f.clock())),0)
        player=copy.deepcopy(self.f.store.state.identity['vitality'])
        self.case.skill(self.rid);self.assertTrue(self.row()['status_mask']&32)
        self.f.clock.now+=60;self.rt.poll_replies()
        self.assertEqual(pet_lifetime.elapsed(self.row(),int(self.f.clock())),60)
        self.case.skill(self.rid,90041,flow=602);self.assertFalse(self.row()['status_mask']&32)
        self.f.clock.now+=MONTH;self.reload();self.rt.initial()
        self.assertEqual(pet_lifetime.elapsed(self.row(),int(self.f.clock())),60)
        current=self.f.store.state.identity['vitality']
        self.assertEqual((current['current'],current['maximum']),(player['current'],player['maximum']))
        self.assertGreaterEqual(current['last_update'],player['last_update'])
        self.rt.handle_request(0x48db,request(0x48db,b'\x04'+struct.pack('>iQiiiQ',1,self.rid,0,90011,0,ACTOR),flow=603))
        self.assertEqual(pet_lifetime.elapsed(self.row(),int(self.f.clock())),60)
    def test_initial_legacy0_preserves_elapsed_age_and_freezes_once(self):
        state=copy.deepcopy(self.f.store.state);row=state.identity['activities']['pets']['owned'][str(self.rid)]
        row.update(birth_time=int(self.f.clock())-MONTH,frozen_time=0);self.f.store._commit(state)
        self.rt.initial();self.assertEqual(pet_lifetime.elapsed(self.row(),int(self.f.clock())),MONTH)
        saved=self.f.path.read_bytes();self.rt.initial();self.assertEqual(self.f.path.read_bytes(),saved)
        self.f.clock.now+=MONTH;self.assertEqual(pet_lifetime.elapsed(self.row(),int(self.f.clock())),MONTH)
    def test_stale_follow_closes_at_last_verified_owner_tick(self):
        self.case.skill(self.rid);self.f.clock.now+=60;self.rt.poll_replies()
        last=self.rt.state['following']['last_update'];vitality=self.row()['vitality']['current']
        self.f.clock.now+=MONTH*4;self.reload();self.rt.initial()
        self.assertEqual(self.row()['frozen_time'],last);self.assertEqual(pet_lifetime.elapsed(self.row(),int(self.f.clock())),60)
        self.assertEqual(self.row()['vitality']['current'],vitality);self.assertFalse(self.rt.state['following'])
        self.assertEqual(self.f.store.state.achievements['counters']['782'],1)
        self.assertTrue({'835','784','785'}.isdisjoint(self.f.store.state.achievements['counters']))

    def test_life_extension_keeps_the_reached_old_age_achievement(self):
        resource=catalog()[self.pet['type_id']]['original']
        age=int(resource['iLifeTime'])*int(resource['iAdultPercent'])//100
        self.seed(age=age,tid=LIFE)
        self.assertEqual(self.f.store.state.achievements['counters']['784'],1)
        raw=item_request(11,self.rid,LIFE,flow=1400)
        before=copy.deepcopy(self.f.store.state);saved=self.f.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('extension disk failure')):
            packets=self.rt.handle_request(0x48db,raw)
        self.assertEqual(packets,[reply(11,self.rid,error=-120008)])
        self.assertEqual(self.f.store.state,before);self.assertEqual(self.f.path.read_bytes(),saved)
        self.assertEqual(self.error(self.rt.handle_request(0x48db,raw)),0)
        self.assertEqual(pet_lifetime.elapsed(self.row(),int(self.f.clock())),age-MONTH)
        self.assertEqual(self.f.store.state.achievements['counters']['784'],1)
        self.assertNotIn('785',self.f.store.state.achievements['counters'])
        saved=self.f.path.read_bytes();self.rt.handle_request(0x48db,raw)
        self.assertEqual(self.f.path.read_bytes(),saved);self.reload()
        self.assertEqual(self.f.store.state.achievements['counters']['784'],1)
    def test_all125_original_lifetimes_preserve_native_fraction_through_pause_resume(self):
        for pid in catalog():
            with self.subTest(pet=pid):
                row=dict(type_id=pid,birth_time=1700000000-MONTH,frozen_time=1700000000,status_mask=0)
                original=life_fraction(row,1700000100)
                pet_lifetime.resume(row,1700000100);self.assertEqual(life_fraction(row,1700000100),original)
                pet_lifetime.pause(row,1700000100);self.assertEqual(life_fraction(row,1700000100+MONTH),original)
    def test_actual_identity_router_handles_both_original_item_tags(self):
        for tag,tid,age in ((10,FOOD,0),(11,LIFE,MONTH)):
            with self.subTest(tag=tag):
                self.seed(tid=tid,age=age)
                out=self.f.host.handle_request(0x48db,item_request(tag,self.rid,tid,flow=1300+tag))
                self.assertEqual(self.error(out),0)
                self.assertEqual(next(i.count for i in self.f.store.state.items if i.template_id==tid),1)
    def test_reported104_slot_copy_preserves_other_systems_and_installed_bags(self):
        raw=(ROOT/'static/items/reported_discard_input_20261111.json').read_bytes();document=json.loads(raw)
        self.f.clock.now=max(1700000100,int(document['saved_at'])+1)
        self.assertTrue(self.f.path.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()))
        self.f.path.write_bytes(raw)
        loaded=PurchaseStore(self.f.path,ACTOR,self.f.policies,wall_clock=self.f.clock,mono_clock=self.f.store.mono_clock)
        self.f.store=self.f.host.mall.store=loaded;state=copy.deepcopy(loaded.state)
        pets=state.identity['activities'].get('pets',dict(version=1,owned={},origins={},receipts={},following={}))
        owned=copy.deepcopy(self.pet);owned.update(birth_time=int(self.f.clock()),frozen_time=int(self.f.clock()))
        owned['vitality'].update(current=0,last_update=int(self.f.clock()),next_restore=2**32-1)
        pets['owned'][str(self.rid)]=owned;pets['origins'][str(self.rid)]={'fixture':'reported104-food'}
        state.identity['activities']['pets']=pets
        from native_purchase_store import Offer
        self.f.store._deliver(state,Offer('fixture.reported-food',FOOD,1,'points',0,1),1)
        self.f.store._commit(state);before=copy.deepcopy(state)
        out=self.f.host.handle_request(0x48db,item_request(10,self.rid,FOOD,flow=1500))
        self.assertEqual(self.error(out),0);after=copy.deepcopy(self.f.store.state)
        self.assertEqual((after.bag_slots,len(after.installed_bags)),(104,4))
        self.assertEqual(after.installed_bags,before.installed_bags)
        self.assertEqual(self.row()['vitality']['current'],300)
        self.assertEqual(len(after.identity['history']),len(before.identity['history'])+1)
        expected_items=copy.deepcopy(before.items)
        expected_items=[item for item in expected_items if item.template_id!=FOOD]
        self.assertEqual(after.items,expected_items)
        expected_pet=copy.deepcopy(before.identity['activities']['pets']['owned'][str(self.rid)])
        expected_pet['vitality']['current']=300
        expected_pet['vitality']['next_restore']=int(self.f.clock())+expected_pet['vitality']['restore_sec']
        self.assertEqual(self.row(),expected_pet)
        after.identity['activities']['pets']['owned'][str(self.rid)]=before.identity['activities']['pets']['owned'][str(self.rid)]
        after.identity['history']=before.identity['history']
        self.assertEqual(after.identity['vitality']['last_update'],int(self.f.clock()))
        after.identity['vitality']['last_update']=before.identity['vitality']['last_update']
        self.assertEqual(after.identity,before.identity)
        after.items=before.items;after.identity=before.identity
        self.assertEqual(after,before)

if __name__=='__main__':unittest.main()

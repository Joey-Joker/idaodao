"""Actual four-box resources, native counter decoder and temp transactions."""
import copy,struct,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from native_identity import Identity
from native_identity_cook_boxes import CookBoxes,count_sync,resources
from native_purchase_store import PurchaseStore
from native_mall_catalog import MallCatalog
from native_items import NormalItem,response,build_update
from identity_cooking_protocol import open_box_request,parse_open_box_response,open_box_response
from identity_vitality_items import period_keys,initial_state
from static.identity.test_native_identity_contracts import ACTOR,Clock

def request(box=2220157,count=1,selected=(2210001,),slot=0,flow=1):
    body=open_box_request(box,slot,count,selected);return struct.pack('>IIQQI',28+len(body),0x7dce,flow,ACTOR,0x7dce)+body

class CookBoxTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.policies=MallCatalog().policies
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'role.json';self.clock=Clock()
        self.store=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=self.clock)
        self.mall=NS(actor=ACTOR,store=self.store,_restore=lambda:None,snapshot=lambda:build_update(self.store.state.items),money=lambda:response(99,bytes(4)))
        self.mall.snapshot_packets=lambda:[self.mall.snapshot()]
        self.c=NS(active=[NS(),NS(),self.mall],role=dict(career=5,level=130,model='00000000'),session_nonce='cook-box-test',scene_ready=True)
        self.events=[];self.h=Identity(self.c,lambda e,**k:self.events.append((e,k)),clock=self.clock);self.box=CookBoxes(self.h)
        self.stock(2220157,1,1)
    def stock(self,tid,amount,flags):
        p=copy.deepcopy(self.store.state);p.items=[NormalItem(tid,1234,amount,0,flags=flags)];self.store._commit(p)
    def count(self,tid):return sum(i.count for i in self.store.state.items if i.template_id==tid)
    def test_original_permanent_box_weekly_ten_asserted_not_consumed(self):
        out=self.box.handle_request(0x7dce,request(count=10));self.assertEqual(parse_open_box_response(out[0][12:])['ret'],0)
        self.assertEqual(self.count(2220157),1);self.assertEqual(self.count(2210001),180)
        self.assertEqual(next(i.flags for i in self.store.state.items if i.template_id==2210001),1)
        self.assertEqual(self.h.state['activities']['vitality_items']['counts']['16']['week_count'],10)
        self.assertEqual(self.h.state['vitality']['current'],64000);self.assertEqual(self.h.state['cooking'],{'recipes':{}})
        old=self.path.read_bytes();self.box.handle_request(0x7dce,request(flow=2));self.assertEqual(old,self.path.read_bytes())
    def test_consumable_unbound_and_bound_source_inherit_original_bind3(self):
        for flags in(0,1):
            self.stock(2220158,3,flags);self.box.handle_request(0x7dce,request(box=2220158,count=2,flow=10+flags))
            self.assertEqual(self.count(2220158),1);self.assertEqual(self.count(2210001),36)
            self.assertEqual(next(i.flags for i in self.store.state.items if i.template_id==2210001),flags)
    def test_original_low_box_no_extra_drop_is_fully_defined_base(self):
        self.stock(2220400,2,0);self.box.handle_request(0x7dce,request(box=2220400,count=2))
        self.assertEqual(self.count(2220400),0);self.assertEqual(self.count(2210001),36)
        e=next(k for e,k in self.events if e=='identity_cook_box_opened');self.assertEqual(e['omitted_extra_drops'],[])
    def test_non_cook_gift_requires_three_distinct_choices_and_forces_bound(self):
        self.stock(2220488,2,0);self.box.handle_request(0x7dce,request(box=2220488,count=2,selected=(1801696,180908,3000392)))
        self.assertEqual([self.count(i)for i in(1801696,180908,3000392)],[2,4,110]);self.assertEqual(self.count(2220488),0)
        self.assertTrue(all(i.flags==1 for i in self.store.state.items))
    def test_original_guaranteed_quantities_vary_per_material_and_batch_cap999(self):
        self.stock(2220400,1000,0);self.box.handle_request(0x7dce,request(box=2220400,count=999,selected=(2210020,)))
        self.assertEqual(self.count(2210020),1998);self.assertEqual(self.count(2220400),1)
        old=self.path.read_bytes();self.box.handle_request(0x7dce,request(box=2220400,count=1000,flow=2));self.assertEqual(old,self.path.read_bytes())
    def test_original_200_batch_cap_is_distinct_from_generic_item_batch_one(self):
        self.stock(2220158,201,0);old=self.path.read_bytes();self.box.handle_request(0x7dce,request(box=2220158,count=201))
        self.assertEqual(old,self.path.read_bytes());self.box.handle_request(0x7dce,request(box=2220158,count=200,selected=(2210020,),flow=2))
        self.assertEqual(self.count(2220158),1);self.assertEqual(self.count(2210020),400)
    def test_medicine_then_box_in_same_second_preserves_millisecond_clock(self):
        p=copy.deepcopy(self.store.state);s=initial_state();s['last_ms']=1000125;p.identity['activities']['vitality_items']=s;self.store._commit(p)
        self.clock.now=1000.25;self.box.handle_request(0x7dce,request())
        self.assertEqual(self.count(2210001),18);self.assertEqual(self.h.state['activities']['vitality_items']['last_ms'],1000250)
    def test_replay_reload_and_counter_query_never_repeat_grants(self):
        raw=request();self.box.handle_request(0x7dce,raw);saved=self.path.read_bytes();self.box.handle_request(0x7dce,raw)
        self.assertEqual(saved,self.path.read_bytes());loaded=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=self.clock)
        self.assertEqual(loaded.state,self.store.state)
        query=struct.pack('>IIQQI',29,0x54d9,2,ACTOR,0x54d9)+b'\0';packet=self.box.handle_request(0x54d9,query)[0]
        self.assertEqual(int.from_bytes(packet[4:8],'big'),0x54da)
        self.assertEqual(struct.unpack('>iIIHHHi',packet[12:]),(1,16,1000,1,1,0,0))
    def test_week_group16_shared_usage_and_original_monday_reset(self):
        p=copy.deepcopy(self.store.state);state=initial_state();keys=period_keys(1000,resources()['limits']['16'])
        state['counts']['16']=dict(day_key=keys['day'],week_key=keys['week'],day_count=9,week_count=9)
        p.identity['activities']['vitality_items']=state;self.store._commit(p)
        old=self.path.read_bytes();self.box.handle_request(0x7dce,request(count=2));self.assertEqual(old,self.path.read_bytes())
        self.box.handle_request(0x7dce,request(flow=2));self.assertEqual(self.h.state['activities']['vitality_items']['counts']['16']['week_count'],10)
        self.clock.now+=7*86400;self.box.handle_request(0x7dce,request(flow=3))
        self.assertEqual(self.h.state['activities']['vitality_items']['counts']['16']['week_count'],1);self.assertEqual(self.count(2220157),1)
    def test_invalid_selection_duplicate_missing_slot_and_level_do_not_debit(self):
        old=self.path.read_bytes()
        for raw in(request(selected=()),request(selected=(2210001,2210002)),request(selected=(123,)),request(slot=2),request(count=0)):
            self.box.handle_request(0x7dce,raw);self.assertEqual(old,self.path.read_bytes())
        self.stock(2220488,1,1);old=self.path.read_bytes();self.box.handle_request(0x7dce,request(box=2220488,selected=(1801696,1801696,1801696)))
        self.assertEqual(old,self.path.read_bytes());self.stock(2220157,1,1);self.h.role['level']=29;old=self.path.read_bytes()
        self.box.handle_request(0x7dce,request());self.assertEqual(old,self.path.read_bytes())
    def test_permanent_item_assertion_catches_removal_inside_transaction_boundary(self):
        commit=self.h._commit
        def race(*args):
            p=copy.deepcopy(self.store.state);p.items=[];self.store._commit(p);return commit(*args)
        with patch.object(self.h,'_commit',side_effect=race):out=self.box.handle_request(0x7dce,request())
        self.assertNotEqual(parse_open_box_response(out[0][12:])['ret'],0);self.assertEqual(self.count(2210001),0)
        self.assertNotIn('vitality_items',self.h.state['activities'])
    def test_io_failure_no_counter_no_grants_and_same_request_retries_once(self):
        old=self.path.read_bytes();raw=request()
        with patch('native_purchase_store.os.replace',side_effect=OSError('save unavailable')):
            self.assertEqual(self.box.handle_request(0x7dce,raw),[response(0x7dcf,open_box_response(-1,2220157,0,0))])
        self.assertEqual(old,self.path.read_bytes());self.box.handle_request(0x7dce,raw)
        self.assertEqual(self.count(2210001),18);self.assertEqual(self.count(2220157),1)
    def test_native54da_decoder_accepts_exact18_byte_counters(self):
        from static.identity.test_identity_contract_protocol import native,OUTPUT
        packet=count_sync([dict(id=16,last_update=1000,daily=3,weekly=7,monthly=0,free_num=0)])
        c=native(0x3939760,packet[12:]);self.assertEqual(c.read(OUTPUT,4),1);self.assertEqual(c.read(OUTPUT+4,4),16)
        self.assertEqual(c.read(OUTPUT+14,2),7)
    def test_missing_extra_drop_policy_is_explicit_and_never_randomly_grants_high_food(self):
        self.box.handle_request(0x7dce,request());e=next(k for e,k in self.events if e=='identity_cook_box_opened')
        self.assertFalse(e['original_extra_drop_restored']);self.assertEqual(e['omitted_extra_drops'],[5400,5401])
        self.assertEqual({i.template_id for i in self.store.state.items},{2220157,2210001})
if __name__=='__main__':unittest.main()

"""Original two quiver boxes: temporary saves, complete delivery, no new supply.

Source: static/identity/ESCORT_ADVANCED_FLAG_SOURCE_AUDIT_1101.txt.
All source boxes below are explicit synthetic inventory fixtures. No real save,
game process, item acquisition route, or drop probability is touched.
"""
from dataclasses import replace
from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_native_gifts as fixtures
from native_items import NormalItem,EquipmentItem
from native_purchase_store import PurchaseError

PARTICIPATION=1001701
QUIVER_BOX=1002501
QUIVER=4022007
REWARDS={2100123:10,40102007:10,10301022:10,QUIVER:1,2100002:15}

class IdentityToolGiftTests(unittest.TestCase):
    # Borrow only setup helpers: discovery must not inherit the unrelated
    # fixed-box tests from fixtures.GiftTests.
    setUpClass=classmethod(fixtures.GiftTests.setUpClass.__func__)
    setUp=fixtures.GiftTests.setUp
    tearDown=fixtures.GiftTests.tearDown
    attach=fixtures.GiftTests.attach
    handler_for=fixtures.GiftTests.handler_for

    def box(self,tid=PARTICIPATION,*,level=None,count=1,flags=0,others=()):
        self.mall=self.attach([NormalItem(tid,5,count,7,flags=flags),*others])
        level=(30 if tid==PARTICIPATION else 61) if level is None else level
        self.handler=self.handler_for(self.mall,dict(fixtures.ROLE,level=level))
        self.mall.persist()
        return fixtures.request()

    def counts(self):
        result={}
        for item in self.mall.store.state.items:
            result[item.template_id]=result.get(item.template_id,0)+(item.count if type(item)is NormalItem else 1)
        return result

    def unchanged(self,state,raw,live):
        self.assertEqual(self.mall.store.state,state)
        self.assertEqual(self.mall.store.path.read_bytes(),raw)
        self.assertEqual(self.mall.items.bag.items,live)
        self.assertFalse(any(event=='gift_opened' for event,_ in self.events))

    def test_original_compiled_recipes_and_exact_runtime_tool_policy(self):
        expected=((PARTICIPATION,30,REWARDS),(QUIVER_BOX,61,{QUIVER:1}))
        for tid,minimum,grants in expected:
            with self.subTest(tid=tid):
                row=self.gifts['items'][str(tid)]
                self.assertEqual((row['min_level'],row['max_level']),(minimum,0))
                self.assertEqual({g['template_id']:g['count'] for g in row['grants']},grants)
                self.assertEqual(len(row['grants']),len(grants))
                self.assertNotIn(str(tid),self.gifts['unsupported'])
        policy=self.catalog.policies[QUIVER]
        self.assertEqual((policy.kind,policy.stack_limit,policy.durability,policy.use_count),('equipment',1,0,100))
        self.assertTrue(all(g['bound'] is True for g in self.gifts['items'][str(PARTICIPATION)]['grants']))
        self.assertIsNone(self.gifts['items'][str(QUIVER_BOX)]['grants'][0]['bound'])
        self.assertEqual(self.gifts['items'][str(QUIVER_BOX)]['grants'][0]['binding'],1)

    def test_participation_level30_delivers_all_five_original_bound_rewards(self):
        packet=self.box()
        self.assertEqual(fixtures.error(self.handler.handle_request(0x3e80,packet)),0)
        self.assertEqual(self.counts(),REWARDS)
        self.assertTrue(all(item.flags==1 for item in self.mall.store.state.items))
        gear=next(item for item in self.mall.store.state.items if item.template_id==QUIVER)
        self.assertIs(type(gear),EquipmentItem)
        self.assertEqual((gear.use_count,gear.durability),(100,0))
        # Target equip level61 is not a box-opening restriction at source level30.
        loaded=self.attach().store.state
        self.assertEqual(loaded.items,self.mall.store.state.items)
        self.assertEqual(len(next(iter(loaded.receipts.values()))['lines']),5)

    def test_quiver_box_level61_preserves_original_source_binding_inheritance(self):
        for flags in (0,1):
            with self.subTest(source_flags=flags):
                self.tmp.cleanup();self.setUp()
                packet=self.box(QUIVER_BOX,flags=flags)
                self.assertEqual(fixtures.error(self.handler.handle_request(0x3e80,packet)),0)
                self.assertEqual(self.counts(),{QUIVER:1})
                gear=self.mall.store.state.items[0]
                self.assertIs(type(gear),EquipmentItem)
                self.assertEqual((gear.flags,gear.use_count,gear.durability),(flags,100,0))
                self.assertEqual(self.attach().store.state.items,[gear])

    def test_source_levels29_and60_reject_without_consumption(self):
        for tid,level in ((PARTICIPATION,29),(QUIVER_BOX,60)):
            with self.subTest(tid=tid):
                self.tmp.cleanup();self.setUp()
                packet=self.box(tid,level=level)
                state=copy.deepcopy(self.mall.store.state);raw=self.mall.store.path.read_bytes();live=dict(self.mall.items.bag.items)
                self.assertLess(fixtures.error(self.handler.handle_request(0x3e80,packet)),0)
                self.unchanged(state,raw,live)

    def test_retry_after_reload_never_refills_partially_used_or_exhausted_quiver(self):
        for tid in (PARTICIPATION,QUIVER_BOX):
            for remaining in (17,0):
                with self.subTest(tid=tid,remaining=remaining):
                    self.tmp.cleanup();self.setUp();packet=self.box(tid)
                    self.assertEqual(fixtures.error(self.handler.handle_request(0x3e80,packet)),0)
                    proposed=copy.deepcopy(self.mall.store.state)
                    index=next(i for i,item in enumerate(proposed.items) if item.template_id==QUIVER)
                    proposed.items[index]=replace(proposed.items[index],use_count=remaining)
                    self.mall.store._commit(proposed);self.mall._restore()
                    state=copy.deepcopy(self.mall.store.state);raw=self.mall.store.path.read_bytes()
                    self.assertEqual(fixtures.error(self.handler.handle_request(0x3e80,packet)),0)
                    self.assertEqual(self.mall.store.state,state)
                    loaded=self.attach();handler=self.handler_for(loaded,dict(fixtures.ROLE,level=130))
                    self.assertEqual(fixtures.error(handler.handle_request(0x3e80,packet)),0)
                    self.assertEqual(loaded.store.state,state)
                    self.assertEqual(loaded.store.path.read_bytes(),raw)
                    self.assertEqual(next(item for item in loaded.store.state.items if item.template_id==QUIVER).use_count,remaining)

    def test_two_distinct_boxes_make_two_guids_without_refilling_the_first_tool(self):
        packet=self.box(QUIVER_BOX,count=2)
        self.assertEqual(fixtures.error(self.handler.handle_request(0x3e80,packet)),0)
        proposed=copy.deepcopy(self.mall.store.state)
        first=next(item for item in proposed.items if item.template_id==QUIVER)
        proposed.items[proposed.items.index(first)]=replace(first,use_count=3)
        self.mall.store._commit(proposed);self.mall._restore();self.now[0]+=1
        self.assertEqual(fixtures.error(self.handler.handle_request(0x3e80,fixtures.request(2))),0)
        self.assertEqual(fixtures.error(self.handler.handle_request(0x3e80,packet)),0)
        gear=[item for item in self.attach().store.state.items if item.template_id==QUIVER]
        self.assertEqual(len({item.guid for item in gear}),2)
        self.assertEqual(sorted(item.use_count for item in gear),[3,100])
        self.assertEqual(next(item for item in gear if item.guid==first.guid).use_count,3)

    def test_each_of_five_capacity_boundaries_rolls_back_the_complete_recipe(self):
        # Source count2 keeps its slot occupied; exactly0..4 ordinary cells free
        # lets a progressively longer prefix fit but never the complete5 lines.
        for free in range(5):
            with self.subTest(free_cells=free):
                self.tmp.cleanup();self.setUp()
                available=[i for i in range(32) if i!=7]
                others=[NormalItem(2002018,100+i,9999,i) for i in available[free:]]
                packet=self.box(count=2,others=others)
                state=copy.deepcopy(self.mall.store.state);raw=self.mall.store.path.read_bytes();live=dict(self.mall.items.bag.items)
                self.assertLess(fixtures.error(self.handler.handle_request(0x3e80,packet)),0)
                self.unchanged(state,raw,live)

    def test_failure_on_any_delivery_line_never_leaves_a_partial_five_item_gift(self):
        for failed_line in range(1,6):
            with self.subTest(failed_line=failed_line):
                self.tmp.cleanup();self.setUp();packet=self.box(count=2)
                state=copy.deepcopy(self.mall.store.state);raw=self.mall.store.path.read_bytes();live=dict(self.mall.items.bag.items)
                original=self.mall.store._deliver;calls=[]
                def failing(proposed,offer,quantity):
                    calls.append(offer.template_id)
                    if len(calls)==failed_line:raise PurchaseError('injected gift delivery failure')
                    return original(proposed,offer,quantity)
                with patch.object(self.mall.store,'_deliver',side_effect=failing):
                    self.assertLess(fixtures.error(self.handler.handle_request(0x3e80,packet)),0)
                self.assertEqual(len(calls),failed_line);self.unchanged(state,raw,live)
                self.assertEqual(fixtures.error(self.handler.handle_request(0x3e80,packet)),0)
                self.assertEqual(self.counts(),REWARDS|{PARTICIPATION:1})

    def test_disk_failure_for_either_box_preserves_inventory_wallet_and_receipts(self):
        for tid in (PARTICIPATION,QUIVER_BOX):
            with self.subTest(tid=tid):
                self.tmp.cleanup();self.setUp();packet=self.box(tid)
                state=copy.deepcopy(self.mall.store.state);raw=self.mall.store.path.read_bytes();live=dict(self.mall.items.bag.items)
                with patch('native_purchase_store.os.replace',side_effect=OSError('injected disk failure')):
                    io_failed = self.handler.handle_request(0x3e80,packet)
                    self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
                    self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
                self.unchanged(state,raw,live)
                self.assertEqual(fixtures.error(self.handler.handle_request(0x3e80,packet)),0)

    def test_expanded_inventory_wallet_appearance_cultivation_identity_are_preserved(self):
        from fashion_protocol import build_set_wire
        from identity_catalog import IdentityCatalog
        from identity_core import initial_core
        from vitality_state import initialize
        packet=self.box(others=(NormalItem(2002018,300,12,31),))
        proposed=copy.deepcopy(self.mall.store.state)
        proposed.bag_slots=50;proposed.installed_bags=[NormalItem(9554009,301,1,0,container=3,flags=1)]
        proposed.items.extend([NormalItem(2002018,302,3,49),NormalItem(2220250,303,4,50)])
        proposed.wallets.update(points=111,silver=222,bound_silver=333)
        proposed.fashion_owned={8047:0};proposed.fashion_sets={1:build_set_wire(name='gift-preservation').hex()};proposed.fashion_active=1
        proposed.cultivation['xinfa']={'bag':{'0':{'id':1,'level':1}},'pages':{'0':{'0':0}}}
        proposed.cultivation['equipment']={'active_container':8}
        proposed.identity['core']=initial_core(130,'SEX_MALE',1000,IdentityCatalog())
        proposed.identity['vitality']=initialize(5,130,1000,current=12345,restore_sec=0,restore_count=0)
        proposed.identity['cooking']={'recipes':{}}
        self.mall.store._commit(proposed);self.mall._restore()
        before=copy.deepcopy(self.mall.store.state);consume=self.mall.consume()
        self.assertEqual(fixtures.error(self.handler.handle_request(0x3e80,packet)),0)
        after=self.attach().store.state
        for key in vars(before):
            if key not in ('items','receipts','next_guid'):
                with self.subTest(field=key):self.assertEqual(getattr(after,key),getattr(before,key))
        self.assertEqual([item for item in after.items if item.guid in (300,302,303)],
                         [item for item in before.items if item.guid in (300,302,303)])
        self.assertEqual(self.mall.consume(),consume)
        self.assertEqual((self.mall.items.bag_slots,self.mall.items.installed_bags),(50,tuple(before.installed_bags)))
        self.assertEqual(len(after.receipts),len(before.receipts)+1)

def load_tests(loader,standard_tests,pattern):
    return unittest.TestSuite(IdentityToolGiftTests(name) for name in IdentityToolGiftTests.__dict__ if name.startswith('test_'))

if __name__=='__main__':unittest.main()

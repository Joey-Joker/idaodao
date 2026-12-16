"""时效字段原协议、存档及背包操作；仅使用临时档和显式合成实例。"""
from dataclasses import asdict,replace
from pathlib import Path
from types import SimpleNamespace
import copy,hashlib,json,struct,sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_items import NormalItem,EquipmentItem,Inventory,item_wire
from native_purchase_store import PurchaseStore,ItemPolicy,Offer,PurchaseError,VERSION,row
from native_inventory_transfer import BagTransfers
from native_bag_sort import quote as sort_quote
from native_inventory_store import save_state,SaveError
from gm_core import sorted_bag

ROOT=Path(__file__).resolve().parents[1]
ACTOR=281475032260659
POLICIES={100:ItemPolicy('normal',10),200:ItemPolicy('equipment',1,1000)}

def move(a,b,n):
    body=struct.pack('>BBHBHHi',1,2,a,2,b,n,77)
    return struct.pack('>IIIIQI',28+len(body),0x3e80,0,1,ACTOR,0x3e80)+body

def sort_command(merges=(),swaps=()):
    return dict(action=5,operation='sort',container=2,merges=list(merges),swaps=[dict(source_slot=a,destination_slot=b)for a,b in swaps],callback=77)

class ItemLifetimeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'role.json';self.wall=1000

    def store(self,**kwargs):
        return PurchaseStore(self.path,ACTOR,POLICIES,initial_wallets={'coin':100},wall_clock=lambda:self.wall,mono_clock=lambda:100,**kwargs)

    def test_wire_changes_only_original_common_u32_fields_for_both_kinds(self):
        for base,length in((NormalItem(100,101,3,0),63),(EquipmentItem(200,102,1,1000),75)):
            original=item_wire(base);self.assertEqual(len(original),length)
            self.assertEqual(original[14:22],bytes(8))
            for expiry,duration in((0,2592000),(1794438000,604800),(2**32-1,2**32-1)):
                encoded=item_wire(replace(base,expire_time=expiry,expire_duration=duration))
                self.assertEqual(encoded[:14],original[:14]);self.assertEqual(encoded[22:],original[22:])
                self.assertEqual(struct.unpack_from('>II',encoded,14),(expiry,duration))

    def test_retained_native_decoder_reads_lifetimes_and_entire_item(self):
        from static.mall.emulate_empty_actor import CPU,OUTPUT
        cases=[NormalItem(100,101,3,0),EquipmentItem(200,102,1,1000),
               NormalItem(500010020,103,1,2,subtype=15,affix_card=dict(reward_tid=500010030,cost_tid=150241)),
               NormalItem(30101001,104,1,3,subtype=17,pet_pro=dict(invitor_actor=ACTOR,acceptor_actor=ACTOR,purity_value=700))]
        for base in cases:
            with self.subTest(kind=type(base).__name__,template=base.template_id):
                raw=item_wire(replace(base,expire_time=2**32-1,expire_duration=2592000))
                cpu=CPU(raw);self.assertEqual(cpu.run(0x392b8e0),(0,len(raw)))
                self.assertEqual(cpu.read(OUTPUT+0xe,4),2**32-1)
                self.assertEqual(cpu.read(OUTPUT+0x12,4),2592000)
                self.assertEqual(cpu.read(OUTPUT+6,8),base.guid)

    def test_protocol_and_save_reject_invalid_lifetime_values(self):
        for base in(NormalItem(100,101,1,0),EquipmentItem(200,102,0,1000)):
            for field in('expire_time','expire_duration'):
                for value in(-1,2**32,True,1.5,'1',None):
                    with self.subTest(kind=type(base).__name__,field=field,value=value):
                        item=replace(base,**{field:value})
                        with self.assertRaisesRegex(ValueError,'lifetime'):item_wire(item)
                        with self.assertRaises(PurchaseError):self.store(initial_items=[item])
        self.assertFalse(self.path.exists())

    def test_cold_reload_keeps_absolute_fields_and_old_zero_shape(self):
        items=[NormalItem(100,101,3,0,expire_time=1794438000),EquipmentItem(200,102,1,1000,expire_duration=2592000)]
        worn=EquipmentItem(200,103,0,1000,container=1,expire_time=1794438001,expire_duration=7)
        store=self.store(initial_items=items,initial_equipped=[worn]);store._commit(store.state)
        doc=json.loads(self.path.read_bytes());self.assertEqual(doc['version'],VERSION)
        self.assertNotIn('expire_time',doc['items'][1]);self.assertNotIn('expire_duration',doc['items'][0])
        raw=self.path.read_bytes();self.wall=9999999999
        loaded=self.store();self.assertEqual(loaded.state.items,items);self.assertEqual(loaded.state.equipped,[worn])
        self.assertEqual(self.path.read_bytes(),raw)
        self.assertNotIn('expire_time',row(NormalItem(100,9,1,0)))
        self.assertNotIn('expire_duration',row(EquipmentItem(200,8,0,1000)))

    def test_all_four_old_schema_collections_reject_even_zero_lifetime_fields(self):
        store=self.store(initial_items=[NormalItem(100,101,1,0)])
        store._commit(store.state);doc=json.loads(self.path.read_bytes());doc['version']=38
        for field in ('gift_cooldowns','world_experience','force_calendar','actor_activity','force_completion',
                      'renown','force_ordinary','social','partners','children','story_opening',
                      'wardrobe_achievements','island_profit'):
            doc.pop(field,None)
        for collection in('items','equipped','installed_bags','xinfa_fragments'):
            for field in('expire_time','expire_duration'):
                candidate=copy.deepcopy(doc)
                candidate[collection]=[dict(row(NormalItem(100,101,1,0)),**{field:0})]
                with self.subTest(collection=collection,field=field):
                    with self.assertRaisesRegex(PurchaseError,'schema39'):store._decode(candidate)
        self.path.write_text(json.dumps(doc),encoding='utf-8');raw=self.path.read_bytes()
        loaded=self.store();self.assertEqual(loaded.state.items,[NormalItem(100,101,1,0)])
        self.assertEqual(self.path.read_bytes(),raw)

    def test_failed_commit_preserves_timer_and_file_then_unrelated_reward_cannot_extend_stack(self):
        timed=NormalItem(100,101,3,0,expire_time=1794438000)
        store=self.store(initial_items=[timed]);store._commit(store.state)
        before=store.state;raw=self.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failure')):
            with self.assertRaises(OSError):store.purchase(Offer('permanent',100,1,'coin',2),1,'failed')
        self.assertIs(store.state,before);self.assertEqual(self.path.read_bytes(),raw)
        store.purchase(Offer('permanent',100,1,'coin',2),1,'ok')
        self.assertEqual(next(i for i in store.state.items if i.guid==101),timed)
        reward=next(i for i in store.state.items if i.guid!=101)
        self.assertEqual((reward.count,reward.expire_time,reward.expire_duration),(1,0,0))

    def test_transfer_split_merge_same_clock_and_swap_different_clocks(self):
        original=NormalItem(100,101,5,0,expire_time=1794438000,expire_duration=604800)
        bag=Inventory([original]);handler=BagTransfers(bag,bag_slots=32,stack_limits={100:10})
        for a,b,n in((0,1,2),(1,0,2),(0,2,5)):
            handler.handle_request(0x3e80,move(a,b,n));self.assertTrue(handler.last_result['accepted'])
            self.assertEqual(sum(i.count for i in bag.items.values()),5)
            self.assertEqual({(i.expire_time,i.expire_duration)for i in bag.items.values()},{(1794438000,604800)})
        other=replace(original,guid=202,count=4,position=3,expire_time=1794438001)
        bag.items[(2,3)]=other;before=dict(bag.items)
        handler.handle_request(0x3e80,move(2,3,1));self.assertFalse(handler.last_result['accepted']);self.assertEqual(bag.items,before)
        handler.handle_request(0x3e80,move(2,3,5));self.assertTrue(handler.last_result['accepted'])
        self.assertEqual(bag.items[(2,2)],replace(other,position=2))
        self.assertEqual(bag.items[(2,3)],replace(original,position=3))

    def test_sort_requires_equal_clocks_and_retains_equipment_lifetime(self):
        a=NormalItem(100,101,3,0,expire_time=1794438000)
        b=NormalItem(100,102,4,1,expire_time=1794438001)
        equipment=EquipmentItem(200,103,2,1000,expire_duration=2592000)
        role=dict(bag_slots=32,inventory=list(map(asdict,[a,b,equipment])),stack_limits={100:10})
        merge=[dict(source_slot=0,destination_slot=1,count=3)]
        plan=sort_quote(role,{},sort_command(merge),10)
        self.assertEqual(plan['error'],-117007);self.assertNotIn('bag_replacement',plan)
        role['inventory'][1]['expire_time']=a.expire_time
        plan=sort_quote(role,{},sort_command(merge,[(2,5)]),10)
        self.assertEqual(plan['bag_replacement'],[replace(b,count=7,expire_time=a.expire_time),replace(equipment,position=5)])
        role['inventory'][0]['expire_duration']=True
        with self.assertRaisesRegex(ValueError,'lifetime'):sort_quote(role,{},sort_command(),10)

    def test_gm_sort_does_not_merge_different_deadlines_or_durations(self):
        a=NormalItem(100,101,3,0,expire_time=1794438000)
        b=replace(a,guid=102,count=4,position=1,expire_time=1794438001)
        c=replace(a,guid=103,count=2,position=2,expire_duration=604800)
        same=replace(a,guid=104,count=1,position=3)
        result=sorted_bag([a,b,c,same],POLICIES)
        self.assertEqual({(i.expire_time,i.expire_duration):i.count for i in result},{(a.expire_time,0):4,(b.expire_time,0):4,(a.expire_time,c.expire_duration):2})

    def test_legacy_writer_refuses_to_silently_drop_lifetime(self):
        base=NormalItem(2220250,101,1,0)
        for item in(replace(base,expire_time=1794438000),replace(base,expire_duration=604800),replace(base,expire_time=False),replace(base,expire_duration=None)):
            with self.assertRaisesRegex(SaveError,'lifetime'):save_state(self.path,ACTOR,[item],{0:(100,280),1:(100,500)},{})
        self.assertFalse(self.path.exists())

    def test_actual_104_slot_save_only_migrates_in_a_temp_copy(self):
        from native_mall_catalog import MallCatalog
        source=ROOT/'role_inventory_281475032260659.mall.json';raw=source.read_bytes();digest=hashlib.sha256(raw).hexdigest()
        self.path.write_bytes(raw);policies=MallCatalog().policies
        store=PurchaseStore(self.path,ACTOR,policies);old=copy.deepcopy(store.state)
        self.assertEqual(store.state.bag_slots,104);self.assertEqual(len(store.state.installed_bags),4)
        self.assertEqual(self.path.read_bytes(),raw)
        from achievement_events import record_changes
        record_changes(store.state,old,store)
        store._commit(store.state);loaded=PurchaseStore(self.path,ACTOR,policies)
        self.assertEqual(loaded.state,old);self.assertEqual(json.loads(self.path.read_bytes())['version'],VERSION)
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),digest)

if __name__=='__main__':unittest.main()

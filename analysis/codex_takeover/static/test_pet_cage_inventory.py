"""Original subtype17 survives atomic saves, movement and native sorting."""
import copy,json,struct,sys,tempfile,unittest
from dataclasses import replace,asdict
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_items import NormalItem,Inventory,item_wire
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore,PurchaseError,VERSION
from native_inventory_transfer import BagTransfers
from native_bag_sort import quote
from identity_pet_cage_extension import decode
ACTOR=1234567

def cage(guid=1,slot=0,purity=700):
    return NormalItem(30101001,guid,1,slot,flags=1,subtype=17,
        pet_pro=dict(invitor_actor=ACTOR,acceptor_actor=ACTOR,purity_value=purity))

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.policies=MallCatalog().policies
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.path=Path(t.name)/'state.json'
        self.store=PurchaseStore(self.path,ACTOR,self.policies)
    def test_native24plus20_and_schema17_migration_keep_all_other_data(self):
        s=copy.deepcopy(self.store.state);s.items=[NormalItem(2220250,9,4,0)];s.wallets={'silver':5000}
        legacy_fields={'schema','version','actor_id','bag_slots','saved_at','items','powers','cooldowns',
                       'wallets','receipts','next_guid','equipped','fashion_owned','fashion_sets','fashion_active',
                       'gm_history','shenbing','shenbing_history','cultivation','cultivation_history','travel',
                       'identity','installed_bags','bag_expansion_history'}
        self.store._commit(s);doc={k:v for k,v in json.loads(self.path.read_text('utf8')).items()if k in legacy_fields};doc['version']=17
        for key in ('fusion','zhenpai','affix'):doc['cultivation'].pop(key)
        self.path.write_text(json.dumps(doc),encoding='utf8')
        old=PurchaseStore(self.path,ACTOR,self.policies)
        expected=copy.deepcopy(self.store.state);expected.achievements={}
        self.assertEqual(old.state,expected)
        s=copy.deepcopy(old.state);s.items=[cage()];old._commit(s)
        self.assertEqual(json.loads(self.path.read_text('utf8'))['version'],VERSION)
        loaded=PurchaseStore(self.path,ACTOR,self.policies);self.assertEqual(loaded.state,s)
        raw=item_wire(s.items[0]);self.assertEqual(len(raw),39+24+20)
        self.assertEqual(raw[41],17);self.assertEqual(decode(raw[63:]),s.items[0].pet_pro)
        self.assertEqual(loaded.state.wallets,{'silver':5000})
        bad={k:v for k,v in json.loads(self.path.read_text('utf8')).items()if k in legacy_fields};bad['version']=17
        for key in ('fusion','zhenpai','affix'):bad['cultivation'].pop(key)
        self.path.write_text(json.dumps(bad),encoding='utf8')
        with self.assertRaises(PurchaseError):PurchaseStore(self.path,ACTOR,self.policies)
    def test_invalid_extension_and_failed_disk_commit_preserve_old_save(self):
        s=copy.deepcopy(self.store.state);s.items=[cage()];self.store._commit(s)
        disk=self.path.read_bytes();before=copy.deepcopy(self.store.state)
        for item in (replace(cage(),count=2),replace(cage(),subtype=0),replace(cage(),fish_weight=10),
                     replace(cage(),pet_pro=dict(invitor_actor=ACTOR+1,acceptor_actor=ACTOR,purity_value=700)),
                     replace(cage(),pet_pro=dict(invitor_actor=ACTOR,acceptor_actor=ACTOR,purity_value=-1))):
            bad=copy.deepcopy(before);bad.items=[item]
            with self.assertRaises(PurchaseError):self.store._commit(bad)
            self.assertEqual(self.path.read_bytes(),disk);self.assertEqual(self.store.state,before)
        moved=copy.deepcopy(before);moved.items=[replace(cage(),position=7)]
        with patch('native_purchase_store.os.replace',side_effect=OSError('test disk')):
            with self.assertRaises(OSError):self.store._commit(moved)
        self.assertEqual(self.path.read_bytes(),disk);self.assertEqual(self.store.state,before)
    def test_move_swap_sort_keep_distinct_purity_and_cannot_merge(self):
        a,b=cage(1,0,700),cage(2,1,900);bag=Inventory([a,b])
        transfers=BagTransfers(bag,bag_slots=32,stack_limits={a.template_id:99})
        def move(src,dst):
            raw=struct.pack('>IIQQIBBHBHHi',41,0x3e80,1,ACTOR,0x3e80,1,2,src,2,dst,1,77)
            return transfers.handle_request(0x3e80,raw)
        move(0,7);self.assertEqual(bag.items[(2,7)],replace(a,position=7))
        move(7,1);self.assertEqual(transfers.last_result['operation'],'swap')
        self.assertEqual(bag.items[(2,1)],replace(a,position=1));self.assertEqual(bag.items[(2,7)],replace(b,position=7))
        role=dict(bag_slots=32,inventory=list(bag.items.values()),stack_limits={a.template_id:99})
        command=dict(action=5,operation='sort',container=2,merges=[],swaps=[dict(source_slot=1,destination_slot=10)],callback=77)
        plan=quote(role,{},command,1000);self.assertNotIn('error',plan)
        self.assertEqual(next(x for x in plan['bag_replacement'] if x.guid==1),replace(a,position=10))
        bad=dict(command,merges=[dict(source_slot=1,destination_slot=7,count=1)],swaps=[])
        self.assertIn('error',quote(role,{},bad,1000));self.assertEqual(role['inventory'],list(bag.items.values()))
    def test_legacy_consumable_writer_rejects_pet_data_and_keeps_old_item_fields(self):
        from native_inventory_store import save_state,load_state,SaveError
        path=self.path.with_name('legacy.json');item=NormalItem(2220250,9,4,0)
        save_state(path,ACTOR,[item],{0:(100,280),1:(200,500)},{},wall_now=1000,mono_now=1000)
        self.assertEqual(load_state(path,ACTOR,wall_now=1000,mono_now=1000).items,[item])
        raw=path.read_bytes()
        with self.assertRaises(SaveError):save_state(path,ACTOR,[cage()],{0:(100,280),1:(200,500)},{},wall_now=1000,mono_now=1000)
        self.assertEqual(path.read_bytes(),raw)

if __name__=='__main__':unittest.main()

"""3种固定装备礼盒，实际临时存档发奖与开盒前空位边界。"""
from collections import Counter
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import copy,json,struct,sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gift_catalog import load_catalog
from gift_equipment_rules import compile_equipment
from native_gifts import Gifts
from native_items import NormalItem,EquipmentItem
from native_mall import Mall
from native_mall_catalog import MallCatalog

ROOT=Path(__file__).resolve().parents[1];ACTOR=281475032260659
EXPECTED={9554011:{9554005:5,4020004:1},9554024:{i:1 for i in range(6019006,6019013)},
          9554025:{i:1 for i in range(6019013,6019020)}}


def request(batch=1):
    body=struct.pack('>BBHBIHHHi',3,2,7,0,0,batch,0,0,77)
    return struct.pack('>IIIIQI',28+len(body),0x3e80,0,1,ACTOR,0x3e80)+body


class EquipmentGiftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog=MallCatalog();cls.gifts=load_catalog()
        cls.rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['item_policies']
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
    def attach(self,tid,name='role',flags=0):
        owner=NS(actor=ACTOR,save_path=self.root/(name+'.json'),
            bag=NS(items={(2,7):NormalItem(tid,5,1,7,flags=flags)},effect_handler=NS(
                powers={0:(100,280),1:(100,500)},ready_at={},clock=lambda:100.)),transfers=NS(stack_limits={}))
        mall=Mall(owner,'test',lambda *a,**kw:None,catalog=self.catalog)
        return mall,Gifts(mall,dict(actor_id=ACTOR,career=5,level=200),'test',lambda *a,**kw:None,
                          catalog=self.gifts,clock=lambda:100.)
    def test_all_boxes_exact_equipment_and_binding_reload_and_retry(self):
        self.assertEqual({int(k)for k,r in self.gifts['items'].items()if r.get('mode')=='native_equipment'},set(EXPECTED))
        for tid,expected in EXPECTED.items():
            for flags in(0,1):
                with self.subTest(item=tid,flags=flags):
                    name=f'{tid}-{flags}';mall,h=self.attach(tid,name,flags)
                    reply=h.handle_request(0x3e80,request())
                    self.assertEqual(struct.unpack_from('>i',reply[-1],13)[0],0)
                    actual=Counter()
                    for item in mall.store.state.items:
                        actual[item.template_id]+=getattr(item,'count',1)
                        self.assertEqual(item.container,2)
                        self.assertEqual(item.flags,int(bool(flags)or self.policies[str(tid)]['binding']in(1,2)))
                        if item.template_id!=9554005:self.assertIs(type(item),EquipmentItem)
                    self.assertEqual(actual,Counter(expected))
                    loaded,h2=self.attach(tid,name,flags)
                    self.assertEqual(loaded.store.state.items,mall.store.state.items)
                    before=loaded.store.path.read_bytes();h2.handle_request(0x3e80,request())
                    self.assertEqual(loaded.store.path.read_bytes(),before)
    def test_free_slots_are_checked_before_consuming_source(self):
        for tid in EXPECTED:
            needed=self.gifts['items'][str(tid)]['required_free_slots']
            self.assertEqual(needed,2 if tid==9554011 else 7)
            for free in(needed-1,needed):
                with self.subTest(item=tid,free=free):
                    mall,h=self.attach(tid,f'free-{tid}-{free}')
                    for pos in range(32):
                        if len(mall.items.bag.items)>=32-free:break
                        if pos!=7:mall.items.bag.items[(2,pos)]=NormalItem(2002018,100+pos,9999,pos)
                    mall.persist();before=mall.store.path.read_bytes()
                    reply=h.handle_request(0x3e80,request());error=struct.unpack_from('>i',reply[-1],13)[0]
                    if free<needed:
                        self.assertLess(error,0);self.assertEqual(mall.store.path.read_bytes(),before)
                        self.assertEqual(mall.items.bag.items[(2,7)].template_id,tid)
                    else:self.assertEqual(error,0)
    def test_unknown_effect_extra_cost_and_non_equipment_are_rejected(self):
        row=self.rows['9554024']
        for change in(dict(other_effect=row['other_effect']+';evil()'),dict(cost_item=1),
                       dict(condition='return JudgeActorFreeBag(7) and HasVIP()'),
                       dict(other_effect='AddEquip(9554005)'),dict(other_effect='AddEquip(6019006,2)')):
            with self.subTest(change=change),self.assertRaises(ValueError):
                compile_equipment(dict(row,**change),self.catalog.items,self.policies)
        policies=copy.deepcopy(self.policies);policies['6019006']['expire_duration']=86400
        with self.assertRaisesRegex(ValueError,'lifetime_or_limit'):
            compile_equipment(row,self.catalog.items,policies)
    def test_disk_failure_and_batch_keep_source(self):
        mall,h=self.attach(9554025);mall.persist();before=mall.store.path.read_bytes()
        result=h.handle_request(0x3e80,request(batch=2))
        self.assertLess(struct.unpack_from('>i',result[-1],13)[0],0)
        self.assertEqual(mall.store.path.read_bytes(),before)
        state=copy.deepcopy(mall.store.state)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failure')):
            io_failed = h.handle_request(0x3e80,request())
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(mall.store.path.read_bytes(),before);self.assertEqual(mall.store.state,state)


if __name__=='__main__':unittest.main()

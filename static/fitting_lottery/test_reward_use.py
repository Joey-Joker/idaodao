"""神池中奖礼包开盒、收录、失败回滚和原绑定验证。"""
import copy
from pathlib import Path
from types import SimpleNamespace
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from gift_catalog import load_catalog
from gift_fitting_rules import rules
from native_gifts import Gifts
from native_items import NormalItem,EquipmentItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_fashion import Fashion

ACTOR=281475032260659


def use(sequence=1):
    body=struct.pack('>BBHBIHHHi',3,2,0,0,0,1,0,0,0)
    return struct.pack('>IIIIQI',28+len(body),0x3e80,0,sequence,ACTOR,0x3e80)+body


class RewardUse(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.mall_catalog=MallCatalog();cls.catalog=load_catalog()
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.base=Path(self.temp.name)
        self.role=dict(actor_id=ACTOR,name='test',career=5,level=150)
    def tearDown(self):self.temp.cleanup()
    def attach(self,source,count=1,fill=False):
        initial=[NormalItem(source,100,count,0)]
        if fill:
            policy=self.mall_catalog.policies[8110311]
            initial += [EquipmentItem(8110311,200+i,i,policy.durability)for i in range(1,32)]
        effect=SimpleNamespace(powers={0:(100,280),1:(100,500)},ready_at={},clock=lambda:100.)
        items=SimpleNamespace(actor=ACTOR,save_path=self.base/f'{source}.json',
            bag=SimpleNamespace(items={(i.container,i.position):i for i in initial},effect_handler=effect),
            transfers=SimpleNamespace(stack_limits={}))
        mall=Mall(items,'test',lambda *a,**k:None,catalog=self.mall_catalog)
        return mall,Gifts(mall,self.role,'reward-test',lambda *a,**k:None,catalog=self.catalog)
    def test_all_scoped_boxes_open_using_real_item_policies(self):
        for key,row in rules(self.catalog['source_sha256']).items():
            with self.subTest(box=key):
                mall,gift=self.attach(int(key));packets=gift.handle_request(0x3e80,use())
                self.assertEqual(struct.unpack_from('>i',packets[-1],13)[0],0)
                self.assertFalse(any(i.template_id==int(key)for i in mall.store.state.items))
                for grant in row['grants']:
                    actual=[i for i in mall.store.state.items if i.template_id==grant['template_id']]
                    self.assertEqual(sum(i.count if type(i)is NormalItem else 1 for i in actual),grant['count'])
                    bound=grant['bound']if grant['bound']is not None else row['binding']in (1,2)
                    self.assertTrue(all(i.flags==int(bound or grant['binding']==2)for i in actual))
    def test_reported_boxes_retry_and_source_use_binding(self):
        for source in (2491896,2491898,2491893,2491895):
            with self.subTest(box=source):
                mall,gift=self.attach(source);gift.handle_request(0x3e80,use())
                saved=mall.store.path.read_bytes();gift.handle_request(0x3e80,use())
                self.assertEqual(mall.store.path.read_bytes(),saved)
                self.assertTrue(all(type(i)is EquipmentItem and i.flags==0 for i in mall.store.state.items))
    def test_opened_equipment_can_be_collected_into_wardrobe(self):
        mall,gift=self.attach(2491896);gift.handle_request(0x3e80,use())
        fashion=Fashion(mall,self.role,lambda *a,**k:None)
        equipment=next(i for i in mall.store.state.items if i.template_id==8110213)
        result=fashion.collect(b'original-collect-request',dict(container=2,position=equipment.position,client_data=1))
        self.assertTrue(result)
        self.assertFalse(any(i.template_id==8110213 for i in mall.store.state.items))
        self.assertEqual(len(mall.store.state.fashion_owned),1)
    def test_full_bag_and_save_failure_do_not_consume_box(self):
        mall,gift=self.attach(2491893,count=2,fill=True);before=copy.deepcopy(mall.store.state)
        self.assertLess(struct.unpack_from('>i',gift.handle_request(0x3e80,use())[-1],13)[0],0)
        self.assertEqual(mall.store.state,before)
        mall,gift=self.attach(2491896,count=2);before=copy.deepcopy(mall.store.state)
        with patch.object(mall.store,'_commit',side_effect=OSError('test save failure')):
            packets=gift.handle_request(0x3e80,use())
        self.assertEqual(struct.unpack_from('>i',packets[-1],13)[0],-120008)
        self.assertEqual(mall.store.state,before)


if __name__=='__main__':unittest.main()

"""Real catalogue: purchase -> material collection -> saved and active outfit."""
from pathlib import Path
from types import SimpleNamespace
from dataclasses import replace
import json,struct,sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_mall import Mall
from native_fashion import Fashion
from native_items import NormalItem
from fashion_protocol import build_collect_result,build_set_wire
ACTOR=0x10000034fa033
def request(mid,body,tick=1):return struct.pack('>IIIIQI',28+len(body),mid,0,tick,ACTOR,mid)+body
def collect(position,tick=1):return request(0x48a,struct.pack('>BBHi',1,2,position,0x40000),tick)
def error(packets):return struct.unpack_from('>i',packets[-1],12)[0]
class FashionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'role.json';self.events=[]
        self.fresh()
        body=struct.pack('>BiiiiBBiii',0,1,11567,1,22800,0,0,0,-1,0)
        self.mall.handle_request(0x3a6b,request(0x3a6b,body))
    def tearDown(self):self.tmp.cleanup()
    def fresh(self):
        effect=SimpleNamespace(powers={0:(280,280),1:(500,500)},ready_at={},clock=lambda:100.)
        self.items=SimpleNamespace(actor=ACTOR,save_path=self.path,
            bag=SimpleNamespace(items={(2,17):NormalItem(2220250,5,4,17)},effect_handler=effect),
            equipment=(),transfers=SimpleNamespace(stack_limits={}))
        emit=lambda event,**kw:self.events.append((event,kw))
        self.mall=Mall(self.items,'session',emit)
        self.fashion=Fashion(self.mall,{'career':5,'level':1},emit)
    def body_position(self):return next(i.position for i in self.items.bag.items.values() if i.template_id==8109959)
    def test_unsupported_set_index_does_not_abort_connection_or_mutate_state(self):
        before=self.mall.store.path.read_bytes()
        packet=request(0x48a,b'\2\0'+build_set_wire(name='默认搭配')+bytes(4))
        self.assertEqual(self.fashion.handle_request(0x48a,packet),[])
        self.assertEqual(self.mall.store.path.read_bytes(),before)
        self.assertEqual(self.events[-1][0],'fashion_request_rejected')
        self.assertIsNone(self.fashion.handle_request(0x172,bytes(28)))
    def test_collection_purchase_debit_and_equipped_outfit_survive_restart(self):
        packets=self.fashion.handle_request(0x48a,collect(self.body_position()))
        self.assertEqual(error(packets),0)
        self.assertEqual(self.mall.store.state.fashion_owned,{8048:0})
        self.assertFalse(any(i.template_id==8109959 for i in self.items.bag.items.values()))
        ids=[0]*35;ids[2]=8048;wire=build_set_wire(ids,name='萤雪')
        save=request(0x48a,b'\2\1'+wire+struct.pack('>i',9),2)
        self.assertEqual(error(self.fashion.handle_request(0x48a,save)),0)
        self.assertEqual(error(self.fashion.handle_request(0x48a,request(0x48a,b'\3\1'+bytes(4),3))),0)
        self.fresh()
        self.assertEqual(self.mall.store.state.wallets['points'],977200)
        self.assertEqual(self.mall.store.state.fashion_owned,{8048:0})
        self.assertEqual(bytes.fromhex(self.mall.store.state.fashion_sets[1]),wire)
        self.assertEqual(self.mall.store.state.fashion_active,1)
        info=self.fashion.initial();self.assertEqual(int.from_bytes(info[:4],'big'),len(info))
        self.assertTrue(info[12+8048//8]&(1<<(8048%8)))
    def test_collection_disk_failure_preserves_material_and_owned_state(self):
        packet=collect(self.body_position());before=dict(self.items.bag.items);raw=self.mall.store.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failure')):
            self.assertEqual(self.fashion.handle_request(0x48a,packet),
                             [build_collect_result(0,0x40000,error=-120008)])
        self.assertEqual(self.items.bag.items,before);self.assertEqual(self.mall.store.state.fashion_owned,{})
        self.assertEqual(self.mall.store.path.read_bytes(),raw)
    def test_retry_does_not_consume_another_material_now_in_old_slot(self):
        position=self.body_position();packet=collect(position)
        self.fashion.handle_request(0x48a,packet)
        source=next(k for k,i in self.items.bag.items.items() if i.template_id==8109958)
        item=self.items.bag.items.pop(source);self.items.bag.items[(2,position)]=replace(item,position=position)
        self.items.persist()
        self.assertEqual(error(self.fashion.handle_request(0x48a,packet)),0)
        self.assertEqual(self.items.bag.items[(2,position)].template_id,8109958)
        self.assertEqual(self.mall.store.state.fashion_owned,{8048:0})
    def test_unowned_wrong_part_and_missing_material_do_not_mutate(self):
        before=self.mall.store.path.read_bytes()
        ids=[0]*35;ids[2]=8048
        packet=request(0x48a,b'\2\1'+build_set_wire(ids)+bytes(4))
        self.assertNotEqual(error(self.fashion.handle_request(0x48a,packet)),0)
        self.assertNotEqual(error(self.fashion.handle_request(0x48a,collect(31))),0)
        self.assertEqual(self.mall.store.path.read_bytes(),before)
        self.fashion.handle_request(0x48a,collect(self.body_position()))
        ids[2]=0;ids[0]=8048
        wrong=request(0x48a,b'\2\1'+build_set_wire(ids)+bytes(4))
        self.assertNotEqual(error(self.fashion.handle_request(0x48a,wrong)),0)
    def test_native_zero_index_autosave_is_dropped_without_exception_or_corruption(self):
        before=self.mall.store.path.read_bytes()
        packet=request(0x48a,b'\2\0'+build_set_wire()+bytes(4))
        self.assertEqual(self.fashion.handle_request(0x48a,packet),[])
        self.assertEqual(self.mall.store.path.read_bytes(),before)
        self.assertEqual(self.mall.store.state.fashion_active,1)
if __name__=='__main__':unittest.main()

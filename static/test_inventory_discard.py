"""原生丢弃协议与原子背包事务，所有删除仅发生在临时存档。"""
from dataclasses import asdict,replace
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import copy,hashlib,json,struct,sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_inventory_discard import Discard,discard_rules
from native_items import NormalItem,EquipmentItem,decode_drop
from native_mall import Mall
from native_mall_catalog import MallCatalog

ACTOR=281475032260659
def request(count=0,position=45,tick=1,container=2,actor=ACTOR):
    body=struct.pack('>BBHii',2,container,position,count,77)
    return struct.pack('>IIIIQI',28+len(body),0x3e80,0,tick,actor,0x3e80)+body
def error(replies):return struct.unpack_from('>i',replies[-1],13)[0]

class DiscardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.catalog=MallCatalog()
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.events=[]
    def attach(self,source=None):
        item=source if source is not None else NormalItem(1001913,5,12,45,flags=1)
        owner=NS(actor=ACTOR,save_path=self.root/'role.json',equipment=(),
                 bag=NS(items={(2,7):replace(item,position=7)},effect_handler=NS(powers={0:(100,280),1:(100,500)},ready_at={},clock=lambda:100.)),
                 transfers=NS(stack_limits={}))
        mall=Mall(owner,'test',lambda *a,**kw:None,catalog=self.catalog)
        if not mall.store.path.exists():
            proposed=copy.deepcopy(mall.store.state);proposed.bag_slots=50;proposed.items=[item]
            proposed.installed_bags=[NormalItem(9554009,10000,1,0,container=3,flags=1)]
            mall.store._commit(proposed);mall._restore()
        return mall,Discard(mall,'test',lambda event,**kw:self.events.append((event,kw)))
    def test_exact_reported_request_temp_copy_preserves_all_other_state(self):
        folder=Path(__file__).parent/'items'
        raw=(folder/'reported_discard_input_20261111.json').read_bytes()
        case=json.loads((folder/'reported_discard_case_20261111.json').read_bytes())
        self.assertEqual(hashlib.sha256(raw).hexdigest(),case['source_sha256'])
        (self.root/'role.mall.json').write_bytes(raw)
        mall,h=self.attach();before=copy.deepcopy(mall.store.state)
        packet=bytes.fromhex(case['request_hex']);self.assertEqual(decode_drop(packet)['count'],0)
        self.assertEqual(error(h.handle_request(0x3e80,packet)),0)
        self.assertFalse(any(i.guid==case['item']['guid']for i in mall.store.state.items))
        loaded,_=self.attach()
        self.assertEqual(loaded.store.state.items,[i for i in before.items if i.guid!=case['item']['guid']])
        for key,value in asdict(before).items():
            if key not in('items','receipts'):self.assertEqual(asdict(loaded.store.state)[key],value,key)
        saved=mall.store.path.read_bytes();h.handle_request(0x3e80,packet)
        self.assertEqual(mall.store.path.read_bytes(),saved)
    def test_partial_drop_preserves_stack_guid_and_replays_after_slot_reuse(self):
        mall,h=self.attach();packet=request(3)
        self.assertEqual(error(h.handle_request(0x3e80,packet)),0)
        self.assertEqual(mall.store.state.items,[NormalItem(1001913,5,9,45,flags=1)])
        proposed=copy.deepcopy(mall.store.state);proposed.items=[NormalItem(1001913,999,4,45)]
        mall.store._commit(proposed);mall._restore();saved=mall.store.path.read_bytes()
        loaded,h2=self.attach();self.assertEqual(error(h2.handle_request(0x3e80,packet)),0)
        self.assertEqual(loaded.store.path.read_bytes(),saved)
        self.assertEqual(error(h2.handle_request(0x3e80,request(0,tick=2))),0)
        self.assertEqual(loaded.store.state.items,[])
    def test_native_prohibition_bad_quantities_and_nonbag_container_do_not_delete(self):
        mall,h=self.attach();saved=mall.store.path.read_bytes()
        for packet in(request(-1),request(13),request(position=44),request(container=3),request(container=1)):
            self.assertLess(error(h.handle_request(0x3e80,packet)),0)
            self.assertEqual(mall.store.path.read_bytes(),saved)
        h.rules={1001913:False}
        self.assertLess(error(h.handle_request(0x3e80,request())),0)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        self.assertTrue(discard_rules()[1001913]);self.assertFalse(discard_rules()[17001])
    def test_equipment_can_drop_only_one_and_locked_refine_cannot_drop(self):
        mall,h=self.attach(EquipmentItem(6201001,9,45,1000))
        saved=mall.store.path.read_bytes()
        self.assertLess(error(h.handle_request(0x3e80,request(2))),0)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        mall.store.state.cultivation['lingshi']['pending_refine']={'guid':9}
        self.assertLess(error(h.handle_request(0x3e80,request())),0)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        mall.store.state.cultivation['lingshi'].pop('pending_refine')
        self.assertEqual(error(h.handle_request(0x3e80,request())),0)
        self.assertEqual(mall.store.state.items,[])
    def test_disk_and_encoding_failure_do_not_publish_or_acknowledge(self):
        mall,h=self.attach();saved=mall.store.path.read_bytes();before=copy.deepcopy(mall.store.state)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failure')):
            self.assertEqual(error(h.handle_request(0x3e80,request())),-120008)
        self.assertEqual(mall.store.path.read_bytes(),saved);self.assertEqual(mall.store.state,before)
        self.assertEqual(mall.items.bag.items[(2,45)].count,12)
        with patch.object(mall,'snapshot_packets',side_effect=ValueError('encode failure')):
            with self.assertRaises(ValueError):h.handle_request(0x3e80,request())
        self.assertEqual(mall.store.path.read_bytes(),saved);self.assertEqual(mall.store.state,before)
    def test_owner_envelope_and_dispatch_boundaries(self):
        mall,h=self.attach();saved=mall.store.path.read_bytes()
        with self.assertRaises(ValueError):h.handle_request(0x3e80,request(actor=ACTOR+1))
        with self.assertRaises(ValueError):h.handle_request(0x3e80,request()+b'\x00')
        self.assertIsNone(h.handle_request(0x3a6b,request()))
        packet=bytearray(request());packet[28]=3
        self.assertIsNone(h.handle_request(0x3e80,bytes(packet)))
        self.assertEqual(mall.store.path.read_bytes(),saved)
    def test_real_coordinator_routes_discard_before_unhandled_inventory(self):
        from test_career_session_integration import CareerSessionTests
        case=CareerSessionTests();case.setUp()
        try:
            role=case.session.roles.roles[0];case.select(case.session,role)
            mall=case.session.active[2];proposed=copy.deepcopy(mall.store.state)
            queued=bytes.fromhex('0000001d000023ab00000000000000f00000000000000000000023ab20')
            self.assertEqual(case.session.handle_request(0x23ab,queued),[])
            self.assertEqual(mall.store.state,proposed)
            source=proposed.items[0];self.assertTrue(discard_rules()[source.template_id])
            packet=request(position=source.position,actor=role['actor_id'])
            before=copy.deepcopy(mall.store.state)
            replies=case.session.handle_request(0x3e80,packet)
            self.assertEqual(error(replies),0)
            self.assertEqual(mall.store.state.items,[i for i in before.items if i.guid!=source.guid])
        finally:case.tearDown()

if __name__=='__main__':unittest.main()

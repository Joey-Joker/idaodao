"""KNACK UI commits once with role isolation and preservation of other systems."""
import copy,struct,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_gm_tool as fixtures
import knack_protocol as p
import native_knack as k
from knack_state import active_deco_ids,catalog
from native_cultivation import Cultivation
from deco_protocol import build_deco_sync,decode_deco_sync,merge_deco_ids

def request(mid,body,seq=1,actor=fixtures.ACTOR):
    return struct.pack('>IIQQI',28+len(body),mid,seq,actor,mid)+body
def opcode(packet):return int.from_bytes(packet[4:8],'big')

class KnackAtomicTests(unittest.TestCase):
    def setUp(self):
        self.case=fixtures.GMTests();self.case.setUp();self.mall=self.case.mall
        self.role=dict(fixtures.ROLE,level=130);self.events=[]
        self.engine=self.engine_for(self.mall,'knack-test')
        self.before=copy.deepcopy(self.mall.store.state)
    def tearDown(self):self.case.tearDown()
    def engine_for(self,mall,nonce):
        return Cultivation(mall,self.role,nonce,lambda *a,**kw:self.events.append((a,kw)),adapters={'knack':k.adapter(self.role)},
            prepare_profile=lambda progress,**kw:(active_deco_ids(progress['knack'],5,130),copy.deepcopy(mall.store.state.powers)),
            post_commit=lambda ids:[build_deco_sync(fixtures.ACTOR,merge_deco_ids([123456],ids))])
    def send(self,mid,body,seq=1):return self.engine.handle_request(mid,request(mid,body,seq))
    def initialize(self):
        pages=[{'name':x['name'],'is_default':1} for x in catalog().default_plans(5)]+[{'name':'诀要配置1','is_default':0}]
        body=struct.pack('>i',len(pages))+b''.join(p._name(x['name'])+bytes([x['is_default']]) for x in pages)
        self.send(0x1971,body)
    def test_select_switch_retry_and_reload_preserve_inventory_money_and_growth(self):
        self.initialize();self.send(0x1967,bytes([3]),2)
        raw=request(0x196d,struct.pack('>Bi',0,50202),3)
        replies=self.engine.handle_request(0x196d,raw)
        self.assertEqual(opcode(replies[-1]),0x196e)
        self.assertEqual(decode_deco_sync(next(x for x in replies if opcode(x)==0x1b8))[1],(123456,19001100))
        saved=self.mall.store.path.read_bytes()
        self.engine.handle_request(0x196d,raw)
        self.assertEqual(self.mall.store.path.read_bytes(),saved)
        loaded=self.case.make_mall();state=loaded.store.state
        self.assertEqual(state.cultivation['knack']['pages'][3]['knack_ids'],[50202,0,0,0,0,0])
        for key in ('items','wallets','equipped','powers','gm_history','shenbing','fashion_owned','travel'):
            self.assertEqual(getattr(state,key),getattr(self.before,key))
        for key in state.cultivation:
            if key!='knack':self.assertEqual(state.cultivation[key],self.before.cultivation[key])
        snapshot=k.initial(fixtures.ACTOR,state.cultivation['knack'],career=5,level=130)
        self.assertEqual(p.decode_info(snapshot)['active'],3)
    def test_disk_failure_does_not_ack_or_modify_progress(self):
        self.initialize();self.send(0x1967,bytes([3]),2)
        old=self.mall.store.state;saved=self.mall.store.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('blocked')):
            with self.assertRaises(OSError):self.send(0x196d,struct.pack('>Bi',0,50202),3)
        self.assertIs(self.mall.store.state,old);self.assertEqual(self.mall.store.path.read_bytes(),saved)
    def test_readonly_and_foreign_requests_never_commit(self):
        self.initialize();saved=self.mall.store.path.read_bytes()
        reply=self.send(0x196d,struct.pack('>Bi',0,50202),2)
        self.assertNotEqual(struct.unpack_from('>i',reply[-1],12)[0],0)
        self.assertEqual(self.engine.handle_request(0x1967,request(0x1967,b'\x03',3,fixtures.ACTOR+1)),[])
        self.assertEqual(self.mall.store.path.read_bytes(),saved)
    def test_create_snapshot_precedes_native_ack_and_query_is_readonly(self):
        self.initialize()
        replies=self.send(0x196f,b'\x00'+p._name(''),2)
        mids=[opcode(x) for x in replies]
        self.assertLess(mids.index(0x1966),mids.index(0x1970))
        self.assertEqual(len(self.mall.store.state.cultivation['knack']['pages']),5)
        saved=self.mall.store.path.read_bytes();self.send(0x1965,bytes(4),3)
        self.assertEqual(self.mall.store.path.read_bytes(),saved)

if __name__=='__main__':unittest.main()

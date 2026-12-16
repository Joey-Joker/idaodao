"""Full native role re-entry must retain KNACK pages without empty-init overwrite."""
import struct,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_career_session_integration as career_fixtures
from native_role_store import save_roles
import knack_protocol as p
from knack_state import catalog
from deco_protocol import decode_deco_sync

def request(mid,body,actor,seq=1):return struct.pack('>IIQQI',28+len(body),mid,seq,actor,mid)+body
def op(packet):return int.from_bytes(packet[4:8],'big')

class KnackSessionTests(unittest.TestCase):
    def setUp(self):
        self.case=career_fixtures.CareerSessionTests();self.case.setUp()
        old=self.case.session.roles.roles[0]
        self.role=dict(old,career=5,level=130,actor_id=old['actor_id']+200,name='诀要测试')
        save_roles(self.case.root/'offline_roles.json',[self.role])
        self.session=self.case.fresh();self.case.login(self.session);self.case.select(self.session,self.role)
    def tearDown(self):self.case.tearDown()
    def test_page_selection_relogin_snapshot_and_second_actor_isolation(self):
        actor=self.role['actor_id']
        pages=[{'name':x['name'],'is_default':1} for x in catalog().default_plans(5)]+[{'name':'诀要配置1','is_default':0}]
        body=struct.pack('>i',4)+b''.join(p._name(x['name'])+bytes([x['is_default']]) for x in pages)
        self.session.handle_request(0x1971,request(0x1971,body,actor))
        self.session.handle_request(0x1967,request(0x1967,b'\x03',actor,2))
        replies=self.session.handle_request(0x196d,request(0x196d,struct.pack('>Bi',0,50202),actor,3))
        self.assertIn(19001100,decode_deco_sync(next(x for x in replies if op(x)==0x1b8))[1])
        fresh=self.case.fresh();self.case.login(fresh);entry=self.case.select(fresh,self.role)
        self.assertIn(19001100,decode_deco_sync(next(x for x in entry if op(x)==0x1b8))[1])
        map_id=fresh.travel.location['map_id']
        replies=fresh.handle_request(0xd47,request(0xd47,struct.pack('>III',map_id,0,0),actor,4))
        info=p.decode_info(next(x for x in replies if op(x)==0x1966))
        self.assertEqual(info['active'],3)
        self.assertEqual(info['pages'][3]['knack_ids'],[50202,0,0,0,0,0])
        other=dict(self.role,actor_id=actor+1,name='独立角色')
        save_roles(self.case.root/'offline_roles.json',[self.role,other])
        another=self.case.fresh();self.case.login(another);self.case.select(another,other)
        info=p.decode_info(another.handle_request(0x1965,request(0x1965,bytes(4),other['actor_id']))[0])
        self.assertEqual(info['pages'],[])

if __name__=='__main__':unittest.main()

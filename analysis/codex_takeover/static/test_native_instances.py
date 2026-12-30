"""Private-map entry and return, with temporary journal and native requests."""
import copy,struct,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_travel import Travel
from native_instances import Instances,ADMISSION_POLICY,entry_key
from test_native_shenbing import TestMall,ROLE,ACTOR

ORIGIN=dict(map_id=10011,x=206257,y=130542,z=123,layer=0,direction=0.)
def req(mid,body,tick=1):return struct.pack('>IIIIQI',28+len(body),mid,0,tick,ACTOR,mid)+body

class Npcs:
    position=(206257,130542,123,0)
    def interaction_point(self,actor):return dict(template_id=10105543) if actor==0x2000000001234 else None

class InstanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.mall=TestMall(Path(self.tmp.name)/'role.json')
        self.calls=[];self.now=100
        def begin(location,*,prepare,instance_id=0):
            self.calls.append((copy.deepcopy(location),prepare,instance_id));return [b'scene'] if prepare else []
        self.travel=Travel(self.mall,ROLE,'session',lambda *a,**k:None,begin,ORIGIN,clock=lambda:self.now)
        self.manager=Instances(self.mall,ROLE,self.travel,Npcs(),'session',lambda *a,**k:None,
            admission_policy=ADMISSION_POLICY,wall_clock=lambda:1793400000)
    def tearDown(self):self.tmp.cleanup()
    def test_entry_requires_explicit_local_policy_and_changes_nothing_when_disabled(self):
        self.manager.admission_policy=None;before=copy.deepcopy(self.mall.store.state)
        packets=self.manager.handle_request(0x3f4,req(0x3f4,struct.pack('>i',504342)))
        self.assertEqual(struct.unpack_from('>i',packets[0],12)[0],-1)
        self.assertEqual(self.mall.store.state,before)
    def test_single_entry_count_only_after_matching_load_and_retry_is_idempotent(self):
        raw=req(0x3f4,struct.pack('>i',504342));packets=self.manager.handle_request(0x3f4,raw)
        self.assertEqual(struct.unpack_from('>i',packets[0],12)[0],0)
        self.assertTrue(self.calls[0][2]);self.assertEqual(self.manager.context['map_id'],10940)
        self.assertEqual(self.mall.store.state.travel.get('entries',{}),{})
        self.assertEqual(self.manager.handle_request(0x3f4,raw),[])
        self.assertFalse(self.travel.loaded(10011,'old'))
        self.travel.loaded(10940,'new')
        key=entry_key(504342,1793400000)
        self.assertEqual(self.mall.store.state.travel['entries'][key],1)
        self.assertEqual(self.manager.handle_request(0x3f4,raw),[])
    def test_original_npc_leaf_local_substitute_is_specific_and_range_checked(self):
        before=copy.deepcopy(self.mall.store.state)
        raw=req(0xcc8,struct.pack('>Qi',0x2000000009999,1010554305))
        self.assertEqual(struct.unpack_from('>i',self.manager.handle_request(0xcc8,raw)[0],12)[0],-1)
        self.assertEqual(self.mall.store.state,before)
        raw=req(0xcc8,struct.pack('>Qi',0x2000000001234,1010554314))
        self.assertEqual(struct.unpack_from('>i',self.manager.handle_request(0xcc8,raw)[0],12)[0],-1)
        raw=req(0xcc8,struct.pack('>Qi',0x2000000001234,1010554305))
        self.assertEqual(struct.unpack_from('>i',self.manager.handle_request(0xcc8,raw)[0],12)[0],0)
    def test_exit_returns_exact_origin_and_does_not_add_week_count(self):
        self.manager.handle_request(0x3f4,req(0x3f4,struct.pack('>i',504342)))
        self.travel.loaded(10940,'private');counts=copy.deepcopy(self.mall.store.state.travel['entries'])
        raw=req(0x4e2f,struct.pack('>i',0),2);packets=self.manager.handle_request(0x4e2f,raw)
        self.assertEqual(self.calls[-1],(ORIGIN,False,0))
        self.assertEqual(struct.unpack_from('>i',packets[0],12)[0],0)
        self.travel.loaded(10011,'outside')
        self.assertIsNone(self.manager.context);self.assertEqual(self.travel.location,ORIGIN)
        self.assertEqual(self.mall.store.state.travel['entries'],counts)
    def test_timeout_entry_does_not_spend_limit_and_solo_raid_keeps_level_gate(self):
        self.manager.handle_request(0x3f4,req(0x3f4,struct.pack('>i',504342)))
        self.now+=61;self.travel.poll_replies()
        self.assertIsNone(self.manager.context);self.assertEqual(self.mall.store.state.travel.get('entries',{}),{})
        self.manager.role=dict(ROLE,level=73)
        packet=self.manager.handle_request(0x3f4,req(0x3f4,struct.pack('>i',501398),2))[0]
        self.assertEqual(struct.unpack_from('>i',packet,12)[0],-1)
        self.manager.role=dict(ROLE,level=74)
        packet=self.manager.handle_request(0x3f4,req(0x3f4,struct.pack('>i',501398),3))[0]
        self.assertEqual(struct.unpack_from('>i',packet,12)[0],0)
    def test_actual151a_entry_inspection_is_explicit_and_spends_no_limit(self):
        self.manager.admission_policy=None;self.manager.inspection=True
        raw=req(0x151a,struct.pack('>QiI',0x2000000001234,1010554305,0))
        packets=self.manager.handle_request(0x151a,raw)
        self.assertEqual(int.from_bytes(packets[0][4:8],'big'),0x1519)
        self.assertEqual(struct.unpack_from('>i',packets[0],12)[0],0)
        self.assertEqual(int.from_bytes(packets[1][4:8],'big'),0xcef)
        self.travel.loaded(10940,'inspection')
        self.assertEqual(self.mall.store.state.travel.get('entries',{}),{})
        self.assertEqual(self.manager.context['hp'],{})
        self.assertEqual(self.manager.context['dead'],[])
        self.assertEqual(self.manager.handle_request(0x151a,raw),[])
    def test_original_exit_confirmation5079_returns_without_rewards(self):
        self.manager.handle_request(0x3f4,req(0x3f4,struct.pack('>i',504342)))
        self.travel.loaded(10940,'private')
        before=copy.deepcopy(self.mall.store.state)
        raw=req(0x5079,b'\xa5',2)
        self.assertEqual(self.manager.handle_request(0x5079,raw),[b'scene'])
        self.assertEqual(self.calls[-1],(ORIGIN,False,0))
        self.assertEqual(self.manager.handle_request(0x5079,raw),[])
        self.travel.loaded(10011,'outside')
        self.assertIsNone(self.manager.context)
        self.assertEqual((self.mall.store.state.items,self.mall.store.state.wallets),
                         (before.items,before.wallets))

if __name__=='__main__':unittest.main()

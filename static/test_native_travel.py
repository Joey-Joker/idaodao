"""Atomic map reservations, real original routes, and load-confirmed locations."""
import copy,json,struct,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_travel import Travel
from native_travel_catalog import route
from native_purchase_store import PurchaseStore
from test_native_shenbing import TestMall,ROLE,ACTOR,POLICIES

ORIGIN=dict(map_id=10001,x=269200,y=362800,z=100,layer=0,direction=0.)
def request(point=39,tick=1,actor=ACTOR,skip=0):return struct.pack('>IIIIQIii',36,0x4e25,0,tick,actor,0x4e25,point,skip)

class TravelTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'role.json';self.mall=TestMall(self.path)
        self.mall.store._commit(copy.deepcopy(self.mall.store.state))
        self.now=100.;self.calls=[];self.events=[]
        def begin(location,prepare,instance_id=0):
            self.calls.append((copy.deepcopy(location),prepare))
            return [b'scene'] if prepare else []
        self.begin=begin
        self.travel=self.make()
    def tearDown(self):self.tmp.cleanup()
    def make(self):return Travel(self.mall,ROLE,'session',lambda *a,**k:self.events.append((a,k)),self.begin,ORIGIN,clock=lambda:self.now)
    def test_actual_world_routes(self):
        self.assertEqual((route(1)['transfer_id'],route(1)['location']['map_id'],route(1)['location']['x']),(5000,10001,268935))
        r=route(39);self.assertEqual((r['transfer_id'],r['cost'],r['skip_cd_cost'],r['location']['map_id'],r['location']['x'],r['location']['y']),(6005,75,20000,10002,308359,132737))
        self.assertEqual(route(1)['skip_cd_cost'],20000)
        self.assertFalse(r['source_has_z'])
    def test_instance_origin_prefers_fresh_owned_physics_after_skill_motion(self):
        from types import SimpleNamespace
        seen=[];t=self.travel;t.scene='current'
        def sample(*scope):
            seen.append(scope);return dict(position=(240970,131841,7456,0))
        t.terrain=SimpleNamespace(player_sample=sample)
        disk=self.path.read_bytes();old=copy.deepcopy(t.location)
        result=t.current_location()
        self.assertEqual((result['x'],result['y'],result['z']),(240970,131841,7456))
        self.assertEqual(seen,[('current',ACTOR,10001)])
        self.assertEqual(t.location,old);self.assertEqual(self.path.read_bytes(),disk)
        t.terrain.player_sample=lambda *scope:None
        self.assertEqual(t.current_location(),old)
    def test_fee_and_pending_once_then_native_map_finish_commits(self):
        old=self.mall.store.state.wallets['bound_silver'];reply=self.travel.handle_request(0x4e25,request())
        self.assertEqual(struct.unpack_from('>Iiii',reply[0],12),(39,0,0,0));self.assertEqual(reply[1],b'scene')
        self.assertEqual(self.mall.store.state.wallets['bound_silver'],old-75)
        self.assertIsNone(self.mall.store.state.travel['location'])
        self.assertEqual(self.travel.handle_request(0x4e25,request()),[])
        self.assertFalse(self.travel.loaded(10001,'old'))
        self.assertTrue(self.travel.loaded(10002,'current'))
        self.assertIsNone(self.mall.store.state.travel['pending']);self.assertEqual(self.mall.store.state.travel['location']['map_id'],10002)
        self.assertEqual(self.travel.handle_request(0x4e25,request()),[])
        reloaded=PurchaseStore(self.path,ACTOR,POLICIES)
        self.assertEqual(reloaded.state.travel,self.mall.store.state.travel)
    def test_paid_cooldown_skip_charges_original_fee_and_finishes_once(self):
        now=int(self.mall.store.wall_clock()*1000)
        proposed=copy.deepcopy(self.mall.store.state)
        proposed.travel['map_teleport_cooldown']=dict(until_ms=now+60000,duration_ms=780000)
        self.mall.store._commit(proposed)
        before=self.mall.store.state.wallets['bound_silver']
        reply=self.travel.handle_request(0x4e25,request(skip=1))
        self.assertEqual(struct.unpack_from('>Iiii',reply[0],12),(39,0,1,0))
        self.assertEqual(self.mall.store.state.wallets['bound_silver'],before-20075)
        self.assertEqual(self.mall.store.state.travel['pending']['costs'],{'bound_silver':20075})
        self.assertEqual(self.mall.store.state.travel['pending']['skip_cd'],1)
        self.assertTrue(self.travel.loaded(10002,'current'))
        self.assertEqual(self.mall.store.state.travel['map_teleport_cooldown']['until_ms'],now+780000)
        self.assertEqual(self.travel.handle_request(0x4e25,request(skip=1)),[])
    def test_paid_cooldown_skip_is_refunded_when_map_load_times_out(self):
        now=int(self.mall.store.wall_clock()*1000)
        proposed=copy.deepcopy(self.mall.store.state)
        proposed.travel['map_teleport_cooldown']=dict(until_ms=now+60000,duration_ms=780000)
        self.mall.store._commit(proposed)
        before=self.mall.store.state.wallets['bound_silver']
        self.travel.handle_request(0x4e25,request(skip=1))
        self.now+=61
        self.travel.poll_replies()
        self.assertEqual(self.mall.store.state.wallets['bound_silver'],before)
        self.assertIsNone(self.mall.store.state.travel['pending'])
    def test_failed_save_cannot_charge_or_claim_success(self):
        before=copy.deepcopy(self.mall.store.state);disk=self.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk full')),self.assertRaises(OSError):
            self.travel.handle_request(0x4e25,request())
        self.assertEqual(self.mall.store.state,before);self.assertEqual(self.path.read_bytes(),disk)
        self.assertTrue(all(prepare for _,prepare in self.calls))
    def test_disconnect_recovery_and_timeout_refund_only_reserved_fee(self):
        before=self.mall.store.state.wallets['bound_silver'];self.travel.handle_request(0x4e25,request())
        self.make()
        self.assertEqual(self.mall.store.state.wallets['bound_silver'],before)
        self.assertIsNone(self.mall.store.state.travel['pending'])
        self.assertEqual(self.make().location,ORIGIN)
        self.travel=self.make();self.travel.handle_request(0x4e25,request(tick=2));self.now+=61
        self.assertEqual(self.travel.poll_replies(),[b'scene'])
        self.assertEqual(self.mall.store.state.wallets['bound_silver'],before)
    def test_unknown_skip_busy_dead_and_foreign_cannot_charge(self):
        for raw in (request(point=999999),request(skip=2)):
            before=copy.deepcopy(self.mall.store.state);reply=self.travel.handle_request(0x4e25,raw)
            self.assertNotEqual(struct.unpack_from('>i',reply[0],16)[0],0);self.assertEqual(self.mall.store.state,before)
        with self.assertRaises(ValueError):self.travel.handle_request(0x4e25,request(actor=ACTOR+1))
        self.travel.handle_request(0x4e25,request())
        before=copy.deepcopy(self.mall.store.state);self.travel.handle_request(0x4e25,request(point=1,tick=2))
        self.assertEqual(self.mall.store.state,before)
    def test_version8_migrates_without_changing_old_inventory_and_growth(self):
        current=json.loads(self.path.read_text())
        doc={key:current[key]for key in('schema','version','actor_id','bag_slots','saved_at','items','powers',
            'cooldowns','wallets','receipts','next_guid','equipped','fashion_owned','fashion_sets','fashion_active',
            'gm_history','shenbing','shenbing_history','cultivation','cultivation_history')}
        doc['version']=8
        doc['cultivation']={key:doc['cultivation'][key]for key in('xinfa','jingmai','lingshi','jingwei')}
        self.path.write_text(json.dumps(doc),encoding='utf-8');old=self.mall.store.state
        loaded=PurchaseStore(self.path,ACTOR,POLICIES)
        self.assertEqual((loaded.state.items,loaded.state.shenbing,loaded.state.cultivation),(old.items,old.shenbing,old.cultivation))
        self.assertIsNone(loaded.state.travel['pending'])
    def test_ground_height_requires_observed_physics_without_forcing_movement(self):
        class Terrain:
            def __init__(self):self.z=0;self.queries=[]
            def activate(self,*args):pass
            def player_sample(self,*args):return dict(position=[ORIGIN['x'],ORIGIN['y'],self.z//2,0],physical_position=[ORIGIN['x'],ORIGIN['y'],self.z])
            def request(self,*args):self.queries.append(args);return 'job'
            def take(self,key):return dict(points=[dict(key='travel-ground',x=ORIGIN['x'],y=ORIGIN['y'],ok=True,physical_z=600,wire_z=300,z_factor=2)])
        terrain=Terrain();self.travel.terrain=terrain;self.travel.loaded(10001,'scene')
        self.assertEqual(self.travel.poll_replies(),[])
        self.assertEqual(self.travel.poll_replies(),[])
        self.assertTrue(self.travel.ground_pending)
        self.assertIsNone(self.mall.store.state.travel['location'])
        terrain.z=600;self.travel.poll_replies()
        self.assertEqual(self.mall.store.state.travel['location']['z'],300)
        self.assertFalse(self.travel.ground_pending)
    def test_private_map_keeps_world_return_and_disconnect_exits_private_instance(self):
        target=dict(ORIGIN,map_id=10940,x=205675,y=139585,z=0)
        context=dict(id=123,plane_id=504342,map_id=10940,origin=ORIGIN,location=target,created=1000,
            phase='loading',session='session',hp={},dead=[],casts=[])
        token='a'*64
        packets=self.travel.change_instance(target,context,token)
        self.assertEqual(packets,[b'scene']);self.assertEqual(self.mall.store.state.travel['location'],ORIGIN)
        self.travel.loaded(10940,'instance-scene')
        self.assertEqual(self.mall.store.state.travel['instance']['phase'],'active')
        self.assertEqual(self.mall.store.state.travel['location'],ORIGIN)
        # A new connection honours the original no-private-map-on-login policy.
        recovered=self.make();self.assertEqual(recovered.location,ORIGIN)
        self.assertIsNone(self.mall.store.state.travel['instance'])
    def test_villa_zero_height_requests_one_original_recheck_and_waits_for_physics(self):
        from npc_terrain import TerrainBridge
        sent=[];terrain=TerrainBridge(clock=lambda:self.now);terrain.bind(sent.append)
        t=self.travel;t.terrain=terrain
        t.location=dict(ORIGIN,map_id=260007,x=96900,y=316944,z=0)
        t.loaded(260007,'villa-scene')
        def sample(z):
            return dict(kind='npc_player_sample',scene='villa-scene',actor=str(ACTOR),map_id=260007,
                position=[96900,316944,int(z),0],physical_position=[96900,316944,z],z_factor=1)
        self.assertTrue(terrain.receive(sample(0)))
        t.poll_replies()
        query=next(row['payload'] for row in sent if row['type']=='npc_height_query')
        self.assertTrue(terrain.receive(dict(query,kind='npc_height_result',points=[dict(
            key='travel-ground',x=96900,y=316944,ok=True,physical_z=50117.375,wire_z=50117,z_factor=1)])))
        disk=self.path.read_bytes();t.poll_replies();t.poll_replies()
        commands=[row for row in sent if row['type']=='npc_villa_height_recheck']
        self.assertEqual(commands,[dict(type='npc_villa_height_recheck',payload=dict(
            scene='villa-scene',actor=str(ACTOR),map_id=260007,x=96900,y=316944,physical_z=50117.375,layer=0))])
        self.assertEqual(self.path.read_bytes(),disk);self.assertTrue(t.ground_pending)
        self.assertTrue(terrain.receive(sample(50117.375)));t.poll_replies()
        self.assertFalse(t.ground_pending);self.assertEqual(t.location['z'],50117)
        self.assertEqual(self.mall.store.state.travel['location']['z'],50117)
    def test_private_exit_and_failed_exit_timeout_restore_context(self):
        target=dict(ORIGIN,map_id=10940,x=205675,y=139585,z=0)
        context=dict(id=123,plane_id=504342,map_id=10940,origin=ORIGIN,location=target,created=1000,
            phase='loading',session='session',hp={},dead=[],casts=[])
        self.travel.change_instance(target,context,'a'*64);self.travel.loaded(10940,'private')
        self.travel.change_instance(ORIGIN,None,'b'*64)
        self.now+=61;self.travel.poll_replies()
        self.assertEqual(self.travel.location['map_id'],10940)
        self.assertEqual(self.mall.store.state.travel['instance']['id'],123)
        self.travel.change_instance(ORIGIN,None,'c'*64);self.travel.loaded(10001,'outside')
        self.assertIsNone(self.mall.store.state.travel['instance']);self.assertEqual(self.travel.location,ORIGIN)

if __name__=='__main__':unittest.main()

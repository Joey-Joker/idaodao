"""Runtime spawn path plus real Python name bridge, no game/native execution."""
import copy,sys,unittest
from pathlib import Path
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(Path(__file__).resolve().parent)]
from npc_terrain import TerrainBridge,route_bridge_message
from native_world_mob_runtime import WorldMobRuntime
import test_world_mob_runtime as runtime_fixtures
from test_world_mob_runtime import Terrain,ACTOR,SERVICE


class NamedTerrain(Terrain):
    def __init__(self,clock):
        super().__init__();self.messages=[];self.enable_count=0
        self.native=TerrainBridge(clock=clock)
        self.native.bind(lambda message:self.messages.append(copy.deepcopy(message)))
    def enable_world_names(self):
        self.enable_count+=1;return self.native.enable_world_names()
    def activate(self,*args):return self.native.activate(*args)
    def commands(self):return [m['payload'] for m in self.messages if m['type']=='world_mob_name_command']


class WorldMobRuntimeNameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):runtime_fixtures.RuntimeTests.setUpClass()
    def setUp(self):
        self.f=runtime_fixtures.RuntimeTests('test_native_verified_original_spawns_wait_for_terrain_and_set_positive_hp')
        self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.t=NamedTerrain(self.f.clock);self.t.activate('scene-A',ACTOR,10011)
        self.f.terrain=self.t
        self.rt=self.f.rt=WorldMobRuntime(self.f.c,self.t,
            lambda e,**kw:self.f.events.append((e,kw)),catalog=self.f.catalog,clock=self.f.clock)
    def test_only_successfully_spawned_owned_mobs_get_original_name_requests(self):
        self.rt.scene_loaded(10011);self.rt.poll_replies()
        self.assertFalse(self.t.commands());self.assertEqual(self.t.enable_count,1)
        self.t.complete();self.rt.poll_replies();commands=self.t.commands()
        self.assertEqual({int(c['target']) for c in commands},self.rt.visible)
        self.assertEqual(len(commands),2);self.assertNotIn(SERVICE,self.rt.visible)
        for command in commands:
            self.assertEqual((command['scene'],command['actor'],command['map_id']),('scene-A',str(ACTOR),10011))
            mob=self.rt.state['mobs'][int(command['target'])]
            self.assertEqual((command['generation'],command['template_id']),(mob['generation'],mob['template_id']))
            self.assertGreater(mob['hp'][0],0)
    def test_private_unverified_and_no_ground_cannot_queue_name_calls(self):
        self.f.catalog.data['definitions']['original']['native_verified']=False
        self.rt.scene_loaded(10011);self.rt.poll_replies();self.assertFalse(self.t.commands())
        self.f.store.state.travel['instance']={'id':123};self.rt.reset()
        self.rt.scene_loaded(10011);self.rt.poll_replies();self.assertFalse(self.t.commands())
    def test_real_ack_is_drained_to_diagnostics_even_without_physics_sample(self):
        self.f.spawn();command=self.t.commands()[0]
        event=dict(command,kind='world_mob_name_result',ok=True,reason='original_mode0_applied',
            before={'B91':0,'B90':1,'AC':0},after={'B91':1,'B90':1,'AC':1},B91=1,B90=1,AC=1)
        self.assertTrue(route_bridge_message(self.t.native,dict(type='send',payload=event)))
        self.t.have_sample=False;self.rt.poll_replies()
        actual=next(data for name,data in self.f.events if name=='world_mob_name_result')
        self.assertEqual(actual['token'],command['token']);self.assertTrue(actual['ok'])
        self.assertEqual(actual['after']['AC'],1)
        self.assertFalse(self.t.native.world_names.receive(event))
    def test_timeout_is_logged_once_without_sample_and_never_claims_success(self):
        self.f.spawn();self.t.have_sample=False;self.f.clock.now+=7
        self.rt.poll_replies();events=[d for n,d in self.f.events if n=='world_mob_name_result']
        self.assertEqual(len(events),2)
        self.assertTrue(all(not e['ok'] and e['reason']=='native_name_initialization_timeout' for e in events))
        self.rt.poll_replies();self.assertEqual(len([n for n,d in self.f.events if n=='world_mob_name_result']),2)
    def test_native_failure_remains_failure_in_diagnostic(self):
        self.f.spawn();command=self.t.commands()[0]
        self.assertTrue(self.t.native.world_names.receive(dict(command,kind='world_mob_name_result',
            ok=False,reason='target_not_living',before=None,after=None)))
        self.rt.poll_replies()
        event=next(data for name,data in self.f.events if name=='world_mob_name_result')
        self.assertFalse(event['ok']);self.assertEqual(event['reason'],'target_not_living')
    def test_reset_revokes_and_same_scene_same_rid_can_be_requested_again(self):
        self.f.spawn();before=self.t.commands();self.assertTrue(self.t.native.world_names.pending)
        old_targets={c['target'] for c in before};self.rt.reset()
        self.assertFalse(self.t.native.world_names.pending)
        self.assertTrue(any(m['type']=='world_mob_name_context' and m['payload'] is None for m in self.t.messages))
        self.f.spawn();after=self.t.commands()[len(before):]
        self.assertEqual({c['target'] for c in after},old_targets)
        self.assertTrue({c['token'] for c in before}.isdisjoint({c['token'] for c in after}))
    def test_visibility_reentry_reissues_for_same_native_rid(self):
        self.f.spawn();before=self.t.commands();self.t.pos=(50000,50000,1000,0);self.rt.poll_replies()
        self.assertFalse(self.rt.visible)
        self.t.pos=(1000,1000,1000,0);self.rt.poll_replies();after=self.t.commands()[len(before):]
        self.assertEqual({c['target'] for c in after},{c['target'] for c in before})
        self.assertTrue({c['token'] for c in before}.isdisjoint({c['token'] for c in after}))


if __name__=='__main__':unittest.main()

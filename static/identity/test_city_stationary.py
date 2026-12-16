"""Real global1s terrain TTL + tempstore, no game process/native invocation."""
from pathlib import Path
from unittest.mock import patch
import copy,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]));sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_native_identity_city as fixture
from native_identity_city import City
from native_movement_state import MovementState
from npc_terrain import TerrainBridge
import identity_city as rules
import test_native_identity_contracts as f

class StationaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.CityTests.setUpClass();cls.profile=fixture.CityTests.profile;cls.policies=fixture.CityTests.policies
    choose=fixture.CityTests.choose;select=fixture.CityTests.select;attributes=fixture.CityTests.attributes
    raw=fixture.CityTests.raw;enter=fixture.CityTests.enter;start=fixture.CityTests.start;tick=fixture.CityTests.tick
    def setUp(self):
        fixture.CityTests.setUp(self);self.enter();p=rules.catalog().job(277001)['point']
        self.c.movement=MovementState(f.ACTOR,(p['x'],p['y'],500,0));self.c.movement.sampled=True
        self.bridge=TerrainBridge(clock=self.clock);self.bridge.bind(lambda m:None)
        self.bridge.activate(self.c.npcs.scene,f.ACTOR,202618)
        self.terrain.player_sample=self.bridge.player_sample;self.fresh()
    def fresh(self,*,dx=0,layer=0):
        p=rules.catalog().job(277001)['point']
        self.assertTrue(self.bridge.receive(dict(kind='npc_player_sample',scene=self.c.npcs.scene,actor=str(f.ACTOR),map_id=202618,
            position=[p['x']+dx,p['y'],500,layer],physical_position=[p['x']+dx,p['y'],1000],z_factor=2)))
    def move(self,mid=4,*,count=1,flow=800):
        pos=self.c.movement.position
        body=struct.pack('>iiiB',*pos)if mid==0xc else struct.pack('>i',count)+struct.pack('>iiiB',*pos)*count+struct.pack('>IBfIiB',10,0,0.,0,0,0)
        raw=self.raw(mid,body,flow);self.assertTrue(self.c.movement.observe(mid,raw));self.assertTrue(self.a.observe_activity(mid,raw));return raw
    def test_minimized_entire_finite_round_and_global_ttl_unchanged(self):
        self.start();self.assertIsNotNone(self.a._anchor);self.tick(300)
        self.assertIsNone(self.bridge.player_sample(self.c.npcs.scene,f.ACTOR,202618))
        job=rules.current(self.a.state)['job'];self.assertEqual(job['completed'],5);self.assertEqual(job['status'],'claimable')
        self.assertEqual(rules.current(self.a.state)['energy'],295);self.assertIsNone(self.a._anchor)
        # Original idle6s recovery can resume after finishing; completedunits
        # and private reward remain fixed even when independentenergy recovers.
        self.tick(30);self.assertEqual(rules.current(self.a.state)['job']['completed'],5)
        self.assertEqual(rules.current(self.a.state)['items'],{})
    def test_same_first_point_move_revokes_missing_sample_pauses_no_backfill(self):
        self.start();self.tick(10);self.move();self.assertIsNone(self.a._anchor);self.tick(120)
        job=rules.current(self.a.state)['job'];self.assertEqual(job['completed'],0);self.assertEqual(job['status'],'running')
        self.fresh();self.a.poll_replies();self.assertEqual(rules.current(self.a.state)['job']['completed'],0)
        self.tick(49);self.assertEqual(rules.current(self.a.state)['job']['completed'],0)
        self.tick(1);self.assertEqual(rules.current(self.a.state)['job']['completed'],1)
    def test_count_zero_four_and_same_point_stop_also_revoke(self):
        self.start()
        for mid,count in((4,0),(0xc,1)):
            self.fresh();self.a.poll_replies();self.assertIsNotNone(self.a._anchor)
            self.move(mid,count=count);self.assertIsNone(self.a._anchor);self.tick(2)
            self.assertTrue(self.a.work_paused);self.assertEqual(rules.current(self.a.state)['job']['completed'],0)
    def test_pre_input_fresh_sample_cannot_immediately_regrant_then_expire(self):
        self.start();self.move();self.a.poll_replies()
        self.assertIsNone(self.a._anchor);self.assertTrue(self.a.work_paused);self.assertEqual(self.a.elapsed,0.)
        self.clock.now+=1;self.a.poll_replies() # Exactly1s sample is still globallyfresh.
        self.assertIsNotNone(self.bridge.player_sample(self.c.npcs.scene,f.ACTOR,202618))
        self.assertIsNone(self.a._anchor);self.assertEqual(self.a.elapsed,0.)
        self.clock.now+=.02;self.a.poll_replies();self.assertIsNone(self.a._anchor)
        self.fresh();self.a.poll_replies();self.assertIsNotNone(self.a._anchor);self.assertEqual(self.a.elapsed,0.)
    def test_start_after_input_rejects_old_sample_without_energy_or_work(self):
        self.move();p=rules.catalog().job(277001)['point'];self.terrain.pos=(p['x'],p['y'],1000,0)
        raw=self.raw(0x8b3b,struct.pack('>2i',277001,5),44);self.a.handle_request(0x8b3b,raw);self.terrain.complete()
        saved=self.path.read_bytes();self.a.poll_replies();self.assertEqual(saved,self.path.read_bytes())
        self.assertIsNone(self.a._anchor);self.assertFalse(rules.current(self.a.state)['job'])
    def test_own_cast_only_revokes_and_bad_or_foreign_frames_do_nothing(self):
        self.start();anchor=self.a._anchor;revision=self.a.activity_revision
        good=f.cast(17121901,111,f.ACTOR)
        bad=[b'',good[:-1],good[:16]+(f.ACTOR+1).to_bytes(8,'big')+good[24:]]
        nan=bytearray(good);struct.pack_into('>f',nan,39,float('nan'));bad.append(bytes(nan))
        for raw in bad:
            self.assertFalse(self.a.observe_activity(0x172,raw));self.assertIs(self.a._anchor,anchor);self.assertEqual(self.a.activity_revision,revision)
        self.assertTrue(self.a.observe_activity(0x172,good));self.assertIsNone(self.a._anchor)
        self.tick(80);self.assertEqual(rules.current(self.a.state)['job']['completed'],0)
        self.assertEqual(self.c.movement.position,anchor['fingerprint'][0])
    def test_bad_movement_or_foreign_owner_does_not_revoke(self):
        self.start();anchor=self.a._anchor
        bad=self.raw(4,struct.pack('>i',21)+bytes(18),60)
        for raw in(bad,bad[:-1],self.raw(0xc,bytes(13),61)[:16]+(f.ACTOR+1).to_bytes(8,'big')+self.raw(0xc,bytes(13),61)[24:]):
            self.assertFalse(self.a.observe_activity(int.from_bytes(raw[4:8],'big'),raw));self.assertIs(self.a._anchor,anchor)
    def test_fresh_outside_original_range_stops_without_claim_or_refill(self):
        self.start();self.tick(60);self.fresh(dx=1000);self.a.poll_replies()
        self.assertEqual(rules.current(self.a.state)['job'],{});self.assertEqual(rules.current(self.a.state)['energy'],299)
        self.assertIsNone(self.a._anchor)
    def test_unobserved_movement_state_change_and_object_replacement_cannot_fallback(self):
        self.start();self.tick(2);m=self.c.movement;self.c.movement=MovementState(f.ACTOR,m.position)
        self.tick(80);self.assertTrue(self.a.work_paused);self.assertEqual(rules.current(self.a.state)['job']['completed'],0)
        self.fresh();self.a.poll_replies();self.assertIs(self.a._anchor['movement'],self.c.movement)
        self.c.movement.path_id=123;self.tick(80);self.assertEqual(rules.current(self.a.state)['job']['completed'],0)
    def test_disconnect_death_and_private_scope_change_revoke_no_offline_work(self):
        for mode in('close','death','scene','instance'):
            with self.subTest(mode=mode):
                self.setUp();self.start();self.tick(60)
                if mode=='close':self.a.close()
                elif mode=='death':
                    p=copy.deepcopy(self.store.state);p.powers[0]=(0,p.powers[0][1]);self.store._commit(p);self.a.poll_replies()
                elif mode=='scene':self.c.npcs.scene='different-scene';self.a.poll_replies()
                else:self.c.instance_id+=1;self.a.poll_replies()
                self.assertIsNone(self.a._anchor);self.assertEqual(rules.current(self.a.state)['job'],{})
                self.assertEqual(rules.current(self.a.state)['energy'],299)
    def test_live_clock_jump_counts_only_original_two_second_poll_bound(self):
        self.start();self.clock.now+=100000;self.a.poll_replies()
        self.assertEqual(rules.current(self.a.state)['job']['completed'],0);self.assertEqual(self.a.elapsed,2.)
    def test_failed_start_never_grants_stationary_capability(self):
        p=rules.catalog().job(277001)['point'];self.terrain.pos=(p['x'],p['y'],1000,0)
        raw=self.raw(0x8b3b,struct.pack('>2i',277001,5),4);self.a.handle_request(0x8b3b,raw);self.terrain.complete()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk')):
            with self.assertRaises(OSError):self.a.poll_replies()
        self.assertIsNone(self.a._anchor);self.assertFalse(rules.current(self.a.state)['job'])
if __name__=='__main__':unittest.main()

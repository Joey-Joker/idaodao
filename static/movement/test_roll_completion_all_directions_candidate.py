"""All8 original roots use the same real completed transaction predicate."""
from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static/combat')]
from static.combat import test_roll_completion_repair as fixtures
from static.movement.roll_completion_all_directions_candidate import ROOTS,installed
from native_roll_completion import completed_single_roll
import native_entry_motion as motion


class AllDirections(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixtures.RollCompletionRepairTests.setUpClass()
    def setUp(self):
        self.f=fixtures.RollCompletionRepairTests();self.f.profiles=fixtures.RollCompletionRepairTests.profiles
        self.addCleanup(self.f.doCleanups);self.mode=installed();self.mode.__enter__()
        self.addCleanup(self.mode.__exit__,None,None,None)
        # The old isolated fixture used integer42 for a scene. The current
        # passive owner validates the real production scene string shape.
        original=fixtures.audit.fixture.RuntimeTests.setUp
        def setup(f):
            original(f);f.c.npcs.scene='a'*32
        self.scene_patch=patch.object(fixtures.audit.fixture.RuntimeTests,'setUp',setup)
        self.scene_patch.start();self.addCleanup(self.scene_patch.stop)
    def test_all8_real_private_routes_accept_new_flow_without_old800ms_hold(self):
        from native_buff_protocol import build_buff_add

        for sid in sorted(ROOTS):
            with self.subTest(root=sid):
                c,e=self.f.case(sid)
                self.assertFalse(e._buff(e.state,e.actor,1059,c.clock()))
                self.f.answer(c);packets=motion.poll(c.r)
                self.assertTrue(completed_single_roll(e,c.r));c.clock.advance(.6)
                marker=e.state['buffs'][str(e.actor)]['1059']
                self.assertEqual(marker['source'],e.actor)
                self.assertAlmostEqual(marker['until'],c.clock()+.4)
                self.assertEqual(packets.count(build_buff_add(e.actor,1059,e.actor,marker['serial'],1000)),1)
                mp=c.store.state.powers[1][0];c.route(sid,102)
                self.assertTrue(e.last_result['accepted'],e.last_result)
                self.assertEqual(c.store.state.powers[1][0],mp-70)
    def test_water_roll_uses_original_strike_one_duration(self):
        from native_buff_protocol import build_buff_add

        c,e=self.f.case(1107005,water=True)
        phase=e.authorize(e.pending['plan']['stages'][0]['default'])
        self.assertEqual((phase['behavior'],phase['strike_type']),(11061,1))
        self.f.answer(c);packets=motion.poll(c.r)
        marker=e.state['buffs'][str(e.actor)]['1059']
        self.assertAlmostEqual(marker['until'],c.clock()+1.165)
        self.assertEqual(packets.count(build_buff_add(e.actor,1059,e.actor,marker['serial'],1165)),1)
    def test_missing_hs_directions_do_not_release_uncommitted_failed_or_revoked(self):
        for sid in(1107001,1107003,1107004):
            for why in('pending','write','generation','scene'):
                with self.subTest(root=sid,why=why):
                    c,e=self.f.case(sid);before=copy.deepcopy(c.store.state)
                    if why=='write':
                        self.f.answer(c)
                        with patch.object(c.store,'_commit',side_effect=OSError('isolated phase writer')):motion.poll(c.r)
                        self.assertEqual(c.store.state,before)
                        self.assertFalse(e._buff(e.state,e.actor,1059,c.clock()))
                    elif why in('generation','scene'):
                        self.f.answer(c);motion.poll(c.r)
                        if why=='generation':e.generation+=1
                        else:e.scope=tuple([*e.scope[:2],'changed',e.scope[3]])
                    self.assertFalse(completed_single_roll(e,c.r))
    def test_same_flow_replay_and_original_mana_gate_remain_exact(self):
        for sid in(1107001,1107003,1107004):
            with self.subTest(root=sid):
                c,e=self.f.case(sid);self.f.answer(c);motion.poll(c.r);c.clock.advance(.6)
                disk=c.store.path.read_bytes();self.assertEqual(c.route(sid,101),[])
                self.assertEqual(c.store.path.read_bytes(),disk)
                state=copy.deepcopy(c.store.state);state.powers[1]=(70,state.powers[1][1]);c.store._commit(state)
                c.effect.powers[1]=state.powers[1];disk=c.store.path.read_bytes()
                c.route(sid,102);self.assertFalse(e.last_result['accepted'])
                self.assertEqual(c.store.path.read_bytes(),disk)
    def test_unrelated_meditation_never_uses_roll_completion(self):
        c,e=self.f.case(2104001);self.assertFalse(completed_single_roll(e,c.r))
        c.clock.advance(.6);c.route(2104001,102);self.assertFalse(e.last_result['accepted'])
    def test_all3_missing_hs_roots_complete_through_real_public_map_authority(self):
        from static.world_mobs import test_world_mob_runtime as world
        original=world.request
        original_setup=world.RuntimeTests.setUp
        def setup(f):
            original_setup(f);f.c.npcs.scene='b'*32
        for sid in(1107001,1107003,1107004):
            with self.subTest(root=sid):
                def req(spell,*a,**k):return original(sid if spell==1107005 else spell,*a,**k)
                with patch.object(world,'request',side_effect=req),patch.object(world.RuntimeTests,'setUp',setup):
                    f,e,route=self.f.public_case()
                    self.assertFalse(e._buff(e.state,e.actor,1059,f.clock()))
                    f.terrain.complete();motion.poll(f.rt)
                    self.assertTrue(completed_single_roll(e,f.rt))
                    self.assertAlmostEqual(e.state['buffs'][str(e.actor)]['1059']['until'],f.clock()+1)
                    self.assertNotIn('accepted',f.rt.casts[(sid,101)])
                    f.clock.now+=.6;mp=f.store.state.powers[1][0];route(102)
                    self.assertTrue(e.last_result['accepted'],e.last_result)
                    self.assertEqual(f.store.state.powers[1][0],mp-70)


if __name__=='__main__':unittest.main()

"""Independent candidate tests, all native packets/Store paths are synthetic."""
from pathlib import Path
import copy,json,sys,unittest
from unittest.mock import patch
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path[:0]=[str(CORE),str(HERE)]
import audit_normal_skill_routes as audit
from native_offline_learning import decorate_profile
import native_entry_motion as motion
from roll_hold_candidate_20261102 import completed_single_roll,bind_candidate

class RollHoldCandidate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
    def case(self,spell=1107005):
        c=audit.RouteCase(decorate_profile(self.profiles[5]));self.addCleanup(c.close)
        c.f.terrain.wire_z=500;sample=c.f.terrain.player_sample
        c.f.terrain.player_sample=lambda *a:dict(sample(*a),z_factor=2)
        e=c.skills.entry_skills;bind_candidate(e,c.r);c.route(spell,101)
        c.r.accepted(c.skills.poll_replies());return c,e
    def answer(self,c):
        for job in list(getattr(c.r,'_entry_motion_jobs',{}).values()):
            c.f.terrain.results[job['ticket']]=dict(scene=job['scope'][2],points=[dict(**p,ok=True,wire_z=500,physical_z=1000)for p in job['points']])
    def test_completed_last_done_roll_accepts_same_direction_before800ms(self):
        for sid in(1107002,1107005,1107006,1107007,1107008):
            with self.subTest(spell=sid):
                c,e=self.case(sid);self.answer(c);motion.poll(c.r)
                self.assertTrue(completed_single_roll(e,c.r));c.clock.advance(.6)
                mp=c.store.state.powers[1][0];c.route(sid,102)
                self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(c.store.state.powers[1][0],mp-70)
    def test_terrain_pending_does_not_release_old_hold(self):
        c,e=self.case();self.assertTrue(c.r._entry_motion_jobs)
        self.assertFalse(completed_single_roll(e,c.r));c.clock.advance(.6);disk=c.store.path.read_bytes()
        c.route(1107005,102);self.assertFalse(e.last_result['accepted']);self.assertEqual(e.last_result['reason'],'offline_action_hold');self.assertEqual(c.store.path.read_bytes(),disk)
    def test_phase_save_failure_does_not_release_old_hold(self):
        c,e=self.case();self.answer(c);disk=c.store.path.read_bytes()
        with patch.object(c.store,'_commit',side_effect=OSError('candidate isolated phase failure')):motion.poll(c.r)
        self.assertFalse(completed_single_roll(e,c.r));self.assertEqual(c.store.path.read_bytes(),disk)
        c.clock.advance(.6);c.route(1107005,102)
        self.assertFalse(e.last_result['accepted']);self.assertEqual(e.last_result['reason'],'offline_action_hold')
    def test_uncommitted_phase_without_motion_job_still_cannot_release_hold(self):
        c,e=self.case();self.assertTrue(c.r._entry_motion_jobs);c.r._entry_motion_jobs.clear()
        self.assertFalse(completed_single_roll(e,c.r));c.clock.advance(.6);c.route(1107005,102)
        self.assertFalse(e.last_result['accepted']);self.assertEqual(e.last_result['reason'],'offline_action_hold')
    def test_wrong_generation_invalid_token_and_not_last_each_fail_closed(self):
        c,e=self.case();self.answer(c);motion.poll(c.r);phase=e.authorize(e.pending['plan']['stages'][0]['default'])
        for key,bad in(('last',False),('done',False),('valid',False),('generation',-1)):
            old=phase[key];phase[key]=bad;self.assertFalse(completed_single_roll(e,c.r),key);phase[key]=old
    def test_existing_meditation_hold_unchanged(self):
        c,e=self.case(2104001);self.assertFalse(completed_single_roll(e,c.r))
        c.clock.advance(.6);c.route(2104001,102)
        self.assertFalse(e.last_result['accepted']);self.assertEqual(e.last_result['reason'],'offline_action_hold')
    def test_original_cost_and_dedup_still_enforced(self):
        c,e=self.case();self.answer(c);motion.poll(c.r);c.clock.advance(.6)
        disk=c.store.path.read_bytes();self.assertEqual(c.route(1107005,101),[]);self.assertEqual(c.store.path.read_bytes(),disk)
        e.effect.powers[1]=(70,e.effect.powers[1][1]);state=copy.deepcopy(c.store.state);state.powers[1]=e.effect.powers[1];c.store._commit(state)
        disk=c.store.path.read_bytes();c.route(1107005,102)
        self.assertFalse(e.last_result['accepted']);self.assertEqual(c.store.path.read_bytes(),disk)
    def public_case(self):
        from static.world_mobs import test_world_mob_runtime as fxt
        from native_gameplay import Skills
        from native_item_effects import ItemEffects
        from native_movement_state import MovementState
        from native_entry_world import authority
        fxt.RuntimeTests.setUpClass();f=fxt.RuntimeTests();f.setUp();self.addCleanup(f.doCleanups);f.spawn()
        c=f.c;c.profile=decorate_profile(c.profile)
        sample=f.terrain.player_sample
        f.terrain.player_sample=lambda *a:dict(sample(*a),z_factor=2,native_status=dict(water=dict(known=True,value=False)))
        powers={i:(v,v)for i,v in enumerate(c.profile['powers'])if v>0 or i in(0,1,4)};powers.update(f.store.state.powers)
        effect=ItemEffects(fxt.ACTOR,powers,clock=f.clock);c.active[1].bag.effect_handler=effect
        skills=Skills(CORE/'player_speed_candidate.dat',lambda *a,**k:None,profile=c.profile,actor=fxt.ACTOR,
            clock=f.clock,movement=MovementState(fxt.ACTOR,f.terrain.pos))
        skills.skillbar.root=Path(f.tmp.name);skills.skillbar.path=Path(f.tmp.name)/'candidate-public.skillbar.json'
        skills.bind_power_effect(effect);c.active[0]=skills;e=skills.entry_skills
        e.bind_authority(lambda action,proposal:authority(f.rt,action,proposal));bind_candidate(e,f.rt)
        def route(flow):
            raw=fxt.request(1107005,flow,0);pre=f.rt.preflight(0x172,raw)
            return pre if pre is not None else f.rt.accepted(skills.handle_request(0x172,raw)or[])
        route(101);f.rt.accepted(skills.poll_replies())
        return f,e,route
    def test_public_completed_roll_accepts_at600ms_without_private_accepted_field(self):
        f,e,route=self.public_case();f.terrain.complete();motion.poll(f.rt)
        self.assertNotIn('accepted',f.rt.casts[(1107005,101)])
        self.assertTrue(completed_single_roll(e,f.rt));f.clock.now+=.6;mp=f.store.state.powers[1][0];route(102)
        self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(f.store.state.powers[1][0],mp-70)
    def test_public_pending_ground_query_never_releases_hold(self):
        f,e,route=self.public_case();self.assertTrue(f.rt._entry_motion_jobs)
        self.assertFalse(completed_single_roll(e,f.rt));f.clock.now+=.6;disk=f.store.path.read_bytes();route(102)
        self.assertFalse(e.last_result['accepted']);self.assertEqual(e.last_result['reason'],'offline_action_hold')
        self.assertEqual(f.store.path.read_bytes(),disk)

if __name__=='__main__':unittest.main()

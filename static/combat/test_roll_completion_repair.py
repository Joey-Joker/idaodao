"""Independent candidate tests, all native packets/Store paths are synthetic."""
from pathlib import Path
import copy,json,sys,unittest
from unittest.mock import patch
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path[:0]=[str(CORE),str(HERE)]
import audit_normal_skill_routes as audit
from native_offline_learning import decorate_profile
import native_entry_motion as motion
from native_roll_completion import completed_single_roll

class RollCompletionRepairTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
    def case(self,spell=1107005,*,water=False):
        c=audit.RouteCase(decorate_profile(self.profiles[5]));self.addCleanup(c.close)
        c.f.terrain.wire_z=500;sample=c.f.terrain.player_sample
        def status_sample(*args):
            pose=dict(sample(*args),z_factor=2)
            pose['native_status']['water']['value']=water
            return pose
        c.f.terrain.player_sample=status_sample
        e=c.skills.entry_skills;c.route(spell,101)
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
    def test_pending_terrain_query_does_not_hold_the_next_roll(self):
        c,e=self.case();self.assertTrue(c.r._entry_motion_jobs)
        self.assertFalse(completed_single_roll(e,c.r));c.clock.advance(.6)
        raw=next(iter(e.issued));mp=c.store.state.powers[1][0]
        c.route(1107005,102)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual(c.store.state.powers[1][0],mp-70)
        # 被替换的旧阶段已撤销，迟到的回执不再命中也不重复扣费。
        self.assertEqual(c.r.accepted([raw]),[]);self.assertEqual(c.store.state.powers[1][0],mp-70)
    def test_phase_save_failure_keeps_store_and_allows_the_retry_roll(self):
        c,e=self.case();self.answer(c);disk=c.store.path.read_bytes()
        with patch.object(c.store,'_commit',side_effect=OSError('candidate isolated phase failure')):motion.poll(c.r)
        self.assertFalse(completed_single_roll(e,c.r));self.assertEqual(c.store.path.read_bytes(),disk)
        c.clock.advance(.6);mp=c.store.state.powers[1][0];c.route(1107005,102)
        self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(c.store.state.powers[1][0],mp-70)
    def test_uncommitted_phase_does_not_hold_the_next_roll(self):
        c,e=self.case();self.assertTrue(c.r._entry_motion_jobs);c.r._entry_motion_jobs.clear()
        self.assertFalse(completed_single_roll(e,c.r));c.clock.advance(.6)
        mp=c.store.state.powers[1][0];c.route(1107005,102)
        self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(c.store.state.powers[1][0],mp-70)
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

    def baohun_case(self):
        profile=decorate_profile(self.profiles[5]);profile['_description_semantics_enabled']=True
        c=audit.RouteCase(profile);self.addCleanup(c.close)
        c.route(17101001,501)
        self.assertTrue(c.skills.entry_skills.last_result['accepted'])
        return c

    def test_baohun_roll_releases_original_damage_once_and_keeps_roll(self):
        c=self.baohun_case();e=c.skills.entry_skills;c.clock.advance(1.069)
        hp=c.r.boss['hp'][0];mp=c.store.state.powers[1][0];cd=dict(c.r.cooldowns)
        out=c.route(1107001,502)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual([int.from_bytes(p[12:16],'big') for p in out if p[4:8]==b'\0\0\x01\x5f'],[1107001,17101201])
        self.assertLess(c.r.boss['hp'][0],hp)
        self.assertEqual(c.store.state.powers[1][0],mp-70)
        self.assertEqual(c.r.cooldowns[c.r._cd_key(17101001)],cd[c.r._cd_key(17101001)])
        self.assertEqual(e.pending['plan']['spell'],1107001)
        self.assertEqual(c.route(1107001,502),[])
        self.assertEqual(sum(name=='wudu_baohun_roll_followup_issued' for name,_ in c.events),1)

    def test_baohun_failed_roll_commit_can_retry_and_expired_window_cannot_fire(self):
        c=self.baohun_case();c.clock.advance(.4);before=c.store.path.read_bytes()
        with patch.object(c.store,'_commit',side_effect=OSError('isolated roll Store failure')):
            c.route(1107005,502)
        self.assertEqual(c.store.path.read_bytes(),before)
        self.assertFalse(any(name=='wudu_baohun_roll_followup_issued' for name,_ in c.events))
        c.route(1107005,503)
        self.assertTrue(any(name=='wudu_baohun_roll_followup_issued' for name,_ in c.events))
        expired=self.baohun_case();expired.clock.advance(1.51);expired.route(1107005,502)
        self.assertTrue(expired.skills.entry_skills.last_result['accepted'])
        self.assertFalse(any(name=='wudu_baohun_roll_followup_issued' for name,_ in expired.events))

    def public_case(self):
        from static.world_mobs import test_world_mob_runtime as fxt
        from native_gameplay import Skills
        from native_item_effects import ItemEffects
        from native_movement_state import MovementState
        from native_entry_world import authority
        fxt.RuntimeTests.setUpClass();f=fxt.RuntimeTests();f.setUp();self.addCleanup(f.doCleanups)
        f.c.npcs.scene='a'*32;f.spawn()
        c=f.c;c.profile=decorate_profile(c.profile)
        sample=f.terrain.player_sample
        f.terrain.player_sample=lambda *a:dict(sample(*a),z_factor=2,native_status=dict(water=dict(known=True,value=False)))
        powers={i:(v,v)for i,v in enumerate(c.profile['powers'])if v>0 or i in(0,1,4)};powers.update(f.store.state.powers)
        effect=ItemEffects(fxt.ACTOR,powers,clock=f.clock);c.active[1].bag.effect_handler=effect
        skills=Skills(CORE/'player_speed_candidate.dat',lambda *a,**k:None,profile=c.profile,actor=fxt.ACTOR,
            clock=f.clock,movement=MovementState(fxt.ACTOR,f.terrain.pos))
        skills.skillbar.root=Path(f.tmp.name);skills.skillbar.path=Path(f.tmp.name)/'candidate-public.skillbar.json'
        skills.bind_power_effect(effect);c.active[0]=skills;e=skills.entry_skills
        e.bind_authority(lambda action,proposal:authority(f.rt,action,proposal));None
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
    def test_public_pending_ground_query_does_not_hold_the_next_roll(self):
        f,e,route=self.public_case();self.assertTrue(f.rt._entry_motion_jobs)
        self.assertFalse(completed_single_roll(e,f.rt));f.clock.now+=.6
        mp=f.store.state.powers[1][0];route(102)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual(f.store.state.powers[1][0],mp-70)

    def test_public_baohun_roll_hits_the_original_area_from_before_displacement(self):
        from static.world_mobs.test_world_mob_runtime import request
        f,e,_=self.public_case();f.terrain.complete();motion.poll(f.rt)
        profile=copy.deepcopy(f.c.profile);profile['_description_semantics_enabled']=True
        f.c.profile=profile;skills=f.c.active[0];skills.update_profile(profile)
        def route(spell,flow,selected):
            raw=request(spell,flow,selected)
            self.assertIsNone(f.rt.preflight(0x172,raw))
            return f.rt.accepted(skills.handle_request(0x172,raw))
        route(17101001,501,f.target())
        self.assertTrue(e.last_result['accepted'],e.last_result)
        f.clock.now+=.4
        before={actor:row['hp'][0] for actor,row in f.rt.state['mobs'].items()}
        out=route(1107001,502,0)
        self.assertIn(17101201,[int.from_bytes(p[12:16],'big') for p in out if p[4:8]==b'\0\0\x01\x5f'])
        self.assertTrue(all(f.rt.state['mobs'][actor]['hp'][0]<hp for actor,hp in before.items()))

    def test_real_backward_roll_with_description_gate_emits_opposite_ground_path(self):
        import math
        from skill_protocol import decode_cast_request
        f,e,_=self.public_case();f.terrain.complete();motion.poll(f.rt)
        profile=copy.deepcopy(f.c.profile);profile['_description_semantics_enabled']=True
        f.c.profile=profile;f.c.active[0].update_profile(profile)
        raw=bytes.fromhex('000000380000017200000000000011fd00010000034fa03300000172'
                          '000000000010e439000a03bf77d6ad14df9800000000000000000000')
        direction=decode_cast_request(raw)['caster_direction']
        mp=f.store.state.powers[1][0]
        self.assertIsNone(f.rt.preflight(0x172,raw))
        f.rt.accepted(f.c.active[0].handle_request(0x172,raw))
        f.rt.accepted(f.c.active[0].poll_replies())
        self.assertTrue(e.last_result['accepted'],e.last_result)
        f.terrain.complete();motion.poll(f.rt)
        row=next(v for k,v in f.events if k=='career_motion_issued' and v['root']==1107001)
        self.assertTrue(row['issued_motion'],row)
        dx=row['points'][-1][0]-row['points'][0][0]
        dy=row['points'][-1][1]-row['points'][0][1]
        self.assertLess(dx*math.cos(direction)+dy*math.sin(direction),-590)
        self.assertEqual(f.store.state.powers[1][0],mp-70)

    def test_moving_public_baohun_keeps_second_strike_after_first_impact(self):
        from static.world_mobs.test_world_mob_runtime import request

        f,e,_=self.public_case();f.terrain.complete();motion.poll(f.rt)
        profile=copy.deepcopy(f.c.profile);profile['_description_semantics_enabled']=True
        f.c.profile=profile;skills=f.c.active[0];skills.update_profile(profile)
        original_sample=f.terrain.player_sample
        offset=0
        def moving_sample(*args):
            nonlocal offset
            sample=original_sample(*args)
            offset=(offset+3)%24
            return dict(sample,physical_position=(sample['physical_position'][0]+offset,*sample['physical_position'][1:]),
                        position=(sample['position'][0]+offset,*sample['position'][1:]))
        f.terrain.player_sample=moving_sample
        target=f.target()
        for row in f.rt.state['mobs'].values():
            row['hp']=f.rt.entries[row['point_id']]['hp']=(30000,30000)
            row['original_definition']['attributes']['nMAX_HP']=30000
        def route(spell,flow,target):
            raw=request(spell,flow,target)
            self.assertIsNone(f.rt.preflight(0x172,raw))
            with f.rt.basic_attack_pose():
                return f.rt.accepted(skills.handle_request(0x172,raw))
        route(17101001,501,target)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        terrain_queries=len(f.terrain.calls)
        for _ in range(6):
            f.clock.now+=.12
            f.rt.accepted(skills.poll_replies())
            if len(f.terrain.calls)>terrain_queries:
                f.terrain.complete();terrain_queries=len(f.terrain.calls)
            motion.poll(f.rt)
        self.assertTrue(any(k=='world_mob_hit' and v['resolved']==17101101 for k,v in f.events),f.events[-15:])
        f.clock.now+=.85
        out=route(1107001,502,0)
        self.assertIn(17101201,[int.from_bytes(p[12:16],'big') for p in out if p[4:8]==b'\0\0\x01\x5f'])
        self.assertTrue(any(k=='world_mob_hit' and v['resolved']==17101201 for k,v in f.events))

if __name__=='__main__':unittest.main()

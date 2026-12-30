from pathlib import Path
import copy,math,sys,unittest
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static/combat'),str(CORE/'static/mall')]
import audit_normal_skill_routes as audit
from native_offline_learning import decorate_profile
import native_entry_motion as motion
from common_motion_protocol import _one
from emulate_empty_actor import CPU
from static.movement.test_native_jump_cleanup import frame

class CommonMotionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
    def case(self,*,flight=False):
        profile=decorate_profile(self.profiles[5],known_unlocks=[1200000,1109460] if flight else ())
        c=audit.RouteCase(profile);self.addCleanup(c.close)
        c.f.terrain.wire_z=500;sample=c.f.terrain.player_sample
        c.f.terrain.player_sample=lambda *args:dict(sample(*args),z_factor=2)
        e=c.skills.entry_skills;original=e.authority
        def authority(action,proposal):
            value=original(action,proposal)
            if action=='snapshot':
                value['native_grounded']=not getattr(c,'airborne',False)
                if flight:value['original_native_is_air']=getattr(c,'airborne',False)
            return value
        e.bind_authority(authority);return c
    def phase(self,c,*,shift=0):
        e=c.skills.entry_skills
        if e.pending:c.clock.advance(max(0,e.pending['next_at']-c.clock())+.0001)
        packets=c.skills.poll_replies();out=c.r.accepted(packets)
        if shift:
            x,y,z,layer=c.f.terrain.point
            c.f.terrain.point=(x,y+shift,z,layer)
        for _ in range(2 if shift else 1):
            for job in list(getattr(c.r,'_entry_motion_jobs',{}).values()):
                c.f.terrain.results[job['ticket']]=dict(scene=job['scope'][2],points=[dict(**p,ok=True,wire_z=500,physical_z=1000)for p in job['points']])
            out+=motion.poll(c.r)
        return packets,out
    def test_forward_roll_authoritative_path_is_not_just_clip_and_cost_once(self):
        c=self.case();mp=c.store.state.powers[1][0];c.route(1107005,2);raw,out=self.phase(c)
        event=next(v for k,v in c.events if k=='career_motion_issued');self.assertTrue(event['issued_motion'])
        self.assertEqual(event['points'][-1][0]-event['points'][0][0],motion.ROLL_DISTANCE)
        self.assertEqual(c.store.state.powers[1][0],mp-70)
        visual=next(p for p in out if int.from_bytes(p[4:8],'big')==0x15f)
        cpu=CPU(visual[12:]);self.assertEqual(cpu.run(0x3BEFEF0),(0,len(visual)-12))
    def test_original_soar_offsets_and_reference_speed_policy_with_physical_wire_scale(self):
        c=self.case();c.route(1101700,2);self.phase(c);c.clock.advance(1);c.route(1101700,3)
        raw,out=self.phase(c);event=next(v for k,v in c.events if k=='career_motion_issued')
        self.assertTrue(event['issued_motion']);self.assertIn('reference650',event['policy'])
        self.assertEqual(event['points'][-1][0]-event['points'][0][0],200)
        self.assertEqual(max(p[2]for p in event['points'])-event['points'][0][2],200)
        self.assertEqual(event['points'][-1][2],700)
        self.assertGreater(c.skills.entry_skills.state['air_until'],c.clock())
        visual=next(p for p in out if int.from_bytes(p[4:8],'big')==0x15f)
        cpu=CPU(visual[12:]);self.assertEqual(cpu.run(0x3BEFEF0),(0,len(visual)-12))
        self.assertEqual(c.f.terrain.point[2],1000) # fixture is not an arrival proof
    def test_missing_ascend_semantics_has_separate_labeled_offline_geometry(self):
        c=self.case();c.route(1101700,2);self.phase(c);c.clock.advance(1);c.route(1101700,3);self.phase(c)
        c.events.clear();c.route(1103200,4);self.assertTrue(c.skills.entry_skills.last_result['accepted'],c.skills.entry_skills.last_result)
        for _ in range(4):
            raw,out=self.phase(c)
            if any(k=='career_motion_issued'for k,v in c.events):break
        event=next(v for k,v in c.events if k=='career_motion_issued')
        self.assertTrue(event['issued_motion']);self.assertIn('air-rush-grounded-arc600',event['policy'])
        self.assertEqual(event['points'][-1][0]-event['points'][0][0],600)
        self.assertGreater(max(p[2]for p in event['points']),event['points'][0][2])
        self.assertEqual(event['points'][-1][2],512)
    def test_airborne_completion_queries_fresh_ground_then_lands_without_second_cost_or_damage(self):
        c=self.case();c.route(1101700,2);self.phase(c);c.clock.advance(1);c.route(1101700,3);self.phase(c)
        job=c.r._air_landing;disk=c.store.path.read_bytes();boss=c.r.boss['hp']
        c.f.terrain.point=(c.f.terrain.point[0]+200,c.f.terrain.point[1],1400,0);c.f.terrain.wire_z=700
        c.clock.advance(1.21);self.assertEqual(motion.poll(c.r),[])
        q=job['point'];c.f.terrain.results[job['ticket']]=dict(scene=job['scope'][2],points=[dict(**q,ok=True,wire_z=500,physical_z=1000)])
        out=motion.poll(c.r);visual=next(p for p in out if int.from_bytes(p[4:8],'big')==0x15f)
        self.assertEqual(int.from_bytes(visual[12:16],'big'),1101721)
        cpu=CPU(visual[12:]);self.assertEqual(cpu.run(0x3BEFEF0),(0,len(visual)-12))
        self.assertEqual(c.store.path.read_bytes(),disk);self.assertEqual(c.r.boss['hp'],boss);self.assertIsNone(c.r._air_landing)
        self.assertEqual(motion.poll(c.r),[])
    def test_new_airborne_phase_replaces_old_landing_and_scene_change_revokes_it(self):
        c=self.case();c.route(1101700,2);self.phase(c);c.clock.advance(1);c.route(1101700,3);self.phase(c)
        old=c.r._air_landing;c.clock.advance(.9);c.route(1103200,4);self.phase(c)
        self.assertGreater(c.r._air_landing['serial'],old['serial'])
        c.c.scene_ready=False;c.clock.advance(2);self.assertEqual(motion.poll(c.r),[]);self.assertIsNone(c.r._air_landing)

    def test_air_rush_waits_for_native_ground_confirmation_after_transition(self):
        c=self.case();c.route(1101700,2);self.phase(c);c.clock.advance(1);c.route(1101700,3);self.phase(c)
        c.clock.advance(.9);c.route(1103200,4);self.phase(c)
        landing=c.r._air_landing;self.assertTrue(landing['natural_touchdown'])
        airborne={'value':True};sample=c.f.terrain.player_sample
        c.f.terrain.player_sample=lambda *args:dict(sample(*args),native_air=airborne)
        c.f.terrain.point=(c.f.terrain.point[0]+600,c.f.terrain.point[1],1024,0);c.f.terrain.wire_z=512
        c.clock.advance(1.21);self.assertEqual(motion.poll(c.r),[])
        q=landing['point'];floor=dict(**q,ok=True,wire_z=500,physical_z=1000,z_factor=2)
        c.f.terrain.results[landing['ticket']]=dict(scene=landing['scope'][2],points=[floor])
        touchdown=[]
        c.f.terrain.confirm_air_touchdown=lambda *args:touchdown.append(args) or True
        disk=c.store.path.read_bytes();out=motion.poll(c.r)
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x15f for p in out))
        self.assertEqual(touchdown,[(landing['scope'][2],landing['scope'][0],landing['scope'][1],floor)])
        self.assertIs(c.r._air_landing,landing);self.assertEqual(motion.poll(c.r),[])
        airborne['value']=False;self.assertEqual(motion.poll(c.r),[]);self.assertIsNone(c.r._air_landing)
        self.assertEqual(c.store.path.read_bytes(),disk)

    def test_air_rush_can_start_after_first_jump_and_advances_from_fresh_position(self):
        from native_first_jump import transition
        c=self.case(flight=True);e=c.skills.entry_skills
        c.route(1101700,1);self.phase(c);c.airborne=True
        transition(e,1101091,e.state,dict(scope=e.scope),[])
        mp=c.store.state.powers[1][0];c.route(1103200,2)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual(c.store.state.powers[1][0],mp)
        for _ in range(4):
            c.clock.advance(max(0,e.pending['next_at']-c.clock())+.0001)
            c.r.accepted(c.skills.poll_replies())
            if c.r._entry_motion_jobs:break
        job=next(iter(c.r._entry_motion_jobs.values()))
        x,y,z,layer=c.f.terrain.point;c.f.terrain.point=(x+130,y,z,layer)
        c.f.terrain.results[job['ticket']]=dict(scene=job['scope'][2],points=[dict(**p,ok=True,wire_z=500,physical_z=1000) for p in job['points']])
        motion.poll(c.r)
        event=next(v for k,v in c.events if k=='career_motion_issued' and v['root']==1103200)
        self.assertTrue(event['issued_motion'],event)
        self.assertEqual(event['points'][0][0],x+130)
        self.assertEqual(c.store.state.powers[1][0],mp-e.row(1103200)['costMP'])

    def test_air_rush_near_ground_finishes_before_fixed_delay(self):
        c=self.case();c.route(1101700,2);self.phase(c);c.clock.advance(1);c.route(1101700,3);self.phase(c)
        c.clock.advance(.9);c.route(1103200,4);self.phase(c)
        landing=c.r._air_landing;air={'known':True,'value':True,'touchdown_ready':True}
        sample=c.f.terrain.player_sample;c.f.terrain.player_sample=lambda *args:dict(sample(*args),native_air=air)
        c.f.terrain.point=(c.f.terrain.point[0]+600,c.f.terrain.point[1],1024,0);c.f.terrain.wire_z=512
        c.clock.advance(.55);self.assertLess(c.clock(),landing['due']);self.assertEqual(motion.poll(c.r),[])
        self.assertIsNotNone(landing['ticket'])
        q=landing['point'];floor=dict(**q,ok=True,wire_z=500,physical_z=1000,z_factor=2)
        c.f.terrain.results[landing['ticket']]=dict(scene=landing['scope'][2],points=[floor])
        touchdown=[];c.f.terrain.confirm_air_touchdown=lambda *args:touchdown.append(args)or True
        saved=c.store.path.read_bytes();powers=copy.deepcopy(c.store.state.powers);boss=c.r.boss['hp']
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x15f for p in motion.poll(c.r)))
        self.assertEqual(len(touchdown),1);self.assertIs(c.r._air_landing,landing)
        air['value']=False;air['touchdown_ready']=False
        self.assertEqual(motion.poll(c.r),[]);self.assertIsNone(c.r._air_landing)
        self.assertLess(c.clock(),landing['due']);self.assertEqual(c.store.path.read_bytes(),saved)
        self.assertEqual(c.store.state.powers,powers);self.assertEqual(c.r.boss['hp'],boss)

    def test_air_rush_early_probe_never_forces_high_or_active_air_to_ground(self):
        c=self.case();c.route(1101700,2);self.phase(c);c.clock.advance(1);c.route(1101700,3);self.phase(c)
        c.clock.advance(.9);c.route(1103200,4);self.phase(c)
        landing=c.r._air_landing;air={'known':True,'value':True,'touchdown_ready':False}
        sample=c.f.terrain.player_sample;c.f.terrain.player_sample=lambda *args:dict(sample(*args),native_air=air)
        c.clock.advance(.3);self.assertEqual(motion.poll(c.r),[]);self.assertIsNone(landing['ticket'])
        air['touchdown_ready']=True;c.f.terrain.point=(*c.f.terrain.point[:2],1400,0);c.f.terrain.wire_z=700
        self.assertEqual(motion.poll(c.r),[]);self.assertIsNotNone(landing['ticket'])
        q=landing['point'];c.f.terrain.results[landing['ticket']]=dict(scene=landing['scope'][2],points=[dict(**q,ok=True,wire_z=500,physical_z=1000,z_factor=2)])
        touchdown=[];c.f.terrain.confirm_air_touchdown=lambda *args:touchdown.append(args)or True
        self.assertEqual(motion.poll(c.r),[]);self.assertEqual(touchdown,[])
        self.assertIs(c.r._air_landing,landing)
        c.f.terrain.point=(*c.f.terrain.point[:2],1024,0);c.f.terrain.wire_z=512
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x15f for p in motion.poll(c.r)))
        self.assertEqual(len(touchdown),1)
    def test_blocked_air_path_clears_new_markers_without_touching_active_air_lease(self):
        c=self.case();c.route(1101700,2);self.phase(c);c.clock.advance(1);c.route(1101700,3)
        raw=c.skills.poll_replies();c.r.accepted(raw)
        for job in c.r._entry_motion_jobs.values():
            c.f.terrain.results[job['ticket']]=dict(scene=job['scope'][2],points=[dict(**p,ok=True,wire_z=1500,physical_z=3000)for p in job['points']])
        import copy
        before=copy.deepcopy(c.store.state.powers);boss=c.r.boss['hp'];motion.poll(c.r)
        e=c.skills.entry_skills;own=e.state['buffs'].get(str(e.actor),{})
        self.assertFalse({str(x)for x in(11007,11008,11053)}&set(own));self.assertNotIn('1101700',e.state['combos'])
        self.assertFalse(getattr(c.r,'_air_landing',None));self.assertEqual(c.store.state.powers,before);self.assertEqual(c.r.boss['hp'],boss)
        state=copy.deepcopy(e.state);state['buffs'].setdefault(str(e.actor),{})['11008']=dict(native=False)
        expected=copy.deepcopy(state);c.r._air_landing=dict(owner=e,scope=e.scope,deadline=c.clock()+1)
        motion.clear_failed_air_state(c.r,dict(root=1101700),dict(issued_motion=False,air_seconds=2),state,[])
        self.assertEqual(state,expected)
    def test_native_prediction_1105013_never_receives_second_trajectory(self):
        c=self.case();c.route(1105013,2)
        self.assertFalse(getattr(c.r,'_entry_motion_jobs',{}));self.assertFalse(any(k=='career_motion_issued'for k,v in c.events))

    def test_alternate_flight_requires_soar_then_charges_only_committed_launch(self):
        c=self.case();e=c.skills.entry_skills

        def send(flow,sequence):
            raw=bytearray(frame(1105013,e.actor,flow))
            raw[28:32]=sequence.to_bytes(4,'big');raw[32:36]=(1101800).to_bytes(4,'big')
            raw=bytes(raw);pre=c.r.preflight(0x172,raw)
            return pre if pre is not None else c.r.accepted(c.skills.handle_request(0x172,raw)or[])

        mp=c.store.state.powers[1][0]
        send(1,0);self.assertFalse(e.last_result['accepted']);self.assertEqual(c.store.state.powers[1][0],mp)
        c.route(1101700,2);self.phase(c);c.clock.advance(1);c.route(1101700,3);self.phase(c)
        mp=c.store.state.powers[1][0]
        send(4,0);self.assertTrue(e.last_result['accepted'],e.last_result);self.phase(c)
        self.assertEqual(c.store.state.powers[1][0],mp)
        c.clock.advance(.4);send(5,1101814);self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual(c.store.state.powers[1][0],mp)
        _,out=self.phase(c)
        event=next(v for k,v in c.events if k=='career_motion_issued' and v['root']==1101800)
        self.assertTrue(event['issued_motion'])
        self.assertAlmostEqual(math.dist(event['points'][0][:2],event['points'][-1][:2]),880,delta=1)
        self.assertEqual(event['points'][-1][2]-event['points'][0][2],300)
        self.assertEqual(c.store.state.powers[1][0],mp-200)
        self.assertTrue(e.members(e.state,e.actor,'ID',11009,c.clock()))
        buff=next(p for p in out if int.from_bytes(p[4:8],'big')==0x161 and (11052).to_bytes(4,'big') in p[12:])
        self.assertTrue(buff)

    def test_wudu_owned_flight_commits_all_four_native_stages(self):
        from native_career_flight import resources,roots
        from native_air_fact import POLICY as AIR_POLICY
        from native_skill_facts import SkillFacts
        from skill_book_state import SPECIAL
        from native_common_skills import common_entry_resources
        for career in self.profiles:
            book=SPECIAL[career]
            profile=decorate_profile(self.profiles[career],known_unlocks=[1200000,book])
            offered=common_entry_resources(profile)['entries']
            self.assertTrue(set(roots(career))<=set(offered))
            self.assertEqual(len(resources(career)),12)

        c=self.case(flight=True);e=c.skills.entry_skills
        sample=c.f.terrain.player_sample
        def live_sample(scene,actor,map_id):
            air=getattr(c,'airborne',False)
            return dict(sample(scene,actor,map_id),scene=scene,actor=str(actor),map_id=map_id,
                native_air=dict(known=True,value=air,flags=0x40000 if air else 0,forced=0,extra=0,policy=AIR_POLICY),
                native_transport=dict(known=True,mode=0))
        c.f.terrain.player_sample=live_sample
        def send(spell,flow):
            raw=bytearray(frame(1105013,e.actor,flow));raw[32:36]=spell.to_bytes(4,'big');raw=bytes(raw)
            pre=c.r.preflight(0x172,raw)
            return pre if pre is not None else c.r.accepted(c.skills.handle_request(0x172,raw)or[])

        send(1105013,1);self.phase(c)
        e.common.mark_readiness(e,e.state,[])
        idle_serial=e.state['status']['common_readiness_serial']
        for stage,(spell,cost) in enumerate(zip(roots(5),(50,100,200,220)),1):
            before=c.store.state.powers[1][0];send(spell,stage+1)
            self.assertTrue(e.last_result['accepted'],e.last_result)
            self.assertEqual(c.store.state.powers[1][0],before)
            _,out=self.phase(c,shift=120 if stage==1 else 0)
            event=next(v for k,v in c.events if k=='career_motion_issued' and v['root']==spell)
            self.assertTrue(event['issued_motion'],event)
            self.assertEqual(c.store.state.powers[1][0],before-cost)
            self.assertTrue(any(int.from_bytes(p[12:16],'big')==resources(5)[spell]['subSkills']['values'][0] for p in out if int.from_bytes(p[4:8],'big')==0x15f))
            if stage>1:
                import struct
                visual=next(p for p in out if int.from_bytes(p[4:8],'big')==0x15f)
                self.assertEqual(visual[-14:-8],bytes([55])+struct.pack('>iB',(1,3,4)[stage-2],0))
                cpu=CPU(visual[12:])
                self.assertEqual(cpu.run(0x3BEFEF0),(0,len(visual)-12))
            if stage==1:self.assertNotEqual(e.state['buffs'][str(e.actor)]['11007']['serial'],idle_serial)
            c.airborne=True
            if stage==2:
                scope=e.scope
                c.c.power4_scope=lambda:dict(zip(('actor','map_id','scene','instance'),scope))
                facts=SkillFacts(c.c,c.f.terrain,c.emit,clock=c.clock)
                self.assertEqual(facts.stop(),[])
                self.assertEqual(e.state['status']['career_flight_active'],2)
                self.assertTrue(e.members(e.state,e.actor,'ID',11008,c.clock()))
            c.clock.advance(.25)
        self.assertEqual([v['root'] for k,v in c.events if k=='career_flight_ground_requeried'],roots(5)[:1])

    def first_flight(self):
        from native_career_flight import roots
        c=self.case(flight=True);e=c.skills.entry_skills
        def send(spell,flow):
            raw=bytearray(frame(1105013,e.actor,flow));raw[32:36]=spell.to_bytes(4,'big');raw=bytes(raw)
            pre=c.r.preflight(0x172,raw)
            return pre if pre is not None else c.r.accepted(c.skills.handle_request(0x172,raw)or[])
        send(1105013,1);self.phase(c);e.common.mark_readiness(e,e.state,[])
        send(roots(5)[0],2);self.assertTrue(e.last_result['accepted'],e.last_result);self.phase(c)
        c.airborne=True
        from native_air_fact import POLICY as AIR_POLICY
        air=dict(known=True,value=True,touchdown_ready=True,flags=0x40004,forced=0,extra=0,policy=AIR_POLICY)
        sample=c.f.terrain.player_sample
        c.f.terrain.player_sample=lambda scene,actor,map_id:dict(sample(scene,actor,map_id),scene=scene,actor=str(actor),map_id=map_id,
            native_air=air,native_transport=dict(known=True,mode=0))
        x,y,z,layer=c.f.terrain.point;c.f.terrain.point=(x+1600,y,3250,layer);c.f.terrain.wire_z=1625
        c.clock.advance(2.)
        return c,e,send,air

    def test_first_flight_descends_once_after_native_motion_then_lands(self):
        c,e,send,air=self.first_flight();landing=c.r._air_landing
        self.assertLess(c.clock(),landing['due']);self.assertEqual(motion.poll(c.r),[])
        self.assertIsNotNone(landing['ticket'])
        q=landing['point'];floor=dict(**q,ok=True,wire_z=500,physical_z=1000,z_factor=2)
        c.f.terrain.results[landing['ticket']]=dict(scene=landing['scope'][2],points=[floor])
        saved=c.store.path.read_bytes();powers=copy.deepcopy(c.store.state.powers)
        down=motion.poll(c.r);visual=next(p for p in down if int.from_bytes(p[4:8],'big')==0x15f)
        cpu=CPU(visual[12:]);self.assertEqual(cpu.run(0x3BEFEF0),(0,len(visual)-12))
        air['touchdown_ready']=False;c.clock.advance(5.5)
        self.assertEqual(motion.poll(c.r),[]);self.assertIs(c.r._air_landing,landing)
        self.assertIsNone(landing['ticket'])
        c.f.terrain.point=(*c.f.terrain.point[:2],1024,0);c.f.terrain.wire_z=512;air['touchdown_ready']=True
        self.assertEqual(motion.poll(c.r),[]);q=landing['point']
        floor=dict(**q,ok=True,wire_z=500,physical_z=1000,z_factor=2)
        c.f.terrain.results[landing['ticket']]=dict(scene=landing['scope'][2],points=[floor])
        touchdown=[];c.f.terrain.confirm_air_touchdown=lambda *args:touchdown.append(args)or True
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x15f for p in motion.poll(c.r)))
        self.assertEqual(len(touchdown),1);air.update(value=False,flags=0x20001,touchdown_ready=False)
        self.assertEqual(motion.poll(c.r),[]);self.assertIsNone(c.r._air_landing)
        self.assertEqual(c.store.path.read_bytes(),saved);self.assertEqual(c.store.state.powers,powers)

    def test_next_flight_stage_replaces_first_stage_descent_lease(self):
        from native_career_flight import roots
        c,e,send,air=self.first_flight();landing=c.r._air_landing
        motion.poll(c.r);self.assertIsNotNone(landing['ticket'])
        q=landing['point'];c.f.terrain.results[landing['ticket']]=dict(scene=landing['scope'][2],points=[dict(**q,ok=True,wire_z=500,physical_z=1000,z_factor=2)])
        motion.poll(c.r);air['touchdown_ready']=False
        self.assertEqual(e.state['status']['career_flight_active'],1)
        send(roots(5)[1],3);self.assertTrue(e.last_result['accepted'],e.last_result);self.phase(c)
        self.assertIsNot(c.r._air_landing,landing);self.assertEqual(c.r._air_landing['root'],roots(5)[1])
        self.assertEqual(e.state['status']['career_flight_active'],2)

    def test_natural_first_flight_touchdown_clears_old_markers_and_preserves_new_run(self):
        from native_career_flight import roots
        c,e,send,air=self.first_flight();landing=c.r._air_landing
        old_marker=copy.deepcopy(e.state['buffs'][str(e.actor)]['11007'])
        air['touchdown_ready']=False;self.assertEqual(motion.poll(c.r),[])
        c.clock.advance(2.2);c.airborne=False;air.update(value=False,flags=0x20001)
        c.f.terrain.point=(*c.f.terrain.point[:2],1024,0);c.f.terrain.wire_z=512
        send(1105002,3);self.assertTrue(e.last_result['accepted'],e.last_result);self.phase(c)
        send(1105013,4);self.assertTrue(e.last_result['accepted'],e.last_result);self.phase(c)
        new_run=copy.deepcopy(e.state['buffs'][str(e.actor)]['11028']);new_air_until=e.state['air_until']
        self.assertLess(c.clock(),landing['due']);self.assertEqual(motion.poll(c.r),[])
        self.assertIsNotNone(landing['ticket'])
        q=landing['point'];c.f.terrain.results[landing['ticket']]=dict(scene=landing['scope'][2],points=[dict(**q,ok=True,wire_z=500,physical_z=1000,z_factor=2)])
        out=motion.poll(c.r);self.assertIsNone(c.r._air_landing)
        self.assertNotIn('11007',e.state['buffs'][str(e.actor)])
        self.assertEqual(e.state['buffs'][str(e.actor)]['11028'],new_run)
        self.assertEqual(e.state['air_until'],new_air_until)
        removed=[(int.from_bytes(p[-4:],'big'),int.from_bytes(p[-8:-4],'big'))for p in out if int.from_bytes(p[4:8],'big')==0x162]
        self.assertIn((11007,old_marker['serial']),removed);self.assertNotIn((11028,new_run['serial']),removed)
        before=c.store.state.powers[1][0];send(roots(5)[0],5)
        self.assertTrue(e.last_result['accepted'],e.last_result);self.phase(c)
        self.assertEqual(c.store.state.powers[1][0],before-50)
        self.assertEqual(c.r._air_landing['root'],roots(5)[0])

    def test_ground_sample_before_first_flight_has_seen_air_does_not_end_launch(self):
        c,e,send,air=self.first_flight();landing=c.r._air_landing
        c.airborne=False;air.update(value=False,flags=0x20001,touchdown_ready=False)
        c.f.terrain.point=(*c.f.terrain.point[:2],1024,0);c.f.terrain.wire_z=512
        self.assertEqual(motion.poll(c.r),[]);self.assertIsNone(landing['ticket'])
        self.assertIs(c.r._air_landing,landing);self.assertIn('11007',e.state['buffs'][str(e.actor)])

    def test_short_hop_and_airborne_second_input_can_launch_original_first_flight(self):
        from native_career_flight import HOP,roots
        c=self.case(flight=True);e=c.skills.entry_skills
        def send(spell,flow):
            raw=bytearray(frame(1105013,e.actor,flow));raw[32:36]=spell.to_bytes(4,'big');raw=bytes(raw)
            pre=c.r.preflight(0x172,raw)
            return pre if pre is not None else c.r.accepted(c.skills.handle_request(0x172,raw)or[])
        second=roots(5)[1]
        send(second,1);self.assertFalse(e.last_result['accepted'])
        send(1105013,2);self.phase(c)
        mp=c.store.state.powers[1][0]
        send(HOP,3);self.assertTrue(e.last_result['accepted'],e.last_result)
        _,out=self.phase(c)
        hop=next(p for p in out if int.from_bytes(p[12:16],'big')==1115102)
        self.assertEqual(hop[-37],45);self.assertEqual(c.store.state.powers[1][0],mp)
        c.airborne=True
        send(second,4);self.assertTrue(e.last_result['accepted'],e.last_result)
        _,out=self.phase(c)
        self.assertEqual(e.state['status']['career_flight_active'],1)
        self.assertEqual(c.store.state.powers[1][0],mp-50)
        self.assertTrue(any(int.from_bytes(p[12:16],'big')==1106531 for p in out))

if __name__=='__main__':unittest.main()

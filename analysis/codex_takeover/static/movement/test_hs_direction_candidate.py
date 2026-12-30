"""Fixed directional source and actual temporary Store route checks;no live IO."""
from pathlib import Path
import copy,math,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static/combat')]
from static.movement import test_jump_self_selection_candidate as fixture
from native_offline_learning import decorate_profile
import native_common_skills as common
import native_entry_motion as motion
from static.world_mobs.test_world_mob_runtime import request
from native_jump_request import project_self_jump_request
from skill_protocol import decode_cast_request
MISSING=frozenset((1107001,1107003,1107004))
ANGLES={1107001:math.pi,1107003:math.pi/2,1107004:-math.pi/2}


class DirectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.CandidateTests.setUpClass.__func__(cls)
    def private(self):
        c=fixture.CandidateTests.private(self);c.f.terrain.wire_z=500;return c
    def public(self):return fixture.CandidateTests.public(self)
    def case(self,factory):
        return factory()
    def send(self,c,sid,flow=1):
        packet=bytearray(request(sid,flow,748208491991453,c.skills.actor));packet[28:32]=bytes(4);packet=bytes(packet)
        pre=c.r.preflight(0x172,packet)
        return pre if pre is not None else c.r.accepted(c.skills.handle_request(0x172,packet)or[])
    def finish(self,c):
        c.r.accepted(c.skills.poll_replies())
        for job in list(getattr(c.r,'_entry_motion_jobs',{}).values()):
            c.f.terrain.results[job['ticket']]=dict(scene=job['scope'][2],points=[dict(**p,ok=True,wire_z=500,physical_z=1000)for p in job['points']])
        return motion.poll(c.r)
    def test_exact_original_family_anchor_no_newbie_or187_grant(self):
        for career in range(14):
            profile=decorate_profile(self.profiles[career]);before=copy.deepcopy(profile)
            out=common.common_entry_resources(profile)
            for sid in MISSING:
                self.assertTrue(out['entries'][sid]['intrinsic']);self.assertNotIn(sid,profile['skills'])
                self.assertEqual(out['rows'][sid]['learning_fields']['need_not_learn'],1)
            self.assertEqual(profile,before)
        profile=decorate_profile(self.profiles[5]);profile['_offline_learning']['intrinsic_ids']=[]
        self.assertFalse(MISSING&set(common.common_entry_resources(profile)['entries']))
    def test_private_public_original_three_directions_cost_once_and_do_not_hit_selection(self):
        for factory in(self.private,self.public):
            for sid in sorted(MISSING):
                c=self.case(factory);before=c.store.state.powers[1][0]
                enemy=copy.deepcopy(c.r.boss['hp']if hasattr(c.r,'boss')else c.r.state['mobs'])
                self.send(c,sid);self.assertTrue(c.skills.entry_skills.last_result['accepted'])
                out=self.finish(c);self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x15F for p in out))
                # Candidate reuses existing native31 geometry;no physical
                # arrival claim follows from these intended point checks.
                event=next(v for k,v in (c.events if hasattr(c,'events')else c.f.events)if k=='career_motion_issued')
                dx=event['points'][-1][0]-event['points'][0][0];dy=event['points'][-1][1]-event['points'][0][1]
                angle=ANGLES[sid]
                self.assertEqual((dx,dy),(round(300*math.cos(angle)),round(300*math.sin(angle))))
                self.assertEqual(c.store.state.powers[1][0],before-70)
                self.assertEqual(c.r.boss['hp']if hasattr(c.r,'boss')else c.r.state['mobs'],enemy)
                self.assertEqual(self.send(c,sid),[])
                self.assertNotIn(sid,c.profile['skills'])
    def test_original_strict_mana_greater70_and_failed_cost_keep_state(self):
        for mode in('mana70','io'):
            c=self.case(self.private);e=c.skills.entry_skills
            if mode=='mana70':
                state=copy.deepcopy(c.store.state);state.powers[1]=(70,state.powers[1][1]);c.store._commit(state);c.effect.powers[1]=state.powers[1]
            disk=c.store.path.read_bytes()
            if mode=='io':
                with patch.object(c.store,'_commit',side_effect=OSError('isolated direction cost failure')):out=self.send(c,1107003)
            else:out=self.send(c,1107003)
            self.assertFalse(e.last_result['accepted']);self.assertEqual(c.store.path.read_bytes(),disk)
            self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x15F for p in out))
    def test_mutated_source_and_nonself_request_projection_reject_without_permission_expansion(self):
        profile=decorate_profile(self.profiles[5]);source=copy.deepcopy(common.material())
        source['rows'][1107003]['functions']['LogicFunc']['frames'][0]['operations']=[]
        with self.assertRaises(ValueError):common.hs_direction_rows(profile,source)
        with patch.object(common,'material',return_value=source):
            self.assertFalse(MISSING&set(common.common_entry_resources(profile)['entries']))
        packet=bytearray(request(1107001,1,748208491991453));packet[28:32]=bytes(4);packet=bytes(packet)
        old=decode_cast_request(packet);new=project_self_jump_request(old,packet,0x10000034fa033,profile)
        self.assertEqual(new['selected_target_id'],0);self.assertEqual(new['observed_selected_target_id'],748208491991453)
        self.assertEqual(old['selected_target_id'],748208491991453)
        invalid=dict(old,target_type=1,target_raw='0000000000000001')
        with self.assertRaises(ValueError):project_self_jump_request(invalid,packet,0x10000034fa033,profile)
        with self.assertRaises(ValueError):project_self_jump_request(old,packet,0x10000034fa034,profile)


if __name__=='__main__':unittest.main()

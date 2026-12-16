"""Real Entry selector routes, deferred toggle, cooldown and failed commits."""
from pathlib import Path
import copy,struct,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static/combat')]
import audit_normal_skill_routes as audit
from native_offline_learning import decorate_profile
from native_common_skills import common_entry_resources
from native_jump_request import project_self_jump_request
from skill_protocol import decode_cast_request
from static.movement.test_native_jump_cleanup import frame


class SelectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
    def case(self):
        p=decorate_profile(self.profiles[5],known_unlocks=[1200000,1109460])
        c=audit.RouteCase(p);self.addCleanup(c.close);return c
    def test_requires_actual_book_pair_and_no_hidden_grants(self):
        p=decorate_profile(self.profiles[5]);self.assertNotIn(1200000,common_entry_resources(p)['entries'])
        p['skills'].append(1200000);self.assertNotIn(1200000,common_entry_resources(p)['entries'])
        c=self.case();self.assertIn(1200000,c.skills.entry_skills.entries)
        self.assertNotIn(1109460,c.skills.entry_skills.entries)
        self.assertIn(1106530,c.skills.spells)
        self.assertNotIn(1106530,c.profile['skills'])
        self.assertNotIn(1106531,c.skills.spells)
        self.assertNotIn('19014',c.skills.entry_skills.fresh_state('test')['buffs'].get(str(c.skills.actor),{}))
    def test_two_accepted_uses_toggle_old_then_new_original10s_cooldown(self):
        c=self.case();e=c.skills.entry_skills;hp=c.r.boss['hp'];powers=copy.deepcopy(c.store.state.powers)
        root=c.route(1200000,2);self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertFalse(e.members(e.state,e.actor,'ID',19014,c.clock()))
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x161 for p in root))
        out=c.drain();self.assertTrue(e.members(e.state,e.actor,'ID',19014,c.clock()))
        self.assertEqual(e.state['status']['special_jump_mode'],'old')
        self.assertEqual(e.state['buffs'][str(e.actor)]['19014']['until'],float('inf'))
        rejected=c.route(1200000,3)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in rejected))
        self.assertTrue(e.members(e.state,e.actor,'ID',19014,c.clock()))
        c.clock.advance(11);c.route(1200000,4);self.assertTrue(e.last_result['accepted'],e.last_result);c.drain()
        self.assertFalse(e.members(e.state,e.actor,'ID',19014,c.clock()))
        self.assertEqual(e.state['status']['special_jump_mode'],'new')
        self.assertEqual(c.r.boss['hp'],hp);self.assertEqual(c.store.state.powers,powers)
        e.clear();self.assertIsNone(e.state)
    def test_phase_writer_failure_cannot_toggle_before_successful_commit(self):
        c=self.case();e=c.skills.entry_skills;c.route(1200000,2)
        default=c.skills.poll_replies();state=copy.deepcopy(e.state);disk=c.store.path.read_bytes()
        with patch.object(c.store,'_commit',side_effect=OSError('isolated failure')):
            with self.assertRaises(OSError):c.r.accepted(default)
        self.assertEqual(e.state,state);self.assertEqual(c.store.path.read_bytes(),disk)
        self.assertFalse(e.members(e.state,e.actor,'ID',19014,c.clock()))
        out=c.r.accepted(default);self.assertTrue(e.members(e.state,e.actor,'ID',19014,c.clock()))
        self.assertEqual(sum(int.from_bytes(p[4:8],'big')==0x161 for p in out),1)
        self.assertEqual(c.r.accepted(default),[])
    def test_original_return_clears_the_old_mode_without_charging(self):
        c=self.case();e=c.skills.entry_skills;c.route(1200000,2);c.drain()
        powers=copy.deepcopy(c.store.state.powers)
        raw=bytearray(frame(1105013,e.actor,3));raw[32:36]=(1200001).to_bytes(4,'big');raw=bytes(raw)
        self.assertIsNone(c.r.preflight(0x172,raw))
        out=c.r.accepted(c.skills.handle_request(0x172,raw)or[])
        self.assertTrue(e.last_result['accepted'],e.last_result);c.drain()
        self.assertFalse(e.members(e.state,e.actor,'ID',19014,c.clock()))
        self.assertEqual(e.state['status']['special_jump_mode'],'new')
        self.assertEqual(c.store.state.powers,powers)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x162 for p in out+c.outputs))
    def test_selected_enemy_metadata_is_not_a_flight_or_damage_target(self):
        c=self.case();raw=bytearray(audit.fixture.request(1200000,2,c.r.boss['actor']))
        struct.pack_into('>I',raw,28,0);raw=bytes(raw);request=decode_cast_request(raw)
        got=project_self_jump_request(request,raw,e_actor:=c.skills.actor,c.skills.profile)
        self.assertEqual(got['selected_target_id'],0)
        self.assertEqual(got['observed_selected_target_id'],c.r.boss['actor'])
        bad=dict(request,sequence_id=17104301)
        with self.assertRaises(ValueError):project_self_jump_request(bad,raw,e_actor,c.skills.profile)


if __name__=='__main__':unittest.main()

"""Production normal172 routing and timing, isolated temporary Stores only."""
from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
from dataclasses import replace
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from static.combat import audit_normal_skill_routes as fixture
from native_career_enhancements import enhance_profile
from native_knack_effects import expand_groups
import native_dungeon_damage as damage
from native_normal_event_bridge import arguments


class NormalEventBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)
    def case(self,career,group):
        p=copy.deepcopy(self.profiles[career]);p.update(_knack_deco_groups=[group],deco_ids=expand_groups([group]))
        c=fixture.RouteCase(enhance_profile(p));self.addCleanup(c.close);return c
    def test_actual_taibai_precast_timing_uses_initial_sword_count(self):
        c=self.case(1,16122300);c.effect.powers[9]=(2,5);before=c.clock()
        c.route(16106001,11)
        self.assertEqual(len(c.skills.pending),1,c.events[-4:])
        self.assertAlmostEqual(c.skills.pending[0][0]-before,.32)
        p=c.skills.normal_event_previews[(16106001,11)]
        self.assertEqual(p.modifiers.reading_ms,320)
        c.effect.powers[9]=(5,5)
        self.assertEqual(p.modifiers.reading_ms,320)
        c.drain()
        self.assertTrue(any(e=='dungeon_player_hit'for e,_ in c.events))
    def test_actual_shenwei_quote_receives_selected_addition_after_cap(self):
        c=self.case(2,15305300);base=c.r._player
        def player(position):
            p=base(position);return replace(p,stats=replace(p.stats,crit_rate=.8))
        with patch('random.Random.random',return_value=.85),patch.object(c.r,'_player',side_effect=player),patch('native_dungeon_damage.quote_attack',wraps=damage.quote_attack)as quote:
            c.route(15305001,21);c.drain()
        self.assertTrue(quote.call_args_list,c.events[-5:])
        modifiers=quote.call_args.kwargs['event_modifiers']
        self.assertEqual(modifiers.crit_add,.5)
        self.assertEqual(modifiers.identity.flow,21)
        self.assertTrue(c.r.casts[(15305001,21)]['hit'])
        hp=c.r.boss['hp'];disk=c.store.path.read_bytes()
        c.route(15305001,21)
        self.assertEqual((c.r.boss['hp'],c.store.path.read_bytes()),(hp,disk))
    def test_current_profile_change_rejects_stale_preview_before_quote(self):
        c=self.case(2,15305300);sid=15305001;flow=31
        raw=fixture.fixture.request(sid,flow,c.r.boss['actor']);self.assertIsNone(c.r.preflight(0x172,raw))
        c.skills.handle_request(0x172,raw)
        cast=c.r.casts[(sid,flow)];before=c.store.path.read_bytes()
        c.c.profile=copy.deepcopy(c.c.profile);c.c.profile['level']=129
        with self.assertRaisesRegex(ValueError,'profile'):
            arguments(c.r,(sid,flow),cast,sid,c.r.boss['actor'])
        self.assertEqual(c.store.path.read_bytes(),before)


if __name__=='__main__':unittest.main()

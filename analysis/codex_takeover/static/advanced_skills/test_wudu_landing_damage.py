"""Real original resources + temporary Store; no live game or role files."""
from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'static/dungeons'))
sys.path.insert(0,str(ROOT/'static/mall'))
import test_dungeon_runtime as f
from native_wudu_advanced import WuduAdvanced
from native_dungeon_runtime import FEIQUE_LANDING_DELAY
from native_dungeon_damage import quote_player_attack
from career_profiles import load_profiles
from skill_protocol import build_cast_visual_probe
from emulate_empty_actor import CPU,OUTPUT

class FeiqueLandingTests(unittest.TestCase):
    setUpClass=f.RuntimeTests.__dict__['setUpClass']
    setUp=f.RuntimeTests.setUp
    spawn=f.RuntimeTests.spawn
    cast=f.RuntimeTests.cast
    persist_hp=f.RuntimeTests.persist_hp

    def ready(self,*,distance=100):
        self.spawn();b=self.rt.boss
        self.terrain.point=(b['physical'][0]+distance,*b['physical'][1:])
        self.effect.powers[9]=(3898,3898)
        self.w=WuduAdvanced(f.ACTOR,clock=self.clock);self.w.bind_power_effect(self.effect)
        self.w.bind_feique_planner(self.rt.wudu_tracking.plan);self.skill.wudu_advanced=self.w
        return b

    def entry(self,flow=2,*,target=None):
        b=self.rt.boss;target=b['actor'] if target is None else target
        pre=self.rt.preflight(0x172,f.request(17104001,flow,target))
        if pre is not None:return pre
        return self.rt.accepted(self.w.handle_entry(17104001,flow,0,target))

    def land(self):
        self.clock.advance(FEIQUE_LANDING_DELAY+.0001)
        return self.rt._poll_feique_landing()

    def test_actual_pursuit_lands_original_damage_once_after_delay_no_extra_cost(self):
        b=self.ready();self.cast(1,17121901);before_hp=b['hp'];before_mp=self.store.state.powers[1]
        original_profile=copy.deepcopy(self.profile);original_row=copy.deepcopy(b['row'])
        packets=self.entry();self.assertEqual(self.w.last_result['visual_branch'],17104201)
        self.assertEqual(b['hp'],before_hp);self.assertEqual(self.effect.powers[9],(1949,3898))
        self.assertEqual(self.rt._poll_feique_landing(),[])
        with patch('native_dungeon_damage.quote_player_attack',wraps=quote_player_attack) as quote:
            out=self.land()
        self.assertLess(b['hp'][0],before_hp[0]);self.assertEqual(b['hp'][1],before_hp[1])
        self.assertEqual(quote.call_args.args[0],17104301)
        self.assertIsNone(quote.call_args.kwargs['resolved_spell'])
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0xDA3 for p in out))
        self.assertTrue(any(int.from_bytes(p[12:16],'big')==17104301 for p in out if int.from_bytes(p[4:8],'big')==0x15f))
        visual=next(p for p in out if int.from_bytes(p[4:8],'big')==0x15f)
        cpu=CPU(visual[12:]);self.assertEqual(cpu.run(0x3BEFEF0),(0,len(visual)-12))
        self.assertEqual(cpu.read(OUTPUT,4),17104301);self.assertEqual(cpu.read(OUTPUT+0x15,8),b['actor'])
        event=OUTPUT+0x21A+(cpu.read(OUTPUT+0x219,1)-1)*0x111
        self.assertEqual(cpu.read(event,1),37);self.assertEqual(cpu.read(event+4,4),before_hp[0]-b['hp'][0])
        powers=next(p for p in out if int.from_bytes(p[4:8],'big')==0xDA3)
        cpu=CPU(powers[12:]);self.assertEqual(cpu.run(0x3ADE570),(0,len(powers)-12))
        self.assertEqual(cpu.read(OUTPUT+16,4),b['hp'][0]);self.assertEqual(cpu.read(OUTPUT+20,4),b['hp'][1])
        after=(b['hp'],list(self.rt.context['casts']),self.store.path.read_bytes())
        self.assertEqual(self.rt._poll_feique_landing(),[])
        self.assertEqual(self.rt.accepted(packets),packets)
        self.assertEqual((b['hp'],list(self.rt.context['casts']),self.store.path.read_bytes()),after)
        self.assertEqual(self.effect.powers[9],(1949,3898));self.assertEqual(self.store.state.powers[1],before_mp)
        self.assertEqual(self.profile,original_profile);self.assertEqual(b['row'],original_row)
        self.assertEqual(self.rt.cooldowns[self.rt._cd_key(17104001)],100+5)

    def test_surrounding_form_uses600_not_entry3800_and_waits_for_physical_arrival(self):
        b=self.ready(distance=1500);before=b['hp'];self.entry(target=0)
        self.assertEqual(self.w.last_result['visual_branch'],17104101)
        self.assertEqual(self.land(),[]);self.assertEqual(b['hp'],before)
        # No authoritative hit merely because a pursuit/visual packet was sent.
        self.terrain.point=(b['physical'][0]+600,*b['physical'][1:])
        self.assertTrue(self.rt._poll_feique_landing());self.assertLess(b['hp'][0],before[0])
        self.assertFalse(self.rt.wudu_tracking.marks) # Landing is not an implant skill.

    def test_missing_sample_layer_vertical_window_and_scope_never_fabricate_hit(self):
        for failure in ('sample','layer','height','expired','scene','dead','boss'):
            with self.subTest(failure=failure):
                self.setUp();b=self.ready();before=b['hp'];self.entry()
                if failure=='sample':self.terrain.have_sample=False
                elif failure=='layer':self.terrain.point=(*self.terrain.point[:3],1)
                elif failure=='height':self.terrain.point=(*self.terrain.point[:2],self.terrain.point[2]+601,0)
                elif failure=='expired':self.clock.advance(1)
                elif failure=='scene':self.c.npcs.scene=43
                elif failure=='dead':
                    state=copy.deepcopy(self.store.state);state.powers[0]=(0,state.powers[0][1]);self.store._commit(state)
                elif failure=='boss':b['actor']+=1
                self.land();self.assertEqual(b['hp'],before)
                self.assertFalse(any(e=='dungeon_player_hit' and row.get('spell')==17104001 for e,row in self.events))

    def test_rejected_or_unaccepted_entry_has_no_landing_and_new_cast_cancels(self):
        b=self.ready();self.effect.powers[9]=(0,3898);self.entry()
        self.assertFalse(self.w.last_result['accepted']);self.assertEqual(self.land(),[])
        self.clock.advance(6);self.effect.powers[9]=(3898,3898);self.entry(3)
        self.assertIn('landing',self.rt.casts[(17104001,3)])
        self.cast(4,17121901);hp=b['hp'];self.assertEqual(self.land(),[]);self.assertEqual(b['hp'],hp)
        self.assertNotIn('landing',self.rt.casts[(17104001,3)])

    def test_persistence_failure_does_not_consume_landing_or_damage_receipt(self):
        b=self.ready();self.entry();hp=b['hp'];raw=self.store.path.read_bytes();self.clock.advance(FEIQUE_LANDING_DELAY+.0001)
        with patch.object(self.rt,'_commit',side_effect=OSError('test disk failure')):
            with self.assertRaises(OSError):self.rt._poll_feique_landing()
        self.assertEqual(b['hp'],hp);self.assertEqual(self.store.path.read_bytes(),raw)
        self.assertFalse(self.rt.feique_landed);self.assertFalse(self.rt.casts[(17104001,2)]['hit'])
        self.assertTrue(self.rt._poll_feique_landing());self.assertLess(b['hp'][0],hp[0])

    def test_explicit_hidden_landing_gated_upstream_is_not_rejected_as_unlearned(self):
        b=self.ready();self.entry();hp=b['hp'];self.clock.advance(.1)
        self.assertIn(17104301,self.profile['script_casts'])
        raw=f.request(17104301,3,b['actor']);self.assertIsNone(self.rt.preflight(0x172,raw))
        out=self.rt.accepted([build_cast_visual_probe(17104301,f.ACTOR,3,routine=0x101)])
        self.assertLess(b['hp'][0],hp[0]);after=b['hp'];self.assertTrue(out)
        self.assertEqual(self.land(),[]);self.assertEqual(b['hp'],after)
        self.assertIsNone(self.rt.preflight(0x172,f.request(17104301,4,b['actor'])))
        self.rt.accepted([build_cast_visual_probe(17104301,f.ACTOR,4,routine=0x101)])
        self.assertEqual(b['hp'],after)

    def test_original_non_damaging_parent_does_not_swallow_later_accepted_child(self):
        b=self.ready();spell=17104001;raw=f.request(spell,8,b['actor'])
        self.assertIsNone(self.rt.preflight(0x172,raw));hp=b['hp']
        self.rt.accepted([build_cast_visual_probe(spell,f.ACTOR,8,routine=0x101)])
        self.assertFalse(self.rt.casts[(spell,8)]['hit']);self.assertEqual(b['hp'],hp)
        # No authenticated Wudu entry/marker: a visual alone cannot schedule it.
        self.rt.accepted([build_cast_visual_probe(17104201,f.ACTOR,8,routine=0x101)])
        self.assertNotIn('landing',self.rt.casts[(spell,8)]);self.assertEqual(self.land(),[])

    def test_large_xp_parent_cannot_bypass_owned_pool_and_controller_with_child_packet(self):
        b=self.ready();p=load_profiles(130)[3];self.c.profile=p
        state=copy.deepcopy(self.store.state);state.powers[0]=(p['fight'][0],p['fight'][0]);self.store._commit(state)
        hp=b['hp'];disk=self.store.path.read_bytes()
        rejected=self.rt.preflight(0x172,f.request(13400001,9,b['actor']))
        self.assertEqual([int.from_bytes(p[4:8],'big')for p in rejected],[0x17d])
        self.assertNotIn((13400001,9),self.rt.casts)
        # Hand-fed child15F no longer stands in for a normal accepted root.
        # test_gaibang_xp_dungeon covers the owned normal172 timed chain.
        with patch('native_dungeon_damage.quote_player_attack',wraps=quote_player_attack) as quote:
            self.rt.accepted([build_cast_visual_probe(13400001,f.ACTOR,9,routine=0x101)])
            self.rt.accepted([build_cast_visual_probe(13400101,f.ACTOR,9,routine=0x101)])
        quote.assert_not_called();self.assertEqual(b['hp'],hp);self.assertEqual(self.store.path.read_bytes(),disk)

    def test_exit_and_clear_cancel_without_marker_refund_or_damage(self):
        for clear in (lambda:self.rt.before_leave(),lambda:self.rt._clear_casts()):
            self.setUp();b=self.ready();self.entry();hp=b['hp'];clear()
            self.assertEqual(self.land(),[]);self.assertEqual(b['hp'],hp)
            self.assertEqual(self.effect.powers[9],(1949,3898))

    def test_real_poll_kill_feedback_and_reward_once_and_clear_cancels(self):
        b=self.ready();self.persist_hp(1);self.entry();self.clock.advance(FEIQUE_LANDING_DELAY+.0001)
        out=self.rt.poll_replies();self.assertEqual(b['hp'][0],0)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x533 for p in out))
        self.assertEqual(self.rt.context['dead'],[b['actor']])
        self.assertEqual(self.rt._poll_feique_landing(),[])
        self.assertEqual(len(self.store.state.travel['dungeons']['runs'][str(self.rt.instance)]['dead']),1)

if __name__=='__main__':unittest.main()

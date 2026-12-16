"""Genuine isolated DungeonRuntime/store hit -> status -> paid Feique plan."""
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch
import copy,struct,sys,unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'static/dungeons'))
import test_dungeon_runtime as fixture
ACTOR=fixture.ACTOR
from native_dungeon_damage import quote_player_attack
from career_profiles import load_profiles
from native_wudu_advanced import WuduAdvanced
from native_wudu_dungeon import SOUL_BUFF
from native_item_effects import ItemEffects
from wudu_pursuit_protocol import PursuitPlan

class WuduDungeonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.profile=load_profiles(130)[5]
    setUp=fixture.RuntimeTests.setUp
    spawn=fixture.RuntimeTests.spawn
    cast=fixture.RuntimeTests.cast
    persist_hp=fixture.RuntimeTests.persist_hp
    def ready(self):
        self.spawn();b=self.rt.boss
        self.terrain.point=(b['physical'][0]+100,b['physical'][1],b['physical'][2],b['physical'][3])
        return b
    def mark(self,flow=1):
        packets=self.cast(flow,17121901)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x161 for p in packets))
        return packets
    def controller(self):
        effect=ItemEffects(ACTOR,powers={9:(3898,3898)})
        w=WuduAdvanced(ACTOR,clock=self.clock);w.bind_power_effect(effect)
        w.bind_feique_planner(self.rt.wudu_tracking.plan)
        return w,effect
    def test_only_committed_real_hit_plants_owned_mark_without_parasite(self):
        b=self.ready();self.assertIsNone(self.rt.wudu_tracking.plan(b['actor'],1,0))
        packets=self.mark();p=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x161)
        self.assertEqual(int.from_bytes(p[12:20],'big'),b['actor'])
        self.assertEqual(struct.unpack_from('>IQI',p,24)[:2],(SOUL_BUFF,ACTOR))
        self.assertEqual(self.cast(1,17121901),[])
        self.assertEqual(len(self.rt.wudu_tracking.marks),1)
        self.assertIsNotNone(self.rt.wudu_tracking.plan(0,2,0))
    def test_actual_auto_pursuit_half_resource_once_and_no_target_spoof(self):
        b=self.ready();self.mark();w,effect=self.controller()
        # Automatic mark selection works with selectedRID0; a forged selected
        # RID cannot redirect this known marked target.
        packets=w.handle_entry(17104001,2,0,target_id=0)
        self.assertEqual(w.last_result['pursuit']['target'],b['actor'])
        self.assertEqual(w.last_result['visual_branch'],17104201)
        self.assertEqual(effect.powers[9],(1949,3898))
        self.assertEqual(w.handle_entry(17104001,2,0,target_id=123),[])
        self.assertEqual(effect.powers[9],(1949,3898))
        effect.powers[9]=(3898,3898)
        w.handle_entry(17104001,3,0,target_id=123)
        self.assertEqual(w.last_result['pursuit']['target'],b['actor'])
    def test_unmarked_selection_casts_in_place_dead_wrong_layer_outside30m_never_pursued(self):
        b=self.ready();w,effect=self.controller()
        packets=w.handle_entry(17104001,1,0,b['actor'])
        self.assertTrue(w.last_result['accepted']);self.assertNotIn('pursuit',w.last_result)
        self.assertEqual(w.last_result['visual_branch'],17104101)
        self.assertEqual(effect.powers[9],(1949,3898));self.mark()
        original=self.terrain.point
        for n,point in enumerate(((b['physical'][0]+3001,*original[1:]),(*original[:3],1)),2):
            self.terrain.point=point
            self.assertIsNone(self.rt.wudu_tracking.plan(0,n,0))
        self.terrain.point=original;self.persist_hp(0)
        self.assertIsNone(self.rt.wudu_tracking.plan(0,4,0))
    def test_expiry_refresh_death_and_scene_clear(self):
        self.ready();self.mark();target=self.rt.boss['actor']
        self.clock.advance(9.999);self.assertIsNotNone(self.rt.wudu_tracking.plan(0,3,0))
        self.clock.advance(.001);self.assertIsNone(self.rt.wudu_tracking.plan(0,4,0))
        packets=self.rt.wudu_tracking.poll();self.assertEqual([int.from_bytes(p[4:8],'big') for p in packets],[0x162])
        self.assertEqual(self.rt.wudu_tracking.poll(),[])
        self.clock.advance(1);self.mark(5);self.c.npcs.scene=43
        self.assertIsNone(self.rt.wudu_tracking.plan(0,6,0));self.rt.wudu_tracking.poll()
        self.assertFalse(self.rt.wudu_tracking.marks)
        self.c.npcs.scene=42;self.assertIsNone(self.rt.wudu_tracking.plan(0,7,0))
    def test_miss_failure_and_pure_visual_never_implant(self):
        b=self.ready();tracking=self.rt.wudu_tracking
        hp=b['hp'][0]
        self.rt.accepted([]);self.assertFalse(tracking.marks)
        # Real damage quote with forced miss; HP transaction is still valid,
        # but it grants no on-hit state.
        def low_accuracy(spell,caster,target,**kw):
            return quote_player_attack(spell,replace(caster,level=1,stats=replace(caster.stats,hit_rate=0)),target,**kw)
        with patch('random.Random.random',return_value=.999999),patch('native_dungeon_damage.quote_player_attack',side_effect=low_accuracy):
            self.cast(1,17121901)
        self.assertEqual(b['hp'][0],hp);self.assertFalse(tracking.marks)
        self.assertIsNone(tracking.plan(b['actor'],2,0))
    def test_interpolation_preserves_distinct_wire_and_physical_heights(self):
        b=self.ready();self.mark();start=b['physical'];wire=b['wire']
        b['step']=dict(start=start,end=(start[0]+200,start[1],2000,start[3]),
            wire_end=(wire[0]+200,wire[1],30,wire[3]),begin=self.clock(),end_at=self.clock()+2)
        self.clock.advance(1);plan=self.rt.wudu_tracking.plan(0,2,0)
        self.assertEqual(plan.end_wire,(wire[0]+100,wire[1],20,wire[3]))
        self.assertNotEqual(plan.end_wire[2],1500)
    def test_missing_sample_allows_local_form_bad_pursuit_packet_never_debits_death_clears(self):
        b=self.ready();self.mark();w,effect=self.controller();self.terrain.have_sample=False
        w.handle_entry(17104001,2,0,b['actor']);self.assertEqual(effect.powers[9],(1949,3898))
        self.assertEqual(w.last_result['visual_branch'],17104101)
        self.terrain.have_sample=True;self.terrain.wire_z=-1
        w.handle_entry(17104001,3,0,b['actor']);self.assertEqual(w.last_result['reason'],'pursuit_plan_unavailable')
        self.assertEqual(effect.powers[9],(1949,3898))
        cleared=self.rt._clear_casts();self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x162 for p in cleared))
        self.assertFalse(self.rt.wudu_tracking.marks)
    def test_reimplant_refreshes_once_after_success_and_other_skill_does_not_mark(self):
        self.ready();self.cast(1,17106001);self.assertFalse(self.rt.wudu_tracking.marks)
        self.mark(2);old=self.rt.wudu_tracking.marks[self.rt.boss['actor']]
        self.clock.advance(8.1);packets=self.mark(3)
        statuses=[int.from_bytes(p[4:8],'big') for p in packets if int.from_bytes(p[4:8],'big') in (0x161,0x162)]
        self.assertEqual(statuses,[0x162,0x161])
        fresh=self.rt.wudu_tracking.marks[self.rt.boss['actor']]
        self.assertGreater(fresh[0],old[0]);self.assertAlmostEqual(fresh[1],self.clock()+10)
        self.clock.advance(2);self.assertIsNotNone(self.rt.wudu_tracking.plan(0,4,0))
    def test_uncommitted_hp_write_grants_no_status_and_foreign_role_cannot_use_it(self):
        b=self.ready()
        with patch.object(self.rt,'_commit',side_effect=OSError('isolated write failure')):
            with self.assertRaises(OSError):self.cast(1,17121901)
        self.assertFalse(self.rt.wudu_tracking.marks)
        self.clock.advance(9);self.mark(2)
        self.mall.actor=ACTOR+1;self.assertIsNone(self.rt.wudu_tracking.plan(0,3,0))
        self.mall.actor=ACTOR;self.c.profile=dict(self.profile,id=0)
        self.assertIsNone(self.rt.wudu_tracking.plan(0,4,0))
    def test_malformed_planner_fails_before_buffs_or_resource_and_zero_mp_has_no_write(self):
        b=self.ready();self.mark();w,effect=self.controller()
        w.bind_feique_planner(lambda selected,flow,direction:PursuitPlan(
            b'invalid-wire-packet',ACTOR,b['actor'],flow,'isolated',
            (1,1,1,0),(2,2,2,0),1.,'invalid-test-plan'))
        w.handle_entry(17104001,2,0,b['actor'])
        self.assertFalse(w.last_result['accepted']);self.assertFalse(w._buffs)
        self.assertEqual(effect.powers[9],(3898,3898))
        w.bind_feique_planner(self.rt.wudu_tracking.plan)
        self.assertIsNone(self.rt.preflight(0x172,fixture.request(17104001,3,b['actor'])))
        packets=w.handle_entry(17104001,3,0,b['actor'])
        with patch.object(self.rt,'_commit',side_effect=OSError('unnecessary write')):
            returned=self.rt.accepted(packets)
        self.assertTrue(returned);self.assertEqual(effect.powers[9],(1949,3898))
        self.assertEqual(w.handle_entry(17104001,3,0,b['actor']),[])
    def test_external_same_scene_death_removes_visible_status(self):
        self.ready();self.mark()
        state=copy.deepcopy(self.store.state);state.powers[0]=(0,state.powers[0][1]);self.store._commit(state)
        self.assertEqual([int.from_bytes(p[4:8],'big')for p in self.rt.wudu_tracking.poll()],[0x162])
        self.assertFalse(self.rt.wudu_tracking.marks)

if __name__=='__main__':unittest.main()

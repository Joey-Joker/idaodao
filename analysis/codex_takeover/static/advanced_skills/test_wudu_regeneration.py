"""Accepted20%offline soul settlements through genuine isolated hit routing."""
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch
import copy,struct,sys,unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'static/dungeons'))
import test_dungeon_runtime as fixture
from static.advanced_skills import test_wudu_dungeon as tracking_fixture
from career_profiles import load_profiles
from native_wudu_advanced import WuduAdvanced
from native_dungeon_damage import quote_player_attack

ACTOR=fixture.ACTOR
def mid(p):return int.from_bytes(p[4:8],'big')
def power_values(packets):
    return [struct.unpack_from('>ii',p,28)for p in packets if mid(p)==0xda3 and len(p)==36]

class RegenerationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.profile=load_profiles(130)[5]
    setUp=fixture.RuntimeTests.setUp
    spawn=fixture.RuntimeTests.spawn
    cast=fixture.RuntimeTests.cast
    persist_hp=fixture.RuntimeTests.persist_hp
    ready=tracking_fixture.WuduDungeonTests.ready
    mark=tracking_fixture.WuduDungeonTests.mark
    def gauge(self,current=0,maximum=3898):self.rt.effect.powers[9]=(current,maximum)
    def gained(self):return [row for event,row in self.events if event=='wudu_soul_recovered']
    def test_expiry_recovers20pct_floor_once_with_original_absolute_wire_and_no_save_write(self):
        self.ready();self.gauge();self.mark();saved=self.path.read_bytes()
        self.clock.advance(9.999);self.assertEqual(self.rt.wudu_tracking.poll(),[])
        self.clock.advance(.001);packets=self.rt.wudu_tracking.poll()
        self.assertEqual([mid(p)for p in packets],[0x162,0xda3])
        self.assertEqual(power_values(packets),[(779,3898)])
        self.assertEqual(self.rt.effect.powers[9],(779,3898))
        self.assertEqual(struct.unpack_from('>QBBBIB',packets[1],12),(ACTOR,1,0,26,1<<9,1))
        self.assertEqual(self.rt.wudu_tracking.poll(),[]);self.assertEqual(len(self.gained()),1)
        self.assertEqual(self.path.read_bytes(),saved)
    def test_reimplant_only_after_real_commit_and_duplicate_flow_does_not_recover_twice(self):
        self.ready();self.gauge();self.mark(1);old=self.rt.wudu_tracking.marks[self.rt.boss['actor']]
        self.clock.advance(8.1);packets=self.mark(2)
        self.assertEqual(self.rt.effect.powers[9],(779,3898));self.assertEqual(len(self.gained()),1)
        self.assertEqual(self.gained()[0]['reason'],'reimplant')
        self.assertIn((779,3898),power_values(packets));self.assertEqual(self.cast(2,17121901),[])
        self.assertGreater(self.rt.wudu_tracking.marks[self.rt.boss['actor']][0],old[0])
        self.clock.advance(1.9);self.rt.wudu_tracking.poll();self.assertEqual(self.rt.effect.powers[9][0],779)
        self.clock.advance(8.1);self.rt.wudu_tracking.poll();self.assertEqual(self.rt.effect.powers[9][0],1558)
    def test_exact_deadline_reimplant_and_poll_order_both_settle_old_mark_once(self):
        self.ready();self.gauge();self.mark(1);self.clock.advance(10)
        self.mark(2);self.assertEqual(self.rt.effect.powers[9][0],779)
        self.rt.wudu_tracking.poll();self.assertEqual(self.rt.effect.powers[9][0],779)
        self.clock.advance(10);self.rt.wudu_tracking.poll()
        self.assertEqual(self.rt.effect.powers[9][0],1558)
        self.mark(3);self.assertEqual(self.rt.effect.powers[9][0],1558)
        self.assertEqual(len(self.gained()),2)
    def test_pruned_selector_does_not_lose_expiry_credit(self):
        self.ready();self.gauge();self.mark();self.clock.advance(10)
        self.assertIsNone(self.rt.wudu_tracking.plan(0,2,0))
        self.assertTrue(self.rt.wudu_tracking.marks)
        self.rt.wudu_tracking.poll();self.assertEqual(self.rt.effect.powers[9][0],779)
    def test_cap_consumes_settlement_and_full_bar_does_not_bank_future_credit(self):
        self.ready();self.gauge(3800);self.mark();self.clock.advance(10)
        self.rt.wudu_tracking.poll();self.assertEqual(self.rt.effect.powers[9][0],3898)
        self.assertEqual(self.gained()[0]['gained'],98);self.assertEqual(self.gained()[0]['requested'],779)
        self.mark(2);self.clock.advance(10);packets=self.rt.wudu_tracking.poll()
        self.assertEqual([mid(p)for p in packets],[0x162]);self.assertEqual(self.gained()[-1]['gained'],0)
        self.gauge();self.rt.wudu_tracking.poll();self.assertEqual(self.rt.effect.powers[9][0],0)
    def test_target_death_at_deadline_and_manual_clear_never_credit(self):
        self.ready();self.gauge();self.mark();self.clock.advance(10);self.persist_hp(0)
        packets=self.rt.wudu_tracking.poll();self.assertEqual([mid(p)for p in packets],[0x162])
        self.assertEqual(self.rt.effect.powers[9][0],0);self.assertFalse(self.gained())
        self.persist_hp(9406);self.mark(2);self.rt._clear_casts()
        self.clock.advance(10);self.rt.wudu_tracking.poll();self.assertEqual(self.rt.effect.powers[9][0],0)
    def test_player_death_at_deadline_never_credits(self):
        self.ready();self.gauge();self.mark();self.clock.advance(10)
        state=copy.deepcopy(self.store.state);state.powers[0]=(0,state.powers[0][1]);self.store._commit(state)
        self.rt.wudu_tracking.poll();self.assertEqual(self.rt.effect.powers[9][0],0);self.assertFalse(self.gained())
    def test_scene_change_or_foreign_owner_discards_pending_credit(self):
        self.ready();self.gauge();self.mark();self.clock.advance(10);self.c.npcs.scene=43
        self.assertEqual(self.rt.wudu_tracking.poll(),[]);self.assertEqual(self.rt.effect.powers[9][0],0)
        self.c.npcs.scene=42;self.mark(2);self.clock.advance(10);self.mall.actor=ACTOR+1
        self.assertEqual(self.rt.wudu_tracking.poll(),[]);self.assertEqual(self.rt.effect.powers[9][0],0)
        self.assertFalse(self.gained())
    def test_missed_reimplant_and_unrelated_skill_do_not_pay_or_extend_mark(self):
        self.ready();self.gauge();self.mark();old=dict(self.rt.wudu_tracking.marks)
        self.cast(2,17106001);self.assertEqual(self.rt.effect.powers[9][0],0)
        self.clock.advance(8.1)
        def miss(spell,caster,target,**kw):
            return quote_player_attack(spell,replace(caster,level=1,stats=replace(caster.stats,hit_rate=0)),target,**kw)
        with patch('random.Random.random',return_value=.999999),patch('native_dungeon_damage.quote_player_attack',side_effect=miss):self.cast(3,17121901)
        self.assertEqual(self.rt.wudu_tracking.marks,old);self.assertEqual(self.rt.effect.powers[9][0],0)
    def test_failed_reimplant_write_cannot_credit_before_commit(self):
        self.ready();self.gauge();self.mark();old=dict(self.rt.wudu_tracking.marks);self.clock.advance(8.1)
        with patch.object(self.store,'_commit',side_effect=OSError('isolated write failure')):
            with self.assertRaises(OSError):self.cast(2,17121901)
        self.assertEqual(self.rt.effect.powers[9][0],0);self.assertEqual(self.rt.wudu_tracking.marks,old)
        self.assertFalse(self.gained());self.clock.advance(1.9);self.rt.wudu_tracking.poll()
        self.assertEqual(self.rt.effect.powers[9][0],779)
    def test_native_packet_failure_preserves_mark_and_resource_for_retry(self):
        self.ready();self.gauge();self.mark();self.clock.advance(10);old=dict(self.rt.wudu_tracking.marks)
        for function in ('build_power_sync','build_buff_remove'):
            with patch('native_wudu_dungeon.'+function,side_effect=ValueError('isolated codec failure')):
                with self.assertRaises(ValueError):self.rt.wudu_tracking.poll()
            self.assertEqual(self.rt.effect.powers[9][0],0);self.assertEqual(self.rt.wudu_tracking.marks,old)
        self.rt.wudu_tracking.poll();self.assertEqual(self.rt.effect.powers[9][0],779)
    def test_current_power_dictionary_is_used_after_profile_replacement(self):
        self.ready();self.gauge();self.mark();old=self.rt.effect.powers
        self.rt.effect.powers={**old,9:(100,2000)};self.clock.advance(10)
        self.rt.wudu_tracking.poll();self.assertEqual(self.rt.effect.powers[9],(500,2000));self.assertEqual(old[9],(0,3898))
    def test_missing_or_invalid_power_never_creates_or_defers_a_grant(self):
        self.ready();self.mark();self.clock.advance(10);self.rt.effect.powers.pop(9,None)
        self.rt.wudu_tracking.poll();self.assertNotIn(9,self.rt.effect.powers)
        self.gauge();self.rt.wudu_tracking.poll();self.assertEqual(self.rt.effect.powers[9][0],0)
        self.mark(2);self.rt.effect.powers[9]=(100,0);self.clock.advance(10)
        self.rt.wudu_tracking.poll();self.assertEqual(self.rt.effect.powers[9],(100,0));self.assertFalse(self.gained())
    def test_real_settlement_and_feique_cost_cycle_allows_third_cast_without_grant(self):
        self.ready();self.gauge(3898);w=WuduAdvanced(ACTOR,clock=self.clock)
        w.bind_power_effect(self.rt.effect);w.bind_feique_planner(self.rt.wudu_tracking.plan)
        def feique(flow):
            raw=fixture.request(17104001,flow)
            blocked=self.rt.preflight(0x172,raw)
            if blocked is not None:return blocked
            return self.rt.accepted(w.handle_entry(17104001,flow,0))
        self.mark(1);feique(2);self.clock.advance(5);feique(3)
        self.assertEqual(self.rt.effect.powers[9][0],0)
        self.clock.advance(5);self.rt.wudu_tracking.poll();self.assertEqual(self.rt.effect.powers[9][0],779)
        self.mark(4);self.clock.advance(8.1);self.mark(5)
        self.assertEqual(self.rt.effect.powers[9][0],1558);self.assertEqual(mid(feique(6)[0]),0x17d)
        self.clock.advance(8.1);self.mark(7);packets=feique(8)
        self.assertTrue(any(mid(p)==0x15f for p in packets));self.assertEqual(self.rt.effect.powers[9][0],388)

if __name__=='__main__':unittest.main()

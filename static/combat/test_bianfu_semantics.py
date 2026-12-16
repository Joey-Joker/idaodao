"""Isolated state/transaction tests; no game, process, socket or real save."""
import copy
from dataclasses import replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import native_wudu_bianfu as b


class BianfuTests(unittest.TestCase):
    def setUp(self):
        self.now=100.0;self.actor=281475032260659
        self.scope=(self.actor,10001,'scene-a',0)
        self.powers={0:(400,1000),1:(70,100),9:(1000,1000)}
        self.shield=b.BianfuShield(self.actor,lambda:self.now)

    def profile(self,variant=0):
        from native_knack_effects import expand_groups
        return dict(id=5,skills=[b.ENTRY],_knack_deco_groups=[variant]if variant else[],
                    deco_ids=expand_groups([variant])if variant else[])

    def apply(self,proposal):
        changes=self.shield.commit(proposal,self.powers)
        self.powers.update(changes)
        return proposal

    def open(self,variant=0,controlled=False):
        return self.apply(self.shield.quote_open(self.scope,1,self.profile(variant),self.powers,controlled=controlled))

    def test_original_entry_resources_are_not_extra_learning(self):
        p=self.profile();old=copy.deepcopy(p);rows=b.entry_resources(p)
        self.assertEqual([r['id']for r in rows],[b.ENTRY,b.CANCEL])
        self.assertEqual([r['cdLength']for r in rows],[23000,0])
        rows[0]['cdLength']=0
        self.assertEqual(b.entry_resources(p)[0]['cdLength'],23000)
        self.assertEqual(p,old)

    def test_other_career_or_unlearned_rejected(self):
        for p in [dict(id=4,skills=[b.ENTRY]),dict(id=5,skills=[])]:
            with self.assertRaises(b.BianfuRejected):b.entry_resources(p)

    def test_quote_is_pure_when_store_write_fails(self):
        before=self.shield.state;old=copy.deepcopy(self.powers)
        plan=self.shield.quote_open(self.scope,1,self.profile(b.WUQU),self.powers)
        # A caller's failed durable write never invokes commit.
        try:raise OSError('simulated full disk')
        except OSError:pass
        self.assertEqual(self.shield.state,before);self.assertEqual(self.powers,old)
        self.assertFalse(self.shield.can_cancel(self.scope))
        self.apply(plan);self.assertTrue(self.shield.can_cancel(self.scope))

    def test_open_retains_base_cooldown_and_has_exact_lifetime(self):
        plan=self.open();self.assertEqual(self.shield.state.until,115)
        self.assertEqual(self.shield.state.cooldown_until,123)
        self.assertEqual(int.from_bytes(plan.packets[0][4:8],'big'),0x161)
        self.assertEqual(self.shield.cooldown_display(),dict(total_ms=0,remaining_ms=0))
        self.assertEqual(self.powers[9],(1000,1000))

    def test_active_before_cd_cancel_and_original_cd_survives(self):
        self.open();self.now=101
        self.apply(self.shield.quote_cancel(self.scope,2,self.powers))
        self.assertFalse(self.shield.can_cancel(self.scope))
        self.assertEqual(self.shield.state.cooldown_until,123)
        self.assertEqual(self.shield.cooldown_display(),dict(total_ms=23000,remaining_ms=22000))
        with self.assertRaisesRegex(b.BianfuRejected,'cooldown'):
            self.shield.quote_open(self.scope,3,self.profile(),self.powers)

    def test_cancel_has_control_intent_but_does_not_fake_wire(self):
        self.open();plan=self.shield.quote_cancel(self.scope,2,self.powers)
        self.assertEqual((plan.control,plan.control_source),('knockdown',b.CANCEL))
        self.assertEqual(len(plan.packets),1)
        self.assertEqual(int.from_bytes(plan.packets[0][4:8],'big'),0x162)
        self.assertIn('original_knockdown_animation_wire_unverified',plan.unresolved)

    def test_wuqu_active_cancel_restores_only_maximum_based_35pct(self):
        self.open(b.WUQU);self.powers[9]=(100,1000)
        self.apply(self.shield.quote_cancel(self.scope,2,self.powers))
        self.assertEqual(self.powers[9],(450,1000))

    def test_wuqu_cap_and_integer_rounding(self):
        self.powers[9]=(1000,1001);self.open(b.WUQU)
        self.apply(self.shield.quote_cancel(self.scope,2,self.powers))
        self.assertEqual(self.powers[9],(1001,1001))

    def test_base_cancel_never_restores_resource(self):
        self.open();self.powers[9]=(100,1000)
        self.apply(self.shield.quote_cancel(self.scope,2,self.powers))
        self.assertEqual(self.powers[9],(100,1000))

    def test_duplicate_cancel_cannot_refund_twice(self):
        self.open(b.WUQU);self.powers[9]=(100,1000)
        plan=self.shield.quote_cancel(self.scope,2,self.powers);self.apply(plan)
        for method in [lambda:self.shield.quote_cancel(self.scope,2,self.powers),
                       lambda:self.shield.commit(plan,self.powers)]:
            with self.assertRaises(b.BianfuRejected):method()
        self.assertEqual(self.powers[9],(450,1000))

    def test_exact_15_seconds_expires_without_control_or_refund(self):
        self.open(b.WUQU);self.powers[9]=(100,1000);self.now=115
        self.assertFalse(self.shield.can_cancel(self.scope))
        with self.assertRaises(b.BianfuRejected):self.shield.quote_cancel(self.scope,2,self.powers)
        plan=self.shield.quote_expire();self.assertEqual(plan.control,'');self.apply(plan)
        self.assertEqual(self.powers[9],(100,1000));self.assertIsNone(self.shield.quote_expire())

    def test_clear_causes_never_refund_or_launch_enemies(self):
        for cause in ('scene_changed','role_changed','dead','knack_changed','logout'):
            with self.subTest(cause=cause):
                self.setUp();self.open(b.WUQU);self.powers[9]=(100,1000)
                plan=self.shield.quote_clear(cause)
                self.assertEqual(plan.control,'');self.assertEqual(plan.changes,())
                self.apply(plan);self.assertEqual(self.powers[9],(100,1000))

    def test_damage_absorption_debits_pool_but_caller_owns_hp(self):
        self.open();plan=self.shield.quote_damage(self.scope,'npc:1',70,self.powers)
        self.assertEqual((plan.absorbed,plan.damage_remaining),(70,0))
        self.apply(plan);self.assertEqual(self.powers[9],(900,1000))
        self.assertEqual(self.powers[0],(400,1000))

    def test_damage_over_capacity_exhausts_shield_once(self):
        self.open();self.powers[9]=(100,1000)
        plan=self.shield.quote_damage(self.scope,'npc:1',100,self.powers)
        self.assertEqual((plan.absorbed,plan.damage_remaining,plan.kind),(70,30,'broken'))
        self.apply(plan);self.assertEqual(self.powers[9],(0,1000))
        next_plan=self.shield.quote_damage(self.scope,'npc:2',100,self.powers)
        self.assertEqual((next_plan.absorbed,next_plan.damage_remaining),(0,100))

    def test_small_fractional_residue_is_not_infinite_shield(self):
        self.open();self.powers[9]=(1,1000)
        plan=self.shield.quote_damage(self.scope,'npc:1',1,self.powers)
        self.assertEqual((plan.absorbed,plan.damage_remaining),(0,1));self.apply(plan)
        self.assertEqual(self.powers[9],(0,1000));self.assertFalse(self.shield.can_cancel(self.scope))

    def test_wuqu_broken_is_knockup_not_proactive_refund(self):
        self.open(b.WUQU);self.powers[9]=(10,1000)
        plan=self.shield.quote_damage(self.scope,'npc:1',100,self.powers)
        self.assertEqual(plan.control,'knockup');self.apply(plan)
        self.assertEqual(self.powers[9],(0,1000))

    def test_zero_damage_does_not_break_an_empty_shield(self):
        self.powers[9]=(0,1000);self.open(b.WUQU)
        plan=self.shield.quote_damage(self.scope,'npc:1',0,self.powers)
        self.apply(plan);self.assertTrue(self.shield.can_cancel(self.scope))
        self.assertEqual(plan.control,'')

    def test_expired_incoming_attack_does_not_absorb_or_knock_up(self):
        self.open(b.WUQU);self.now=115
        plan=self.shield.quote_damage(self.scope,'npc:1',100,self.powers)
        self.assertEqual((plan.absorbed,plan.damage_remaining,plan.control),(0,100,''))
        self.apply(plan);self.assertFalse(self.shield.can_cancel(self.scope))

    def test_foreign_scope_cannot_cancel_or_use_shield(self):
        self.open();other=(self.actor,10002,'scene-b',0)
        with self.assertRaises(b.BianfuRejected):self.shield.quote_cancel(other,2,self.powers)
        plan=self.shield.quote_damage(other,'other:1',100,self.powers)
        self.assertEqual((plan.absorbed,plan.damage_remaining),(0,100))
        self.assertTrue(self.shield.can_cancel(self.scope))

    def test_power_or_state_race_rejects_commit(self):
        self.open();plan=self.shield.quote_cancel(self.scope,2,self.powers)
        self.powers[9]=(990,1000)
        with self.assertRaisesRegex(b.BianfuRejected,'power_changed'):self.shield.commit(plan,self.powers)
        self.powers[9]=(1000,1000)
        hit=self.shield.quote_damage(self.scope,'npc:1',70,self.powers);self.apply(hit)
        with self.assertRaisesRegex(b.BianfuRejected,'stale'):self.shield.commit(plan,self.powers)

    def test_incoming_hp_expected_cas_before_quote_and_commit(self):
        self.open()
        with self.assertRaisesRegex(b.BianfuRejected,'hp_changed_before_quote'):
            self.shield.quote_damage(self.scope,'npc:1',70,self.powers,expected_hp=(399,1000))
        plan=self.shield.quote_damage(self.scope,'npc:1',70,self.powers,expected_hp=(400,1000))
        self.assertEqual(plan.expected_hp,(400,1000));self.shield.validate(plan,self.powers)
        self.powers[0]=(399,1000)
        with self.assertRaisesRegex(b.BianfuRejected,'power_changed'):
            self.shield.validate(plan,self.powers)

    def test_pipeline_commit_uses_retained_before_store_snapshot(self):
        self.open();before=copy.deepcopy(self.powers)
        plan=self.shield.quote_damage(self.scope,'npc:1',800,before,expected_hp=before[0])
        self.shield.validate(plan,before)
        # Simulated single Store write; effect-handler snapshot is unchanged.
        durable_hp=(max(0,before[0][0]-plan.damage_remaining),before[0][1])
        changes=self.shield.commit(plan,before)
        self.assertEqual(durable_hp,(300,1000));self.assertEqual(changes[9],(0,1000))
        self.assertEqual(self.powers,before)

    def test_pojun_periodic_heal_cannot_resurrect(self):
        self.open(b.POJUN);self.powers[0]=(0,1000)
        with self.assertRaisesRegex(b.BianfuRejected,'dead_player'):
            self.shield.quote_drain(self.scope,'tick:1',100,self.powers)

    def test_foreign_plan_cannot_be_committed(self):
        other=b.BianfuShield(self.actor,lambda:self.now)
        plan=other.quote_open(self.scope,1,self.profile(),self.powers)
        with self.assertRaisesRegex(b.BianfuRejected,'foreign'):self.shield.commit(plan,self.powers)

    def test_conflicting_or_uncommitted_variants_rejected(self):
        p=self.profile(b.WUQU);p['deco_ids']=[]
        with self.assertRaises(b.BianfuRejected):self.shield.quote_open(self.scope,1,p,self.powers)
        p=self.profile();p['_knack_deco_groups']=[b.WUQU,b.QISHA]
        with self.assertRaises(b.BianfuRejected):self.shield.quote_open(self.scope,1,p,self.powers)

    def test_qisha_reduces_cd_only_when_not_controlled(self):
        self.open(b.QISHA);self.assertEqual(self.shield.state.cooldown_until,118)
        self.setUp();self.open(b.QISHA,controlled=True)
        self.assertEqual(self.shield.state.cooldown_until,123)

    def test_native_recovery_suppressed_only_during_owned_live_shield(self):
        self.assertFalse(self.shield.suppresses_time_recovery(self.scope));self.open()
        self.assertTrue(self.shield.suppresses_time_recovery(self.scope))
        self.now=115;self.assertFalse(self.shield.suppresses_time_recovery(self.scope))

    def test_pojun_has_no_automatic_guessed_drain(self):
        plan=self.open(b.POJUN);self.now=114
        self.assertEqual(self.powers[9],(1000,1000));self.assertIsNone(self.shield.quote_expire())
        self.assertIn('original_pojun_spend_rate_replaced_by_approved_local_policy',plan.unresolved)

    def test_pojun_trusted_drain_accumulates_each_10pct_threshold(self):
        self.open(b.POJUN)
        self.apply(self.shield.quote_drain(self.scope,'tick:1',60,self.powers))
        self.assertEqual(self.powers[0],(400,1000))
        self.apply(self.shield.quote_drain(self.scope,'tick:2',150,self.powers))
        self.assertEqual(self.powers[0],(440,1000));self.assertEqual(self.powers[9],(790,1000))

    def test_new_shield_never_reuses_old_instance(self):
        self.open();old=self.shield.state.instance
        self.now=115;self.apply(self.shield.quote_expire());self.now=123
        self.apply(self.shield.quote_open(self.scope,2,self.profile(),self.powers))
        self.assertGreater(self.shield.state.instance,old)

    def test_new_scene_can_reuse_native_cast_flow_without_clearing_old_replay_guards(self):
        self.open();old_instance=self.shield.state.instance
        self.apply(self.shield.quote_clear('scene_changed'));self.now=124
        new_scope=(self.actor,10002,'scene-b',0)
        plan=self.shield.quote_open(new_scope,1,self.profile(),self.powers)
        self.apply(plan);self.assertTrue(self.shield.can_cancel(new_scope))
        self.assertGreater(self.shield.state.instance,old_instance)
        with self.assertRaisesRegex(b.BianfuRejected,'duplicate'):
            self.shield.quote_cancel(self.scope,1,self.powers)

    def test_invalid_flow_or_numeric_values_do_not_change_state(self):
        original=self.shield.state
        for flow in (-1,65536,True):
            with self.assertRaises(ValueError):self.shield.quote_open(self.scope,flow,self.profile(),self.powers)
        self.assertEqual(self.shield.state,original)
        self.open()
        for damage in (-1,True,float('nan')):
            with self.assertRaises(ValueError):self.shield.quote_damage(self.scope,'bad',damage,self.powers)


if __name__=='__main__':unittest.main(verbosity=2)

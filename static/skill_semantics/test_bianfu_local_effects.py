"""Human-approved local support rules, pure proposals and Store retry proof."""
from pathlib import Path
import copy
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import native_wudu_bianfu as shield
import native_bianfu_effects as effects


class LocalBianfuEffectsTests(unittest.TestCase):
    def setUp(self):
        self.now=100.;self.actor=281475032260659;self.scope=(self.actor,10001,'scene',0)
        self.controller=shield.BianfuShield(self.actor,lambda:self.now)
        self.powers={0:(400,1000),1:(100,100),9:(1000,1000)}

    def profile(self,variant):
        from native_knack_effects import expand_groups
        return dict(id=5,skills=[shield.ENTRY],_knack_deco_groups=[variant],deco_ids=expand_groups([variant]))

    def commit(self,proposal):
        self.powers.update(self.controller.commit(proposal,self.powers));return proposal

    def open(self,variant=shield.POJUN):
        return self.commit(self.controller.quote_open(self.scope,1,self.profile(variant),self.powers))

    def test_policy_separates_native_source_and_local_relationships(self):
        p=effects.policy();json.dumps(p)
        self.assertEqual(p['original']['qisha_speed_buff'],171214)
        self.assertEqual(p['original']['qisha_speed_operation'],['SpeedWalk','Mul','0.5'])
        self.assertEqual(p['original']['pojun_text_interval_seconds'],1)
        self.assertEqual(p['local']['pojun_spend_percent_of_opening_maximum_per_tick'],2)
        self.assertFalse(p['native_control_animation_verified'])

    def test_qisha_has_exact_native_speed_id_and_explicit_local_five_seconds(self):
        plan=self.open(shield.QISHA);before=self.controller.state
        bundle=effects.effects_for_transition(plan);json.dumps(bundle)
        self.assertEqual(bundle['native_buffs'][0]['buff'],171214)
        self.assertEqual(bundle['native_buffs'][0]['lifetime_ms'],5000)
        self.assertEqual(bundle['speed'][0]['multiplier'],1.5)
        self.assertEqual(bundle['speed'][0]['until'],105.)
        self.assertEqual(bundle['threat'][0]['multiplier'],.5)
        self.assertEqual(bundle['threat'][0]['radius_cm'],2000)
        self.assertEqual(self.controller.state,before)

    def test_pojun_native_recovery_marker_is_not_a_guessed_id(self):
        bundle=effects.effects_for_transition(self.open())
        self.assertEqual(bundle['native_buffs'][0]['buff'],171091)
        self.assertEqual(bundle['native_buffs'][0]['lifetime_ms'],15000)
        self.assertEqual(bundle['controls'],[])

    def test_cancel_control_has_server_lock_without_claiming_bind_as_knockdown(self):
        self.open(shield.WUQU);self.now=101
        plan=self.controller.quote_cancel(self.scope,2,self.powers)
        row=effects.effects_for_transition(plan)['controls'][0]
        self.assertEqual((row['kind'],row['radius_cm'],row['until']),('knockdown',500,103))
        self.assertEqual(row['source_skill'],shield.CANCEL)
        self.assertTrue(row['action_lock']);self.assertTrue(row['npc_stop'])
        self.assertIsNone(row['native_control_buff']);self.assertFalse(row['native_animation_verified'])

    def test_wuqu_break_control_differs_from_proactive_cancel(self):
        self.powers[9]=(10,1000);self.open(shield.WUQU)
        plan=self.controller.quote_damage(self.scope,'hit',100,self.powers)
        row=effects.effects_for_transition(plan)['controls'][0]
        self.assertEqual(row['kind'],'knockup');self.assertEqual(row['seconds'],2)
        self.assertEqual(plan.power_changes()[9],(0,1000))

    def test_no_tick_before_one_second_and_each_tick_is_two_percent(self):
        self.open();self.now=100.999
        self.assertIsNone(self.controller.quote_periodic(self.scope,self.powers))
        self.now=101
        plan=self.controller.quote_periodic(self.scope,self.powers)
        self.assertEqual(plan.power_changes()[9],(980,1000))
        self.commit(plan);self.assertEqual(self.controller.state.next_drain_at,102)
        self.assertIsNone(self.controller.quote_periodic(self.scope,self.powers))

    def test_five_ticks_pay_one_two_percent_hp_threshold(self):
        self.open()
        for i in range(1,6):
            self.now=100+i;self.commit(self.controller.quote_periodic(self.scope,self.powers))
        self.assertEqual(self.powers[9],(900,1000));self.assertEqual(self.powers[0],(420,1000))
        self.assertEqual(self.controller.state.healed_steps,1)

    def test_missed_elapsed_ticks_are_discarded_instead_of_burst_healing(self):
        self.open();self.now=114.5
        self.commit(self.controller.quote_periodic(self.scope,self.powers))
        self.assertEqual(self.powers[9],(980,1000));self.assertEqual(self.powers[0],(400,1000))
        self.assertEqual(self.controller.state.next_drain_at,115.5)
        self.assertIsNone(self.controller.quote_periodic(self.scope,self.powers))
        self.now=115.5;self.assertIsNone(self.controller.quote_periodic(self.scope,self.powers))

    def test_zero_start_resource_generates_no_heal_and_removes_empty_shield(self):
        self.powers[9]=(0,1000);self.open();self.now=101
        plan=self.controller.quote_periodic(self.scope,self.powers)
        self.assertEqual(plan.power_changes(),{});self.commit(plan)
        self.assertEqual(self.powers[0],(400,1000));self.assertEqual(self.powers[9],(0,1000))
        self.assertFalse(self.controller.can_cancel(self.scope))
        self.assertEqual(effects.effects_for_transition(plan)['remove_native_buffs'][0]['buff'],171091)

    def test_zero_hp_does_not_drain_or_resurrect(self):
        self.open();self.powers[0]=(0,1000);self.now=101
        plan=self.controller.quote_periodic(self.scope,self.powers)
        self.assertEqual(plan.kind,'dead');self.assertEqual(plan.changes,())
        self.commit(plan);self.assertEqual(self.powers[0],(0,1000));self.assertEqual(self.powers[9],(1000,1000))

    def test_io_failure_keeps_due_time_and_resources_then_identical_tick_retry(self):
        self.open();self.now=104
        before=copy.deepcopy(self.powers);state=self.controller.state
        plan=self.controller.quote_periodic(self.scope,self.powers)
        try:raise OSError('temporary Store failure')
        except OSError:pass
        self.assertEqual(self.controller.state,state);self.assertEqual(self.powers,before)
        retry=self.controller.quote_periodic(self.scope,self.powers)
        self.assertEqual(retry.key,plan.key);self.assertEqual(retry.power_changes(),plan.power_changes())
        self.commit(retry)
        with self.assertRaises(ValueError):self.controller.commit(plan,before)
        self.assertIsNone(self.controller.quote_periodic(self.scope,self.powers))

    def test_real_store_failed_fifth_tick_changes_neither_hp_nor_pool_then_retries_once(self):
        from native_purchase_store import PurchaseStore
        self.open()
        for i in range(1,5):
            self.now=100+i;self.commit(self.controller.quote_periodic(self.scope,self.powers))
        self.now=105;old=self.controller.state;old_powers=copy.deepcopy(self.powers)
        proposal=self.controller.quote_periodic(self.scope,self.powers)
        self.assertEqual(proposal.power_changes()[0],(420,1000))
        with tempfile.TemporaryDirectory()as folder:
            store=PurchaseStore(Path(folder)/'pojun.role.json',self.actor,{},
                                initial_powers={i:self.powers[i]for i in(0,1)})
            store._commit(store.state);saved=store.path.read_bytes()
            proposed=copy.deepcopy(store.state);proposed.powers[0]=proposal.power_changes()[0]
            self.controller.validate(proposal,self.powers)
            with patch('native_purchase_store.os.replace',side_effect=OSError('tick Store disk full')):
                with self.assertRaises(OSError):store._commit(proposed)
            self.assertEqual(store.path.read_bytes(),saved);self.assertEqual(store.state.powers[0],(400,1000))
            self.assertEqual(self.controller.state,old);self.assertEqual(self.powers,old_powers)
            retry=self.controller.quote_periodic(self.scope,self.powers)
            store._commit(proposed);self.commit(retry)
            self.assertEqual(store.state.powers[0],(420,1000));self.assertEqual(self.powers[9],(900,1000))
            with self.assertRaises(ValueError):self.controller.commit(proposal,old_powers)

    def test_tick_caps_hp_and_spend_and_breaks_at_resource_zero(self):
        self.powers[0]=(999,1000);self.open()
        for i in range(1,6):
            self.now=100+i;self.commit(self.controller.quote_periodic(self.scope,self.powers))
        self.assertEqual(self.powers[0],(1000,1000))
        self.powers[9]=(1,1000);self.now=106
        plan=self.controller.quote_periodic(self.scope,self.powers);self.commit(plan)
        self.assertEqual(self.powers[9],(0,1000));self.assertFalse(self.controller.can_cancel(self.scope))

    def test_cancellation_or_expiry_stops_drain_without_future_reward(self):
        self.open();self.now=101
        self.commit(self.controller.quote_cancel(self.scope,2,self.powers));self.now=102
        self.assertIsNone(self.controller.quote_periodic(self.scope,self.powers))
        self.assertEqual(self.powers[9],(1000,1000));self.assertEqual(self.powers[0],(400,1000))

    def test_tick_foreign_scope_or_changed_hp_cannot_apply(self):
        self.open();self.now=101
        self.assertIsNone(self.controller.quote_periodic((self.actor,10001,'other',0),self.powers))
        with self.assertRaisesRegex(ValueError,'hp_changed'):
            self.controller.quote_periodic(self.scope,self.powers,expected_hp=(399,1000))

    def test_cleanup_removes_only_owned_support_even_after_shield_has_closed(self):
        self.open(shield.QISHA);self.now=101
        self.commit(self.controller.quote_cancel(self.scope,2,self.powers))
        self.assertFalse(self.controller.can_cancel(self.scope))
        bundle=effects.cleanup_effects(self.scope,self.now,'knack_changed')
        self.assertEqual({r['buff']for r in bundle['remove_native_buffs']},{171091,171214})
        self.assertTrue(all(r['owned_only']for r in bundle['remove_native_buffs']))
        self.assertEqual(bundle['remove_speed'][0]['buff'],171214)
        self.assertEqual(bundle['controls'],[])


if __name__=='__main__':unittest.main(verbosity=2)

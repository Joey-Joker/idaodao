"""Settled-player hit counting and the LOCAL 63404 fifth-stage damage lease."""
import copy
import unittest

from native_career_mechanic_state import NAMESPACE
from native_player_combat_transfer import Ack, Binding, Request
from native_knack_effects import expand_groups
import native_wanxiang_mechanics as mechanics
import native_wanxiang_player_guard as guard


ACTOR = 281475032260659
SCOPE = (ACTOR, 10001, 'wanxiang-pvp', 0)
GUARD_RECEIPT = 'paid-wanxiang-guard-63404'


class WanxiangPlayerGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from career_profiles import load_profiles
        cls.base = load_profiles(130)[13]

    def setUp(self):
        self.profile = copy.deepcopy(self.base)
        self.profile['_description_semantics_enabled'] = True
        self.profile['_knack_deco_groups'] = [guard.POJUN]
        self.profile['deco_ids'] = expand_groups([guard.POJUN])
        self.state = {NAMESPACE: {}}
        self.context = dict(scope=SCOPE, powers={0: (800, 1000), 9: (50, 100), 10: (0, 4)},
            now=100.0, root=guard.GUARD, flow=42, generation=3, ordinal=5,
            event_id=GUARD_RECEIPT, guard_fifth_stage=True, target=0)

    def outcome(self, actor, entry, *, hit=True, receipt=GUARD_RECEIPT, flow=42):
        source = Binding(ACTOR, 'source-lease', 'source-nonce', SCOPE, 3, 'source-binding')
        target_scope = (actor, *SCOPE[1:])
        target = Binding(actor, f'lease-{actor}', f'nonce-{actor}', target_scope, entry, f'binding-{actor}')
        token = f'request-{actor}-{entry}'
        request = Request(token, f'wanxiang-guard:{flow}:{actor}', source, target,
            {'wanxiang_guard_receipt': receipt}, 99.0, 101.0)
        plan = dict(caster=ACTOR, target=actor, skill_id=guard.GUARD,
            hits=[dict(hit=hit)], damage=100 if hit else 0)
        quotation = dict(request=token, source=vars(source), target=vars(target))
        ack = Ack(True, dict(hit=hit, plan=plan, quotation=quotation))
        return request, ack

    def test_local_hit_scaling_and_caps(self):
        self.assertEqual([guard.counter_multiplier(n) for n in (0, 1, 2, 6, 64)],
            [1, 1, 1.1, 1.5, 1.5])
        self.assertEqual([guard.fifth_multiplier(n) for n in (0, 1, 2, 3, 4, 64)],
            [1, 1, 1.1, 1.2, 1.275, 1.275])
        for invalid in (-1, 65, True, 1.5):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                guard.counter_multiplier(invalid)

    def test_fifth_buff_uses_distinct_accepted_player_hits_and_applies_to_later_damage(self):
        outcomes = (self.outcome(ACTOR + 1, 7), self.outcome(ACTOR + 2, 9),
                    self.outcome(ACTOR + 1, 7))
        plan = guard.fifth_stage_buff(self.profile, self.state, self.context, outcomes,
            guard_receipt=GUARD_RECEIPT)
        self.assertEqual(plan.after_namespace and plan.handled,
            ('guard.pojun_fifth_player_damage', 'wanxiang_guard_pojun_damage'))
        installed = plan.install(self.state)
        status = installed[NAMESPACE]['13']['statuses'][guard.BUFF]
        self.assertEqual((status['multiplier'], status['player_hits'], status['until']), (1.1, 2, 115.0))

        before = mechanics.evaluate('before_damage', self.profile, installed,
            dict(self.context, root=mechanics.POJUN, guard_fifth_stage=False, ordinal=1, event_id='next-hit'))
        self.assertEqual(before.modifiers['damage_multiplier'], 1.1)
        expired = mechanics.evaluate('before_damage', self.profile, installed,
            dict(self.context, now=115.0, root=mechanics.POJUN, guard_fifth_stage=False,
                 ordinal=1, event_id='expired-hit'))
        self.assertNotIn('damage_multiplier', expired.modifiers)

    def test_miss_single_target_and_wrong_receipt_do_not_grant_buff(self):
        self.assertIsNone(guard.fifth_stage_buff(self.profile, self.state, self.context,
            (self.outcome(ACTOR + 1, 7, hit=False),), guard_receipt=GUARD_RECEIPT))
        self.assertIsNone(guard.fifth_stage_buff(self.profile, self.state, self.context,
            (self.outcome(ACTOR + 1, 7),), guard_receipt=GUARD_RECEIPT))
        with self.assertRaises(ValueError):
            guard.fifth_stage_buff(self.profile, self.state, self.context,
                (self.outcome(ACTOR + 1, 7, receipt='different-guard'),), guard_receipt=GUARD_RECEIPT)

    def test_rejected_duplicate_identity_or_tampered_ack_is_not_counted(self):
        request, accepted = self.outcome(ACTOR + 1, 7)
        rejected = Ack(False, {})
        self.assertEqual(guard.settled_player_hits(((request, rejected),),
            owner_scope=SCOPE, guard_receipt=GUARD_RECEIPT), frozenset())
        self.assertEqual(len(guard.settled_player_hits(((request, accepted), (request, accepted)),
            owner_scope=SCOPE, guard_receipt=GUARD_RECEIPT)), 1)
        same_player_new_entry = self.outcome(ACTOR + 1, 8)
        self.assertEqual(len(guard.settled_player_hits(((request, accepted), same_player_new_entry),
            owner_scope=SCOPE, guard_receipt=GUARD_RECEIPT)), 1)
        tampered = Ack(True, dict(accepted.value, hit=False))
        with self.assertRaises(ValueError):
            guard.settled_player_hits(((request, tampered),),
                owner_scope=SCOPE, guard_receipt=GUARD_RECEIPT)

    def test_profile_or_fifth_stage_gate_is_required(self):
        profile = copy.deepcopy(self.profile)
        profile['_knack_deco_groups'] = []
        self.assertIsNone(guard.fifth_stage_buff(profile, self.state, self.context,
            (self.outcome(ACTOR + 1, 7), self.outcome(ACTOR + 2, 9)),
            guard_receipt=GUARD_RECEIPT))
        with self.assertRaises(ValueError):
            guard.fifth_stage_buff(self.profile, self.state,
                dict(self.context, guard_fifth_stage=False),
                (self.outcome(ACTOR + 1, 7), self.outcome(ACTOR + 2, 9)),
                guard_receipt=GUARD_RECEIPT)


if __name__ == '__main__':
    unittest.main(verbosity=2)

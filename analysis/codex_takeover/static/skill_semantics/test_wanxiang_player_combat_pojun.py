"""Focused transaction tests for Wanxiang Pojun PvP scaling."""
import unittest
import copy
from types import SimpleNamespace

from native_career_mechanic_state import NAMESPACE
from native_player_combat_transfer import Ack, Binding, Request
import native_wanxiang_player_guard as guard
import native_player_combat_wanxiang_pojun as pojun


ACTOR = 281475032260659
SCOPE = (ACTOR, 10001, 'wanxiang-pvp', 0)
GUARD_RECEIPT = 'paid-wanxiang-guard'
WAVE = 'wanxiang-guard-wave-1'
FIFTH_SKILL = 11160201


class TransferOwner:
    def __init__(self):
        self.jobs = {}
        self.checked = []

    def _check(self, job):
        if (self.jobs.get(job.request.token) is not job or type(job.ack.accepted) is not bool
            or type(job.ack.value) is not dict):
            raise ValueError('invalid settled transfer')
        self.checked.append(job.request.token)


class WanxiangPojunPlayerCombatTests(unittest.TestCase):
    def setUp(self):
        self.source_binding = Binding(ACTOR, 'source-lease', 'source-nonce', SCOPE, 3, 'source-binding')
        transfers = TransferOwner()
        self.owner = SimpleNamespace(tx=SimpleNamespace(binding=self.source_binding),
            manager=SimpleNamespace(transfers=transfers))

    def outcome(self, actor, entry=3, *, hit=True, wave=WAVE, receipt=GUARD_RECEIPT,
                stage='apply', skill_id=pojun.LEAF, flow=42, generation=3, ordinal=1):
        target_scope = (actor, SCOPE[1], f'target-scene-{actor}', SCOPE[3])
        target = Binding(actor, f'lease-{actor}', f'nonce-{actor}', target_scope, entry, f'binding-{actor}-{entry}')
        token = f'request-{actor}-{entry}'
        key = f'{pojun.KEY}{wave}:apply:{actor}'
        source = dict(facts=dict(root=pojun.ROOT, phase=skill_id, target=actor,
                flow=flow, generation=generation, ordinal=ordinal,
                wanxiang_guard_receipt=receipt, wanxiang_wave_id=wave),
            career=dict(damage_factor=1.0))
        request = Request(token, key, self.source_binding, target,
            {'relation': f'relation-{actor}', 'source': source,
             'wanxiang_guard_receipt': receipt, 'wanxiang_wave_id': wave,
             'wanxiang_player_stage': stage}, 99.0, 101.0)
        plan = dict(caster=ACTOR, target=actor, skill_id=skill_id,
            hits=[dict(hit=hit)], damage=100 if hit else 0)
        quotation = dict(request=token, relation=f'relation-{actor}',
            source=vars(self.source_binding), target=vars(target))
        ack = Ack(True, dict(hit=hit, plan=plan, quotation=quotation))
        return request, ack

    def register_settled(self, outcomes, *, status='settled', committed=True):
        transfers = self.owner.manager.transfers
        for request, ack in outcomes:
            transfers.jobs[request.token] = SimpleNamespace(request=request, ack=ack,
                status=status, target_committed=committed)

    def test_only_owner_validated_distinct_actual_hit_acks_count(self):
        first = self.outcome(ACTOR + 1, 7)
        second = self.outcome(ACTOR + 2, 9)
        same_player_new_entry = self.outcome(ACTOR + 1, 8)
        miss = self.outcome(ACTOR + 3, hit=False)
        outcomes = (first, second, same_player_new_entry, miss)
        self.register_settled(outcomes)
        hits = pojun.settled_player_hits(self.owner, outcomes, owner_scope=SCOPE,
            guard_receipt=GUARD_RECEIPT, wave_id=WAVE)
        self.assertEqual(hits, frozenset((ACTOR + 1, ACTOR + 2)))
        self.assertEqual(len(self.owner.manager.transfers.checked), 4)

    def test_uncommitted_or_pending_transfer_is_not_a_settled_hit(self):
        outcome = self.outcome(ACTOR + 1)
        for status, committed in (('acknowledged', True), ('settled', False)):
            self.register_settled((outcome,), status=status, committed=committed)
            with self.subTest(status=status, committed=committed), self.assertRaises(ValueError):
                pojun.settled_player_hits(self.owner, (outcome,), owner_scope=SCOPE,
                    guard_receipt=GUARD_RECEIPT, wave_id=WAVE)
            self.owner.manager.transfers.jobs.clear()

    def test_source_scaling_uses_actual_cohort_and_caps(self):
        base = self.outcome(ACTOR + 1)[0].payload['source']
        three = pojun.scaled_source(base, (ACTOR + 1, ACTOR + 2, ACTOR + 3),
            target=ACTOR + 1, guard_receipt=GUARD_RECEIPT, wave_id=WAVE)
        self.assertEqual(three['career']['damage_factor'], 1.2)
        self.assertEqual((three['facts']['target_count'], three['facts']['target_player_count']), (3, 3))
        many = pojun.scaled_source(base, tuple(range(ACTOR + 1, ACTOR + 8)),
            target=ACTOR + 1, guard_receipt=GUARD_RECEIPT, wave_id=WAVE)
        self.assertEqual(many['career']['damage_factor'], 1.5)
        self.assertEqual(base['career']['damage_factor'], 1.0)

    def test_settled_rejection_without_target_commit_does_not_count(self):
        request, _ = self.outcome(ACTOR + 1)
        outcome = (request, Ack(False, {}))
        self.register_settled((outcome,), committed=False)
        self.assertEqual(pojun.settled_player_hits(self.owner, (outcome,), owner_scope=SCOPE,
            guard_receipt=GUARD_RECEIPT, wave_id=WAVE), frozenset())

    def test_wrong_wave_stage_receipt_and_tampered_ack_are_rejected(self):
        for kwargs in ({'wave': 'other-wave'}, {'receipt': 'other-guard'}, {'stage': 'probe'}):
            request, ack = self.outcome(ACTOR + 1, **kwargs)
            self.register_settled(((request, ack),))
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                pojun.settled_player_hits(self.owner, ((request, ack),), owner_scope=SCOPE,
                    guard_receipt=GUARD_RECEIPT, wave_id=WAVE)
            self.owner.manager.transfers.jobs.clear()

        request, ack = self.outcome(ACTOR + 1)
        tampered = Ack(True, dict(ack.value, hit=False))
        self.register_settled(((request, ack),))
        with self.assertRaises(ValueError):
            pojun.settled_player_hits(self.owner, ((request, tampered),), owner_scope=SCOPE,
                guard_receipt=GUARD_RECEIPT, wave_id=WAVE)

    def test_scaled_source_rejects_double_apply_and_noncohort_target(self):
        base = self.outcome(ACTOR + 1)[0].payload['source']
        scaled = pojun.scaled_source(base, (ACTOR + 1, ACTOR + 2), target=ACTOR + 1,
            guard_receipt=GUARD_RECEIPT, wave_id=WAVE)
        with self.assertRaises(ValueError):
            pojun.scaled_source(scaled, (ACTOR + 1, ACTOR + 2), target=ACTOR + 1,
                guard_receipt=GUARD_RECEIPT, wave_id=WAVE)
        with self.assertRaises(ValueError):
            pojun.scaled_source(base, (ACTOR + 1, ACTOR + 2), target=ACTOR + 3,
                guard_receipt=GUARD_RECEIPT, wave_id=WAVE)

    def test_fifth_stage_buff_requires_a_completed_multi_player_hit_wave(self):
        from career_profiles import load_profiles
        profile = copy.deepcopy(load_profiles(130)[13])
        profile['_description_semantics_enabled'] = True
        profile['_knack_deco_groups'] = [guard.POJUN]
        context = dict(scope=SCOPE, powers={0: (800, 1000), 9: (50, 100), 10: (0, 4)},
            now=100.0, root=guard.GUARD, flow=42, generation=3, ordinal=5,
            event_id=GUARD_RECEIPT, guard_fifth_stage=True, target=0)
        state = {NAMESPACE: {}}
        for wrong in ({'skill_id': pojun.LEAF}, {'flow': 43}, {'generation': 4}, {'ordinal': 1}):
            args = dict(skill_id=FIFTH_SKILL, ordinal=5)
            args.update(wrong)
            outcome = self.outcome(ACTOR + 1, **args)
            self.register_settled((outcome,))
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                pojun.fifth_stage_buff_plan(profile, state, context, self.owner,
                    (outcome,), guard_receipt=GUARD_RECEIPT, wave_id=WAVE, skill_id=FIFTH_SKILL)
            self.assertEqual(state, {NAMESPACE: {}})
            self.owner.manager.transfers.jobs.clear()
        outcomes = (self.outcome(ACTOR + 1, 7, skill_id=FIFTH_SKILL, ordinal=5),
                    self.outcome(ACTOR + 2, 9, skill_id=FIFTH_SKILL, ordinal=5))
        self.register_settled(outcomes)
        with self.assertRaises(ValueError):
            pojun.fifth_stage_buff_plan(profile, state, dict(context, ordinal=1), self.owner,
                outcomes, guard_receipt=GUARD_RECEIPT, wave_id=WAVE, skill_id=FIFTH_SKILL)
        plan = pojun.fifth_stage_buff_plan(profile, state, context, self.owner,
            outcomes, guard_receipt=GUARD_RECEIPT, wave_id=WAVE, skill_id=FIFTH_SKILL)
        self.assertEqual(plan.after_namespace and plan.handled,
            ('guard.pojun_fifth_player_damage', 'wanxiang_guard_pojun_damage'))
        installed = plan.install(state)
        status = installed[NAMESPACE]['13']['statuses'][guard.BUFF]
        self.assertEqual((status['multiplier'], status['player_hits'], status['until']), (1.1, 2, 115.0))


if __name__ == '__main__':
    unittest.main(verbosity=2)

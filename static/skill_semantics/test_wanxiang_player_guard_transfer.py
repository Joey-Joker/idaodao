"""万象回执经过真实双 socket、Transfer 和临时 Store；报价为受控夹具。

这些测试验证提交边界，不代表墨演四象已接入生产真人技能路由。
"""
import copy
import math
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from career_profiles import load_profiles
from native_career_mechanic_state import NAMESPACE
from native_knack_effects import expand_groups
from native_player_combat_transfer import Prepared, Transfers, TransferRejected
from native_raid_team import Registry
import native_player_combat_wanxiang_pojun as pojun
import native_wanxiang_player_guard as guard
import native_wanxiang_mechanics as mechanics
from static.skill_semantics.test_player_combat_transfer import Peer


RECEIPT = 'paid-wanxiang-transfer-guard'
WAVE = 'wanxiang-transfer-fifth-wave'
# Existing documented LOCAL fifth phase; production must pass its paid phase ID.
FIFTH_SKILL = 11160201


class WanxiangPeer(Peer):
    def validate(self, request):
        self._thread()
        if request.payload['source']['facts']['root'] != guard.GUARD:
            raise ValueError('夹具只接受万象原根技能')

    def target(self, request):
        self._thread()
        before = self.store.state.powers[0]
        factor = request.payload['source']['career']['damage_factor']
        hit = request.payload['fixture_hit']
        damage = math.floor(10 * factor) if hit else 0
        after = (max(0, before[0] - damage), before[1])
        proposed = copy.deepcopy(self.store.state)
        proposed.powers[0] = after
        plan = dict(caster=request.source.actor, target=self.actor,
                    skill_id=request.payload['source']['facts']['phase'],
                    hits=[dict(hit=hit)], damage=damage, expected_hp=before, new_hp=after)
        quotation = dict(request=request.token, relation=request.payload['relation'],
                         source=vars(request.source), target=vars(request.target))

        def install():
            self._thread()
            self.powers[0] = after

        return Prepared(proposed, lambda: None, install,
                        dict(hit=hit, plan=plan, quotation=quotation), (), {0: after})

    def source(self, request, ack):
        self._thread()
        self.owner.validate_ack(request, ack)
        return Prepared(None, lambda: self.owner.validate_ack(request, ack),
                        lambda: None, {}, (), {})


class WanxiangPlayerGuardTransferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = copy.deepcopy(load_profiles(130)[13])
        cls.profile['_description_semantics_enabled'] = True
        cls.profile['_knack_deco_groups'] = [guard.POJUN]
        cls.profile['deco_ids'] = expand_groups([guard.POJUN])

    def setUp(self):
        self.now = 100.
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.registry = Registry(clock=lambda: self.now)
        self.transfers = Transfers(self.registry)
        self.a = WanxiangPeer(self, 0x1000000000101)
        self.addCleanup(self.a.close)
        self.b = WanxiangPeer(self, 0x1000000000102)
        self.addCleanup(self.b.close)
        self.owner = SimpleNamespace(tx=self.a.owner, manager=SimpleNamespace(transfers=self.transfers))

    def submit(self, *, wave=WAVE, cohort=None, hit=True, target=None,
               skill_id=pojun.LEAF, flow=42, generation=None, ordinal=1):
        target = self.b if target is None else target
        actor = target.actor
        source = dict(facts=dict(root=pojun.ROOT, phase=skill_id, target=actor, flow=flow,
                      generation=self.a.entry.generation if generation is None else generation,
                      ordinal=ordinal,
                      wanxiang_guard_receipt=RECEIPT, wanxiang_wave_id=wave),
                      career=dict(damage_factor=1.))
        if cohort is not None:
            source = pojun.scaled_source(source, cohort, target=actor,
                                        guard_receipt=RECEIPT, wave_id=wave)
        key = f'{pojun.KEY}{wave}:apply:{actor}'
        payload = dict(relation='fixture-authorized-relation', source=source,
                       wanxiang_guard_receipt=RECEIPT, wanxiang_wave_id=wave,
                       wanxiang_player_stage='apply', fixture_hit=hit)
        return self.a.submit(target, key=key, payload=payload, deadline=self.now + 3)

    def count(self, token):
        job = self.transfers.jobs[token]
        return self.a.call(lambda: pojun.settled_player_hits(self.owner, ((job.request, job.ack),),
            owner_scope=self.a.owner.binding.scope, guard_receipt=RECEIPT,
            wave_id=job.request.payload['wanxiang_wave_id']))

    def test_real_target_store_then_source_settlement_is_required(self):
        token = self.submit()
        job = self.transfers.jobs[token]
        self.b.poll()
        self.assertTrue(job.target_committed)
        self.assertEqual(job.status, 'acknowledged')
        with self.assertRaises(ValueError):
            self.count(token)
        self.a.poll()
        self.assertEqual(job.status, 'settled')
        self.assertEqual(self.count(token), frozenset((self.b.actor,)))
        self.assertEqual(self.b.store.state.powers[0], (90, 100))

    def test_failed_store_has_no_ack_and_retry_or_duplicate_never_hits_twice(self):
        before = self.b.store.path.read_bytes()
        token = self.submit()
        job = self.transfers.jobs[token]
        with patch.object(self.b.store, '_commit', side_effect=OSError('controlled Store failure')):
            with self.assertRaises(OSError):
                self.b.poll()
        self.assertIsNone(job.ack)
        self.assertFalse(job.target_committed)
        self.assertEqual(self.b.store.path.read_bytes(), before)
        self.assertEqual(self.a.poll(), ())
        self.assertEqual(self.submit(), token)
        with patch.object(self.b.store, '_commit', wraps=self.b.store._commit) as writer:
            self.b.poll()
            self.a.poll()
            self.assertEqual(self.submit(), token)
            self.b.poll()
            self.a.poll()
            self.assertEqual(writer.call_count, 1)
        self.assertEqual(self.count(token), frozenset((self.b.actor,)))
        self.assertEqual(self.b.store.state.powers[0], (90, 100))

    def test_scaled_source_reaches_real_receiver_commit_and_miss_does_not_count(self):
        token = self.submit(cohort=(self.b.actor, self.b.actor + 1, self.b.actor + 2))
        self.b.poll()
        self.a.poll()
        self.assertEqual(self.b.store.state.powers[0], (88, 100))
        self.assertEqual(self.transfers.jobs[token].ack.value['plan']['damage'], 12)
        miss = self.submit(wave='miss-wave', hit=False)
        self.b.poll()
        self.a.poll()
        self.assertEqual(self.count(miss), frozenset())
        self.assertEqual(self.b.store.state.powers[0], (88, 100))

    def test_real_committed_other_phase_or_flow_cannot_supply_fifth_stage_buff(self):
        context = dict(scope=self.a.owner.binding.scope, powers=dict(self.a.powers),
                       now=self.now, root=guard.GUARD, flow=42, generation=self.a.entry.generation,
                       ordinal=5, event_id=WAVE, guard_fifth_stage=True, target=0)
        for index, wrong in enumerate(({'skill_id': pojun.LEAF}, {'flow': 43},
                                      {'generation': self.a.entry.generation + 1}, {'ordinal': 1})):
            args = dict(skill_id=FIFTH_SKILL, ordinal=5, wave=f'wrong-fifth-{index}')
            args.update(wrong)
            token = self.submit(**args)
            self.b.poll()
            self.a.poll()
            job = self.transfers.jobs[token]
            self.assertEqual(job.status, 'settled')
            before = self.a.view()['state']
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                self.a.call(lambda: pojun.fifth_stage_buff_plan(self.a.entry.profile,
                    self.a.entry.state, context, self.owner, ((job.request, job.ack),),
                    guard_receipt=RECEIPT, wave_id=args['wave'], skill_id=FIFTH_SKILL))
            self.assertEqual(self.a.view()['state'], before)

    def test_real_rejection_has_no_store_commit_and_does_not_count(self):
        token = self.submit()
        before = self.b.store.path.read_bytes()
        with patch.object(self.b.owner, 'validate_request',
                          side_effect=TransferRejected('controlled revoked relation')):
            self.b.poll()
        self.a.poll()
        job = self.transfers.jobs[token]
        self.assertEqual(job.status, 'settled')
        self.assertFalse(job.ack.accepted)
        self.assertFalse(job.target_committed)
        self.assertEqual(self.b.store.path.read_bytes(), before)
        self.assertEqual(self.count(token), frozenset())

    def test_two_committed_target_receipts_install_fifth_buff_once_and_expire(self):
        rival = WanxiangPeer(self, self.b.actor + 1)
        self.addCleanup(rival.close)
        first = self.submit(skill_id=FIFTH_SKILL, ordinal=5)
        self.b.poll()
        self.a.poll()
        second = self.submit(target=rival, skill_id=FIFTH_SKILL, ordinal=5)
        rival.poll()
        self.a.poll()
        outcomes = tuple((self.transfers.jobs[token].request, self.transfers.jobs[token].ack)
                         for token in (first, second, first))

        def install_buff():
            state = self.a.entry.state
            context = dict(scope=self.a.owner.binding.scope, powers=dict(self.a.powers),
                           now=self.now, root=guard.GUARD, flow=42, generation=self.a.entry.generation,
                           ordinal=5, event_id=WAVE, guard_fifth_stage=True, target=0)
            plan = pojun.fifth_stage_buff_plan(self.a.entry.profile, state, context, self.owner,
                outcomes, guard_receipt=RECEIPT, wave_id=WAVE, skill_id=FIFTH_SKILL)
            plan.validate(self.a.entry.profile, state, context)
            self.a.entry.state = plan.install(state)
            return plan, context

        before = self.a.store.path.read_bytes()
        with patch.object(self.a.store, '_commit', side_effect=AssertionError('会话 Buff 不得重写源 Store')):
            plan, context = self.a.call(install_buff)
        status = self.a.view()['state'][NAMESPACE]['13']['statuses'][guard.BUFF]
        self.assertEqual((status['player_hits'], status['multiplier'], status['until']), (2, 1.1, 115.))
        self.assertEqual(self.a.store.path.read_bytes(), before)
        self.now += 1
        duplicate, _ = self.a.call(install_buff)
        self.assertTrue(duplicate.duplicate)
        self.assertEqual(self.a.view()['state'][NAMESPACE]['13']['statuses'][guard.BUFF]['until'], 115.)
        state = self.a.view()['state']
        before_damage = mechanics.evaluate('before_damage', self.profile, state,
            dict(context, now=114.99, root=mechanics.POJUN, event_id='later-hit', guard_fifth_stage=False))
        self.assertEqual(before_damage.modifiers['damage_multiplier'], 1.1)
        expired = mechanics.evaluate('before_damage', self.profile, state,
            dict(context, now=115., root=mechanics.POJUN, event_id='expired-hit', guard_fifth_stage=False))
        self.assertNotIn('damage_multiplier', expired.modifiers)


if __name__ == '__main__':
    unittest.main(verbosity=2)

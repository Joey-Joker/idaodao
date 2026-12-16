from copy import deepcopy
import hashlib
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import achievement_protocol as wire
from achievement_catalog import catalog
from achievement_progress import Conditions
from achievement_state import initial
from native_achievements import Achievements, handle_completion, initial_packets
from native_partners import NativePartners
from native_purchase_store import ItemPolicy, PurchaseError, PurchaseStore
import partner_protocol as protocol
import partner_state


class PartnerAchievementProgressTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix='achievement_partner_')
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'partner.json'
        self.now = 1795665600
        self.sequence = 100
        self.actor = 73
        self.role = dict(actor_id=self.actor, career=5, level=130, model='00000000')
        self.requirement = catalog()['requirements']['27021']
        self.policies = {tid: ItemPolicy('normal', 9999, allowed_flags=(0, 1))
                         for tid in (3330601, 3330602, 3330603, 3330897)}
        self.attach(PurchaseStore(self.path, self.actor, self.policies,
                                  initial_wallets={'bound_points': 100000},
                                  wall_clock=lambda: self.now))

    def attach(self, store):
        self.store = store
        self.mall = SimpleNamespace(store=store, actor=self.actor, _restore=lambda: None,
                                    snapshot_packets=lambda: [], money=lambda: b'')
        self.service = NativePartners(self.mall, self.role, lambda *args, **kwargs: None)

    def seed(self, count=9, counter=None):
        proposed = deepcopy(self.store.state)
        proposed.partners = partner_state.initial()
        progression = partner_state.new_partner()
        progression['level'] = 60
        proposed.partners['owned']['1'] = progression
        proposed.achievements = initial()
        proposed.achievements['login_days'] = 3
        if counter is not None:
            proposed.achievements['counters']['27021'] = counter
        for index in range(count):
            started_at = self.now - 86400 - (count - index) * 3600
            proposed.partners['operations'][f'{2 * index:064x}'] = dict(
                action='dispatch', partner_id=1,
                result=dict(started_at=started_at, end_time=started_at + 3600, module=1, count=1))
            proposed.partners['operations'][f'{2 * index + 1:064x}'] = dict(
                action='dispatch_reward', partner_id=1, result={})
        proposed.partners['dispatches']['1001'] = dict(
            partner_ids=[1], started_at=self.now - 3600, ready_at=self.now, claimed=1)
        self.store._commit(proposed)

    def cold(self):
        return PurchaseStore(self.path, self.actor, self.policies, wall_clock=lambda: self.now)

    def value(self, store=None):
        return Conditions((store or self.store).state, self.role).value(self.requirement)

    def request(self, mid):
        self.sequence += 1
        body = (struct.pack('>iiB', 1, 1001, 1) if mid == protocol.DISPATCH_REQ
                else struct.pack('>ii', 1, 1001))
        return struct.pack('>IIQQI', 28 + len(body), mid, self.sequence, self.actor, mid) + body

    def send(self, raw):
        mid = int.from_bytes(raw[4:8], 'big')
        packets = self.service.handle_request(mid, raw)
        reply = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == mid + 1)
        return struct.unpack_from('>i', reply, 12)[0]

    def start(self):
        self.assertEqual(self.send(self.request(protocol.DISPATCH_REQ)), 0)
        self.now = self.store.state.partners['dispatches']['1001']['ready_at']

    def snapshot(self):
        return deepcopy(self.store.state), self.path.read_bytes()

    def test_projection_uses_success_receipts_and_keeps_higher_history(self):
        self.seed()
        saved = self.snapshot()
        self.assertEqual(self.value(), 9)
        self.assertNotIn('27021', self.store.state.achievements['counters'])
        self.assertEqual(self.snapshot(), saved)
        for counter, expected in ((0, 9), (3, 9), (9, 9), (20, 20)):
            with self.subTest(counter=counter):
                state = deepcopy(self.store.state)
                state.achievements['counters']['27021'] = counter
                self.assertEqual(Conditions(state, self.role).value(self.requirement), expected)
                self.assertEqual(state.achievements['counters']['27021'], counter)
        state = deepcopy(self.store.state)
        state.partners['operations'] = {key: row for key, row in state.partners['operations'].items()
                                        if row['action'] == 'dispatch'}
        self.assertEqual(Conditions(state, self.role).value(self.requirement), 0)

    def test_legacy_rewards_survive_overwritten_dispatch_and_old_replays(self):
        self.seed()
        historical = deepcopy(self.store.state.partners['operations'])
        self.attach(self.cold())
        self.assertEqual(self.value(), 9)
        self.start()
        first = self.request(protocol.DISPATCH_REWARD_REQ)
        self.assertEqual(self.send(first), 0)
        self.assertEqual(self.value(), 10)
        self.attach(self.cold())
        self.now += 86400
        self.assertEqual(self.send(self.request(protocol.DISPATCH_REQ)), 0)
        saved = self.snapshot()
        self.assertEqual(self.send(first), 0)
        self.assertEqual(self.snapshot(), saved)
        self.assertEqual(self.store.state.partners['dispatches']['1001']['claimed'], 0)
        self.now = self.store.state.partners['dispatches']['1001']['ready_at']
        self.assertEqual(self.send(first), 0)
        self.assertEqual(self.snapshot(), saved)
        second = self.request(protocol.DISPATCH_REWARD_REQ)
        self.assertEqual(self.send(second), 0)
        self.assertEqual(self.value(), 11)
        for key, receipt in historical.items():
            self.assertEqual(self.store.state.partners['operations'][key], receipt)
        self.assertEqual(sum(row['action'] == 'dispatch_reward'
                             for row in self.store.state.partners['operations'].values()), 11)
        for tid in self.policies:
            self.assertEqual(sum(item.count for item in self.store.state.items if item.template_id == tid), 2)
        saved = self.snapshot()
        self.assertEqual(self.send(second), 0)
        self.assertEqual(self.send(self.request(protocol.DISPATCH_REWARD_REQ)), -120008)
        self.assertEqual(self.snapshot(), saved)
        self.assertEqual(self.value(self.cold()), 11)

    def test_not_ready_and_disk_failure_retry_leave_rewards_and_progress_atomic(self):
        self.seed()
        self.assertEqual(self.send(self.request(protocol.DISPATCH_REQ)), 0)
        self.assertEqual(self.value(), 9)
        raw = self.request(protocol.DISPATCH_REWARD_REQ)
        saved = self.snapshot()
        self.assertEqual(self.send(raw), -120008)
        self.assertEqual(self.snapshot(), saved)
        self.now = self.store.state.partners['dispatches']['1001']['ready_at']
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('partner reward save failed')):
            self.assertEqual(self.send(raw), -120008)
        self.assertEqual(self.snapshot(), saved)
        self.assertEqual(self.value(self.cold()), 9)
        self.assertNotIn(hashlib.sha256(raw).hexdigest(), self.store.state.partners['operations'])
        self.assertEqual(self.send(raw), 0)
        self.assertEqual(self.value(), 10)
        self.assertEqual(self.value(self.cold()), 10)
        for tid in self.policies:
            self.assertEqual(sum(item.count for item in self.store.state.items if item.template_id == tid), 1)
        saved = self.snapshot()
        self.assertEqual(self.send(raw), 0)
        self.assertEqual(self.snapshot(), saved)

    def test_partial_reward_delivery_failure_is_retryable_without_partial_grants(self):
        self.seed()
        self.start()
        raw = self.request(protocol.DISPATCH_REWARD_REQ)
        saved = self.snapshot()
        deliver = self.store._deliver
        calls = []

        def fail_second(proposed, offer, quantity):
            calls.append(offer.template_id)
            if len(calls) == 2:
                raise PurchaseError('partner reward delivery failed')
            return deliver(proposed, offer, quantity)

        with patch.object(self.store, '_deliver', side_effect=fail_second):
            self.assertEqual(self.send(raw), -120008)
        self.assertEqual(len(calls), 2)
        self.assertEqual(self.snapshot(), saved)
        self.assertEqual(self.value(), 9)
        self.assertEqual(self.send(raw), 0)
        self.assertEqual(self.value(self.cold()), 10)
        for tid in self.policies:
            self.assertEqual(sum(item.count for item in self.store.state.items if item.template_id == tid), 1)

    def test_dispatch_reward_confirms_after_committed_profile_sync_failure(self):
        self.seed()
        self.start()
        raw = self.request(protocol.DISPATCH_REWARD_REQ)
        self.service.prepare_profile = lambda proposed: ({}, proposed.powers)
        with patch.object(self.service, 'post_commit', side_effect=OSError('partner profile sync failed')) as sync:
            result = self.send(raw)
            cold = self.cold()
            self.assertEqual(self.value(cold), 10)
            self.assertEqual(cold.state.partners['dispatches']['1001']['claimed'], 1)
            self.assertEqual(result, 0)
            sync.assert_called_once()
        written = self.snapshot()
        self.attach(cold)
        self.assertEqual(self.send(raw), 0)
        self.assertEqual(self.snapshot(), written)
        for tid in self.policies:
            self.assertEqual(sum(item.count for item in self.store.state.items if item.template_id == tid), 1)

    def test_dispatch_reward_confirms_when_bag_snapshot_fails_on_claim_and_replay(self):
        self.seed()
        self.start()
        raw = self.request(protocol.DISPATCH_REWARD_REQ)
        with patch.object(self.mall, 'snapshot_packets', side_effect=OSError('partner bag snapshot failed')):
            self.assertEqual(self.send(raw), 0)
            written = self.snapshot()
            self.assertEqual(self.send(raw), 0)
            self.assertEqual(self.snapshot(), written)
        self.assertEqual(self.value(self.cold()), 10)
        for tid in self.policies:
            self.assertEqual(sum(item.count for item in self.store.state.items if item.template_id == tid), 1)

    def test_new_reward_increments_higher_saved_count_once(self):
        self.seed(counter=20)
        self.start()
        self.assertEqual(self.value(), 20)
        raw = self.request(protocol.DISPATCH_REWARD_REQ)
        self.assertEqual(self.send(raw), 0)
        self.assertEqual(self.value(), 21)
        saved = self.snapshot()
        self.assertEqual(self.send(raw), 0)
        self.assertEqual(self.snapshot(), saved)
        self.assertEqual(self.value(self.cold()), 21)

    def test_receipt_capacity_rejects_new_rewards_without_trimming_history(self):
        self.seed()
        self.start()
        previous = self.request(protocol.DISPATCH_REWARD_REQ)
        self.assertEqual(self.send(previous), 0)
        self.now += 86400
        self.start()
        proposed = deepcopy(self.store.state)
        retained = deepcopy(proposed.partners['operations'])
        operations = proposed.partners['operations']
        for index in range(partner_state.MAX_RECEIPTS - len(operations)):
            operations[f'{10000 + index:064x}'] = dict(action='selection_infight', partner_id=1, result={})
        self.store._commit(proposed)
        self.attach(self.cold())
        saved = self.snapshot()
        self.assertEqual(self.send(self.request(protocol.DISPATCH_REWARD_REQ)), -120008)
        self.assertEqual(self.snapshot(), saved)
        self.assertEqual(self.send(previous), 0)
        self.assertEqual(self.snapshot(), saved)
        self.assertEqual(len(self.store.state.partners['operations']), partner_state.MAX_RECEIPTS)
        for key, receipt in retained.items():
            self.assertEqual(self.store.state.partners['operations'][key], receipt)
        self.assertEqual(self.value(self.cold()), 10)
        self.assertEqual(self.store.state.partners['dispatches']['1001']['claimed'], 0)

    def test_restored_values_sync_claim_and_cold_load(self):
        self.seed(count=10)
        saved = self.snapshot()
        packet = next(packet for packet in initial_packets(self.store.state, self.role, now=self.now)
                      if int.from_bytes(packet[4:8], 'big') == 0x1d6b)
        offset = 24 + int.from_bytes(packet[20:24], 'big') * 8
        offset += 4 + int.from_bytes(packet[offset:offset + 4], 'big') * 12
        count = int.from_bytes(packet[offset:offset + 4], 'big')
        offset += 4
        values = {}
        for _ in range(count):
            rid, wide = struct.unpack_from('>II', packet, offset)
            width = 8 if wide else 4
            values[rid] = int.from_bytes(packet[offset + 8:offset + 8 + width], 'big')
            offset += 8 + width
        self.assertEqual(values[27021], 10)
        coordinator = SimpleNamespace(
            scene_ready=True, cultivation=SimpleNamespace(_condition_state_sent=True),
            active=[None, None, self.mall], role=self.role,
            profile=dict(_ratings=dict(gongli=0, zhanli=0), fight=[0] * 169),
            social=SimpleNamespace(achievement_family_context=lambda: (0, (False, False))),
            fitting_lottery=SimpleNamespace(shop=SimpleNamespace(completed_achievements=lambda: {})))
        packets = Achievements(coordinator, lambda *args, **kwargs: None).sync(force=True)
        self.assertIn(wire.build_requirement_value(27021, 10), packets)
        refreshed = {rid for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x1d79
                     for rid in struct.unpack_from(f'>{struct.unpack_from(">i", packet, 12)[0]}I', packet, 16)}
        self.assertIn(27021, refreshed)
        self.assertEqual(self.snapshot(), saved)
        request = struct.pack('>IIQQII', 32, 0x1d6d, 900, self.actor, 0x1d6d, 270211)
        packets = handle_completion(self.mall, self.role, lambda *args, **kwargs: None, 0x1d6d, request)
        reply = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x1d6e)
        self.assertEqual(struct.unpack_from('>IiI', reply, 12), (270211, 0, self.now))
        saved = self.snapshot()
        handle_completion(self.mall, self.role, lambda *args, **kwargs: None, 0x1d6d, request)
        self.assertEqual(self.snapshot(), saved)
        cold = self.cold()
        self.assertEqual(self.value(cold), 10)
        self.assertEqual(cold.state.achievements['completed']['270211'], self.now)


if __name__ == '__main__':
    unittest.main()

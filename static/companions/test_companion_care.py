import copy
from datetime import datetime, timezone, timedelta
import struct
import unittest
from unittest.mock import patch
from types import SimpleNamespace

import test_offline_companion_progression as previous
from test_offline_companion_progression import ACTOR, request, result
from test_child_protocol import decode as decode_child
from test_partner_protocol import decode as decode_partner
from emulate_empty_actor import CPU, OUTPUT
import child_care
import child_protocol as child
import child_state
import partner_protocol as partner
import partner_state
from native_child_catalog import food_trust
from native_children import NativeChildren
from native_partners import NativePartners
from native_purchase_store import ItemPolicy, PurchaseStore
from native_items import NormalItem


class CompanionCareTests(unittest.TestCase):
    setUp = previous.OfflineProgressionTests.setUp
    adopt = previous.OfflineProgressionTests.adopt

    def services(self):
        tids = [2220001, 3332169, 3332036]
        store = PurchaseStore(self.path, ACTOR,
            {tid: ItemPolicy('normal', 9999, allowed_flags=(0, 1)) for tid in [*tids, 1090146]},
            initial_items=[NormalItem(tid, i + 1, 9999, i, flags=1) for i, tid in enumerate(tids)],
            wall_clock=lambda: self.now, mono_clock=lambda: self.now)
        mall = SimpleNamespace(store=store, nonce='care-test', _restore=lambda: None, snapshot_packets=lambda: [])
        emit = lambda *a, **kw: self.events.append((a, kw))
        return store, NativeChildren(mall, self.role, emit), NativePartners(mall, self.role, emit)

    def pupil(self):
        store, service, partner_service = self.services()
        with patch('child_care.randbelow', return_value=0):
            self.assertEqual(result(self.adopt(service), child.ADOPT_RSP), 0, self.events)
        return store, service, partner_service

    def trust(self, store, value, *, flavor=None):
        draft = copy.deepcopy(store.state)
        row = draft.children['children'][0]
        row['powers'][10][0] = value
        if flavor is not None:
            row['flavor'][0] = flavor
        store._commit(draft)

    def feed(self, service, seq=2):
        return service.handle_request(child.FEED_REQ, request(child.FEED_REQ, struct.pack('>3i', 1, 2, 0), seq))

    def forge(self, service, recipe, times=1, seq=2):
        return service.handle_request(partner.FORGE_REQ,
            request(partner.FORGE_REQ, struct.pack('>BiiB', 0, recipe, times, 0), seq))

    def count(self, store, tid):
        return sum(i.count for i in store.state.items if i.template_id == tid)

    def test_original_food_resource_levels_flavors_and_reward_weights(self):
        self.assertEqual(set(child_care.foods()), set(food_trust()))
        self.assertEqual(len(child_care.foods()), 167)
        self.assertEqual(child_care.foods()[2220001]['flavors'], [3])
        for row in child_care.foods().values():
            self.assertTrue(set(row['flavors']) <= set(range(1, 7)))
            self.assertEqual(sum(w for _, _, w in child_care.flavor_rewards()[row['level']]), 100)
        self.assertEqual(child_care.flavor_rewards()[12], [(2, 15, 80), (2, 15, 20)])

    def test_daily_exact_boundary_and_original_trust_bands(self):
        store, _, _ = self.pupil()
        boundary = child_care.daily_boundary(self.now) + 86400
        for before, after in [(0, 0), (19, 17), (20, 15), (99, 94), (100, 90),
                              (149, 139), (150, 132), (199, 181), (200, 160), (400, 360)]:
            with self.subTest(before=before):
                state = copy.deepcopy(store.state.children)
                state['children'][0]['powers'][10][0] = before
                self.assertFalse(child_care.due(state, boundary - 1))
                self.assertTrue(child_care.due(state, boundary))
                child_care.settle(state, boundary)
                self.assertEqual(state['children'][0]['powers'][10][0], after)
                self.assertFalse(child_care.due(state, boundary))
        self.assertEqual(datetime.fromtimestamp(boundary, timezone(timedelta(hours=8))).strftime('%H:%M'), '08:01')

    def test_offline_decay_recalculates_each_band_and_stops_at_zero(self):
        store, _, _ = self.pupil()
        state = copy.deepcopy(store.state.children)
        state['children'][0]['powers'][10][0] = 400
        child_care.settle(state, self.now + 6 * 86400)
        self.assertEqual(state['children'][0]['powers'][10][0], 160)
        child_care.settle(state, self.now + 7 * 86400)
        self.assertEqual(state['children'][0]['powers'][10][0], 142)
        child_care.settle(state, self.now + 10000 * 86400)
        self.assertEqual(state['children'][0]['powers'][10][0], 0)

    def test_legacy_save_initializes_without_retroactive_decay(self):
        store, service, _ = self.pupil()
        draft = copy.deepcopy(store.state)
        draft.children.pop('care_updated')
        draft.children['children'][0]['powers'][10][0] = 200
        draft.children['children'][0]['flavor'] = [0, 0, 0, 0]
        store._commit(draft)
        self.now += 365 * 86400
        with patch('child_care.randbelow', return_value=5):
            service.poll_care()
        row = store.state.children['children'][0]
        self.assertEqual(row['powers'][10][0], 200)
        self.assertEqual(row['flavor'], [6, 0, 14, self.now])
        self.assertEqual(store.state.children['care_updated'][str(row['rid'])], child_care.daily_boundary(self.now))

    def test_decay_persists_profile_native_packets_and_relogin_once(self):
        store, service, _ = self.pupil()
        self.trust(store, 100)
        draft = copy.deepcopy(store.state)
        draft.children['practice'] = 1
        store._commit(draft)
        prepared, installed = [], []
        def prepare(state):
            value = state.children['children'][0]['powers'][10][0]
            prepared.append(value)
            return value, state.powers
        service.prepare_profile = prepare
        service.post_commit = lambda profile: installed.append(profile) or []
        self.now = child_care.daily_boundary(self.now) + 86400
        packets = service.poll_care()
        self.assertEqual((prepared, installed), ([90], [90]))
        for packet in packets:
            _, status, used = decode_child(int.from_bytes(packet[4:8], 'big'), packet[12:])
            self.assertEqual((status, used), (0, len(packet) - 12))
        row = store.state.children['children'][0]
        cpu = CPU(child.child_record(row))
        self.assertEqual(cpu.run(0x3aae490), (0, len(child.child_record(row))))
        self.assertEqual([cpu.read(OUTPUT + 0x1a38 + 4 * i, 4) for i in range(4)], row['flavor'])
        saved = self.path.read_bytes()
        reloaded, restored, _ = self.services()
        self.assertEqual(restored.poll_care(), [])
        self.now -= 86400
        self.assertEqual(restored.poll_care(), [])
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(reloaded.state.children, store.state.children)

    def test_feeding_and_overdue_decay_commit_atomically_without_double_loss(self):
        store, service, _ = self.pupil()
        self.trust(store, 200)
        self.now += 86400
        before = self.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            packets = self.feed(service)
        self.assertEqual(self.path.read_bytes(), before)
        response = next(p for p in packets if int.from_bytes(p[4:8], 'big') == child.FEED_RSP)
        self.assertEqual(struct.unpack_from('>i', response, 30)[0], -120008)
        self.assertEqual(self.count(store, 2220001), 9999)
        self.now += 5
        self.feed(service)
        self.assertEqual(store.state.children['children'][0]['powers'][10][0], 161)
        self.assertEqual(self.count(store, 2220001), 9998)
        saved = self.path.read_bytes()
        self.feed(service)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_daily_poll_save_failure_retries_and_rejects_stale_session(self):
        store, service, _ = self.pupil()
        self.trust(store, 200)
        _, stale, _ = self.services()
        self.now += 86400
        saved = self.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(service.poll_care(), [])
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(store.state.children['children'][0]['powers'][10][0], 200)
        self.now += 4
        self.assertEqual(service.poll_care(), [])
        self.assertEqual(self.path.read_bytes(), saved)
        self.now += 1
        self.assertTrue(service.poll_care())
        self.assertEqual(store.state.children['children'][0]['powers'][10][0], 160)
        saved = self.path.read_bytes()
        self.assertEqual(stale.poll_care(), [])
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertIn('其他会话', self.events[-1][1]['reason'])

    def test_matched_power_and_tour_rewards_decode_and_replay(self):
        store, service, _ = self.pupil()
        self.trust(store, 10, flavor=3)
        starting_tours = store.state.children['children'][0]['tour'][0]
        for seq, random_value, kind, gain, tour in [(2, 0, 2, 2, 0), (3, 85, 2, 3, 0), (4, 99, 3, 1, 1)]:
            before = store.state.children['children'][0]['powers'][10][0]
            with patch('child_care.randbelow', return_value=random_value):
                packets = self.feed(service, seq)
            response = next(p for p in packets if int.from_bytes(p[4:8], 'big') == child.FEED_RSP)
            self.assertEqual(struct.unpack_from('>4iBB', response, 12), (1, 2, 0, 2220001, 1, kind))
            self.assertEqual(store.state.children['children'][0]['powers'][10][0], before + gain)
            expected = (tour,) if kind == 3 else (10, gain)
            self.assertEqual(struct.unpack_from('>i' if kind == 3 else '>ii', response, 30), expected)
            _, status, used = decode_child(child.FEED_RSP, response[12:])
            self.assertEqual((status, used), (0, len(response) - 12))
            saved = self.path.read_bytes()
            reloaded, service, _ = self.services()
            service.mall.nonce = f'care-reconnect-{seq}'
            with patch('child_care.randbelow', side_effect=AssertionError('replayed reward was rerolled')):
                replay = self.feed(service, seq)
            self.assertIn(response, replay)
            self.assertEqual(self.path.read_bytes(), saved)
            store = reloaded
        row = store.state.children['children'][0]
        self.assertEqual((row['flavor'][1], row['tour'][0]), (3, starting_tours + 1))
        self.assertEqual(self.count(store, 2220001), 9996)

    def test_food_failure_is_atomic_and_cap_does_not_consume(self):
        store, service, _ = self.pupil()
        self.trust(store, 399, flavor=3)
        before = self.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.feed(service)
        self.assertEqual(self.path.read_bytes(), before)
        with patch('child_care.randbelow', return_value=85):
            self.feed(service)
        row = store.state.children['children'][0]
        self.assertEqual((row['powers'][10][0], row['flavor'][1]), (400, 1))
        before = self.path.read_bytes()
        self.feed(service, 3)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.count(store, 2220001), 9998)

    def test_previous_feed_receipt_remains_replayable_after_upgrade(self):
        store, service, _ = self.pupil()
        packets = self.feed(service)
        reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == child.FEED_RSP)
        draft = copy.deepcopy(store.state)
        for token, receipt in draft.receipts.items():
            if token.startswith('child.feed.'):
                receipt['lines'][0]['product_id'] = f'child.feed.{draft.children["children"][0]["rid"]}.1'
        store._commit(draft)
        before = self.path.read_bytes()
        _, service, _ = self.services()
        with patch('child_care.randbelow', side_effect=AssertionError('old receipt was rerolled')):
            self.assertIn(reply, self.feed(service))
        self.assertEqual(self.path.read_bytes(), before)

    def test_feed_replay_cannot_apply_to_a_replacement_child(self):
        store, service, _ = self.pupil()
        first = self.feed(service, seq=20)
        original_reply = next(packet for packet in first
                              if int.from_bytes(packet[4:8], 'big') == child.FEED_RSP)
        original_rid = store.state.children['children'][0]['rid']

        abandoned = service.handle_request(child.ABANDON_REQ,
            request(child.ABANDON_REQ, struct.pack('>i', 1), 21))
        self.assertEqual(result(abandoned, child.ABANDON_RSP), 0)
        self.assertEqual(result(self.adopt(service, '新师妹', 22), child.ADOPT_RSP), 0)
        replacement = store.state.children['children'][0]
        self.assertNotEqual(replacement['rid'], original_rid)
        state_before = copy.deepcopy(store.state)
        save_before = self.path.read_bytes()
        _, restored, _ = self.services()

        replay = self.feed(restored, seq=20)
        replay_reply = next(packet for packet in replay
                            if int.from_bytes(packet[4:8], 'big') == child.FEED_RSP)

        self.assertNotEqual(replay_reply, original_reply)
        self.assertEqual(struct.unpack_from('>i', replay_reply, len(replay_reply) - 4)[0], -120008)
        self.assertEqual(restored.mall.store.state, state_before)
        self.assertEqual(self.path.read_bytes(), save_before)

    def test_weekly_limit_refreshes_monday_and_each_child_has_own_count(self):
        self.now = int(datetime(2026, 11, 22, 23, 59, 59, tzinfo=timezone(timedelta(hours=8))).timestamp())
        store, service, _ = self.pupil()
        with patch('child_care.randbelow', return_value=0):
            self.adopt(service, '第二位', 99)
        for seq in range(2, 16):
            self.feed(service, seq)
        self.assertEqual(store.state.children['children'][0]['flavor'][1], 14)
        self.assertEqual(store.state.children['children'][1]['flavor'][1], 0)
        before = self.path.read_bytes()
        self.feed(service, 16)
        self.assertEqual(self.path.read_bytes(), before)
        self.now += 1
        with patch('child_care.randbelow', return_value=5):
            service.poll_care()
        self.assertEqual(store.state.children['children'][0]['flavor'], [6, 0, 14, self.now])
        self.feed(service, 16)
        self.assertEqual(store.state.children['children'][0]['flavor'][1], 1)

    def test_stale_session_and_abandon_remove_care_records(self):
        store, service, _ = self.pupil()
        _, stale, _ = self.services()
        self.feed(service)
        before = self.path.read_bytes()
        self.feed(stale, 4)
        self.assertEqual(self.path.read_bytes(), before)
        service.handle_request(child.ABANDON_REQ, request(child.ABANDON_REQ, struct.pack('>i', 1), 5))
        self.assertNotIn('care_updated', store.state.children)
        self.assertEqual(service.poll_care(), [])

    def test_adoption_initializes_only_the_new_child_until_daily_poll(self):
        store, service, _ = self.pupil()
        self.trust(store, 200)
        first = copy.deepcopy(store.state.children['children'][0])
        old_cursor = copy.deepcopy(store.state.children['care_updated'])
        self.now += 86400
        self.assertEqual(result(self.adopt(service, '第二位', 2), child.ADOPT_RSP), 0)
        self.assertEqual(store.state.children['children'][0], first)
        self.assertEqual(store.state.children['care_updated'][str(first['rid'])], old_cursor[str(first['rid'])])
        service.poll_care()
        self.assertEqual(store.state.children['children'][0]['powers'][10][0], 160)
        self.assertEqual(store.state.children['children'][1]['powers'][10][0], 0)

    def test_guarantee_group_shares_slots_replays_and_survives_reload(self):
        store, _, service = self.services()
        with patch('partner_gameplay.randbelow', return_value=0):
            self.assertEqual(result(self.forge(service, 115, 9), partner.FORGE_RSP), 0)
        self.assertEqual(store.state.partners['forge_guarantees'], {'1': [9, 0]})
        before = self.path.read_bytes()
        with patch('partner_gameplay.randbelow', side_effect=AssertionError('replayed forge was rerolled')):
            self.forge(service, 115, 9)
        self.assertEqual(self.path.read_bytes(), before)
        store, _, service = self.services()
        with patch('partner_gameplay.randbelow', return_value=0):
            packets = self.forge(service, 116, seq=3)
        self.assertEqual(store.state.partners['equipment'][-1]['quality'], 2)
        self.assertEqual(store.state.partners['equipment'][-1]['slot'], 1)
        self.assertEqual(store.state.partners['forge_guarantees'], {'1': [0, 0]})
        self.assertEqual(self.count(store, 3332169), 9899)
        for packet in packets:
            if int.from_bytes(packet[4:8], 'big') == partner.FORGE_RSP:
                _, status, used = decode_partner(0x3b9d970, packet[8:])
                self.assertEqual((status, used), (0, len(packet) - 8))

    def test_mid_and_high_guarantees_have_independent_counters(self):
        store, _, service = self.services()
        with patch('partner_gameplay.randbelow', return_value=0):
            self.forge(service, 119, 13)
            self.forge(service, 123, 6, seq=3)
        qualities = [r['quality'] for r in store.state.partners['equipment']]
        self.assertEqual(qualities[:13], [1, 1, 1, 2, 1, 1, 1, 2, 1, 1, 1, 2, 3])
        self.assertEqual(qualities[13:], [2, 2, 2, 2, 2, 3])
        self.assertEqual(store.state.partners['forge_guarantees'], {'2': [0, 0], '3': [0, 0]})

    def test_natural_gold_resets_both_and_guarantee_does_not_downgrade_gold(self):
        store, _, service = self.services()
        with patch('partner_gameplay.randbelow', return_value=0):
            self.forge(service, 119, 3)
        with patch('partner_gameplay.randbelow', side_effect=lambda total: total - 1):
            self.forge(service, 119, seq=3)
        self.assertEqual(store.state.partners['equipment'][-1]['quality'], 3)
        self.assertEqual(store.state.partners['forge_guarantees'], {'2': [0, 0]})

    def test_failed_forge_never_consumes_material_or_guarantee(self):
        store, _, service = self.services()
        with patch('partner_gameplay.randbelow', return_value=0):
            self.forge(service, 115, 9)
        before = self.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(result(self.forge(service, 115, seq=3), partner.FORGE_RSP), -120008)
        self.assertEqual(self.path.read_bytes(), before)
        with patch('partner_gameplay.randbelow', return_value=0):
            self.forge(service, 115, seq=3)
        self.assertEqual(store.state.partners['equipment'][-1]['quality'], 2)
        self.assertEqual(store.state.partners['forge_guarantees'], {'1': [0, 0]})

    def test_legacy_forge_and_insufficient_material_do_not_change_guarantees(self):
        store, _, service = self.services()
        with patch('partner_gameplay.randbelow', return_value=0):
            self.forge(service, 111, 10)
        self.assertNotIn('forge_guarantees', store.state.partners)
        draft = copy.deepcopy(store.state)
        draft.items = [i for i in draft.items if i.template_id != 3332169]
        store._commit(draft)
        before = self.path.read_bytes()
        self.assertEqual(result(self.forge(service, 115, seq=3), partner.FORGE_RSP), -120008)
        self.assertEqual(self.path.read_bytes(), before)

    def test_invalid_persisted_care_and_guarantee_state_is_rejected(self):
        store, _, _ = self.pupil()
        draft = copy.deepcopy(store.state.children)
        rid = str(draft['children'][0]['rid'])
        draft['care_updated'][rid] += 1
        with self.assertRaisesRegex(ValueError, 'settlement time'):
            child_state.validate(draft)
        draft = copy.deepcopy(store.state.children)
        draft['children'][0]['flavor'][1] = 15
        with self.assertRaisesRegex(ValueError, 'weekly food'):
            child_state.validate(draft)
        for counters in ({'1': [10, 0]}, {'2': [0, 13]}, {'4': [0, 0]}, {'1': [-1, 0]}):
            state = partner_state.initial()
            state['forge_guarantees'] = counters
            with self.assertRaises(ValueError):
                partner_state.validate(state)


if __name__ == '__main__':
    unittest.main()

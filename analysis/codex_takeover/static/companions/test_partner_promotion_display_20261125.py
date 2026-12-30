import copy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'static')]
import static.test_career_session_integration as integration
import native_partner_catalog as catalog
import partner_promotion_quests as promotion
import partner_protocol
import partner_state
import quest_protocol
from native_role_store import save_roles
from native_purchase_store import Offer, PurchaseStore


def read_snapshot(packet):
    assert int.from_bytes(packet[:4], 'big') == len(packet)
    assert int.from_bytes(packet[4:8], 'big') == quest_protocol.SNAPSHOT
    count, = struct.unpack_from('>i', packet, 24)
    cursor = 28
    rows = {}
    for _ in range(count):
        values = struct.unpack_from('>IIiIBB8i', packet, cursor)
        cursor += struct.calcsize('>IIiIBB8i')
        rows[values[0]] = dict(group_id=values[1], accepted_at=values[2], counters=values[6:])
        grt_count = packet[cursor]
        cursor += 1
        for _ in range(grt_count):
            kind = packet[cursor]
            cursor += 1 + (16 if kind == 0 else struct.calcsize('>' + quest_protocol.GRT_FORMATS[kind]))
        cursor += 4
        deco_count, = struct.unpack_from('>i', packet, cursor)
        cursor += 4
        for _ in range(deco_count):
            kind = packet[cursor]
            cursor += 1 + (16 if kind == 5 else struct.calcsize('>' + quest_protocol.DECO_FORMATS[kind]))
        cursor += 16
    committed = {qid for qid in promotion.QUESTS if packet[cursor + qid // 8] & (1 << (qid % 8))}
    return {qid: row for qid, row in rows.items() if qid in promotion.QUESTS}, committed


class PromotionOriginalResourceTests(unittest.TestCase):
    def test_six_original_groups_match_projection_slots_and_prerequisites(self):
        evidence = json.loads((Path(__file__).parent /
            'partner_promotion_display_resource_evidence_20261125.json').read_text(encoding='utf-8'))
        self.assertEqual(set(map(int, evidence['groups'])), set(promotion.PROMOTIONS))
        with Path(evidence['source']).open('rb') as source:
            for key, group in evidence['groups'].items():
                pid = int(key)
                with self.subTest(partner=pid):
                    source.seek(group['offset'])
                    raw = source.read(group['size'])
                    self.assertEqual(hashlib.sha256(raw).hexdigest(), group['sha256'])
                    group_id, quest_ids, level_index = promotion.PROMOTIONS[pid]
                    self.assertEqual(tuple(int(q['attributes']['dwQuestID']) for q in group['quests']), quest_ids)
                    first, video, story = group['quests']
                    goals = [r['attributes'] for r in first['children'] if r['tag'] == 'request']
                    self.assertEqual(goals[level_index]['enumGoal'], 'QRT_PARTNER_LEVEL')
                    self.assertEqual(int(goals[level_index]['nGoalParam2']), 107)
                    self.assertEqual(goals[1 - level_index]['enumGoal'], 'QRT_PARTNER_FRIENDLY')
                    self.assertEqual(int(goals[1 - level_index]['nGoalParam2']), 10000)
                    for stage, quest in enumerate(group['quests']):
                        self.assertEqual(int(quest['attributes']['dwGroupID']), group_id)
                        forward = [int(r['attributes']['v']) for r in quest['children']
                                   if r['tag'] == 'dwForwardQuestsIdArray']
                        self.assertEqual(forward, [] if stage == 0 else [quest_ids[stage - 1]])
                    self.assertEqual(next(r for r in video['children'] if r['tag'] == 'request')
                                     ['attributes']['enumGoal'], 'QRT_PARTNER_PROMOTE_WATCH_VIDEO')
                    self.assertEqual(next(r for r in story['children'] if r['tag'] == 'request')
                                     ['attributes']['enumGoal'], 'QRT_COMPLETE_EVENT')


class PartnerPromotionDisplayTests(unittest.TestCase):
    setUp = integration.CareerSessionTests.setUp
    tearDown = integration.CareerSessionTests.tearDown
    fresh = integration.CareerSessionTests.fresh
    login = integration.CareerSessionTests.login
    select = integration.CareerSessionTests.select

    def prepare(self, *, mask=0, watched=0, materials=0):
        role = dict(self.session.roles.roles[0], level=107)
        save_roles(self.root / 'offline_roles.json', [role])
        self.select(self.session, role)
        store = self.session.active[2].store
        draft = copy.deepcopy(store.state)
        draft.wallets['bound_silver'] = 0
        for pid, rule in promotion.PROMOTE_ROWS.items():
            row = partner_state.new_partner()
            row.update(level=107, friendly=10000)
            draft.partners['owned'][str(pid)] = row
            if mask:
                draft.partners['promotion_quests'][str(pid)] = dict(
                    accepted_at=int(store.wall_clock()) - 100, video_watched=watched, reward_mask=mask)
            if materials:
                offer = Offer('fixture.promotion', int(rule['nCostItemId']), materials, 'points', 0, 1)
                store._offer(offer)
                store._deliver(draft, offer, 1)
        store._commit(draft)
        self.session.active[2]._restore()
        return store

    def request(self, mid, quest_id):
        body = struct.pack('>IB', quest_id, 0)
        if mid == quest_protocol.COMMIT_REQ:
            body += bytes(4)
        raw = integration.partner_request(mid, self.session.role['actor_id'], body)
        packets = self.session.handle_request(mid, raw)
        response_id = {quest_protocol.ACCEPT_REQ: quest_protocol.ACCEPT_RSP,
                       quest_protocol.COMMIT_REQ: quest_protocol.COMMIT_RSP}[mid]
        reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == response_id)
        self.assertEqual(int.from_bytes(reply[12:16], 'big'), quest_id)
        return int.from_bytes(reply[16:20], 'big', signed=True), packets

    def snapshot(self, packets=None):
        packet = (self.session.calendar.force_quick.snapshot(self.session.active[2].store.state) if packets is None else
                  next(p for p in reversed(packets) if int.from_bytes(p[4:8], 'big') == quest_protocol.SNAPSHOT))
        return read_snapshot(packet)

    def test_unowned_partners_auto_accept_without_rewards_or_save_changes(self):
        role = dict(self.session.roles.roles[0], level=107)
        save_roles(self.root / 'offline_roles.json', [role])
        self.select(self.session, role)
        store = self.session.active[2].store
        self.assertEqual(store.state.partners['owned'], {})
        first_quests = {ids[0] for _, ids, _ in promotion.PROMOTIONS.values()}
        rows, done = self.snapshot()
        self.assertEqual(set(rows), first_quests)
        self.assertEqual(done, set())
        saved = store.path.read_bytes()
        before = copy.deepcopy(store.state)
        for pid, (group, ids, _) in promotion.PROMOTIONS.items():
            with self.subTest(partner=pid):
                self.assertEqual(rows[ids[0]]['group_id'], group)
                self.assertEqual(rows[ids[0]]['counters'], (0,) * 8)
                for _ in range(2):
                    result, packets = self.request(quest_protocol.ACCEPT_REQ, ids[0])
                    self.assertEqual(result, 0)
                    self.assertEqual(set(self.snapshot(packets)[0]), first_quests)
                for qid in ids:
                    self.assertEqual(self.request(quest_protocol.COMMIT_REQ, qid)[0], -1)
                self.assertEqual(self.request(quest_protocol.ACCEPT_REQ, ids[1])[0], -1)
                self.assertEqual(store.state, before)
                self.assertEqual(store.path.read_bytes(), saved)
        cold = PurchaseStore(store.path, store.actor, store.policies)
        self.assertEqual(set(read_snapshot(self.session.calendar.force_quick.snapshot(cold.state))[0]), first_quests)

    def test_unowned_partner_auto_accept_keeps_original_level_gate(self):
        role = dict(self.session.roles.roles[0], level=106)
        save_roles(self.root / 'offline_roles.json', [role])
        self.select(self.session, role)
        store = self.session.active[2].store
        saved = store.path.read_bytes()
        self.assertEqual(self.snapshot(), ({}, set()))
        for _, ids, _ in promotion.PROMOTIONS.values():
            self.assertEqual(self.request(quest_protocol.ACCEPT_REQ, ids[0])[0], -1)
        self.assertEqual(store.path.read_bytes(), saved)

    def test_six_real_session_video_commits_refresh_third_stage_snapshot(self):
        store = self.prepare()
        rows, done = self.snapshot()
        self.assertEqual(set(rows), {ids[0] for _, ids, _ in promotion.PROMOTIONS.values()})
        self.assertEqual(done, set())
        for pid, (group, ids, level_index) in promotion.PROMOTIONS.items():
            with self.subTest(partner=pid):
                self.assertEqual(rows[ids[0]]['group_id'], group)
                self.assertEqual(rows[ids[0]]['counters'][level_index], 107)
                self.assertEqual(rows[ids[0]]['counters'][1 - level_index], 10000)
                for stage in (0, 1):
                    self.assertEqual(self.request(quest_protocol.ACCEPT_REQ, ids[stage])[0], 0)
                    result, packets = self.request(quest_protocol.COMMIT_REQ, ids[stage])
                    self.assertEqual(result, 0)
                    current, completed = self.snapshot(packets)
                    self.assertIn(ids[stage + 1], current)
                    self.assertIn(ids[stage], completed)
                self.assertEqual(current[ids[2]]['counters'][0], 0)
                saved = store.path.read_bytes()
                self.assertEqual(self.request(quest_protocol.COMMIT_REQ, ids[1])[0], -1)
                self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(store.state.wallets['bound_silver'], 24_000_000)

    def test_third_stage_snapshot_uses_native_boolean_goal_for_offline_event_gate(self):
        store = self.prepare(mask=3, watched=1, materials=2)
        for pid, (_, ids, _) in promotion.PROMOTIONS.items():
            with self.subTest(partner=pid):
                rows, _ = self.snapshot()
                self.assertEqual(rows[ids[2]]['counters'], (0,) * 8)
                before = store.path.read_bytes()
                result, packets = self.request(quest_protocol.COMMIT_REQ, ids[2])
                self.assertEqual(result, -1)
                self.assertEqual(self.snapshot(packets)[0][ids[2]]['counters'][0], 0)
                self.assertEqual(store.path.read_bytes(), before)

                draft = copy.deepcopy(store.state)
                offer = Offer('fixture.boolean.promotion', int(promotion.PROMOTE_ROWS[pid]['nCostItemId']),
                              1, 'points', 0, 1)
                store._deliver(draft, offer, 1)
                store._commit(draft)
                before = store.path.read_bytes()
                self.assertEqual(self.snapshot()[0][ids[2]]['counters'], (0,) * 8)
                self.assertEqual(self.request(quest_protocol.COMMIT_REQ, ids[2])[0], -1)
                self.assertEqual(store.path.read_bytes(), before)
                self.assertTrue(promotion.complete_offline_event(
                    store, *partner_state.PROMOTION_EVENTS[pid], role_level=self.session.role['level']))
                before = store.path.read_bytes()
                rows, _ = self.snapshot()
                self.assertEqual(rows[ids[2]]['counters'], (1, 0, 0, 0, 0, 0, 0, 0))
                self.assertEqual(store.path.read_bytes(), before)
                cold = PurchaseStore(store.path, store.actor, store.policies)
                rows, _ = read_snapshot(self.session.calendar.force_quick.snapshot(cold.state))
                self.assertEqual(rows[ids[2]]['counters'][0], 1)
                result, packets = self.request(quest_protocol.COMMIT_REQ, ids[2])
                self.assertEqual(result, 0)
                rows, completed = self.snapshot(packets)
                self.assertNotIn(ids[2], rows)
                self.assertIn(ids[2], completed)

    def test_six_third_stage_expiry_failure_retry_replay_and_reload(self):
        store = self.prepare(mask=3, watched=1, materials=3)
        now = int(store.wall_clock())
        draft = copy.deepcopy(store.state)
        for item in tuple(draft.items):
            if item.template_id in {int(r['nCostItemId']) for r in promotion.PROMOTE_ROWS.values()}:
                draft.items[draft.items.index(item)] = replace(item, expire_time=now, expire_duration=60)
        store._commit(draft)
        for pid, (_, ids, _) in promotion.PROMOTIONS.items():
            with self.subTest(partner=pid):
                rows, _ = self.snapshot()
                self.assertEqual(rows[ids[2]]['counters'][0], 0)
                money = store.state.wallets['bound_silver']
                self.assertEqual(self.request(quest_protocol.COMMIT_REQ, ids[2])[0], -1)
                self.assertEqual(store.state.partners['promotion_quests'][str(pid)]['reward_mask'], 3)
                self.assertEqual(store.state.wallets['bound_silver'], money)
                self.assertTrue(promotion.complete_offline_event(
                    store, *partner_state.PROMOTION_EVENTS[pid], role_level=self.session.role['level']))
                self.assertEqual(self.snapshot()[0][ids[2]]['counters'][0], 1)
                before, state = store.path.read_bytes(), copy.deepcopy(store.state)
                with patch('native_inventory_store.atomic_replace', side_effect=OSError('promotion disk full')):
                    result, _ = self.request(quest_protocol.COMMIT_REQ, ids[2])
                self.assertEqual(result, -1)
                self.assertEqual(store.state, state)
                self.assertEqual(store.path.read_bytes(), before)
                result, packets = self.request(quest_protocol.COMMIT_REQ, ids[2])
                self.assertEqual(result, 0)
                rows, done = self.snapshot(packets)
                self.assertNotIn(ids[2], rows)
                self.assertTrue(set(ids) <= done)
                before = store.path.read_bytes()
                self.assertEqual(self.request(quest_protocol.COMMIT_REQ, ids[2])[0], -1)
                self.assertEqual(store.path.read_bytes(), before)

                material = int(promotion.PROMOTE_ROWS[pid]['nCostItemId'])
                self.assertEqual(sum(i.count for i in store._exchange_candidates(store.state, material)), 1)
                # 真实会话已清理过期三本；剧情完成只新发一本有效奖励。
                self.assertEqual(sum(i.count for i in store.state.items
                                     if i.template_id == material and i.expire_time == now), 0)
                raw = integration.partner_request(partner_protocol.ADVANCED_REQ,
                    self.session.role['actor_id'], struct.pack('>i', pid))
                before_state = copy.deepcopy(store.state)
                packets = self.session.handle_request(partner_protocol.ADVANCED_REQ, raw)
                reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == partner_protocol.ADVANCED_RSP)
                self.assertEqual(struct.unpack_from('>ii', reply, 12), (pid, -120008))
                self.assertEqual(store.state, before_state)
                self.assertEqual(store.path.read_bytes(), before)

                draft = copy.deepcopy(store.state)
                offer = Offer('fixture.valid.promotion', material, 2, 'points', 0, 1)
                store._deliver(draft, offer, 1)
                store._commit(draft)
                packets = self.session.handle_request(partner_protocol.ADVANCED_REQ, raw)
                reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == partner_protocol.ADVANCED_RSP)
                self.assertEqual(struct.unpack_from('>ii', reply, 12), (pid, 0))
                self.assertEqual(sum(i.count for i in store._exchange_candidates(store.state, material)), 0)
                self.assertEqual(store.state.partners['owned'][str(pid)]['advanced'], 1)
        cold = PurchaseStore(store.path, store.actor, store.policies)
        self.assertEqual(cold.state.partners, store.state.partners)
        self.assertEqual(cold.state.wallets['bound_silver'], 12_000_000)
        rows, done = read_snapshot(self.session.calendar.force_quick.snapshot(cold.state))
        self.assertEqual(rows, {})
        self.assertEqual(done, set(promotion.QUESTS))

    def test_six_direct_promotions_keep_offline_video_registration_without_second_reward(self):
        store = self.prepare(mask=1, materials=3)
        for pid, (_, ids, _) in promotion.PROMOTIONS.items():
            with self.subTest(partner=pid):
                body = struct.pack('>i', pid)
                raw = integration.partner_request(partner_protocol.ADVANCED_REQ,
                                                  self.session.role['actor_id'], body)
                packets = self.session.handle_request(partner_protocol.ADVANCED_REQ, raw)
                reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == partner_protocol.ADVANCED_RSP)
                self.assertEqual(struct.unpack_from('>ii', reply, 12), (pid, 0))
                self.assertEqual(store.state.partners['promotion_quests'][str(pid)]['video_watched'], 0)
                money = store.state.wallets['bound_silver']
                self.assertEqual(self.request(quest_protocol.COMMIT_REQ, ids[1])[0], 0)
                self.assertEqual(store.state.wallets['bound_silver'], money)
                rows, done = self.snapshot()
                self.assertTrue(set(ids) <= done)
                self.assertFalse(set(ids) & rows.keys())

    def test_six_offline_three_stage_chains_then_native_promotion(self):
        store = self.prepare()
        for pid, (_, ids, _) in promotion.PROMOTIONS.items():
            with self.subTest(partner=pid):
                for stage, quest_id in enumerate(ids):
                    if stage == 2:
                        self.assertEqual(self.request(quest_protocol.COMMIT_REQ, quest_id)[0], -1)
                        self.assertTrue(promotion.complete_offline_event(
                            store, *partner_state.PROMOTION_EVENTS[pid], role_level=self.session.role['level']))
                    self.assertEqual(self.request(quest_protocol.ACCEPT_REQ, quest_id)[0], 0)
                    result, packets = self.request(quest_protocol.COMMIT_REQ, quest_id)
                    self.assertEqual(result, 0)
                    rows, done = self.snapshot(packets)
                    self.assertTrue(set(ids[:stage + 1]) <= done)
                    self.assertNotIn(quest_id, rows)
                money = store.state.wallets['bound_silver']
                raw = integration.partner_request(partner_protocol.ADVANCED_REQ,
                    self.session.role['actor_id'], struct.pack('>i', pid))
                packets = self.session.handle_request(partner_protocol.ADVANCED_REQ, raw)
                reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == partner_protocol.ADVANCED_RSP)
                self.assertEqual(struct.unpack_from('>ii', reply, 12), (pid, 0))
                self.assertEqual(store.state.wallets['bound_silver'], money)
                self.assertEqual(store.state.partners['owned'][str(pid)]['advanced'], 1)
                material = int(promotion.PROMOTE_ROWS[pid]['nCostItemId'])
                self.assertEqual(sum(i.count for i in store._exchange_candidates(store.state, material)), 0)
                saved = store.path.read_bytes()
                self.session.handle_request(partner_protocol.ADVANCED_REQ, raw)
                self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(store.state.wallets['bound_silver'], 36_000_000)
        packet = self.session.calendar.force_quick.snapshot(store.state)
        rows, done = read_snapshot(packet)
        self.assertEqual(rows, {})
        self.assertEqual(done, set(promotion.QUESTS))
        sys.path.insert(0, str(ROOT / 'static' / 'mall'))
        from emulate_empty_actor import CPU
        self.assertEqual(CPU(packet[12:]).run(0x3ace3a0), (0, len(packet) - 12))


if __name__ == '__main__':
    unittest.main()

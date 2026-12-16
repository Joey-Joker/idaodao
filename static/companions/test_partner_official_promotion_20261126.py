import copy
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

import native_partner_catalog as catalog
import companion_rewards
from native_force_quick import ForceQuick
from native_partners import NativePartners
from native_purchase_store import ItemPolicy, Offer, PurchaseError, PurchaseStore
import partner_promotion_quests as promotion
import partner_protocol
import partner_state
import quest_protocol

ACTOR = 0x100000010001
NOW = 1795700000
EVENTS = {1: (14065, 517175), 2: (14068, 517178), 4: (14066, 517176),
          5: (14067, 517177), 7: (14063, 517173), 8: (14064, 517174)}
POLICIES = {int(row['nCostItemId']): ItemPolicy('normal', 9999, allowed_flags=(0, 1))
            for row in catalog.tables()['promote']}
POLICIES.update({tid: ItemPolicy('normal', 9999, allowed_flags=(0, 1))
                 for rule in catalog.tables()['promote']
                 for tid in companion_rewards.rows()[rule['nCompleteRewardId']]['m_nItemIdArray']})


class OfficialPromotionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'promotion.json'
        self.store = PurchaseStore(self.path, ACTOR, POLICIES, wall_clock=lambda: NOW)
        draft = copy.deepcopy(self.store.state)
        for pid in promotion.PROMOTIONS:
            row = partner_state.new_partner()
            row.update(level=107, friendly=promotion._favor_limit(pid))
            draft.partners['owned'][str(pid)] = row
        self.store._commit(draft)
        self.attach(self.store)

    def attach(self, store):
        self.store = store
        self.role = dict(actor_id=ACTOR, career=2, level=107)
        mall = SimpleNamespace(store=store, actor=ACTOR, _restore=lambda: None,
                               snapshot_packets=lambda: [], money=lambda: b'money')
        quick = ForceQuick(None, mall, self.role, 'promotion-test', lambda *a, **k: None,
                           clock=lambda: NOW)
        self.session = SimpleNamespace(active=(None, None, mall), role=self.role,
                                       calendar=SimpleNamespace(force_quick=quick))

    def reload(self):
        self.attach(PurchaseStore(self.path, ACTOR, POLICIES, wall_clock=lambda: NOW))

    def request(self, pid, stage, mid=quest_protocol.COMMIT_REQ, *, actor=ACTOR):
        qid = promotion.PROMOTIONS[pid][1][stage]
        body = struct.pack('>IB', qid, 0)
        if mid == quest_protocol.COMMIT_REQ:
            body += bytes(4)
        raw = struct.pack('>IIQQI', 28 + len(body), mid, 1, actor, mid) + body
        packets = promotion.handle_request(self.session, mid, raw)
        response = {quest_protocol.COMMIT_REQ: quest_protocol.COMMIT_RSP,
                    quest_protocol.ACCEPT_REQ: quest_protocol.ACCEPT_RSP}[mid]
        packet = next(p for p in packets if int.from_bytes(p[4:8], 'big') == response)
        return int.from_bytes(packet[16:20], 'big', signed=True), packets

    def video_click(self, pid):
        self.assertEqual(self.request(pid, 0)[0], 0)
        self.assertEqual(self.request(pid, 1)[0], 0)

    def finish(self, pid):
        return promotion.complete_offline_event(self.store, *EVENTS[pid], role_level=self.role['level'])

    def rows(self):
        accepted, done = promotion.snapshot_rows(self.store, self.store.state, self.role['level'], NOW)
        return {r.quest_id: r for r in accepted}, done

    def material_count(self, pid):
        tid = int(promotion.PROMOTE_ROWS[pid]['nCostItemId'])
        return sum(item.count for item in self.store._exchange_candidates(self.store.state, tid))

    def test_original_event_mapping_and_reward_quantities_are_byte_verified(self):
        evidence = json.loads((Path(__file__).parent /
            'partner_promotion_display_resource_evidence_20261125.json').read_text(encoding='utf-8'))
        self.assertEqual(partner_state.PROMOTION_EVENTS, EVENTS)
        with Path(evidence['source']).open('rb') as source:
            for pid, (event, map_id) in EVENTS.items():
                with self.subTest(partner=pid):
                    group = evidence['groups'][str(pid)]
                    source.seek(group['offset'])
                    self.assertEqual(hashlib.sha256(source.read(group['size'])).hexdigest(), group['sha256'])
                    goal, = [r['attributes'] for r in group['quests'][2]['children'] if r['tag'] == 'request']
                    self.assertEqual(goal['enumGoal'], 'QRT_COMPLETE_EVENT')
                    self.assertEqual((int(goal['dwGoalParam1']), int(goal['nGoalParam2'])), (event, map_id))
                    from companion_rewards import rows
                    rule = promotion.PROMOTE_ROWS[pid]
                    rewards = [rows()[rid] for rid in rule['nRewardIds'].split(';') if rid]
                    self.assertEqual([r['m_nItemNumArray'] for r in rewards], [[1], [1], [1]])
                    self.assertEqual([r['m_nItemIdArray'] for r in rewards],
                                     [[int(rule['nCostItemId'])]] * 3)

    def test_three_materials_do_not_complete_a_story_event(self):
        for pid in EVENTS:
            with self.subTest(partner=pid):
                self.video_click(pid)
                draft = copy.deepcopy(self.store.state)
                offer = Offer('fixture.third-material', int(promotion.PROMOTE_ROWS[pid]['nCostItemId']),
                              1, 'points', 0, 1)
                self.store._deliver(draft, offer, 1)
                self.store._commit(draft)
                saved = self.path.read_bytes()
                qid = promotion.PROMOTIONS[pid][1][2]
                self.assertEqual(self.rows()[0][qid].counters, (0,) * 8)
                self.assertEqual(self.request(pid, 2)[0], -1)
                self.assertEqual(self.path.read_bytes(), saved)

    def test_six_zero_material_chains_finish_event_then_promote_once(self):
        for pid in EVENTS:
            with self.subTest(partner=pid):
                self.assertEqual(self.material_count(pid), 0)
                self.video_click(pid)
                self.assertEqual(self.material_count(pid), 2)
                self.assertEqual(self.request(pid, 2)[0], -1)
                before = copy.deepcopy(self.store.state)
                self.assertTrue(self.finish(pid))
                self.assertEqual(self.store.state.items, before.items)
                self.assertEqual(self.store.state.wallets, before.wallets)
                self.reload()
                qid = promotion.PROMOTIONS[pid][1][2]
                self.assertEqual(self.rows()[0][qid].counters, (1, 0, 0, 0, 0, 0, 0, 0))
                self.assertEqual(self.request(pid, 2)[0], 0)
                self.assertEqual(self.material_count(pid), 3)
                self.assertIn(qid, self.rows()[1])
                mall = self.session.active[2]
                service = NativePartners(mall, self.role, lambda *a, **k: None)
                body = struct.pack('>i', pid)
                raw = struct.pack('>IIQQI', 32, partner_protocol.ADVANCED_REQ, pid,
                                  ACTOR, partner_protocol.ADVANCED_REQ) + body
                before_money = dict(self.store.state.wallets)
                packets = service.handle_request(partner_protocol.ADVANCED_REQ, raw)
                response = next(p for p in packets if int.from_bytes(p[4:8], 'big')
                                == partner_protocol.ADVANCED_RSP)
                self.assertEqual(struct.unpack_from('>ii', response, 12), (pid, 0))
                self.assertEqual(self.material_count(pid), 0)
                self.assertEqual(self.store.state.partners['owned'][str(pid)]['advanced'], 1)
                self.assertEqual(self.store.state.wallets['bound_silver'], before_money['bound_silver'])
                saved = self.path.read_bytes()
                service.handle_request(partner_protocol.ADVANCED_REQ, raw)
                self.assertEqual(self.path.read_bytes(), saved)
                self.assertEqual(self.request(pid, 2)[0], -1)
                self.assertEqual(self.path.read_bytes(), saved)
                self.assertFalse(self.finish(pid))
        self.reload()
        self.assertEqual(self.store.state.wallets['bound_silver'], 36_000_000)
        self.assertEqual(self.rows()[0], {})
        self.assertEqual(self.rows()[1], set(promotion.QUESTS))

    def test_event_rejects_wrong_map_unknown_event_and_missing_prerequisites(self):
        for event, map_id in ((14065, 517173), (99999, 517175), (14065.0, 517175)):
            with self.subTest(event=event, map_id=map_id):
                before = self.path.read_bytes()
                with self.assertRaises(PurchaseError):
                    promotion.complete_offline_event(self.store, event, map_id, role_level=107)
                self.assertEqual(self.path.read_bytes(), before)
        with self.assertRaises(PurchaseError):
            self.finish(1)
        self.assertEqual(self.request(1, 0)[0], 0)
        with self.assertRaises(PurchaseError):
            self.finish(1)
        self.assertEqual(self.request(1, 1)[0], 0)
        with self.assertRaises(PurchaseError):
            promotion.complete_offline_event(self.store, *EVENTS[1], role_level=106)
        self.assertTrue(self.finish(1))
        self.assertNotIn('completed_event_id', self.store.state.partners['promotion_quests'].get('7', {}))

    def test_event_save_failure_rolls_back_and_same_completion_can_retry(self):
        self.video_click(1)
        saved, before = self.path.read_bytes(), copy.deepcopy(self.store.state)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('promotion event disk full')):
            with self.assertRaisesRegex(OSError, 'event disk full'):
                self.finish(1)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.reload()
        self.assertTrue(self.finish(1))
        saved = self.path.read_bytes()
        self.assertFalse(self.finish(1))
        self.assertEqual(self.path.read_bytes(), saved)
        self.reload()
        self.assertFalse(self.finish(1))

    def test_third_reward_save_failure_and_reload_do_not_double_grant(self):
        self.video_click(1)
        self.finish(1)
        saved, before = self.path.read_bytes(), copy.deepcopy(self.store.state)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('promotion reward disk full')):
            self.assertEqual(self.request(1, 2)[0], -1)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.store.state, before)
        self.reload()
        self.assertEqual(self.request(1, 2)[0], 0)
        self.assertEqual(self.material_count(1), 3)
        saved = self.path.read_bytes()
        self.reload()
        self.assertEqual(self.request(1, 2)[0], -1)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_concurrent_event_completion_and_commit_grant_only_once(self):
        self.video_click(1)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.finish(1), range(2)))
        self.assertEqual(sorted(results), [False, True])
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.request(1, 2)[0], range(2)))
        self.assertEqual(sorted(results), [-1, 0])
        self.assertEqual(self.material_count(1), 3)
        self.assertEqual(self.store.state.wallets['bound_silver'], 6_000_000)

    def test_legacy_settled_rewards_cannot_be_relabelled_as_story_completion(self):
        self.video_click(1)
        draft = copy.deepcopy(self.store.state)
        draft.partners['promotion_quests']['1']['reward_mask'] = 7
        self.store._commit(draft)
        saved = self.path.read_bytes()
        with self.assertRaisesRegex(PurchaseError, '已结算'):
            self.finish(1)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertNotIn('completed_event_id', self.store.state.partners['promotion_quests']['1'])

    def test_legacy_rows_keep_rewards_without_inventing_event_completion(self):
        draft = copy.deepcopy(self.store.state)
        masks = ((0, 0), (1, 0), (3, 1), (7, 1))
        for pid, (mask, watched) in zip(EVENTS, masks):
            draft.partners['promotion_quests'][str(pid)] = dict(
                accepted_at=NOW - 10, video_watched=watched, reward_mask=mask)
        self.store._commit(draft)
        before = copy.deepcopy(self.store.state.partners)
        self.reload()
        self.assertEqual(self.store.state.partners, before)
        self.assertIs(partner_state.migrate(before, 253), before)
        rows, done = self.rows()
        self.assertEqual(rows[promotion.PROMOTIONS[4][1][2]].counters, (0,) * 8)
        self.assertIn(promotion.PROMOTIONS[5][1][2], done)
        self.assertTrue(all('completed_event_id' not in q for q in before['promotion_quests'].values()))

    def test_event_state_rejects_wrong_partner_event_bool_and_premature_completion(self):
        self.video_click(1)
        for event in (True, '14065', 14063, 0):
            with self.subTest(event=event):
                draft = copy.deepcopy(self.store.state)
                draft.partners['promotion_quests']['1']['completed_event_id'] = event
                with self.assertRaises(PurchaseError):
                    self.store._commit(draft)
        for mask, watched in ((0, 0), (1, 0), (7, 0)):
            with self.subTest(mask=mask, watched=watched):
                draft = copy.deepcopy(self.store.state)
                draft.partners['promotion_quests']['1'].update(
                    reward_mask=mask, video_watched=watched, completed_event_id=14065)
                with self.assertRaises(PurchaseError):
                    self.store._commit(draft)

    def test_wrong_actor_and_future_stage_cannot_write_event_or_rewards(self):
        saved = self.path.read_bytes()
        self.assertEqual(self.request(1, 2)[0], -1)
        self.assertEqual(self.request(1, 1, actor=ACTOR + 1)[0], -1)
        self.assertEqual(self.path.read_bytes(), saved)
        self.video_click(1)
        self.assertNotIn('completed_event_id', self.store.state.partners['promotion_quests']['1'])

    def test_real_career_session_six_chains_and_fresh_login(self):
        from static.companions.test_partner_promotion_display_20261125 import (
            PartnerPromotionDisplayTests, read_snapshot)
        import static.test_career_session_integration as integration

        fixture = PartnerPromotionDisplayTests()
        fixture.setUp()
        try:
            store = fixture.prepare()
            for pid, target in EVENTS.items():
                with self.subTest(partner=pid):
                    ids = promotion.PROMOTIONS[pid][1]
                    for qid in ids[:2]:
                        self.assertEqual(fixture.request(quest_protocol.ACCEPT_REQ, qid)[0], 0)
                        self.assertEqual(fixture.request(quest_protocol.COMMIT_REQ, qid)[0], 0)
                    self.assertEqual(fixture.request(quest_protocol.COMMIT_REQ, ids[2])[0], -1)
                    self.assertTrue(promotion.complete_offline_event(store, *target, role_level=107))
                    snapshot = fixture.session.calendar.force_quick.snapshot(store.state)
                    self.assertEqual(read_snapshot(snapshot)[0][ids[2]]['counters'],
                                     (1, 0, 0, 0, 0, 0, 0, 0))
                    self.assertEqual(fixture.request(quest_protocol.ACCEPT_REQ, ids[2])[0], 0)
                    self.assertEqual(fixture.request(quest_protocol.COMMIT_REQ, ids[2])[0], 0)
                    tid = int(promotion.PROMOTE_ROWS[pid]['nCostItemId'])
                    self.assertEqual(sum(i.count for i in store._exchange_candidates(store.state, tid)), 3)
                    mid = partner_protocol.ADVANCED_REQ
                    raw = integration.partner_request(mid, fixture.session.role['actor_id'], struct.pack('>i', pid))
                    packets = fixture.session.handle_request(mid, raw)
                    reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == partner_protocol.ADVANCED_RSP)
                    self.assertEqual(struct.unpack_from('>ii', reply, 12), (pid, 0))
                    self.assertEqual(sum(i.count for i in store._exchange_candidates(store.state, tid)), 0)
            previous = copy.deepcopy(store.state.partners)
            fresh = fixture.fresh()
            fixture.login(fresh)
            fixture.select(fresh, fixture.session.role)
            self.assertEqual(fresh.active[2].store.state.partners, previous)
            rows, done = read_snapshot(fresh.calendar.force_quick.snapshot(fresh.active[2].store.state))
            self.assertFalse(rows)
            self.assertEqual(done, set(promotion.QUESTS))
        finally:
            fixture.tearDown()


if __name__ == '__main__':
    unittest.main()

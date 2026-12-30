"""本地离线双倍规则：临时存档中的入场、退款、通关与奖励防重。"""
import copy
import struct
import unittest
from collections import Counter
from unittest.mock import patch

from static.yulingong import test_yulingong_entry_reward as entry_fixture
from dungeon_journal import claim, reward_key
from native_dungeon_runtime import actor_id
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_travel import Travel
from native_yulingong import (battle_rows, prepare_death, prepare_victory,
                              random_reward_items)
from yulingong_affixes import node_info
from yulingong_catalog import node_at
from yulingong_fire import action as fire_action, tick as fire_tick
from yulingong_state import ensure, progress
import yulingong_protocol as wire


class YulingongLocalRewardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reward_policies = dict(MallCatalog().policies)
        cls.reward_policies.update(entry_fixture.POLICIES)

    def setUp(self):
        backup = patch('gm_core.backup_store', return_value=None)
        backup.start()
        self.addCleanup(backup.stop)
        entry_fixture.YulingongEntryRewardTests.setUp(self)
        self.mall.store.policies.update(self.reward_policies)
        self.tick = 0
        self.cost = int(node_at(1, 1, 1)['Tili'])

    def request_entry(self, *, double=1, training=False):
        self.tick += 1
        body = struct.pack('>4iB', 1, 0, 0, double, int(training))
        raw = entry_fixture.request(wire.CHALLENGE, body, tick=self.tick)
        return raw, self.service.handle_request(wire.CHALLENGE, raw)

    def enter(self, *, double=1, training=False):
        raw, packets = self.request_entry(double=double, training=training)
        self.assertEqual(packets[0], wire.challenge_reply(1, 1, 1, 0, entry_fixture.ACTOR))
        return raw

    def arrive(self):
        self.assertTrue(self.c.travel.loaded(43001, 2))
        self.assertEqual(self.mall.store.state.travel['instance']['phase'], 'active')
        self.assertIsNone(self.mall.store.state.travel['pending'])

    def leave(self):
        self.tick += 1
        raw = entry_fixture.request(wire.QUIT, struct.pack('>i', 0), tick=self.tick)
        packets = self.service.handle_request(wire.QUIT, raw)
        self.assertEqual(packets[0], wire.quit_reply(0))
        self.assertTrue(self.c.travel.loaded(10012, 3))
        self.assertIsNone(self.mall.store.state.travel['instance'])
        self.assertIsNone(self.mall.store.state.travel['pending'])

    def victory_draft(self):
        proposed = copy.deepcopy(self.mall.store.state)
        context = proposed.travel['instance']
        rows = battle_rows(context)
        fire_action(proposed, 'start', 1000)
        for row in rows[:3]:
            prepare_death(proposed, rows, actor_id(context['id'], row['boss_id']), now=1000)
        fire = context['yulingong']['fire']
        while fire['quality'] < 100:
            while fire['temp'] < 830:
                fire_action(proposed, 'heat', 1000)
            fire_action(proposed, 'forge', 1000)
        prepare_victory(proposed, rows, now=1000)
        self.assertEqual(context['phase'], 'complete')
        return proposed, rows

    def reopen(self):
        return entry_fixture.TestMall(self.path, policies=self.reward_policies)

    @staticmethod
    def reward_counts(rows):
        result = Counter()
        for row in rows:
            result[row['template'], int(row['bound'])] += row['count']
        return result

    @staticmethod
    def inventory_counts(state):
        result = Counter()
        for item in state.items:
            result[item.template_id, item.flags] += item.count if isinstance(item, NormalItem) else 1
        return result

    def test_double_entry_pays_and_counts_only_once_then_exit_does_not_refund(self):
        before = copy.deepcopy(self.mall.store.state)
        raw = self.enter()
        reserved = self.mall.store.state
        self.assertEqual(progress(reserved.travel)['stamina'], 100 - 2 * self.cost)
        self.assertEqual(reserved.travel['pending']['yulingong_stamina'], 2 * self.cost)
        self.assertEqual(node_info(reserved.travel, 1)['attempts'], 0)
        self.assertEqual(reserved.wallets, before.wallets)
        self.assertEqual(self.service.handle_request(wire.CHALLENGE, raw), [])
        self.arrive()
        paid = copy.deepcopy(self.mall.store.state)
        self.assertEqual(node_info(paid.travel, 1)['attempts'], 1)
        self.assertEqual(paid.wallets.get('native_money_27', 0),
                         before.wallets.get('native_money_27', 0) + 400)
        self.arrive()
        self.assertEqual(self.service.handle_request(wire.CHALLENGE, raw), [])
        self.assertEqual(self.mall.store.state, paid)
        self.leave()
        restored = self.reopen().store.state
        self.assertEqual(progress(restored.travel)['stamina'], 100 - 2 * self.cost)
        self.assertEqual(node_info(restored.travel, 1)['attempts'], 1)
        self.assertEqual(restored.wallets, paid.wallets)

    def test_double_random_reward_delivers_twice_same_roll_and_never_repeats(self):
        self.enter()
        self.arrive()
        original = copy.deepcopy(self.mall.store.state)
        single_context = copy.deepcopy(original.travel['instance'])
        single_context['yulingong']['double_drop'] = 0
        expected = self.reward_counts(random_reward_items(single_context))
        expected = Counter({key: count * 2 for key, count in expected.items()})
        proposed, rows = self.victory_draft()
        context = proposed.travel['instance']
        key = reward_key(f'yulingong:{context["id"]}:1')
        queued = proposed.travel['dungeons']['pending'][key]['items']
        self.assertEqual(self.reward_counts(queued), expected)
        self.assertEqual(proposed.wallets, original.wallets)
        self.mall.store._commit(proposed)
        self.assertEqual(len(claim(self.mall.store, only=key)), 1)
        delivered = copy.deepcopy(self.mall.store.state)
        self.assertEqual(self.inventory_counts(delivered) - self.inventory_counts(original), expected)
        duplicate = copy.deepcopy(delivered)
        prepare_victory(duplicate, rows, now=1000)
        self.assertEqual(duplicate, delivered)
        self.assertEqual(claim(self.mall.store, only=key), [])
        reopened = self.reopen()
        self.assertEqual(claim(reopened.store, only=key), [])
        self.assertEqual(reopened.store.state.travel, delivered.travel)
        self.assertEqual(reopened.store.state.items, delivered.items)
        self.assertEqual(reopened.store.state.wallets, delivered.wallets)

    def test_double_first_clear_forge_score_is_single_and_reclear_does_not_add_it(self):
        score = int(node_at(1, 1, 1)['FirstPassForgeScore'])
        self.enter()
        self.arrive()
        proposed, _ = self.victory_draft()
        self.mall.store._commit(proposed)
        self.assertEqual(progress(proposed.travel)['forge_total_score'], score)
        self.leave()
        self.enter()
        self.arrive()
        repeated, _ = self.victory_draft()
        self.mall.store._commit(repeated)
        restored = self.reopen().store.state
        self.assertEqual(progress(restored.travel)['forge_total_score'], score)
        self.assertEqual(progress(restored.travel)['cleared_nodes'], [1])
        self.assertEqual(node_info(restored.travel, 1)['attempts'], 2)
        self.assertEqual(len(restored.travel['dungeons']['pending']), 2)

    def test_training_has_no_cost_count_rewards_or_forge_score(self):
        before = copy.deepcopy(self.mall.store.state)
        self.enter(double=0, training=True)
        self.arrive()
        proposed, _ = self.victory_draft()
        self.mall.store._commit(proposed)
        self.leave()
        state = self.reopen().store.state
        self.assertEqual(progress(state.travel)['stamina'], 100)
        self.assertEqual(node_info(state.travel, 1)['attempts'], 0)
        self.assertEqual(progress(state.travel)['forge_total_score'], 0)
        self.assertEqual(progress(state.travel)['cleared_nodes'], [])
        self.assertEqual(state.wallets, before.wallets)
        self.assertEqual(state.items, before.items)
        self.assertFalse(state.travel.get('dungeons', {}).get('pending', {}))

    def test_training_plus_double_rejects_without_reservation_or_disk_change(self):
        before = copy.deepcopy(self.mall.store.state)
        raw = self.path.read_bytes()
        _, packets = self.request_entry(training=True)
        self.assertEqual(packets[0], wire.challenge_reply(1, 1, 1, -1, entry_fixture.ACTOR))
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.path.read_bytes(), raw)

    def test_single_cost_balance_cannot_pay_for_double_entry(self):
        proposed = copy.deepcopy(self.mall.store.state)
        ensure(proposed.travel).update(stamina=self.cost, stamina_at=1000)
        self.mall.store._commit(proposed)
        before = copy.deepcopy(self.mall.store.state)
        raw = self.path.read_bytes()
        _, packets = self.request_entry()
        self.assertEqual(packets[0], wire.challenge_reply(1, 1, 1, -1, entry_fixture.ACTOR))
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.path.read_bytes(), raw)

    def test_cancelled_double_load_refunds_full_cost_and_never_counts(self):
        wallets = copy.deepcopy(self.mall.store.state.wallets)
        self.enter()
        self.assertFalse(self.c.travel.loaded(43002, 2))
        self.c.travel.cancel_pending()
        state = self.reopen().store.state
        self.assertEqual(progress(state.travel)['stamina'], 100)
        self.assertEqual(node_info(state.travel, 1)['attempts'], 0)
        self.assertEqual(state.wallets, wallets)
        self.assertIsNone(state.travel['instance'])
        self.assertIsNone(state.travel['pending'])

    def test_double_load_timeout_refunds_without_a_challenge_count(self):
        self.c.travel.clock = lambda: 100
        self.enter()
        self.c.travel.clock = lambda: 160
        self.c.travel.poll_replies()
        state = self.reopen().store.state
        self.assertEqual(progress(state.travel)['stamina'], 100)
        self.assertEqual(node_info(state.travel, 1)['attempts'], 0)
        self.assertIsNone(state.travel['instance'])
        self.assertIsNone(state.travel['pending'])

    def test_pending_double_restart_refunds_without_a_challenge_count(self):
        self.enter()
        reopened = self.reopen()
        Travel(reopened, self.role, 'local-double-pending-restart', lambda *_a, **_k: None,
               lambda *_a, **_k: [], self.c.travel.location)
        state = self.reopen().store.state
        self.assertEqual(progress(state.travel)['stamina'], 100)
        self.assertEqual(node_info(state.travel, 1)['attempts'], 0)
        self.assertIsNone(state.travel['instance'])
        self.assertIsNone(state.travel['pending'])

    def test_failed_double_battle_keeps_arrival_reward_and_challenge_count(self):
        self.enter()
        self.arrive()
        paid = copy.deepcopy(self.mall.store.state)
        proposed = copy.deepcopy(paid)
        fire_action(proposed, 'start', 1000)
        self.assertTrue(fire_tick(proposed, 1300))
        self.assertEqual(proposed.travel['instance']['yulingong']['fire']['phase'], 'failed')
        self.mall.store._commit(proposed)
        self.leave()
        state = self.reopen().store.state
        self.assertEqual(progress(state.travel)['stamina'], 100 - 2 * self.cost)
        self.assertEqual(node_info(state.travel, 1)['attempts'], 1)
        self.assertEqual(state.wallets, paid.wallets)
        self.assertEqual(progress(state.travel)['cleared_nodes'], [])
        self.assertFalse(state.travel.get('dungeons', {}).get('pending', {}))

    def test_failed_double_arrival_write_is_atomic_and_retry_counts_once(self):
        self.enter()
        before = copy.deepcopy(self.mall.store.state)
        raw = self.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=OSError('local double arrival failure')):
            with self.assertRaisesRegex(OSError, 'local double arrival failure'):
                self.c.travel.loaded(43001, 2)
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.path.read_bytes(), raw)
        self.assertEqual(node_info(self.reopen().store.state.travel, 1)['attempts'], 0)
        self.arrive()
        state = self.reopen().store.state
        self.assertEqual(state.wallets.get('native_money_27', 0), 400)
        self.assertEqual(node_info(state.travel, 1)['attempts'], 1)
        self.assertEqual(progress(state.travel)['stamina'], 100 - 2 * self.cost)

    def test_failed_double_victory_write_can_retry_without_duplicate_rewards(self):
        self.enter()
        self.arrive()
        before = copy.deepcopy(self.mall.store.state)
        raw = self.path.read_bytes()
        proposed, rows = self.victory_draft()
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=OSError('local double victory failure')):
            with self.assertRaisesRegex(OSError, 'local double victory failure'):
                self.mall.store._commit(proposed)
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.path.read_bytes(), raw)
        self.mall.store._commit(proposed)
        saved = copy.deepcopy(self.mall.store.state)
        duplicate = copy.deepcopy(saved)
        prepare_victory(duplicate, rows, now=1000)
        self.assertEqual(duplicate, saved)
        self.assertEqual(len(saved.travel['dungeons']['pending']), 1)
        self.assertEqual(saved.wallets, before.wallets)
        self.assertEqual(self.reopen().store.state.travel, saved.travel)


if __name__ == '__main__':
    unittest.main()

"""真实成就奖励与切磋 outbox 的原子保存；仅使用临时角色存档。"""
from base64 import b64decode
from copy import deepcopy
import json
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CORE), str(CORE / 'static'), str(CORE / 'static/mall'),
                str(CORE / 'static/identity')]

import achievement_protocol as wire
import native_inventory_store
import native_purchase_store
import test_achievement_system as achievement_fixture
import test_native_mall as mall_fixture
from achievement_duel_store import JOURNAL_FILE, OUTBOX_FILE
from achievement_events import record_player_duel_result
from achievement_progress import levels
from achievement_state import ensure
from native_achievements import Achievements, handle_completion
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore


class AchievementDuelRewardsTests(unittest.TestCase):
    STAMP = 1900000000
    REWARD_IDS = (26, 1060, 21001)

    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()

    def setUp(self):
        self.fixture = mall_fixture.MallTests()
        self.fixture.catalog = self.catalog
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.mall = self.fixture.attach(ordinary_history=False)
        self.store = self.mall.store
        self.root = self.store.path.parent
        self.store.wall_clock = lambda: self.STAMP
        self.store.recover_duel_victories()
        self.role = dict(actor_id=self.store.actor, career=5, level=150)
        self.events = []
        draft = deepcopy(self.store.state)
        for aid in self.REWARD_IDS:
            achievement_fixture.AchievementIntegrationTests.satisfy(self, draft, aid)
        record_player_duel_result(draft, True, 45)
        ensure(draft)['completed']['201'] = self.STAMP - 10
        draft.actor_experience = dict(level=150, current=17, extra=23, extra_ratio=7)
        self.store._commit(draft)
        self.mall._restore()
        self.wallets_before = dict(self.store.state.wallets)
        self.loser = PurchaseStore(self.root / 'opponent-arbitrary.fixture',
                                   self.store.actor + 1, self.store.policies,
                                   wall_clock=lambda: self.STAMP)
        self.loser._commit(deepcopy(self.loser.state))

    def emit(self, event, **values):
        self.events.append((event, values))

    def queue_win(self):
        self.loser._commit(deepcopy(self.loser.state), duel_victory=(
            'a' * 32, self.store.actor, 30.001, self.store.path.name))
        self.assertEqual(json.loads((self.root / OUTBOX_FILE).read_bytes()), [
            ['a' * 32, self.store.actor, 31, self.store.path.name]])

    def files(self):
        return {p.name: p.read_bytes() for p in self.root.iterdir() if p.is_file()}

    def claim(self):
        body = struct.pack('>i3I', len(self.REWARD_IDS), *self.REWARD_IDS)
        mid = wire.BATCH_COMPLETE_REQ
        inner = struct.pack('>IIQQI', 28 + len(body), mid, 77, self.store.actor, mid) + body
        return handle_completion(self.mall, self.role, self.emit, mid, inner)

    def assert_claim_result(self, packets, error=0):
        self.assertEqual(int.from_bytes(packets[0][4:8], 'big'), 0x1D78)
        count, = struct.unpack_from('>i', packets[0], 12)
        rows = list(struct.iter_unpack('>IiI', packets[0][16:16 + count * 12]))
        self.assertEqual([(aid, result) for aid, result, stamp in rows],
                         [(aid, error) for aid in self.REWARD_IDS])
        self.assertEqual([stamp for aid, result, stamp in rows],
                         [self.STAMP if error == 0 else 0] * len(self.REWARD_IDS))

    def assert_wins(self, wins):
        counters = self.store.state.achievements['counters']
        self.assertEqual(counters['8'], wins)
        self.assertEqual(counters['5'], wins)
        self.assertEqual(counters.get('253', 0), 0)
        self.assertEqual(counters.get('6', 0), 0)
        self.assertEqual(counters['254'], 31 if wins == 2 else 45)
        self.assertEqual(self.store.state.achievements['completed']['201'], self.STAMP - 10)

    def assert_completion_rewards(self, wins=2):
        state = self.store.state
        self.assert_wins(wins)
        progress = state.achievements
        for aid in self.REWARD_IDS:
            self.assertEqual(progress['completed'][str(aid)], self.STAMP)
        self.assertEqual(progress['titles'], {'4': self.STAMP})
        self.assertEqual(progress['mail'], {'1060': dict(
            sent=self.STAMP, read_at=0, claimed=False, taken=0, items=[[4020007, 1, 1]])})
        expected_wallets = dict(self.wallets_before)
        expected_wallets['bound_silver'] = expected_wallets.get('bound_silver', 0) + 2500
        expected_wallets['bound_points'] += 150
        self.assertEqual(state.wallets, expected_wallets)
        self.assertEqual(state.actor_experience,
                         dict(level=150, current=1017, extra=23, extra_ratio=7))

    def assert_saved(self):
        saved = json.loads(self.store.path.read_bytes())
        self.assertEqual(saved['achievements'], self.store.state.achievements)
        self.assertEqual(saved['wallets'], self.store.state.wallets)
        self.assertEqual(saved['actor_experience'], self.store.state.actor_experience)

    def cold_store(self):
        self.store = PurchaseStore(self.store.path, self.store.actor, self.store.policies,
                                   wall_clock=lambda: self.STAMP)
        self.mall.store = self.store
        self.mall._restore()

    def prepare_level(self):
        draft = deepcopy(self.store.state)
        for aid in (*range(101, 111), 21220, 21225):
            ensure(draft)['completed'][str(aid)] = self.STAMP
        self.store._commit(draft)
        self.assertEqual(levels(self.store.state)[0][0], 2)

    def claim_level(self):
        coordinator = SimpleNamespace(active=[None, None, self.mall])
        return Achievements(coordinator, self.emit).claim_level(0)

    def assert_level_rewards(self):
        self.assert_wins(2)
        self.assertEqual(self.store.state.achievements['claimed_levels'], {'0': 2})
        expected_wallets = dict(self.wallets_before)
        expected_wallets['bound_silver'] = expected_wallets.get('bound_silver', 0) + 1000000
        self.assertEqual(self.store.state.wallets, expected_wallets)
        self.assertEqual(self.store.state.actor_experience,
                         dict(level=150, current=17, extra=23, extra_ratio=7))

    def fail_replacement(self, destination):
        replace = native_inventory_store.atomic_replace

        def failing(source, target):
            if Path(target) == destination:
                raise OSError('reward fixture failure: ' + destination.name)
            return replace(source, target)

        return patch.object(native_inventory_store, 'atomic_replace', side_effect=failing)

    def test_unowned_completion_does_not_consume_pending_until_explicit_recovery(self):
        self.queue_win()
        self.cold_store()
        self.assertFalse(self.store._duel_recovery_enabled)
        queued = (self.root / OUTBOX_FILE).read_bytes()
        self.assert_claim_result(self.claim())
        self.assert_completion_rewards(wins=1)
        self.assert_saved()
        self.assertEqual((self.root / OUTBOX_FILE).read_bytes(), queued)
        self.assertFalse((self.root / JOURNAL_FILE).exists())
        self.store.recover_duel_victories()
        self.assert_completion_rewards()
        self.assert_saved()
        self.assertEqual(json.loads((self.root / OUTBOX_FILE).read_bytes()), [])
        before = self.files()
        self.assert_claim_result(self.claim())
        self.assertEqual(self.files(), before)

    def test_owned_completion_and_win_are_in_one_real_journal(self):
        self.queue_win()
        loser_bytes = self.loser.path.read_bytes()
        writes = []
        replace = native_purchase_store._replace_purchase_bytes

        def observe(destination, data):
            writes.append((Path(destination).name, data))
            return replace(destination, data)

        with patch.object(native_purchase_store, '_replace_purchase_bytes', side_effect=observe):
            self.assert_claim_result(self.claim())
        self.assertEqual([name for name, data in writes],
                         [JOURNAL_FILE, self.store.path.name, OUTBOX_FILE])
        journal = json.loads(writes[0][1])
        self.assertEqual([row[0] for row in journal], [self.store.path.name, OUTBOX_FILE])
        committed = json.loads(b64decode(journal[0][3], validate=True))
        self.assertEqual(committed['achievements'], self.store.state.achievements)
        self.assertEqual(committed['wallets'], self.store.state.wallets)
        self.assertEqual(committed['actor_experience'], self.store.state.actor_experience)
        self.assertEqual(json.loads(b64decode(journal[1][3], validate=True)), [])
        self.assert_completion_rewards()
        self.assert_saved()
        self.assertEqual(self.loser.path.read_bytes(), loser_bytes)
        self.assertFalse((self.root / JOURNAL_FILE).exists())

    def test_owned_level_reward_and_win_commit_together(self):
        self.prepare_level()
        self.queue_win()
        self.assertEqual(struct.unpack_from('>i', self.claim_level()[0], 12)[0], 0)
        self.assert_level_rewards()
        self.assert_saved()
        self.assertEqual(json.loads((self.root / OUTBOX_FILE).read_bytes()), [])
        before = self.files()
        self.assertEqual(struct.unpack_from('>i', self.claim_level()[0], 12)[0], 0)
        self.assertEqual(self.files(), before)

    def test_failure_before_journal_rolls_back_completion_and_pending(self):
        self.queue_win()
        before, state = self.files(), deepcopy(self.store.state)
        with self.fail_replacement(self.root / JOURNAL_FILE) as failure:
            self.assert_claim_result(self.claim(), error=-120008)
        failure.assert_called_once()
        self.assertEqual(self.files(), before)
        self.assertEqual(self.store.state, state)
        self.assertTrue(any(event == 'achievement_rejected' and 'reward fixture failure' in row['reason']
                            for event, row in self.events))
        self.assert_claim_result(self.claim())
        self.assert_completion_rewards()
        self.assert_saved()

    def test_failure_before_journal_rolls_back_level_reward_and_pending(self):
        self.prepare_level()
        self.queue_win()
        before, state = self.files(), deepcopy(self.store.state)
        with self.fail_replacement(self.root / JOURNAL_FILE) as failure:
            packets = self.claim_level()
        failure.assert_called_once()
        self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], -120008)
        self.assertEqual(self.files(), before)
        self.assertEqual(self.store.state, state)
        self.assertEqual(struct.unpack_from('>i', self.claim_level()[0], 12)[0], 0)
        self.assert_level_rewards()
        self.assert_saved()

    def assert_durable_completion(self, failed_destination):
        self.queue_win()
        before = self.files()
        loser_bytes = self.loser.path.read_bytes()
        with self.fail_replacement(failed_destination) as failure:
            self.assert_claim_result(self.claim())
        self.assertGreater(failure.call_count, 1)
        self.assertTrue((self.root / JOURNAL_FILE).exists())
        self.assert_completion_rewards()
        self.assertEqual((self.root / OUTBOX_FILE).read_bytes(), before[OUTBOX_FILE])
        if failed_destination == self.store.path:
            self.assertEqual(self.store.path.read_bytes(), before[self.store.path.name])
        else:
            self.assert_saved()
        committed = deepcopy(self.store.state)
        self.cold_store()
        self.assertFalse(self.store._duel_recovery_enabled)
        self.assertEqual(self.store.state, committed)
        self.assert_completion_rewards()
        self.assert_saved()
        self.assertFalse((self.root / JOURNAL_FILE).exists())
        self.assertEqual(json.loads((self.root / OUTBOX_FILE).read_bytes()), [])
        self.assertEqual(self.loser.path.read_bytes(), loser_bytes)
        before_replay = self.files()
        self.assert_claim_result(self.claim())
        self.store.recover_duel_victories()
        self.assertEqual(self.files(), before_replay)
        self.assertEqual(self.store.state, committed)

    def test_durable_completion_recovers_failed_role_publish_without_duplicate_rewards(self):
        self.assert_durable_completion(self.store.path)

    def test_durable_completion_recovers_failed_queue_publish_without_duplicate_rewards(self):
        self.assert_durable_completion(self.root / OUTBOX_FILE)

    def test_durable_level_reward_recovers_without_repeating_currency(self):
        self.prepare_level()
        self.queue_win()
        queued = (self.root / OUTBOX_FILE).read_bytes()
        with self.fail_replacement(self.root / OUTBOX_FILE):
            packets = self.claim_level()
        self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], 0)
        self.assert_level_rewards()
        self.assertTrue((self.root / JOURNAL_FILE).exists())
        self.assertEqual((self.root / OUTBOX_FILE).read_bytes(), queued)
        committed = deepcopy(self.store.state)
        self.cold_store()
        self.assertEqual(self.store.state, committed)
        self.assert_level_rewards()
        self.assert_saved()
        self.assertFalse((self.root / JOURNAL_FILE).exists())
        self.assertEqual(json.loads((self.root / OUTBOX_FILE).read_bytes()), [])
        before = self.files()
        self.assertEqual(struct.unpack_from('>i', self.claim_level()[0], 12)[0], 0)
        self.store.recover_duel_victories()
        self.assertEqual(self.store.state, committed)
        self.assertEqual(self.files(), before)


if __name__ == '__main__':
    unittest.main()

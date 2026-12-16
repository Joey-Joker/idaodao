"""共享快照查询、跨周期采集及原子领奖的临时存档测试。"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
import struct
import sys
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static'), str(ROOT / 'static/mall')]
from emulate_empty_actor import CPU, OUTPUT, STREAM
import native_gongli_ranking as ranking
import native_ranking_queries as queries
import native_ranking_query_source as source
import native_ranking_rewards as rewards
import native_ranking_snapshots as snapshots
from native_purchase_store import PurchaseStore, ItemPolicy, Offer, MAX_MONEY, MAX_RECEIPTS
from native_ranking_reward_catalog import RewardItem, RewardMoney, catalog as reward_catalog
from weekly_calendar_state import week_start

ACTOR = 0x10000034fa034
PEER = ACTOR + 1
WEEK = 7 * 86400
START = week_start(1795580000)


def request(mid, body, actor=ACTOR):
    return struct.pack('>IIIIQI', 28 + len(body), mid, 0, 1, actor, mid) + body


class SettlementRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.now = START + WEEK
        self.store = PurchaseStore(self.root / 'role.mall.json', ACTOR,
                                   {tid: ItemPolicy('normal', 99, allowed_flags=(0, 1))
                                    for tid in (20201127, 20201128)},
                                   initial_wallets={'points': 0}, wall_clock=lambda: self.now)
        self.store._commit(self.store.state)
        self.mall = SimpleNamespace(store=self.store, _restore=Mock(), snapshot_packets=lambda: [])
        self.session = SimpleNamespace(role={'actor_id': ACTOR, 'career': 0, 'level': 120},
                                       active=[None, None, self.mall],
                                       social=SimpleNamespace(lock=threading.RLock()),
                                       profile={'_ratings': {'gongli': 999999999, 'zhanli': 88}})
        self.snapshots = snapshots.RankingSnapshots(self.root / 'ranking.json')
        self.instance = struct.pack('>Q', ACTOR).hex()
        self.boards = (158, 159, 106, 122, 134)
        self.values = {158: 100, 159: 200, 106: 300, 122: 8, 134: 11}
        self.snapshots.advance(self.boards, START + 1, self.capture)
        self.snapshots.advance(self.boards, self.now, self.capture)

    def capture(self, stamp, boards):
        rows = {board: [[ACTOR, self.values[board], {'career': 0, 'duration': 17}
                         if board in (122, 134) else {}]] for board in boards}
        return rows, {str(ACTOR): {'level': 120, 'career': 0, 'instance': self.instance}}

    def handle(self, mid, body):
        return rewards.handle_local(mid, request(mid, body), self.session, None, None,
                                    snapshots=self.snapshots)

    def status(self, board=158):
        packet, = self.handle(rewards.QUERY, struct.pack('>i', board))
        return struct.unpack('>ihhBi', packet[12:])

    def test_snapshot_count_list_self_and_metadata_never_read_live(self):
        with patch.object(ranking, '_standings', side_effect=AssertionError('不读取实时榜')):
            for board in self.boards:
                packet, = ranking.handle(ranking.COUNT, request(ranking.COUNT, struct.pack('>Ii', board, 2)),
                                          self.session, None, None, snapshots=self.snapshots)
                self.assertEqual(struct.unpack('>iIiI', packet[12:]), (0, board, 2, 1))
                packet, = ranking.handle(ranking.DATA, request(ranking.DATA,
                    struct.pack('>IiIIQ', board, 2, 1, 20, 77)), self.session, None, None,
                    snapshots=self.snapshots)
                cpu = CPU(packet[12:])
                self.assertEqual(cpu.run(0x3a21840), (0, len(packet) - 12))
                self.assertEqual(cpu.read(OUTPUT + 28, 8), ACTOR)
                if board in (122, 134):
                    self.assertEqual(cpu.read(OUTPUT + 28 + 14, 4), 17)
                packet, = ranking.handle(ranking.SELF, request(ranking.SELF, struct.pack('>Ii', board, 2)),
                                          self.session, None, None, snapshots=self.snapshots)
                self.assertEqual(struct.unpack_from('>H', packet, 24)[0], 1)

    def test_history_batch_and_frozen_effigy_use_same_build(self):
        adapter = source.RankingQuerySource(self.session, None, None, self.snapshots)
        self.assertEqual(adapter.versions(158), ((self.now, self.now, 1),))
        self.assertEqual(adapter.self_rank(158, 2), 1)
        self.assertEqual(adapter.self_rank(159, 2), 1)
        self.assertEqual(adapter.self_rank(91, 2), 0)
        self.assertEqual(adapter.period_actors(158, 2), ((bytes.fromhex(self.instance),), self.now))
        self.session.role['name'] = '新名字'
        self.session.profile['_ratings']['gongli'] = 1
        self.assertEqual(adapter.period_actors(158, 2), ((bytes.fromhex(self.instance),), self.now))

    def test_missing_snapshot_stays_unavailable_despite_live_rank(self):
        self.snapshots = snapshots.RankingSnapshots(self.root / 'empty.json')
        before = self.store.path.read_bytes()
        self.assertEqual(self.status(), (158, -1, -1, 0, -1))
        packet, = self.handle(rewards.GET, struct.pack('>i', 158))
        self.assertEqual(packet[12:], struct.pack('>ii', 158, -1))
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertFalse(self.store.state.receipts)

    def test_verified_claim_commits_items_and_receipt_once_and_survives_restart(self):
        self.assertIsNone(reward_catalog().resolve(158, 1, 120).rule.manual_claim)
        self.assertEqual(self.status(), (158, 1, -1, 0, 0))
        packet, = self.handle(rewards.GET, struct.pack('>i', 158))
        self.assertEqual(packet[12:], struct.pack('>ii', 158, 0))
        self.assertEqual([(item.template_id, item.count, item.flags) for item in self.store.state.items],
                         [(20201127, 1, 1)])
        self.assertEqual(self.status(), (158, 1, -1, 1, 0))
        before = self.store.path.read_bytes()
        self.handle(rewards.GET, struct.pack('>i', 158))
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.mall._restore.call_count, 2)
        restored = PurchaseStore(self.store.path, ACTOR, self.store.policies)
        self.mall.store = self.store = restored
        self.snapshots = snapshots.RankingSnapshots(self.snapshots.path)
        self.handle(rewards.GET, struct.pack('>i', 158))
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(len(self.store.state.receipts), 1)

    def test_failed_claim_preserves_bag_and_receipt_and_can_retry(self):
        before = deepcopy(self.store.state)
        raw = self.store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('disk error')):
            packet, = self.handle(rewards.GET, struct.pack('>i', 158))
        self.assertEqual(packet[12:], struct.pack('>ii', 158, -1))
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), raw)
        self.assertEqual(self.status()[-2:], (0, 0))
        self.handle(rewards.GET, struct.pack('>i', 158))
        self.assertEqual(len(self.store.state.receipts), 1)

    def test_concurrent_identical_claims_do_not_duplicate_items(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.handle(rewards.GET, struct.pack('>i', 158)), range(2)))
        self.assertTrue(all(result[0][12:] == struct.pack('>ii', 158, 0) for result in results))
        self.assertEqual(sum(item.count for item in self.store.state.items), 1)
        self.assertEqual(len(self.store.state.receipts), 1)

    def test_full_bag_keeps_reward_unclaimed_and_space_allows_retry(self):
        proposed = deepcopy(self.store.state)
        self.store._deliver(proposed, Offer('fill', 20201127, 99, 'points', 0, flags=1),
                            proposed.bag_slots)
        self.store._commit(proposed)
        before = deepcopy(self.store.state)
        raw = self.store.path.read_bytes()
        packet, = self.handle(rewards.GET, struct.pack('>i', 158))
        self.assertEqual(packet[12:], struct.pack('>ii', 158, -1))
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), raw)
        self.assertEqual(self.status()[-2:], (0, 0))
        self.mall._restore.assert_not_called()
        proposed = deepcopy(self.store.state)
        proposed.items.pop()
        self.store._commit(proposed)
        packet, = self.handle(rewards.GET, struct.pack('>i', 158))
        self.assertEqual(packet[12:], struct.pack('>ii', 158, 0))
        self.assertEqual(len(self.store.state.receipts), 1)

    def test_full_receipts_never_discard_history_or_deliver_reward(self):
        self.store.purchase(Offer('seed', 20201127, 1, 'points', 0, flags=1), 1, 'seed')
        proposed = deepcopy(self.store.state)
        proposed.receipts = {f'seed.{index}': deepcopy(proposed.receipts['seed'])
                             for index in range(MAX_RECEIPTS)}
        self.store._commit(proposed)
        before = deepcopy(self.store.state)
        raw = self.store.path.read_bytes()
        packet, = self.handle(rewards.GET, struct.pack('>i', 158))
        self.assertEqual(packet[12:], struct.pack('>ii', 158, -1))
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), raw)
        self.assertEqual(self.status()[-2:], (0, 0))
        self.mall._restore.assert_not_called()

    def test_two_actors_claim_same_build_into_separate_durable_bags(self):
        peer_store = PurchaseStore(self.root / 'peer.mall.json', PEER, self.store.policies,
                                   initial_wallets={'points': 0}, wall_clock=lambda: self.now)
        peer_store._commit(peer_store.state)
        peer_mall = SimpleNamespace(store=peer_store, _restore=Mock(), snapshot_packets=lambda: [])
        peer = SimpleNamespace(role={'actor_id': PEER, 'career': 0, 'level': 120},
                               active=[None, None, peer_mall], social=self.session.social)

        def capture(stamp, boards):
            rows, actors = self.capture(stamp, boards)
            for values in rows.values():
                values.append([PEER, values[0][1] - 1, deepcopy(values[0][2])])
            actors[str(PEER)] = dict(level=120, career=0, instance=struct.pack('>Q', PEER).hex())
            return rows, actors

        self.now += WEEK
        self.snapshots.advance(self.boards, self.now, capture)
        raw = self.snapshots.path.read_bytes()
        barrier = threading.Barrier(2)

        def claim(session):
            barrier.wait()
            return rewards.handle_local(rewards.GET, request(rewards.GET, struct.pack('>i', 158),
                                         session.role['actor_id']), session, None, None,
                                         snapshots=self.snapshots)

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(claim, (self.session, peer)))
        self.assertTrue(all(result[0][12:] == struct.pack('>ii', 158, 0) for result in results))
        for store, template in ((self.store, 20201127), (peer_store, 20201128)):
            restored = PurchaseStore(store.path, store.actor, store.policies)
            self.assertEqual([(item.template_id, item.count, item.flags) for item in restored.state.items],
                             [(template, 1, 1)])
            self.assertEqual(len(restored.state.receipts), 1)
            self.assertEqual(restored.state.wallets, {'points': 0})
        self.assertNotEqual(set(self.store.state.receipts), set(peer_store.state.receipts))
        self.assertEqual(self.snapshots.path.read_bytes(), raw)

    def test_next_cycle_is_independent_and_summary_has_frozen_old_and_new(self):
        self.handle(rewards.GET, struct.pack('>i', 158))
        self.values = {158: 101, 159: 202, 106: 303, 122: 9, 134: 12}
        self.now += WEEK
        self.snapshots.advance(self.boards, self.now, self.capture)
        self.assertEqual(self.status(), (158, 1, 1, 0, 0))
        packet, = self.handle(rewards.SUMMARY, bytes(4))
        self.assertEqual(struct.unpack('>23i', packet[12:]),
                         (0, self.now - WEEK, self.now, 1, 1, 100, 101,
                          1, 1, 200, 202, 1, 1, 300, 303, 11, 12, 8, 9, *([-1] * 4)))
        self.handle(rewards.GET, struct.pack('>i', 158))
        self.assertEqual(sum(item.count for item in self.store.state.items), 2)
        self.assertEqual(len(self.store.state.receipts), 2)

    def test_summary_cannot_use_tower_build_when_power_snapshot_is_missing(self):
        self.now += WEEK
        self.values[122] = 99
        self.values[134] = 98
        self.snapshots.advance((122, 134), self.now, self.capture)
        self.assertEqual(self.snapshots.latest(122)['time'], self.now)
        packet, = self.handle(rewards.SUMMARY, bytes(4))
        summary = struct.unpack('>23i', packet[12:])
        self.assertEqual(summary, (0, 0, 0, *([-1] * 20)))

    def test_summary_missing_tower_board_row_or_actor_stays_unknown(self):
        for missing in ('board', 'row', 'actor'):
            with self.subTest(missing=missing):
                build = deepcopy(self.snapshots.latest(158))
                if missing == 'board':
                    del build['boards']['134']
                elif missing == 'row':
                    build['boards']['134'] = []
                else:
                    build['actors'] = {}
                    build['boards'] = {board: [] for board in build['boards']}
                source = SimpleNamespace(history=lambda board: (build,), settled=lambda board, now: build)
                summary = rewards._summary(source, ACTOR, self.now)
                self.assertEqual(summary.tower_boss_level_new, -1)
                self.assertEqual(summary.tower_elite_level_new, -1 if missing == 'actor' else 8)

    def test_summary_uses_each_frozen_career_including_newer_schools(self):
        elite = (*range(122, 134), 207, 216)
        boss = (*range(134, 146), 208, 217)
        for career in range(14):
            with self.subTest(career=career):
                older = deepcopy(self.snapshots.latest(158))
                newer = deepcopy(older)
                newer['time'] += WEEK
                for build, selected, scores in ((older, career, (8, 11)),
                                                 (newer, (career + 1) % 14, (9, 12))):
                    build['actors'][str(ACTOR)]['career'] = selected
                    build['boards'] = {'158': [[ACTOR, 100, {}]],
                                       str(elite[selected]): [[ACTOR, scores[0], {}]],
                                       str(boss[selected]): [[ACTOR, scores[1], {}]]}
                source = SimpleNamespace(history=lambda board: (newer, older), settled=lambda board, now: newer)
                summary = rewards._summary(source, ACTOR, newer['time'])
                self.assertEqual((summary.tower_boss_level_old, summary.tower_boss_level_new,
                                  summary.tower_elite_level_old, summary.tower_elite_level_new),
                                 (11, 12, 8, 9))

    def test_missed_settlement_cannot_reuse_history_for_previous_period_or_claim(self):
        old_time = self.now
        self.now += WEEK + 1
        # 当前时刻先于tracking推进也必须拒用旧结算。
        self.assertEqual(self.status(), (158, -1, -1, 0, -1))
        self.snapshots.advance(self.boards, self.now, self.capture)
        raw = self.store.path.read_bytes()
        with patch.object(ranking, '_standings', side_effect=AssertionError('不替换成实时成绩')):
            for board in self.boards:
                packet, = ranking.handle(ranking.COUNT, request(ranking.COUNT, struct.pack('>Ii', board, 2)),
                                          self.session, None, None, snapshots=self.snapshots)
                self.assertEqual(struct.unpack('>iIiI', packet[12:]), (0, board, 2, 0))
                packet, = ranking.handle(ranking.DATA, request(ranking.DATA,
                    struct.pack('>IiIIQ', board, 2, 1, 20, 77)), self.session, None, None,
                    snapshots=self.snapshots)
                self.assertEqual(struct.unpack_from('>III', packet, 28), (0, 1, 0))
                packet, = ranking.handle(ranking.SELF, request(ranking.SELF, struct.pack('>Ii', board, 2)),
                                          self.session, None, None, snapshots=self.snapshots)
                self.assertEqual(struct.unpack_from('>H', packet, 24)[0], 0)
        adapter = source.RankingQuerySource(self.session, None, None, self.snapshots)
        self.assertEqual(adapter.self_rank(158, 2), 0)
        self.assertEqual(adapter.period_actors(158, 2), ((), 0))
        self.assertEqual(adapter.versions(158), ((old_time, old_time, 1),))
        packet, = self.handle(rewards.GET, struct.pack('>i', 158))
        self.assertEqual(packet[12:], struct.pack('>ii', 158, -1))
        packet, = self.handle(rewards.BATCH, struct.pack('>ii', 1, 158))
        self.assertEqual(packet[20:], struct.pack('>ihhBi', 158, -1, -1, 0, -1))
        packet, = self.handle(rewards.SUMMARY, bytes(4))
        self.assertEqual(struct.unpack('>23i', packet[12:]), (0, 0, 0, *([-1] * 20)))
        self.assertEqual(self.store.path.read_bytes(), raw)
        self.assertFalse(self.store.state.receipts)
        self.snapshots = snapshots.RankingSnapshots(self.snapshots.path)
        self.assertEqual(self.status(), (158, -1, -1, 0, -1))

    def test_gap_between_builds_does_not_become_previous_rank_or_previous_week_values(self):
        self.now += WEEK + 1
        self.snapshots.advance(self.boards, self.now, self.capture)
        self.now = START + 3 * WEEK
        self.snapshots.advance(self.boards, self.now, self.capture)
        self.assertEqual(len(self.snapshots.history(158)), 2)
        self.assertEqual(self.status(), (158, 1, -1, 0, 0))
        packet, = self.handle(rewards.SUMMARY, bytes(4))
        self.assertEqual(struct.unpack('>23i', packet[12:]),
                         (0, 0, self.now, -1, 1, -1, 100, -1, 1, -1, 200,
                          -1, 1, -1, 300, -1, 11, -1, 8, *([-1] * 4)))

    def test_snapshot_batch_uses_one_time_even_if_clock_crosses_boundary(self):
        with patch.object(self.store, 'wall_clock', side_effect=(self.now, self.now + WEEK)) as clock:
            packet, = source.handle(queries.BATCH, request(queries.BATCH,
                struct.pack('>iIiIi', 2, 158, 2, 159, 2)), self.session, None, None,
                snapshots=self.snapshots)
        self.assertEqual(packet[12:], struct.pack('>iIiHIiH', 2, 158, 2, 1, 159, 2, 1))
        clock.assert_called_once()


class RankingMoneyRewardTests(unittest.TestCase):
    capture = SettlementRuntimeTests.capture
    handle = SettlementRuntimeTests.handle
    status = SettlementRuntimeTests.status

    def setUp(self):
        SettlementRuntimeTests.setUp(self)
        from money_protocol import build_money_sync
        from native_mall import Mall
        self.mall.money_template = build_money_sync(ACTOR, (0,) * 38)
        self.mall.money = lambda: Mall.money(self.mall)
        self.catalog = reward_catalog()
        proposed = deepcopy(self.store.state)
        proposed.wallets.update(bound_points=10, score=55, native_money_6=17)
        self.store._commit(proposed)

    def rewards(self, entries):
        # 仅隔离事务测试：把原资源奖励绑定到夹具158结算，不开放缺计分的真实榜。
        original = self.catalog
        rule = replace(original.resolve(158, 1, 120).rule, rewards=tuple(entries))
        patcher = patch('native_ranking_reward_catalog.catalog', return_value=replace(original, rules=(rule,)))
        patcher.start()
        self.addCleanup(patcher.stop)

    def claim(self):
        return self.handle(rewards.GET, struct.pack('>i', 158))

    def test_mixed_original_fishing_reward_is_one_commit_and_replayed_as_current_state(self):
        rule = reward_catalog().resolve(65, 1, 120).rule
        self.assertTrue(any(isinstance(item, RewardMoney) for item in rule.rewards))
        for item in rule.rewards:
            if isinstance(item, RewardItem):
                self.store.policies[item.template_id] = ItemPolicy('normal', 99, allowed_flags=(0, 1))
        self.rewards(rule.rewards)
        with patch.object(self.store, '_commit', wraps=self.store._commit) as commit:
            packets = self.claim()
        commit.assert_called_once()
        self.assertEqual(packets[0][12:], struct.pack('>ii', 158, 0))
        amount = sum(item.quantity for item in rule.rewards if isinstance(item, RewardMoney))
        self.assertEqual(self.store.state.wallets['bound_silver'], amount)
        self.assertEqual(self.store.state.weekly_calendar['statistics']['4294'], amount)
        self.assertEqual({(item.template_id, item.count, item.flags) for item in self.store.state.items},
                         {(item.template_id, item.quantity, int(item.bound))
                          for item in rule.rewards if isinstance(item, RewardItem)})
        self.assertEqual(struct.unpack_from('>Q', packets[-1], 28)[0], amount)
        self.assertEqual(struct.unpack_from('>Q', packets[-1], 20 + 6 * 8)[0], 17)
        proposed = deepcopy(self.store.state)
        proposed.wallets['bound_silver'] -= 1
        self.store._commit(proposed)
        self.mall.store = self.store = PurchaseStore(self.store.path, ACTOR, self.store.policies,
                                                    wall_clock=lambda: self.now)
        before = self.store.path.read_bytes()
        packets = self.claim()
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(struct.unpack_from('>Q', packets[-1], 28)[0], amount - 1)
        self.assertEqual(len(self.store.state.receipts), 1)
        self.assertEqual(self.status()[-2:], (1, 0))

    def test_pure_bound_points_reward_works_with_full_bag_and_survives_restart(self):
        rule = next(rule for rule in reward_catalog().rules if rule.reward_id == 4249)
        self.rewards(rule.rewards)
        proposed = deepcopy(self.store.state)
        self.store._deliver(proposed, Offer('fill', 20201127, 99, 'points', 0, flags=1), proposed.bag_slots)
        self.store._commit(proposed)
        before_items = list(self.store.state.items)
        packets = self.claim()
        self.assertEqual(packets[0][12:], struct.pack('>ii', 158, 0))
        self.assertEqual(self.store.state.items, before_items)
        self.assertEqual(self.store.state.wallets['bound_points'], 1210)
        self.assertEqual(struct.unpack_from('>Q', packets[-1], 20 + 2 * 8)[0], 1210)
        receipt, = self.store.state.receipts.values()
        self.assertEqual(receipt['lines'], [])
        restored = PurchaseStore(self.store.path, ACTOR, self.store.policies)
        self.assertEqual(restored.state.wallets, self.store.state.wallets)
        self.assertEqual(restored.state.receipts, self.store.state.receipts)

    def test_money_failure_rolls_back_items_wallet_income_and_receipt_then_retries(self):
        self.rewards((RewardItem(20201127, 1, True), RewardMoney('MONEY_BANGYIN', 100)))
        for failure in ('disk', 'bag', 'capacity', 'receipts'):
            with self.subTest(failure=failure):
                proposed = deepcopy(self.store.state)
                if failure == 'bag':
                    self.store._deliver(proposed, Offer('fill', 20201127, 99, 'points', 0, flags=1), proposed.bag_slots)
                elif failure == 'capacity':
                    proposed.wallets['bound_silver'] = rewards._bound_silver_maximum() - 99
                elif failure == 'receipts':
                    line = dict(product_id='seed', template_id=20201127, pack_count=1,
                                currency='points', unit_price=0, flags=1, purchase_limit=None, quantity=1)
                    proposed.receipts = {f'seed.{i}': {'lines': [line]} for i in range(MAX_RECEIPTS)}
                self.store._commit(proposed)
                before = deepcopy(self.store.state)
                raw = self.store.path.read_bytes()
                with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('disk error')) if failure == 'disk' else nullcontext():
                    packets = self.claim()
                self.assertEqual(packets[0][12:], struct.pack('>ii', 158, -1))
                self.assertEqual(self.store.state, before)
                self.assertEqual(self.store.path.read_bytes(), raw)
                restored = deepcopy(before)
                restored.items = []
                restored.wallets.pop('bound_silver', None)
                restored.receipts = {}
                self.store._commit(restored)
        self.assertEqual(self.claim()[0][12:], struct.pack('>ii', 158, 0))
        self.assertEqual(self.store.state.wallets['bound_silver'], 100)

    def test_currency_caps_accept_exact_limit_and_reject_overflow(self):
        for money_type, key, maximum in (('MONEY_BANGYIN', 'bound_silver', rewards._bound_silver_maximum()),
                                          ('MONEY_BANGYUAN', 'bound_points', MAX_MONEY)):
            with self.subTest(money_type=money_type):
                self.rewards((RewardMoney(money_type, 100),))
                proposed = deepcopy(self.store.state)
                proposed.receipts = {}
                proposed.wallets[key] = maximum - 99
                self.store._commit(proposed)
                raw = self.store.path.read_bytes()
                self.assertEqual(self.claim()[0][12:], struct.pack('>ii', 158, -1))
                self.assertEqual(self.store.path.read_bytes(), raw)
                proposed.wallets[key] = maximum - 100
                self.store._commit(proposed)
                self.assertEqual(self.claim()[0][12:], struct.pack('>ii', 158, 0))
                self.assertEqual(self.store.state.wallets[key], maximum)

    def test_concurrent_money_claims_commit_once(self):
        self.rewards((RewardMoney('MONEY_BANGYUAN', 1200),))
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.claim(), range(2)))
        self.assertTrue(all(result[0][12:] == struct.pack('>ii', 158, 0) for result in results))
        self.assertEqual(self.store.state.wallets['bound_points'], 1210)
        self.assertEqual(len(self.store.state.receipts), 1)

    def test_unknown_money_leaves_reward_unclaimed(self):
        self.rewards((RewardMoney('MONEY_SHENFULING', 600),))
        before = self.store.path.read_bytes()
        self.assertEqual(self.status(), (158, -1, -1, 0, -1))
        self.assertEqual(self.claim()[0][12:], struct.pack('>ii', 158, -1))
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_duplicate_money_claim_checks_current_save_before_sync(self):
        self.rewards((RewardMoney('MONEY_BANGYUAN', 1200),))
        self.assertEqual(self.claim()[0][12:], struct.pack('>ii', 158, 0))
        writer = PurchaseStore(self.store.path, ACTOR, self.store.policies)
        proposed = deepcopy(writer.state)
        proposed.wallets['bound_points'] -= 1
        writer._commit(proposed)
        raw = self.store.path.read_bytes()
        self.mall._restore.reset_mock()
        self.assertEqual(self.claim()[0][12:], struct.pack('>ii', 158, -1))
        self.assertEqual(self.store.path.read_bytes(), raw)
        self.mall._restore.assert_not_called()


if __name__ == '__main__':
    unittest.main()

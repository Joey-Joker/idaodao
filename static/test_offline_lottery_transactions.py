"""活动14/15的真实临时存档：重放、完整回滚与过时实例保护。"""
from copy import deepcopy
from dataclasses import replace
import datetime
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fitting_lottery_protocol import DRAW_REQ, DRAW_RSP, build_draw
from mall_period_policy import LOCAL_TIME
from native_fitting_lottery import ERROR, FittingLottery
from native_hair_palette import snapshot as palette_snapshot, unlock
from native_items import EquipmentItem, NormalItem
from native_mall import Mall as NativeMall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from role_appearance_store import store_path

ACTOR = 0x10000034FA033
NONCE = 'a' * 32
NOW = datetime.datetime(2026, 11, 28, 12, tzinfo=LOCAL_TIME).timestamp()
DAY = datetime.datetime.fromtimestamp(NOW, LOCAL_TIME).date().isoformat()
SOURCES = {
    14: ROOT / 'static/mall/paint_lottery_original_activity14_20261120.json',
    15: ROOT / 'static/mall/qizhen_token_original_draw_20261119.json',
}


def request(activity, config, sequence=1):
    return (struct.pack('>IIIIQI', 40, DRAW_REQ, 0, sequence, ACTOR, DRAW_REQ)
            + struct.pack('>iii', activity, config, 0))


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


def amount(state, template):
    return sum(item.count for item in state.items
               if isinstance(item, NormalItem) and item.template_id == template)


class TemporaryMall:
    snapshot_packets = NativeMall.snapshot_packets

    def __init__(self, store):
        self.store, self.actor = store, store.actor
        self.role = dict(level=150, career=5, sex=1)
        self._restore()

    def _restore(self):
        self.bag = {(item.container, item.position): item for item in self.store.state.items}


class OfflineLotteryTransactions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policies = MallCatalog().policies
        cls.sources = {activity: json.loads(path.read_bytes()) for activity, path in SOURCES.items()}

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='offline_lottery_transactions_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.serial = 0
        self.events = []

    def create(self, activity, *, config_id=None, free=False, full=False):
        self.serial += 1
        directory = self.root / str(self.serial)
        directory.mkdir()
        config = self.sources[activity]['configs'][str(config_id or (27 if activity == 14 else 29))]
        items = [NormalItem(config['nItemId'], 100, 40, 0, flags=1)]
        if full:
            policy = self.policies[8110311]
            items.extend(EquipmentItem(8110311, 200 + position, position, policy.durability)
                         for position in range(1, 32))
        store = PurchaseStore(store_path(directory, ACTOR), ACTOR, self.policies,
            initial_items=items, initial_wallets=dict(points=1000000, bound_points=1000000, score=0),
            wall_clock=lambda: NOW, mono_clock=lambda: 100.)
        proposed = deepcopy(store.state)
        pool = dict(count=8, guarantee=[1] * 5, groups={}, special=2, extra=3,
                    day=DAY, daily=8, offline_misses=3)
        if activity == 15:
            pool['free'] = 0 if free else 1
        proposed.fitting_lottery['pools'][str(activity)] = pool
        unlock(store, proposed, 1190)
        store._commit(proposed)
        service = self.handler(store)
        return service, config

    def handler(self, store, nonce=NONCE):
        return FittingLottery(TemporaryMall(store), nonce,
            lambda event, **values: self.events.append((event, values)),
            clock=lambda: NOW, randbelow=Mock(side_effect=lambda n: n - 1))

    def cold(self, service):
        store = service.mall.store
        return self.handler(PurchaseStore(store.path, ACTOR, self.policies,
            wall_clock=lambda: NOW, mono_clock=lambda: 100.), service.nonce)

    def snapshot(self, service):
        store = service.mall.store
        return (deepcopy(store.state), deepcopy(service.mall.bag),
                store.persisted_sha256, store.path.read_bytes())

    def assert_persisted(self, service):
        cold = self.cold(service)
        live, loaded = service.mall.store, cold.mall.store
        self.assertEqual({item.guid: item for item in loaded.state.items},
                         {item.guid: item for item in live.state.items})
        self.assertEqual(replace(loaded.state, items=[]), replace(live.state, items=[]))
        self.assertEqual(loaded.persisted_sha256, live.persisted_sha256)
        self.assertEqual(loaded.path.read_bytes(), live.path.read_bytes())
        return cold

    def assert_palette_reply(self, packets, activity, state):
        palettes = [packet for packet in packets if opcode(packet) == 0x490]
        self.assertEqual(palettes, [palette_snapshot(state)] if activity == 14 else [])

    def success(self, service, activity, config, *, sequence=1, free=False):
        store = service.mall.store
        before = deepcopy(store.state)
        raw = request(activity, config['nId'], sequence)
        with patch.object(store, '_commit', wraps=store._commit) as commit:
            packets = service.handle_request(DRAW_REQ, raw)
        receipt, = [packet for packet in packets if opcode(packet) == DRAW_RSP]
        self.assertEqual(struct.unpack_from('>4i', receipt, 12), (0, activity, config['nId'], 0))
        commit.assert_called_once()
        self.assertGreater(service.randbelow.call_count, 0)
        self.assertEqual(amount(store.state, config['nItemId']),
                         amount(before, config['nItemId']) - (0 if free else config['nItemNum']))
        pool = store.state.fitting_lottery['pools'][str(activity)]
        self.assertEqual(pool['count'], before.fitting_lottery['pools'][str(activity)]['count'] + config['nOutputNum'])
        token = service.nonce + '.' + hashlib.sha256(raw).hexdigest()
        history = store.state.fitting_lottery['history']
        self.assertEqual(set(history) - set(before.fitting_lottery['history']), {token})
        self.assertEqual(history[token], receipt.hex())
        for key, previous in before.fitting_lottery['history'].items():
            self.assertEqual(history[key], previous)
        self.assertEqual(commit.call_args.args[0].fitting_lottery, store.state.fitting_lottery)
        self.assert_palette_reply(packets, activity, store.state)
        self.assert_persisted(service)
        return raw, packets

    def replay(self, service, activity, raw, original):
        store = service.mall.store
        baseline = self.snapshot(service)
        owner = store.state
        with (patch.object(service, 'randbelow', side_effect=AssertionError('重放不得重新随机')) as rng,
              patch.object(service, 'draw', side_effect=AssertionError('重放不得重新抽取')) as draw,
              patch.object(store, '_commit', side_effect=AssertionError('重放不得重复提交')) as commit):
            packets = service.handle_request(DRAW_REQ, raw)
        self.assertEqual(packets, original)
        self.assert_palette_reply(packets, activity, store.state)
        for operation in (rng, draw, commit):
            operation.assert_not_called()
        self.assertIs(store.state, owner)
        self.assertEqual(self.snapshot(service), baseline)

    def rejected(self, packets, raw):
        activity, config, count = struct.unpack_from('>iii', raw, 28)
        self.assertEqual(packets, [build_draw(activity, config, count, error=ERROR)])

    def test_paid_exact_hot_replay_never_draws_consumes_or_advances_again(self):
        for activity, config_id in ((14, 27), (14, 28), (15, 29), (15, 30)):
            with self.subTest(activity=activity, config=config_id):
                service, config = self.create(activity, config_id=config_id)
                raw, packets = self.success(service, activity, config)
                self.assertEqual(service.mall.store.state.fitting_lottery['pools'][str(activity)]['offline_misses'],
                                 3 + config['nOutputNum'])
                self.replay(service, activity, raw, packets)

    def test_same_nonce_cold_replay_preserves_original_receipt_and_entire_save(self):
        for activity, config_id in ((14, 27), (14, 28), (15, 29), (15, 30)):
            with self.subTest(activity=activity, config=config_id):
                service, config = self.create(activity, config_id=config_id)
                raw, packets = self.success(service, activity, config)
                cold = self.assert_persisted(service)
                self.assertIsNot(cold.mall.store, service.mall.store)
                self.assertEqual(cold.nonce, service.nonce)
                self.replay(cold, activity, raw, packets)

    def test_qizhen_free_single_hot_and_cold_replay_never_spends_or_reuses_free_draw(self):
        service, config = self.create(15, free=True)
        raw, packets = self.success(service, 15, config, free=True)
        pool = service.mall.store.state.fitting_lottery['pools']['15']
        self.assertEqual((pool['day'], pool['daily'], pool['free'], pool['offline_misses']), (DAY, 9, 1, 4))
        self.replay(service, 15, raw, packets)
        cold = self.assert_persisted(service)
        self.replay(cold, 15, raw, packets)
        self.success(cold, 15, config, sequence=2)
        self.assertEqual(cold.mall.store.state.fitting_lottery['pools']['15']['free'], 1)

    def test_paint_new_palette_full_snapshot_and_same_nonce_replays(self):
        service, config = self.create(14)
        before = deepcopy(service.mall.store.state.fashion_palettes)
        service.randbelow = Mock(side_effect=lambda n: 9999 if n == 10000 else 0)
        raw, packets = self.success(service, 14, config)
        palettes = service.mall.store.state.fashion_palettes
        self.assertEqual(len(palettes), len(before) + 1)
        for rid, board in before.items():
            self.assertEqual(palettes[rid], board)
        self.replay(service, 14, raw, packets)
        self.replay(self.assert_persisted(service), 14, raw, packets)

    def test_actual_save_io_failure_rolls_back_items_free_misses_palettes_and_receipt(self):
        for activity, free in ((14, False), (15, False), (15, True)):
            with self.subTest(activity=activity, free=free):
                service, config = self.create(activity, free=free)
                store = service.mall.store
                if activity == 14:
                    service.randbelow = Mock(side_effect=lambda n: 9999 if n == 10000 else 0)
                baseline = self.snapshot(service)
                owner = store.state
                raw = request(activity, config['nId'])
                with (patch('native_inventory_store.atomic_replace', side_effect=OSError('临时抽取存档写盘失败')) as write,
                      patch.object(store, '_commit', wraps=store._commit) as commit):
                    self.rejected(service.handle_request(DRAW_REQ, raw), raw)
                write.assert_called_once()
                commit.assert_called_once()
                self.assertGreater(service.randbelow.call_count, 0)
                draft = commit.call_args.args[0]
                self.assertNotEqual(draft.fitting_lottery, baseline[0].fitting_lottery)
                self.assertEqual(draft.fitting_lottery['pools'][str(activity)]['offline_misses'], 4)
                if activity == 14:
                    self.assertEqual(len(draft.fashion_palettes), len(baseline[0].fashion_palettes) + 1)
                if free:
                    self.assertEqual(draft.fitting_lottery['pools']['15']['free'], 1)
                self.assertIs(store.state, owner)
                self.assertEqual(self.snapshot(service), baseline)
                self.assert_persisted(service)
                self.success(service, activity, config, free=free)

    def test_paint_batch_full_bag_rolls_back_an_already_allocated_palette(self):
        service, _ = self.create(14, full=True)
        config = self.sources[14]['configs']['28']
        store = service.mall.store
        baseline = self.snapshot(service)
        tickets = iter((9999, 0, 0, 0, 0))
        service.randbelow = Mock(side_effect=lambda n: next(tickets, n - 1))
        raw = request(14, config['nId'])
        with (patch.object(service, 'grant', wraps=service.grant) as grant,
              patch.object(store, '_commit', wraps=store._commit) as commit,
              patch('native_inventory_store.atomic_replace', side_effect=AssertionError('满包不得写盘')) as write):
            self.rejected(service.handle_request(DRAW_REQ, raw), raw)
        grant.assert_called_once()
        commit.assert_not_called()
        write.assert_not_called()
        self.assertIn('Bag is full', self.events[-1][1]['reason'])
        draft = grant.call_args.args[0]
        self.assertEqual(len(draft.fashion_palettes), len(baseline[0].fashion_palettes) + 1)
        self.assertGreater(draft.next_guid, baseline[0].next_guid)
        self.assertEqual(draft.fitting_lottery['pools']['14']['count'],
                         baseline[0].fitting_lottery['pools']['14']['count'] + 2)
        self.assertEqual(amount(draft, config['nItemId']),
                         amount(baseline[0], config['nItemId']) - config['nItemNum'])
        self.assertEqual(self.snapshot(service), baseline)
        self.assert_persisted(service)

    def test_real_full_bag_rejection_rolls_back_deducted_ticket_and_free_progress(self):
        for activity, free in ((14, False), (15, False), (15, True)):
            with self.subTest(activity=activity, free=free):
                service, config = self.create(activity, free=free, full=True)
                store = service.mall.store
                service.randbelow = Mock(return_value=0)
                baseline = self.snapshot(service)
                owner = store.state
                raw = request(activity, config['nId'])
                with (patch.object(service, 'grant', wraps=service.grant) as grant,
                      patch.object(store, '_commit', wraps=store._commit) as commit,
                      patch('native_inventory_store.atomic_replace', side_effect=AssertionError('满包不得写盘')) as write):
                    self.rejected(service.handle_request(DRAW_REQ, raw), raw)
                grant.assert_called_once()
                commit.assert_not_called()
                write.assert_not_called()
                self.assertIn('Bag is full', self.events[-1][1]['reason'])
                draft = grant.call_args.args[0]
                self.assertEqual(amount(draft, config['nItemId']),
                                 amount(baseline[0], config['nItemId']) - (0 if free else 1))
                self.assertNotEqual(draft.fitting_lottery, baseline[0].fitting_lottery)
                self.assertEqual(draft.fitting_lottery['pools'][str(activity)]['offline_misses'], 0)
                if free:
                    self.assertEqual(draft.fitting_lottery['pools']['15']['free'], 1)
                self.assertIs(store.state, owner)
                self.assertEqual(self.snapshot(service), baseline)
                self.assert_persisted(service)

    def test_stale_instance_cannot_replay_old_success_or_overwrite_newer_draw(self):
        for activity in (14, 15):
            with self.subTest(activity=activity):
                winner, config = self.create(activity)
                raw, _ = self.success(winner, activity, config)
                stale = self.cold(winner)
                stale_digest = stale.mall.store.persisted_sha256
                self.success(winner, activity, config, sequence=2)
                self.assertNotEqual(stale_digest, winner.mall.store.persisted_sha256)
                winner_before = self.snapshot(winner)
                baseline = self.snapshot(stale)
                owner = stale.mall.store.state
                with (patch.object(stale, 'randbelow', side_effect=AssertionError('过时回执不得重新随机')) as rng,
                      patch.object(stale, 'draw', wraps=stale.draw) as draw,
                      patch.object(stale.mall.store, '_commit', wraps=stale.mall.store._commit) as commit):
                    self.rejected(stale.handle_request(DRAW_REQ, raw), raw)
                for operation in (rng, draw, commit):
                    operation.assert_not_called()
                self.assertEqual(self.snapshot(stale), baseline)
                distinct = request(activity, config['nId'], sequence=3)
                with patch.object(stale.mall.store, '_commit', wraps=stale.mall.store._commit) as commit:
                    self.rejected(stale.handle_request(DRAW_REQ, distinct), distinct)
                commit.assert_not_called()
                self.assertIs(stale.mall.store.state, owner)
                self.assertEqual(self.snapshot(stale), baseline)
                self.assertEqual(self.snapshot(winner), winner_before)
                self.assert_persisted(winner)


if __name__ == '__main__':
    unittest.main(verbosity=2)

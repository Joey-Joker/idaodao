"""Phase37两源砭石礼包的源绑定、显式绑奖、持久回执与保存失败重试。"""
from collections import Counter
import copy
import json
from pathlib import Path
import struct
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static')]

from gift_catalog import load_catalog
from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from static import test_phase35_cached_replay as phase35
from static.test_native_select_gifts import request


ACTOR = 281475032260659
NONCE = 'phase37-cached-replay'
CALLBACK = 317
# pool、最低等级、源模板绑定、完整有序奖励；原权重均为1。
SOURCES = {
    1000723: (9516, 1, 2, (
        110102, 110202, 110302, 110402, 110502,
        120102, 120202, 120302, 120402, 120502,
        130102, 130202, 130302, 130402, 130502)),
    1000812: (9342, 10, 0, (
        110602, 110702, 110802, 110902, 120602, 120702, 120802, 120902,
        121002, 130602, 130702, 130802, 130902, 131002, 131102, 131202)),
}


class Phase37CachedReplayTests(unittest.TestCase):
    assert_rejected = phase35.Phase35CachedReplayTests.assert_rejected
    assert_idle = phase35.Phase35CachedReplayTests.assert_idle
    cold_read = phase35.Phase35CachedReplayTests.cold_read
    open_once = phase35.Phase35CachedReplayTests.open_once

    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.rules = load_catalog()

    def setUp(self):
        phase35.Phase35CachedReplayTests.setUp(self)
        self.source_bounds = {}

    def attach(self, source, name, *, count=1, flags=0, cold=False):
        self.assertIn(str(source), self.rules['items'], f'{source}尚未接入最终目录')
        self.assertNotIn(str(source), self.rules['unsupported'], f'{source}仍在pending目录')
        pool_id, minimum, binding, _ = SOURCES[source]
        rule = self.rules['items'][str(source)]
        self.assertEqual((rule['mode'], rule['min_level'], rule['max_level'],
                          rule['batch_max'], rule['cooldown_ms'], rule['binding'], rule['script']),
                         ('native_cached_random', minimum, 0, 1, 200, binding, f'LuaActorUseRandomBox({pool_id})'))
        self.assertNotIn('progress_key', rule)
        initial = {} if cold else {(2, 7): NormalItem(source, 5, count, 7, flags=flags)}
        effect = NS(powers={0: (280, 280), 1: (500, 500)},
                    ready_at={}, clock=lambda: self.now)
        owner = NS(actor=ACTOR, save_path=self.root / f'{name}.json',
                   bag=NS(items=initial, effect_handler=effect),
                   transfers=NS(stack_limits={}))
        role = dict(actor_id=ACTOR, career=5, level=140, model='00000001')
        emit = lambda event, **details: self.events.append((event, details))

        def store(*args, **kwargs):
            return PurchaseStore(*args, wall_clock=lambda: 1795910400., **kwargs)

        with patch('native_mall.PurchaseStore', side_effect=store):
            mall = Mall(owner, NONCE, emit, catalog=self.catalog, role=role)
        gifts = Gifts(mall, role, NONCE, emit, catalog=self.rules, clock=lambda: self.now)
        if not cold:
            self.source_bounds[mall.store.path] = int(bool(flags & 1) or binding == 2)
            mall.store._commit(copy.deepcopy(mall.store.state))
        return mall, gifts

    def draw_fixture(self, source, *, main_index=0, extra_index=None):
        self.assertIsNone(extra_index, '本轮两源均为单组')
        rule = self.rules['items'][str(source)]
        pool, = rule['cached_pools']
        group, = pool['groups']
        pool_id, _, _, templates = SOURCES[source]
        total = len(templates)
        self.assertEqual(pool['pool_id'], pool_id)
        self.assertEqual((group['probability'], group['rounds'], group['total_weight']),
                         (dict(numerator=1, denominator=1), 1, total))
        self.assertEqual(tuple(choice['weight'] for choice in group['choices']), (1,) * total)
        self.assertEqual([choice['grants'] for choice in group['choices']],
                         [[dict(template_id=tid, count=1, bound=True, binding=0)] for tid in templates])
        self.assertEqual((rule['grants'], rule['wallet_grants']), ([], []))
        return Mock(side_effect=[main_index]), [call(total)], group['choices'][main_index]['grants']

    def assert_success_wire(self, packets, mall, source):
        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in packets],
                         [0x6f5, 0x3e82, 0x3e84, 0x3e81])
        for packet in packets:
            length, mid, mirror = struct.unpack_from('>III', packet)
            self.assertEqual((length, mirror), (len(packet), mid))
        source_bound = self.source_bounds[mall.store.path]
        self.assertEqual(packets[-2][12:], struct.pack('>iiB', source, 1, source_bound))
        self.assertEqual(packets[-1][12:], struct.pack('>BiIi', 3, 0, source, CALLBACK))
        packet = packets[1]
        quiet, count = struct.unpack_from('>BI', packet, 12)
        self.assertEqual(quiet, 1)
        offset, occupied, cleared = 17, {}, set()
        for _ in range(count):
            position, container = struct.unpack_from('>HB', packet, offset)
            offset += 3
            key = container, position
            self.assertNotIn(key, occupied)
            self.assertNotIn(key, cleared)
            if packet[offset] == 0:
                self.assertEqual(packet[offset:offset + 40], bytes(40))
                cleared.add(key)
                offset += 40
                continue
            self.assertEqual(packet[offset], 2)
            common = struct.unpack_from('>BBIQIIBBiHiiB', packet, offset)
            offset += 39
            amount, subtype, creator, param, extra, reserved, fish = struct.unpack_from('>HBQiBii', packet, offset)
            offset += 24
            self.assertEqual((subtype, creator, param, extra, reserved), (0, 0, 0, 0, 0))
            occupied[key] = (common[2], common[3], amount, common[1],
                             common[4], common[5], subtype, common[9], fish)
        self.assertEqual(offset, len(packet))
        expected = {(item.container, item.position):
                    (item.template_id, item.guid, item.count, item.flags,
                     item.expire_time, item.expire_duration, item.subtype,
                     item.use_count, item.fish_weight) for item in mall.store.state.items}
        self.assertEqual(occupied, expected)
        self.assertEqual(mall.items.bag.items,
                         {(item.container, item.position): item for item in mall.store.state.items})

    def assert_committed_result(self, mall, gifts, source, exact, packets, grants, *, remaining=0, flags=0):
        self.assert_success_wire(packets, mall, source)
        expected = Counter()
        for grant in grants:
            self.assertIs(grant['bound'], True)
            expected[grant['template_id'], 1] += grant['count']
        if remaining:
            expected[source, flags] += remaining
        actual = Counter()
        for item in mall.store.state.items:
            actual[item.template_id, item.flags] += item.count
        self.assertEqual(actual, expected)
        token = gifts._request_token(exact)
        self.assertEqual(set(mall.store.state.receipts), {token})
        lines = mall.store._receipt_lines(mall.store.state.receipts[token])
        self.assertEqual([(line['template_id'], line['pack_count'], line['quantity'], line['flags'])
                          for line in lines],
                         [(grant['template_id'], grant['count'], 1, 1) for grant in grants])
        source_bound = self.source_bounds[mall.store.path]
        self.assertEqual([line['product_id'] for line in lines],
                         [f'use.{source}.{source_bound}.{i}' for i in range(len(grants))])
        saved = json.loads(mall.store.path.read_bytes())
        self.assertEqual(saved['receipts'], mall.store.state.receipts)
        self.assertEqual(Counter((item['template_id'], item['flags'], item['count']) for item in saved['items']),
                         Counter((item.template_id, item.flags, item.count) for item in mall.store.state.items))
        self.assertEqual(mall.store.state.gift_pity, {})
        self.assertEqual(mall.store.state.treasure_gift_draws, {})
        self.assertAlmostEqual(gifts.ready_at[source], self.now + .2)

    def test_hot_exact_replay_preserves_bound_rewards_for_both_source_binding_states(self):
        for source in SOURCES:
            for flags in (0, 1):
                with self.subTest(source=source, source_flags=flags):
                    mall, gifts, exact, packets = self.open_once(source, f'hot-{source}-{flags}', flags=flags)
                    self.assert_idle(mall, gifts, source, exact, packets, byte_identical=True)

    def test_cold_exact_replay_keeps_last_reward_bound_and_original_source_identity(self):
        for source, (_, _, _, templates) in SOURCES.items():
            for flags in (0, 1):
                with self.subTest(source=source, source_flags=flags):
                    name = f'cold-{source}-{flags}'
                    mall, gifts, exact, packets = self.open_once(source, name, main_index=len(templates) - 1, flags=flags)
                    self.assert_idle(mall, gifts, source, exact, packets, byte_identical=True)
                    loaded, retry = self.cold_read(source, name, mall)
                    self.assert_idle(loaded, retry, source, exact, packets)

    def test_remaining_source_cooldown_and_old_receipt_after_new_open_have_no_duplicate_effects(self):
        for source, (_, _, _, templates) in SOURCES.items():
            with self.subTest(source=source):
                name = f'remaining-old-{source}'
                mall, gifts, first, first_packets = self.open_once(source, name, count=3)
                self.assert_idle(mall, gifts, source, first, first_packets, byte_identical=True)
                loaded, retry = self.cold_read(source, name, mall)
                self.assert_idle(loaded, retry, source, first, first_packets)
                second = request(tick=42, indices=(), amounts=(), callback=CALLBACK)
                self.assert_idle(loaded, retry, source, second, None, rejected=True, direct=False)
                self.assertEqual(self.events[-1][1]['reason'], 'item_cooldown')
                first_token = retry._request_token(first)
                old_receipt = copy.deepcopy(loaded.store.state.receipts[first_token])
                self.now += .201
                retry.randbelow, calls, _ = self.draw_fixture(source, main_index=len(templates) - 1)
                second_packets = retry.handle_request(0x3e80, second)
                self.assertEqual(retry.randbelow.call_args_list, calls)
                self.assert_success_wire(second_packets, loaded, source)
                self.assertEqual(Counter((item.template_id, item.count, item.flags) for item in loaded.store.state.items),
                                 Counter({(source, 1, 0): 1, (templates[0], 1, 1): 1, (templates[-1], 1, 1): 1}))
                second_token = retry._request_token(second)
                self.assertEqual(set(loaded.store.state.receipts), {first_token, second_token})
                self.assertEqual(loaded.store.state.receipts[first_token], old_receipt)
                lines = loaded.store._receipt_lines(loaded.store.state.receipts[second_token])
                source_bound = self.source_bounds[loaded.store.path]
                self.assertEqual([(line['product_id'], line['template_id'], line['flags']) for line in lines],
                                 [(f'use.{source}.{source_bound}.0', templates[-1], 1)])
                self.assertAlmostEqual(retry.ready_at[source], self.now + .2)
                self.assertEqual(json.loads(loaded.store.path.read_bytes())['receipts'], loaded.store.state.receipts)
                self.assert_idle(loaded, retry, source, first, first_packets)
                self.assert_idle(loaded, retry, source, second, second_packets, byte_identical=True)
                cold, replay = self.cold_read(source, name, loaded)
                self.assert_idle(cold, replay, source, first, first_packets)
                self.assert_idle(cold, replay, source, second, second_packets)

    def test_same_tick_conflicting_bodies_do_not_reuse_or_modify_a_success_receipt(self):
        for source in SOURCES:
            with self.subTest(source=source):
                mall, gifts, exact, packets = self.open_once(source, f'body-conflict-{source}', count=2)
                conflicts = (
                    request(tick=41, batch=2, indices=(), amounts=(), callback=CALLBACK + 1),
                    request(tick=41, reward=1, indices=(), amounts=(), callback=CALLBACK + 2),
                )
                for callback, conflict in enumerate(conflicts, CALLBACK + 1):
                    self.assertNotEqual(gifts._request_token(exact), gifts._request_token(conflict))
                    self.assertIsNone(gifts.replay_request(conflict))
                    self.assert_idle(mall, gifts, source, conflict, None, rejected=True, direct=False, callback=callback)
                self.assert_idle(mall, gifts, source, exact, packets, byte_identical=True)

    def test_stale_receipt_save_identity_rejects_then_the_same_packet_cold_replays(self):
        for source in SOURCES:
            with self.subTest(source=source):
                name = f'save-conflict-{source}'
                mall, gifts, exact, packets = self.open_once(source, name)
                writer, _ = self.cold_read(source, name, mall)
                proposed = copy.deepcopy(writer.store.state)
                proposed.wallets['points'] += 1
                writer.store._commit(proposed)
                self.assertNotEqual(mall.store.persisted_sha256, writer.store.persisted_sha256)
                self.assert_idle(mall, gifts, source, exact, None, rejected=True)
                loaded, retry = self.cold_read(source, name, writer)
                self.assert_idle(loaded, retry, source, exact, packets)

    def test_save_failure_rolls_back_reward_receipt_and_source_then_same_packet_redraws_once(self):
        for source, (_, _, _, templates) in SOURCES.items():
            with self.subTest(source=source):
                name = f'save-failure-{source}'
                mall, gifts = self.attach(source, name)
                exact = request(tick=71, indices=(), amounts=(), callback=CALLBACK)
                before = copy.deepcopy(mall.store.state)
                bag = copy.deepcopy(mall.items.bag.items)
                saved = mall.store.path.read_bytes()
                mtime = mall.store.path.stat().st_mtime_ns
                digest = mall.store.persisted_sha256
                opened = sum(event == 'gift_opened' for event, _ in self.events)
                gifts.randbelow, failed_calls, _ = self.draw_fixture(source)
                with (patch('native_purchase_store._replace_purchase_bytes',
                            side_effect=OSError('phase37 injected save failure')) as replace_file,
                      patch.object(mall, '_restore', side_effect=AssertionError('失败不得重建live背包')) as restore):
                    failed = gifts.handle_request(0x3e80, exact)
                self.assert_rejected(failed, source)
                replace_file.assert_called_once()
                restore.assert_not_called()
                self.assertEqual(replace_file.call_args.args[0], mall.store.path)
                failed_doc = json.loads(replace_file.call_args.args[1])
                self.assertEqual([(item['template_id'], item['count'], item['flags']) for item in failed_doc['items']],
                                 [(templates[0], 1, 1)])
                self.assertIn(gifts._request_token(exact), failed_doc['receipts'])
                self.assertEqual(gifts.randbelow.call_args_list, failed_calls)
                self.assertEqual(mall.store.state, before)
                self.assertEqual(mall.items.bag.items, bag)
                self.assertEqual(mall.store.path.read_bytes(), saved)
                self.assertEqual(mall.store.path.stat().st_mtime_ns, mtime)
                self.assertEqual(mall.store.persisted_sha256, digest)
                self.assertEqual(sum(event == 'gift_opened' for event, _ in self.events), opened)
                self.assertEqual(self.events[-1][1]['reason'], 'phase37 injected save failure')
                self.assertIsNone(gifts.replay_request(exact))
                gifts.randbelow, retry_calls, grants = self.draw_fixture(source, main_index=len(templates) - 1)
                packets = gifts.handle_request(0x3e80, exact)
                self.assertEqual(gifts.randbelow.call_args_list, retry_calls)
                self.assert_committed_result(mall, gifts, source, exact, packets, grants)
                self.assertEqual(sum(event == 'gift_opened' for event, _ in self.events), opened + 1)
                self.assert_idle(mall, gifts, source, exact, packets, byte_identical=True)
                loaded, retry = self.cold_read(source, name, mall)
                self.assert_idle(loaded, retry, source, exact, packets)


if __name__ == '__main__':
    unittest.main()

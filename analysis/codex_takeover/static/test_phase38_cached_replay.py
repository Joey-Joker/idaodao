"""Phase38师妹残页两分支的持久回执、请求身份与失败后重试。"""
from collections import Counter
from dataclasses import replace
import copy
import json
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gift_catalog import load_catalog
from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore


ACTOR = 281475032260659
NONCE = 'phase38-cached-replay'
CALLBACK = 317
SOURCE = 1801033
READY = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase38_READY_20261129.json'
SOURCES = {1801033: (9950, (1084401, 1084402)),
           1801200: (9980, (1084401, 1084402, 1084403))}


def request(*, tick=41, actor=ACTOR, batch=1, reward=0, callback=CALLBACK):
    body = struct.pack('>BBHBIHHHi', 3, 2, 7, 0, 0, batch, reward, 0, callback)
    return struct.pack('>IIIIQI', 28 + len(body), 0x3e80, 0, tick, actor, 0x3e80) + body


class Phase38CachedReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not json.loads(READY.read_bytes())['ready']:
            raise RuntimeError('Phase38生产尚未READY，不执行依赖新注册的业务测试')
        cls.catalog = MallCatalog()
        cls.rules = load_catalog()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='phase38-cached-replay-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.now = 100.
        self.events = []

    def attach(self, name, *, source=SOURCE, count=1, flags=0, cold=False):
        self.assertIn(str(source), self.rules['items'])
        self.assertNotIn(str(source), self.rules['unsupported'])
        rule = self.rules['items'][str(source)]
        pool_id, templates = SOURCES[source]
        self.assertEqual((rule['id'], rule['name'], rule['mode'], rule['min_level'],
                          rule['max_level'], rule['batch_max'], rule['cooldown_ms'],
                          rule['binding'], rule['script'], rule['grants'], rule['wallet_grants']),
                         (source, '随机师妹金色心法残页', 'native_cached_random', 1,
                          0, 1, 0, 2, f'LuaActorUseRandomBox({pool_id})', [], []))
        self.assertNotIn('progress_key', rule)
        self.assertEqual(rule['cached_pools'], [dict(pool_id=pool_id, groups=[dict(
            parcel_index=0, group_index=0, probability=dict(numerator=1, denominator=1),
            rounds=1, total_weight=len(templates), choices=[
                dict(index=index, weight=1, grants=[dict(template_id=tid, count=1,
                                                       bound=True, binding=0)])
                for index, tid in enumerate(templates)])])])
        initial = {} if cold else {(2, 7): NormalItem(source, 5, count, 7, flags=flags)}
        effect = NS(powers={0: (280, 280), 1: (500, 500)}, ready_at={}, clock=lambda: self.now)
        owner = NS(actor=ACTOR, save_path=self.root / f'{name}.json',
                   bag=NS(items=initial, effect_handler=effect), transfers=NS(stack_limits={}))
        role = dict(actor_id=ACTOR, career=5, level=140, model='00000001')
        emit = lambda event, **details: self.events.append((event, details))

        def store(*args, **kwargs):
            return PurchaseStore(*args, wall_clock=lambda: 1795910400., **kwargs)

        with patch('native_mall.PurchaseStore', side_effect=store):
            mall = Mall(owner, NONCE, emit, catalog=self.catalog, role=role)
        gifts = Gifts(mall, role, NONCE, emit, catalog=self.rules, clock=lambda: self.now)
        if not cold:
            mall.store._commit(copy.deepcopy(mall.store.state))
        return mall, gifts

    def assert_success_wire(self, packets, mall, source=SOURCE, *, callback=CALLBACK):
        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in packets],
                         [0x6f5, 0x3e82, 0x3e84, 0x3e81])
        for packet in packets:
            length, mid, mirror = struct.unpack_from('>III', packet)
            self.assertEqual((length, mirror), (len(packet), mid))
        self.assertEqual(packets[-2][12:], struct.pack('>iiB', source, 1, 1))
        self.assertEqual(packets[-1][12:], struct.pack('>BiIi', 3, 0, source, callback))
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
            occupied[key] = (common[2], common[3], amount, common[1], common[4],
                             common[5], subtype, common[9], fish)
        self.assertEqual(offset, len(packet))
        self.assertEqual(occupied, {(item.container, item.position):
                         (item.template_id, item.guid, item.count, item.flags, item.expire_time,
                          item.expire_duration, item.subtype, item.use_count, item.fish_weight)
                         for item in mall.store.state.items})
        self.assertEqual(mall.items.bag.items,
                         {(item.container, item.position): item for item in mall.store.state.items})

    def assert_rejected(self, packets, source=SOURCE, *, callback=CALLBACK):
        self.assertEqual(len(packets), 1)
        self.assertEqual(int.from_bytes(packets[0][4:8], 'big'), 0x3e81)
        self.assertEqual(packets[0][12:], struct.pack('>BiIi', 3, -120008, source, callback))

    def assert_saved(self, mall):
        saved = json.loads(mall.store.path.read_bytes())
        self.assertEqual(saved['receipts'], mall.store.state.receipts)
        self.assertEqual(Counter((item['template_id'], item['flags'], item['count']) for item in saved['items']),
                         Counter((item.template_id, item.flags, item.count) for item in mall.store.state.items))
        self.assertEqual(mall.store.state.gift_ready_at, {})
        self.assertEqual(mall.store.state.gift_pity, {})
        self.assertEqual(mall.store.state.treasure_gift_draws, {})

    def assert_receipt(self, mall, gifts, exact, template, *, source=SOURCE):
        lines = mall.store._receipt_lines(mall.store.state.receipts[gifts._request_token(exact)])
        self.assertEqual([(line['product_id'], line['template_id'], line['pack_count'],
                           line['quantity'], line['flags']) for line in lines],
                         [(f'use.{source}.1.0', template, 1, 1, 1)])

    def open_once(self, name, *, index=0, source=SOURCE, count=1, flags=0):
        mall, gifts = self.attach(name, source=source, count=count, flags=flags)
        templates = SOURCES[source][1]
        gifts.randbelow = Mock(side_effect=[index])
        exact = request()
        packets = gifts.handle_request(0x3e80, exact)
        gifts.randbelow.assert_called_once_with(len(templates))
        self.assert_success_wire(packets, mall, source)
        self.assert_receipt(mall, gifts, exact, templates[index], source=source)
        expected = Counter({(templates[index], 1): 1})
        if count > 1:
            expected[source, flags] = count - 1
        actual = Counter()
        for item in mall.store.state.items:
            actual[item.template_id, item.flags] += item.count
        self.assertEqual(actual, expected)
        self.assertEqual(set(mall.store.state.receipts), {gifts._request_token(exact)})
        self.assert_saved(mall)
        return mall, gifts, exact, packets

    def cold_read(self, name, previous, *, source=SOURCE):
        saved = previous.store.path.read_bytes()
        mtime = previous.store.path.stat().st_mtime_ns
        mall, gifts = self.attach(name, source=source, cold=True)
        normalize = lambda state: replace(state, items=sorted(state.items, key=lambda item: item.guid))
        self.assertEqual(normalize(mall.store.state), normalize(previous.store.state))
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(mall.store.path.stat().st_mtime_ns, mtime)
        return mall, gifts

    def assert_idle(self, mall, gifts, exact, original, *, source=SOURCE, rejected=False,
                    direct=True, byte_identical=False, callback=CALLBACK, owner_error=False):
        state = copy.deepcopy(mall.store.state)
        bag = copy.deepcopy(mall.items.bag.items)
        saved = mall.store.path.read_bytes()
        mtime = mall.store.path.stat().st_mtime_ns
        digest = mall.store.persisted_sha256
        opened = sum(event == 'gift_opened' for event, _ in self.events)
        gifts.randbelow = Mock(side_effect=AssertionError('重放或拒绝不得再次随机'))
        with (patch.object(mall.store, '_commit', side_effect=AssertionError('不得提交')) as commit,
              patch.object(mall.store, '_deliver', side_effect=AssertionError('不得再次交付')) as deliver,
              patch.object(mall, 'persist', side_effect=AssertionError('不得保存背包')) as persist,
              patch.object(mall, '_restore', side_effect=AssertionError('不得重建live背包')) as restore,
              patch('native_purchase_store._replace_purchase_bytes',
                    side_effect=AssertionError('不得替换存档')) as replace_file,
              patch('native_inventory_store.atomic_replace',
                    side_effect=AssertionError('不得原子写盘')) as atomic):
            for replay_api in ((False, True) if direct else (False,)):
                if owner_error:
                    with self.assertRaisesRegex(ValueError, '^foreign gift request owner$'):
                        gifts.handle_request(0x3e80, exact)
                    continue
                packets = gifts.replay_request(exact) if replay_api else gifts.handle_request(0x3e80, exact)
                if rejected:
                    self.assert_rejected(packets, source, callback=callback)
                else:
                    self.assert_success_wire(packets, mall, source, callback=callback)
                    self.assertEqual(packets[-2:], original[-2:])
                    if byte_identical:
                        self.assertEqual(packets, original)
            for guarded in (gifts.randbelow, commit, deliver, persist, restore, replace_file, atomic):
                guarded.assert_not_called()
        self.assertEqual(mall.store.state, state)
        self.assertEqual(mall.items.bag.items, bag)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(mall.store.path.stat().st_mtime_ns, mtime)
        self.assertEqual(mall.store.persisted_sha256, digest)
        self.assertEqual(sum(event == 'gift_opened' for event, _ in self.events), opened)

    def test_both_branches_hot_and_cold_replay_never_redraw_consume_deliver_or_write(self):
        for index in (0, 1):
            for flags in (0, 1):
                with self.subTest(index=index, source_flags=flags):
                    name = f'exhausted-{index}-{flags}'
                    mall, gifts, exact, packets = self.open_once(name, index=index, flags=flags)
                    self.assert_idle(mall, gifts, exact, packets, byte_identical=True)
                    cold, replay = self.cold_read(name, mall)
                    self.assert_idle(cold, replay, exact, packets)

    def test_remaining_source_zero_cooldown_and_old_receipts_after_new_tick_open(self):
        for flags in (0, 1):
            with self.subTest(source_flags=flags):
                name = f'remaining-{flags}'
                mall, gifts, first, first_packets = self.open_once(name, count=3, flags=flags)
                self.assert_idle(mall, gifts, first, first_packets, byte_identical=True)
                loaded, retry = self.cold_read(name, mall)
                self.assert_idle(loaded, retry, first, first_packets)
                first_token = retry._request_token(first)
                first_receipt = copy.deepcopy(loaded.store.state.receipts[first_token])
                second = request(tick=42)
                retry.randbelow = Mock(side_effect=[1])
                second_packets = retry.handle_request(0x3e80, second)
                retry.randbelow.assert_called_once_with(2)
                self.assertEqual(self.now, 100.)
                self.assertEqual(Counter((item.template_id, item.count, item.flags) for item in loaded.store.state.items),
                                 Counter({(SOURCE, 1, flags): 1, (1084401, 1, 1): 1, (1084402, 1, 1): 1}))
                self.assert_success_wire(second_packets, loaded)
                self.assertEqual(set(loaded.store.state.receipts), {first_token, retry._request_token(second)})
                self.assertEqual(loaded.store.state.receipts[first_token], first_receipt)
                self.assert_receipt(loaded, retry, second, 1084402)
                self.assert_saved(loaded)
                self.assert_idle(loaded, retry, first, first_packets)
                self.assert_idle(loaded, retry, second, second_packets, byte_identical=True)
                cold, replay = self.cold_read(name, loaded)
                self.assert_idle(cold, replay, first, first_packets)
                self.assert_idle(cold, replay, second, second_packets)

    def test_same_tick_body_actor_and_nonce_identities_do_not_alias_success_receipt(self):
        name = 'same-tick-identities'
        mall, gifts, exact, packets = self.open_once(name, count=2)
        original_token = gifts._request_token(exact)
        original_receipt = copy.deepcopy(mall.store.state.receipts[original_token])
        for kwargs, reason in ((dict(batch=2), 'batch_open_not_supported'),
                               (dict(reward=1), 'unexpected_target_or_choice')):
            with self.subTest(conflict=reason):
                conflict = request(**kwargs)
                self.assertNotEqual(gifts._request_token(conflict), original_token)
                self.assertIsNone(gifts.replay_request(conflict))
                self.assert_idle(mall, gifts, conflict, None, rejected=True, direct=False)
                self.assertEqual(self.events[-1][1]['reason'], reason)
        foreign = request(actor=ACTOR + 1)
        self.assertNotEqual(gifts._request_token(foreign), original_token)
        self.assertIsNone(gifts.replay_request(foreign))
        self.assert_idle(mall, gifts, foreign, None, direct=False, owner_error=True)
        other_session = Gifts(mall, gifts.role, NONCE + '-other', gifts.emit,
                              catalog=self.rules, clock=lambda: self.now)
        self.assertNotEqual(other_session._request_token(exact), original_token)
        self.assertIsNone(other_session.replay_request(exact))
        second = request(callback=CALLBACK + 1)
        self.assertEqual(exact[12:16], second[12:16])
        self.assertNotEqual(gifts._request_token(second), original_token)
        self.assertIsNone(gifts.replay_request(second))
        gifts.randbelow = Mock(side_effect=[1])
        second_packets = gifts.handle_request(0x3e80, second)
        gifts.randbelow.assert_called_once_with(2)
        self.assert_success_wire(second_packets, mall, callback=CALLBACK + 1)
        self.assertEqual(Counter((item.template_id, item.count, item.flags) for item in mall.store.state.items),
                         Counter({(1084401, 1, 1): 1, (1084402, 1, 1): 1}))
        self.assertEqual(set(mall.store.state.receipts), {original_token, gifts._request_token(second)})
        self.assertEqual(mall.store.state.receipts[original_token], original_receipt)
        self.assert_receipt(mall, gifts, second, 1084402)
        self.assert_saved(mall)
        self.assert_idle(mall, gifts, exact, packets)
        self.assert_idle(mall, gifts, second, second_packets, byte_identical=True, callback=CALLBACK + 1)
        cold, replay = self.cold_read(name, mall)
        self.assert_idle(cold, replay, exact, packets)
        self.assert_idle(cold, replay, second, second_packets, callback=CALLBACK + 1)

    def test_stale_save_identity_rejects_without_write_then_cold_exact_replays(self):
        for index in (0, 1):
            with self.subTest(index=index):
                name = f'stale-save-{index}'
                mall, gifts, exact, packets = self.open_once(name, index=index)
                writer, _ = self.cold_read(name, mall)
                proposed = copy.deepcopy(writer.store.state)
                proposed.wallets['points'] += 1
                writer.store._commit(proposed)
                self.assertNotEqual(mall.store.persisted_sha256, writer.store.persisted_sha256)
                self.assert_idle(mall, gifts, exact, None, rejected=True)
                loaded, replay = self.cold_read(name, writer)
                self.assert_idle(loaded, replay, exact, packets)

    def test_save_failure_discards_proposed_success_then_same_packet_retries_once(self):
        for failed_index in (0, 1):
            for flags in (0, 1):
                with self.subTest(failed_index=failed_index, source_flags=flags):
                    name = f'save-failure-{failed_index}-{flags}'
                    mall, gifts = self.attach(name, flags=flags)
                    exact = request(tick=71)
                    before = copy.deepcopy(mall.store.state)
                    bag = copy.deepcopy(mall.items.bag.items)
                    saved = mall.store.path.read_bytes()
                    mtime = mall.store.path.stat().st_mtime_ns
                    digest = mall.store.persisted_sha256
                    opened = sum(event == 'gift_opened' for event, _ in self.events)
                    gifts.randbelow = Mock(side_effect=[failed_index])
                    with (patch('native_purchase_store._replace_purchase_bytes',
                                side_effect=OSError('phase38 injected save failure')) as replace_file,
                          patch.object(mall, '_restore',
                                       side_effect=AssertionError('失败不得重建live背包')) as restore):
                        failed = gifts.handle_request(0x3e80, exact)
                    self.assert_rejected(failed)
                    replace_file.assert_called_once()
                    restore.assert_not_called()
                    self.assertEqual(replace_file.call_args.args[0], mall.store.path)
                    failed_doc = json.loads(replace_file.call_args.args[1])
                    self.assertEqual([(item['template_id'], item['count'], item['flags']) for item in failed_doc['items']],
                                     [(SOURCES[SOURCE][1][failed_index], 1, 1)])
                    self.assertIn(gifts._request_token(exact), failed_doc['receipts'])
                    gifts.randbelow.assert_called_once_with(2)
                    self.assertEqual(mall.store.state, before)
                    self.assertEqual(mall.items.bag.items, bag)
                    self.assertEqual(mall.store.path.read_bytes(), saved)
                    self.assertEqual(mall.store.path.stat().st_mtime_ns, mtime)
                    self.assertEqual(mall.store.persisted_sha256, digest)
                    self.assertEqual(sum(event == 'gift_opened' for event, _ in self.events), opened)
                    self.assertEqual(self.events[-1][1]['reason'], 'phase38 injected save failure')
                    self.assertIsNone(gifts.replay_request(exact))
                    retry_index = 1 - failed_index
                    template = SOURCES[SOURCE][1][retry_index]
                    gifts.randbelow = Mock(side_effect=[retry_index])
                    packets = gifts.handle_request(0x3e80, exact)
                    gifts.randbelow.assert_called_once_with(2)
                    self.assert_success_wire(packets, mall)
                    self.assertEqual([(item.template_id, item.count, item.flags) for item in mall.store.state.items],
                                     [(template, 1, 1)])
                    self.assertEqual(set(mall.store.state.receipts), {gifts._request_token(exact)})
                    self.assert_receipt(mall, gifts, exact, template)
                    self.assert_saved(mall)
                    self.assertEqual(sum(event == 'gift_opened' for event, _ in self.events), opened + 1)
                    self.assert_idle(mall, gifts, exact, packets, byte_identical=True)
                    cold, replay = self.cold_read(name, mall)
                    self.assert_idle(cold, replay, exact, packets)

    def test_old_same_name_1801200_keeps_three_bound_branches_and_original_receipt_source(self):
        for index in (0, 1, 2):
            for flags in (0, 1):
                with self.subTest(index=index, source_flags=flags):
                    name = f'old-sibling-{index}-{flags}'
                    mall, gifts, exact, packets = self.open_once(name, source=1801200, index=index, flags=flags)
                    line, = mall.store._receipt_lines(mall.store.state.receipts[gifts._request_token(exact)])
                    self.assertNotEqual(line['product_id'], f'use.{SOURCE}.1.0')
                    self.assert_idle(mall, gifts, exact, packets, source=1801200, byte_identical=True)
                    cold, replay = self.cold_read(name, mall, source=1801200)
                    self.assert_idle(cold, replay, exact, packets, source=1801200)


if __name__ == '__main__':
    unittest.main()

"""整批回读并实开清单中的既有原随机礼包消费者。"""
from pathlib import Path
from types import SimpleNamespace
import json
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gift_catalog import load_catalog
from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore

MANIFEST = ROOT / 'static/gifts/offline_random_box_reconcile169_20261209.json'
SOURCE_ROWS = ROOT / 'static/gifts/item_gift_rows.json'
ACTOR = 281475032260659


def request(tick, actor=ACTOR):
    body = struct.pack('>BBHBIHHHi', 3, 2, 7, 0, 0, 1, 0, 0, 77)
    return struct.pack('>IIIIQI', 28 + len(body), 0x3e80, 0, tick, actor, 0x3e80) + body


def result_code(packets):
    return struct.unpack_from('>i', packets[-1], 13)[0]


class OfflineRandomBoxReconcile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads(MANIFEST.read_bytes())
        cls.rows = json.loads(SOURCE_ROWS.read_bytes())['items']
        cls.gifts = load_catalog()
        cls.mall_catalog = MallCatalog()
        from native_item_lifetime import rules as lifetime_rules
        cls.lifetimes = lifetime_rules()

    def test_all_167_catalogued_sources_compile_and_open_through_native_route(self):
        sources = self.manifest['sources']
        blocked = set(self.manifest['still_unsupported_source_ids'])
        candidates = set(sources)
        supported = candidates - blocked
        self.assertEqual(len(candidates), 169)
        self.assertEqual(len(supported), 167)
        self.assertTrue(supported <= self.gifts['items'].keys())

        mode_counts = {}
        for key in supported:
            source = sources[key]
            row = self.gifts['items'][key]
            self.assertEqual(self.rows[key]['other_effect'], source['other_effect'])
            self.assertEqual(row['script'], source['other_effect'])
            self.assertEqual({str(pool['pool_id']) for pool in row['cached_pools']}, set(source['pool_ids']))
            mode_counts[row['mode']] = mode_counts.get(row['mode'], 0) + 1
        self.assertEqual(mode_counts, self.manifest['expected_modes'])

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            rejected = []
            for tick, key in enumerate(sorted(supported), 1):
                with self.subTest(source_id=key):
                    source = self.rows[key]
                    flags = self.mall_catalog.policies[int(key)].allowed_flags[0]
                    level = max(1, source['min_level'])
                    if source['max_level'] and level > source['max_level']:
                        level = source['max_level']
                    career = next((value for value in source['careers'] if value != -1), 5)
                    sex = next((value for value in source['sex'] if value in (1, 2, 3)), 1)
                    effect = SimpleNamespace(powers={0: (100, 280), 1: (100, 500)},
                                             ready_at={}, clock=lambda: 100.0 + tick)
                    lifetime = self.lifetimes.get(key)
                    expire_time = (int(save_time) + lifetime['expire_duration']
                                   if lifetime and lifetime['expire_type'] == 2 else 0)
                    initial = NormalItem(int(key), 5, 1, 7, flags=flags,
                                         expire_time=expire_time)
                    bag = SimpleNamespace(items={(2, 7): initial}, effect_handler=effect)
                    items = SimpleNamespace(actor=ACTOR, save_path=root / f'{key}.json',
                                            bag=bag, transfers=SimpleNamespace(stack_limits={}))
                    save_time = 1_700_000_000.0 + tick
                    factory = lambda *args, **kwargs: PurchaseStore(
                        *args, **kwargs, wall_clock=lambda: save_time)
                    with patch('native_mall.PurchaseStore', side_effect=factory):
                        mall = Mall(items, f'random-box-{key}', lambda *args, **kwargs: None,
                                    catalog=self.mall_catalog)
                    role = dict(actor_id=ACTOR, name='random-box-batch', career=career,
                                level=level, sex=sex)
                    events = []
                    handler = Gifts(mall, role, f'random-box-{key}',
                        lambda kind, **kwargs: events.append((kind, kwargs)), catalog=self.gifts,
                        clock=lambda: 100.0 + tick, randbelow=lambda upper: upper - 1)
                    packets = handler.handle_request(0x3e80, request(tick))
                    if result_code(packets) != 0:
                        rejected.append((key, events[-1][1]['reason']))
                        continue
                    self.assertFalse(any(item.guid == initial.guid for item in mall.store.state.items))
                    self.assertEqual(len(mall.store.state.receipts), 1)
                    self.assertTrue(mall.store.path.exists())
            self.assertEqual(rejected, [])


if __name__ == '__main__':
    unittest.main()

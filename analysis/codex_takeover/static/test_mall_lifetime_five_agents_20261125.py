"""商城时效/回复专项；真实 Items + Mall.persist，仅使用系统临时目录。"""
from copy import deepcopy
from dataclasses import replace
from datetime import datetime
from pathlib import Path
import json
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import native_gameplay
from cooldown_protocol import CooldownRow, decode_cooldown
from native_item_lifetime import MAX_TIME, activate, initial_fields
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from weekly_calendar_state import LOCAL_TIME

ACTOR = 0x7000000000000125
HP, MP = 2220250, 2002018


def request(slot=0, flow=1):
    body = struct.pack('>BBHBIHHHi', 3, 2, slot, 0, 0, 1, 0, 0, 77)
    return struct.pack('>IIQQI', 28 + len(body), 0x3e80, flow, ACTOR, 0x3e80) + body


def error(packets):
    return struct.unpack_from('>i', packets[-1], 13)[0]


class LifetimeGameplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='mall_lifetime_five_agents_')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.wall = 1795564800.0
        self.mono = 1000.0
        self.events = []
        self.open()

    def open(self):
        with patch.object(native_gameplay, 'HERE', self.root):
            self.items = native_gameplay.Items(ACTOR, lambda *a, **k: self.events.append((a, k)))
        self.effect = self.items.bag.effect_handler
        self.effect.clock = lambda: self.mono
        self.effect.wall_clock = lambda: self.wall

        def store(*args, **kwargs):
            kwargs.update(wall_clock=lambda: self.wall, mono_clock=lambda: self.mono)
            return PurchaseStore(*args, **kwargs)

        with patch('native_mall.PurchaseStore', side_effect=store):
            self.mall = Mall(self.items, 'lifetime', lambda *a, **k: None, catalog=self.catalog)

    def prepare(self, *, expires=0, flags=1):
        self.items.bag.items[(2, 0)] = replace(self.items.bag.items[(2, 0)],
                                            flags=flags, expire_time=expires)
        self.effect.powers.update({0: (100, 280), 1: (100, 500)})
        self.items.persist()

    def snapshot(self):
        return dict(items=dict(self.items.bag.items), powers=dict(self.effect.powers),
                    ready_at=dict(self.effect.ready_at), last_effect=deepcopy(self.effect.last_effect),
                    store=deepcopy(self.mall.store.state), saved=self.mall.store.path.read_bytes())

    def test_expired_restore_rejects_without_effect_cooldown_or_consumption(self):
        self.prepare(expires=int(self.wall))
        before = self.snapshot()
        packets = self.items.handle_request(0x3e80, request())
        self.assertEqual(error(packets), -120008)
        self.assertEqual(len(packets), 1)
        self.assertEqual(self.snapshot(), before)

    def test_expiry_rejection_preserves_previous_successful_effect(self):
        self.prepare(expires=int(self.wall) + 1)
        self.assertEqual(error(self.items.handle_request(0x3e80, request())), 0)
        self.wall += 180
        self.mono += 180
        before = self.snapshot()
        self.assertEqual(error(self.items.handle_request(0x3e80, request(flow=2))), -120008)
        self.assertEqual(self.snapshot(), before)

    def test_live_restore_preserves_expiry_and_starts_original_cooldown(self):
        self.prepare(expires=int(self.wall) + 1)
        source = self.items.bag.items[(2, 0)]
        packets = self.items.handle_request(0x3e80, request())
        self.assertEqual(error(packets), 0)
        self.assertEqual(self.items.bag.items[(2, 0)], replace(source, count=source.count - 1))
        self.assertEqual(self.effect.powers[0], (280, 280))
        self.assertEqual(self.effect.ready_at, {HP: self.mono + 180})
        self.assertEqual(self.mall.store.state.powers[0], (280, 280))
        self.assertEqual(self.mall.store.state.ready_at, self.effect.ready_at)
        cooldown = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x4269)
        self.assertEqual(decode_cooldown(cooldown)[1], [CooldownRow(2, HP, 180000, 180000),
                                                       CooldownRow(0, 101, 180000, 180000)])

    def test_cold_relogin_rebases_cooldown_and_rejects_until_exact_deadline(self):
        self.prepare()
        self.assertEqual(error(self.items.handle_request(0x3e80, request())), 0)
        self.wall += 60
        self.mono = 10.0
        self.open()
        self.assertEqual(self.effect.ready_at, {HP: 130.0})
        self.assertEqual(self.items.bag.items[(2, 0)].count, 4)
        self.assertEqual(self.effect.powers[0], (280, 280))
        self.assertEqual(error(self.items.handle_request(0x3e80, request(flow=2))), -120008)
        packets = self.items.decorate_replies(0x320, [], prepare=True)
        cooldown = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x4269)
        self.assertEqual(decode_cooldown(cooldown)[1], [CooldownRow(2, HP, 120000, 180000),
                                                       CooldownRow(0, 101, 120000, 180000)])
        self.wall += 120
        self.mono = 130.0
        self.assertEqual(error(self.items.handle_request(0x3e80, request(flow=3))), 0)
        self.assertEqual(self.items.bag.items[(2, 0)].count, 3)

    def test_offline_elapsed_cooldown_does_not_restart_on_login(self):
        self.prepare()
        self.items.handle_request(0x3e80, request())
        self.wall += 180
        self.mono = 10.0
        self.open()
        self.assertEqual(self.effect.ready_at, {})
        self.assertEqual(error(self.items.handle_request(0x3e80, request(flow=2))), 0)
        self.assertEqual(self.items.bag.items[(2, 0)].count, 3)

    def test_cooldown_rejection_keeps_committed_state(self):
        self.prepare()
        self.items.handle_request(0x3e80, request())
        before = self.snapshot()
        self.assertEqual(error(self.items.handle_request(0x3e80, request(flow=2))), -120008)
        self.assertEqual(self.snapshot(), before)

    def test_failed_cooldown_encoding_does_not_apply_effect(self):
        self.prepare()
        before = self.snapshot()
        with patch.object(self.effect, 'cooldown_builder', side_effect=ValueError('codec failure')):
            with self.assertRaisesRegex(ValueError, 'codec failure'):
                self.items.handle_request(0x3e80, request())
        self.assertEqual(self.snapshot(), before)

    def test_hp_and_mp_cooldowns_remain_independent_after_reload(self):
        self.prepare()
        self.items.handle_request(0x3e80, request())
        self.wall += 30
        self.mono += 30
        self.items.handle_request(0x3e80, request(slot=1, flow=2))
        self.wall += 30
        self.mono = 10.0
        self.open()
        self.assertEqual(self.effect.ready_at, {HP: 130.0, MP: 160.0})
        self.assertEqual(self.items.bag.items[(2, 0)].count, 4)
        self.assertEqual(self.items.bag.items[(2, 1)].count, 4)


class LifetimeBoundaryTests(unittest.TestCase):
    def test_inventory_factory_passes_expiry_clock_to_both_restores(self):
        from native_item_effects import make_inventory
        bag = make_inventory(ACTOR, powers={0: (100, 280), 1: (100, 500)},
                             clock=lambda: 10, wall_clock=lambda: 1000)
        before = dict(bag.effect_handler.powers)
        for slot in (0, 1):
            source = replace(bag.items[(2, slot)], expire_time=1000)
            bag.items[(2, slot)] = source
            self.assertEqual(error(bag.handle_request(0x3e80, request(slot=slot))), -120008)
            self.assertEqual(bag.items[(2, slot)], source)
        self.assertEqual(bag.effect_handler.powers, before)
        self.assertEqual(bag.effect_handler.ready_at, {})
        self.assertIsNone(bag.effect_handler.last_effect)

    def test_use_activation_preserves_original_deadline(self):
        from native_items import EquipmentItem
        source = EquipmentItem(6100967, 1, 0, 0, expire_duration=2592000)
        active = activate(source, 1000)
        self.assertEqual((active.expire_time, active.expire_duration), (2593000, 0))
        self.assertEqual(activate(active, 2000), active)
        with self.assertRaisesRegex(ValueError, 'item_expired'):
            activate(active, 2593000)

    def test_calendar_get_deadlines_use_original_local_boundaries(self):
        cases = ((1083006, (2026, 11, 23, 0, 0, 0), (2026, 11, 30, 0, 0, 0)),
                 (1083010, (2026, 11, 29, 23, 59, 59), (2026, 11, 30, 0, 0, 0)),
                 (1001407, (2026, 11, 29, 0, 0, 0), (2026, 12, 6, 0, 0, 0)),
                 (88143, (2026, 11, 25, 0, 0, 59), (2026, 11, 25, 0, 1, 0)),
                 (88143, (2026, 11, 25, 0, 1, 0), (2026, 11, 26, 0, 1, 0)))
        for tid, start, end in cases:
            with self.subTest(template=tid, start=start):
                now = datetime(*start, tzinfo=LOCAL_TIME).timestamp()
                expected = int(datetime(*end, tzinfo=LOCAL_TIME).timestamp())
                self.assertEqual(initial_fields(tid, now), (expected, 0))

    def test_get_overflow_does_not_create_a_native_deadline(self):
        with self.assertRaisesRegex(ValueError, 'U32'):
            initial_fields(180956, MAX_TIME)


def probe_transaction():
    case = LifetimeGameplayTests()
    LifetimeGameplayTests.setUpClass()
    try:
        case.setUp()
        case.prepare()
        before = case.snapshot()
        raised = None
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('lifetime isolated write failure')):
            try:
                case.items.handle_request(0x3e80, request())
            except OSError as exc:
                raised = str(exc)
        after = case.snapshot()
        live = dict(count=case.items.bag.items[(2, 0)].count, hp=case.effect.powers[0],
                    cooldown=case.effect.ready_at.get(HP), last_effect=case.effect.last_effect)
        retry_error = error(case.items.handle_request(0x3e80, request(flow=2)))
        retry_saved = json.loads(case.mall.store.path.read_bytes())
        return dict(path='native_gameplay.Items.handle_request -> Inventory.handle_request -> Mall.persist',
                    error=raised, saved_unchanged=after['saved'] == before['saved'],
                    store_unchanged=after['store'] == before['store'],
                    live_unchanged=all(after[k] == before[k] for k in ('items', 'powers', 'ready_at', 'last_effect')),
                    before=dict(count=5, hp=[100, 280], cooldown=None), after_failure=live,
                    retry_error=retry_error, retry_saved_count=next(
                        i['count'] for i in retry_saved['items'] if i['template_id'] == HP),
                    retry_saved_hp=retry_saved['powers']['0'],
                    retry_saved_cooldown=retry_saved['cooldowns'].get(str(HP)))
    finally:
        case.doCleanups()


if __name__ == '__main__':
    if sys.argv[1:] == ['--probe-transaction']:
        print(json.dumps(probe_transaction(), ensure_ascii=False, indent=2))
    else:
        unittest.main()

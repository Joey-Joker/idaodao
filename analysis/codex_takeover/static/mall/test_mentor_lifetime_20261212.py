"""敬师牌的原周历、临时角色发放与到期清槽。"""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from gm_core import execute
from native_cultivation import Cultivation
from native_item_effects import ItemEffects
from native_item_lifetime import activate, initial_fields, rules
from native_items import Inventory, NormalItem, item_wire
from native_mall import Mall
from native_mall_catalog import MallCatalog


ACTOR = 281475032260659
PLAQUE = 40103305
MONDAY = int(datetime(2026, 12, 14, tzinfo=timezone(timedelta(hours=8))).timestamp())
WEEK = 7 * 86400


class MentorLifetimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()

    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'role.json'
        self.now = MONDAY - 1

    def mall(self, items=()):
        bag = Inventory(items, effect_handler=ItemEffects(ACTOR))
        owner = SimpleNamespace(actor=ACTOR, bag=bag, save_path=self.path,
                                transfers=SimpleNamespace(stack_limits={}))
        mall = Mall(owner, 'mentor-calendar', lambda *a, **k: None, catalog=self.catalog)
        mall.store.wall_clock = lambda: self.now
        return mall

    def test_original_calendar_and_exact_boundary(self):
        source = ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
        policy = json.loads(source.read_bytes())[str(PLAQUE)]
        self.assertEqual((policy['cron_cycle'], policy['expire_cron']),
                         (1, ['0', '0', '0', '1', '00', '00']))
        fields = ('expire_type', 'expire_duration', 'expire_type2', 'expire_duration2',
                  'expire_cron_bytes', 'expire_cron2_bytes')
        self.assertEqual(rules()[str(PLAQUE)], {k: policy[k] for k in fields})
        for day in range(7):
            now = MONDAY - WEEK + day * 86400
            self.assertEqual(initial_fields(PLAQUE, now), (MONDAY, 0))
        for offset in (-1, 0, 1):
            now = MONDAY + offset
            expected = MONDAY if offset < 0 else MONDAY + WEEK
            self.assertEqual(initial_fields(PLAQUE, now), (expected, 0))
            self.assertEqual(initial_fields(40103329, now), (expected, 0))
        self.assertEqual(initial_fields(10530021, MONDAY), (MONDAY + 8 * 3600, 0))
        for reward in (40103304, 40103309):
            self.assertEqual(initial_fields(reward, MONDAY), (0, 0))

    def test_gm_delivery_stack_reload_expiry_and_replay(self):
        mall = self.mall()
        single = dict(action='grant', template_id=PLAQUE, count=2, bound=1)
        execute(mall, single, '1' * 32)
        execute(mall, dict(action='grant_batch', items=[
            dict(template_id=PLAQUE, count=3, bound=1)]), '2' * 32)
        mall = self.mall()
        old, = mall.store.state.items
        self.assertEqual((old.count, old.flags, old.expire_time, old.expire_duration), (5, 1, MONDAY, 0))
        self.assertEqual(struct.unpack_from('>II', item_wire(old), 14), (MONDAY, 0))
        self.assertEqual(activate(old, self.now), old)
        manager = Cultivation(mall, dict(actor_id=ACTOR), 'mentor-calendar', lambda *a, **k: None)
        self.assertEqual(manager.expire_items(), [])
        self.now = MONDAY
        with self.assertRaisesRegex(ValueError, '^item_expired$'):
            activate(old, self.now)
        execute(mall, single, '3' * 32)
        previous, fresh = mall.store.state.items
        self.assertEqual(previous, old)
        self.assertEqual((fresh.count, fresh.expire_time), (2, MONDAY + WEEK))
        self.assertTrue(manager.expire_items())
        self.assertNotIn((old.container, old.position), mall.items.bag.items)
        self.assertEqual(manager.expire_items(), [])
        mall = self.mall()
        execute(mall, single, '1' * 32)
        self.assertEqual(mall.store.state.items, [fresh])

    def test_old_instances_keep_explicit_deadline_and_reject_missing_birth(self):
        missing = NormalItem(PLAQUE, 101, 1, 0, flags=1)
        dated = NormalItem(PLAQUE, 102, 1, 1, flags=1, expire_time=MONDAY + 3600)
        mall = self.mall([missing, dated])
        mall.store._commit(mall.store.state)
        saved = mall.store.path.read_bytes()
        self.assertNotIn('expire_time', json.loads(saved)['items'][0])
        self.now = MONDAY
        mall = self.mall()
        blank, valid = mall.store.state.items
        with self.assertRaisesRegex(ValueError, '^legacy_calendar_birth_time_missing$'):
            activate(blank, self.now)
        self.assertEqual(activate(valid, self.now), dated)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        execute(mall, dict(action='grant', template_id=PLAQUE, count=1, bound=1), '4' * 32)
        self.assertEqual(mall.store.state.items[:2], [missing, dated])
        self.assertEqual(mall.store.state.items[2].expire_time, MONDAY + WEEK)


if __name__ == '__main__':
    unittest.main()

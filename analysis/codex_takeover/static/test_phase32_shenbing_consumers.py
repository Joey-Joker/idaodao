"""Phase32神兵福袋奖励进入真实激活/注解消费；全部为系统临时档。"""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gift_catalog import load_catalog
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_shenbing_catalog import ShenbingCatalog
from shenbing_protocol import build_activate_response
from static import test_native_gifts as gift_wire
from static import test_phase31_shenbing_consumers as previous


POOLS = {2490554: (9900, 8439, 30),
         2490592: (9906, 5634, 30),
         2490615: (9912, 5637, 33)}
BRANCHES = {2490592: ((5415, 1081101), (5488, 1081102), (5561, 1081103)),
            2490615: ((5466, 1081201), (5523, 1081202), (5580, 1081203))}


class ShenbingConsumersTests(unittest.TestCase):
    # 只借用夹具方法，不继承/导入旧TestCase，避免收集上一轮测试。
    setUp = previous.ShenbingConsumersTests.setUp
    emit = previous.ShenbingConsumersTests.emit
    connect = previous.ShenbingConsumersTests.connect
    snapshot = previous.ShenbingConsumersTests.snapshot
    activate = previous.ShenbingConsumersTests.activate
    assert_missing_material = previous.ShenbingConsumersTests.assert_missing_material
    upgrade = previous.ShenbingConsumersTests.upgrade

    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.gift_catalog = load_catalog()
        cls.shenbing_catalog = ShenbingCatalog()

    def start(self, label, sources):
        self.root = self.temp_root / label
        self.root.mkdir()
        self.tick = 100
        initial = []
        for index, (source, count) in enumerate(sources.items()):
            rule = self.gift_catalog['items'][str(source)]
            self.assertEqual((rule['mode'], rule['min_level'], rule['max_level'],
                              rule['batch_max'], rule['cooldown_ms'], rule['binding']),
                             ('native_cached_random', 1, 0, 1, 200, 2))
            pool, = rule['cached_pools']
            pool_id, weight, choices = POOLS[source]
            self.assertEqual((pool['pool_id'], pool['groups'][0]['total_weight'],
                              len(pool['groups'][0]['choices'])), (pool_id, weight, choices))
            self.assertEqual(len(pool['groups']), 2 if source == 2490554 else 1)
            if source == 2490554:
                bonus = pool['groups'][1]
                self.assertEqual(bonus['probability'], dict(
                    numerator=previous.BONUS_NUMERATOR, denominator=previous.BONUS_DENOMINATOR))
                self.assertEqual(bonus['choices'][0]['grants'], [dict(
                    template_id=1082001, count=50, bound=True, binding=0)])
            initial.append(NormalItem(source, 10 + index, count, 7 + index, flags=1))
        self.connect(initial)
        self.mall.persist()

    def open_box(self, source_id, ticket, material, *, bonus=False):
        self.tick += 1
        self.now[0] += .201
        self.wall += .201
        source = next(i for i in self.mall.store.state.items if i.template_id == source_id)
        raw = gift_wire.request(tick=self.tick, slot=source.position, actor=previous.ACTOR)
        before = deepcopy(self.mall.store.state)
        draws = [ticket]
        calls = [call(POOLS[source_id][1])]
        if source_id == 2490554:
            draws.append(previous.BONUS_NUMERATOR - 1 if bonus else previous.BONUS_NUMERATOR)
            calls.append(call(previous.BONUS_DENOMINATOR))
            if bonus:
                draws.append(0)
                calls.append(call(1))
        else:
            self.assertFalse(bonus)
        self.gifts.randbelow = Mock(side_effect=draws)
        self.assertEqual(gift_wire.error(self.gifts.handle_request(0x3e80, raw)), 0)
        self.assertEqual(self.gifts.randbelow.call_args_list, calls)
        wanted = previous.stock(before)
        wanted[source_id, 1] -= 1
        wanted[material, 1] += 1
        if bonus:
            wanted[1082001, 1] += 50
        self.assertEqual(previous.stock(self.mall.store.state), +wanted)
        self.assertEqual(self.mall.store.state.wallets, before.wallets)
        self.assertEqual(self.mall.store.state.shenbing, before.shenbing)
        self.assertEqual(self.mall.store.state.gift_pity, before.gift_pity)
        self.assertEqual(set(self.mall.store.state.receipts) - set(before.receipts),
                         {self.gifts._request_token(raw)})
        return raw

    def assert_hot_cold_replays(self, boxes, requests):
        before = self.snapshot()
        for cold in (False, True):
            with self.subTest(cold=cold):
                if cold:
                    self.connect()
                self.assertEqual(self.snapshot(), before)
                self.gifts.randbelow = Mock(side_effect=AssertionError('paid gift replay rerolled'))
                with patch.object(self.mall.store, '_commit',
                                  side_effect=AssertionError('paid replay wrote save')), \
                        patch.object(self.shenbing_catalog, 'quote',
                                     side_effect=AssertionError('paid Shenbing replay requoted')):
                    for raw in boxes:
                        self.assertEqual(gift_wire.error(self.gifts.handle_request(0x3e80, raw)), 0)
                        self.assertEqual(self.snapshot(), before)
                    for mid, raw, ack in requests:
                        self.assertEqual(self.shenbing.handle_request(mid, raw)[-1], ack)
                        self.assertEqual(self.snapshot(), before)
                self.gifts.randbelow.assert_not_called()

    def activate_and_grow_from_bags(self, source, weapon, chapter):
        self.start(str(chapter), {source: 4, 2490554: 1})
        branches = BRANCHES[source]
        boxes = [self.open_box(source, ticket, material) for ticket, material in branches[:2]]
        activate = previous.shenbing_request(0x76c1, weapon, 1)
        before = self.snapshot()
        packets = self.shenbing.handle_request(0x76c1, activate)
        self.assertEqual(packets[0], build_activate_response(weapon, error=-1))
        self.assertEqual(self.events[-1][1]['reason'], 'Insufficient exchange items')
        self.assertEqual(self.snapshot(), before)
        ticket, material = branches[2]
        boxes.append(self.open_box(source, ticket, material))
        plan = self.shenbing_catalog.quote(previous.ROLE, self.mall.store.state.shenbing,
                                          dict(action='activate_shenbing', value=weapon), self.wall)
        self.assertEqual(plan['materials'], [dict(template_id=m, count=1) for _, m in branches])
        self.assertEqual(plan['costs'], dict(silver_total=0, shenbing_soul=0))
        wallets = dict(self.mall.store.state.wallets)
        self.activate(weapon, 1)
        self.assertEqual(self.mall.store.state.wallets, wallets)
        self.assertEqual(previous.stock(self.mall.store.state),
                         previous.Counter({(source, 1): 1, (2490554, 1): 1}))
        ticket, material = next(pair for pair in branches if pair[1] == 1080000 + chapter)
        boxes.append(self.open_box(source, ticket, material))
        upgrade = previous.shenbing_request(0x76c7, chapter, 2)
        # 已有对应质料但尚无缘材：失败必须保留先被检查/暂扣的质料与钱包。
        self.assert_missing_material(upgrade)
        boxes.append(self.open_box(2490554, 0, 1080101, bonus=True))
        ack = self.upgrade(upgrade, {material: 1, 1082001: 20}, 200000, 0)
        self.assertEqual(previous.stock(self.mall.store.state),
                         previous.Counter({(1080101, 1): 1, (1082001, 1): 30}))
        self.assertEqual(self.mall.store.state.shenbing['rows'][weapon]['zhiliao'],
                         {chapter: dict(level=1, timestamp=0)})
        self.assert_hot_cold_replays(boxes, [
            (0x76c1, activate, build_activate_response(weapon, error=0)), (0x76c7, upgrade, ack)])

    def test_all_three_new_black_blade_materials_activate_and_grow_from_2490615(self):
        for chapter in (1201, 1202, 1203):
            with self.subTest(chapter=chapter):
                self.activate_and_grow_from_bags(2490615, 12, chapter)

    def test_2490592_high_grade_materials_activate_and_pay_chapter_then_replay(self):
        self.activate_and_grow_from_bags(2490592, 11, 1101)

    def test_2490554_bonus_pays_real_yuancai_cost_and_survives_hot_cold_replay(self):
        self.start('bonus', {2490554: 1})
        self.activate(1, 1)
        upgrade = previous.shenbing_request(0x76c7, 101, 2)
        self.assert_missing_material(upgrade)
        box = self.open_box(2490554, 0, 1080101, bonus=True)
        ack = self.upgrade(upgrade, {1082001: 10}, 50000, 5)
        self.assertEqual(previous.stock(self.mall.store.state),
                         previous.Counter({(1080101, 1): 1, (1082001, 1): 40}))
        self.assert_hot_cold_replays([box], [
            (0x76c1, previous.shenbing_request(0x76c1, 1, 1), build_activate_response(1, error=0)),
            (0x76c7, upgrade, ack)])


if __name__ == '__main__':
    unittest.main(verbosity=2)

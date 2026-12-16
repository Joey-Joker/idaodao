"""Phase33：1801183/4/5实为木叶飞刀质料礼盒，验证真实开包和神兵消费。"""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, call

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gift_catalog import load_catalog
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_shenbing_catalog import ShenbingCatalog
from shenbing_protocol import build_activate_response
from static import test_native_gifts as gift_wire
from static import test_phase31_shenbing_consumers as previous
from static import test_phase32_shenbing_consumers as replay_fixture


SOURCE = 2490871
BONUS_NUMERATOR, BONUS_DENOMINATOR = 5368709, 268435456
BRANCHES = ((561, 1801183, 1081001, 1001),
            (569, 1801184, 1081002, 1002),
            (577, 1801185, 1081003, 1003))


class MuyeFeidaoConsumersTests(unittest.TestCase):
    # 只借用系统临时档/原生请求夹具，不继承旧TestCase或额外收集旧方法。
    setUp = previous.ShenbingConsumersTests.setUp
    emit = previous.ShenbingConsumersTests.emit
    connect = previous.ShenbingConsumersTests.connect
    snapshot = previous.ShenbingConsumersTests.snapshot
    activate = previous.ShenbingConsumersTests.activate
    assert_missing_material = previous.ShenbingConsumersTests.assert_missing_material
    upgrade = previous.ShenbingConsumersTests.upgrade
    assert_hot_cold_replays = replay_fixture.ShenbingConsumersTests.assert_hot_cold_replays

    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.gift_catalog = load_catalog()
        cls.shenbing_catalog = ShenbingCatalog()

    def start(self, chapter):
        self.root = self.temp_root / str(chapter)
        self.root.mkdir()
        self.tick = 100
        self.wall = 1700000000.
        rule = self.gift_catalog['items'][str(SOURCE)]
        self.assertEqual((rule['mode'], rule['min_level'], rule['max_level'],
                          rule['batch_max'], rule['cooldown_ms'], rule['binding']),
                         ('native_cached_random', 1, 0, 1, 200, 2))
        pool, = rule['cached_pools']
        self.assertEqual(pool['pool_id'], 9968)
        main, bonus = pool['groups']
        self.assertEqual((main['total_weight'], len(main['choices']), main['rounds'],
                          main['probability']),
                         (585, 21, 1, dict(numerator=1, denominator=1)))
        self.assertEqual(bonus['probability'], dict(
            numerator=BONUS_NUMERATOR, denominator=BONUS_DENOMINATOR))
        for choice, (_, box, material, _) in zip(main['choices'][-3:], BRANCHES):
            self.assertEqual(choice['weight'], 8)
            self.assertEqual(choice['grants'], [dict(
                template_id=box, count=1, bound=True, binding=2)])
            fixed = self.gift_catalog['items'][str(box)]
            self.assertEqual((fixed['min_level'], fixed['max_level'],
                              fixed['cooldown_ms'], fixed['binding']), (1, 0, 200, 2))
            self.assertEqual(fixed['script'], f'AddGoods({material},1,true)')
            self.assertEqual(fixed['grants'], [dict(
                template_id=material, count=1, bound=True, binding=0)])
        # 只预置原表要求的缘材；1081001/2/3全部经待测福袋及固定礼盒产出。
        self.connect([NormalItem(SOURCE, 5, 4, 7, flags=1),
                      NormalItem(1082001, 6, 20, 8, flags=1)])
        self.mall.persist()

    def open_box(self, source_id, reward, *, ticket=None):
        self.tick += 1
        self.now[0] += .25
        self.wall += .25
        source = next(i for i in self.mall.store.state.items if i.template_id == source_id)
        self.assertEqual(source.flags, 1)
        raw = gift_wire.request(tick=self.tick, slot=source.position, actor=previous.ACTOR)
        before = deepcopy(self.mall.store.state)
        if source_id == SOURCE:
            self.assertIsNotNone(ticket)
            # 只取主组；以独立组门限本身明确强制不命中，不涉及六种额外质料。
            self.gifts.randbelow = Mock(side_effect=[ticket, BONUS_NUMERATOR])
            calls = [call(585), call(BONUS_DENOMINATOR)]
        else:
            self.assertIsNone(ticket)
            self.gifts.randbelow = Mock(side_effect=AssertionError('fixed material box drew RNG'))
            calls = []
        self.assertEqual(gift_wire.error(self.gifts.handle_request(0x3e80, raw)), 0)
        self.assertEqual(self.gifts.randbelow.call_args_list, calls)
        wanted = previous.stock(before)
        wanted[source_id, 1] -= 1
        wanted[reward, 1] += 1
        self.assertEqual(previous.stock(self.mall.store.state), +wanted)
        self.assertEqual(self.mall.store.state.wallets, before.wallets)
        self.assertEqual(self.mall.store.state.shenbing, before.shenbing)
        self.assertEqual(self.mall.store.state.shenbing_history, before.shenbing_history)
        self.assertEqual(self.mall.store.state.gift_pity, before.gift_pity)
        self.assertEqual(self.mall.store.state.treasure_gift_draws, before.treasure_gift_draws)
        self.assertEqual(self.mall.store.state.gift_ready_at, {source_id: self.now[0] + .2})
        self.assertEqual(set(self.mall.store.state.receipts) - set(before.receipts),
                         {self.gifts._request_token(raw)})
        return raw

    def consume_chapter_material(self, chapter):
        self.start(chapter)
        boxes = []
        for ticket, box, material, _ in BRANCHES:
            boxes.append(self.open_box(SOURCE, box, ticket=ticket))
            boxes.append(self.open_box(box, material))
        activate = previous.shenbing_request(0x76c1, 10, 1)
        before = deepcopy(self.mall.store.state)
        plan = self.shenbing_catalog.quote(previous.ROLE, before.shenbing,
                                          dict(action='activate_shenbing', value=10), self.wall)
        self.assertEqual(plan['source'], dict(table='ShenbingLevelPttTable', row_id=1000))
        self.assertEqual(plan['materials'], [dict(template_id=m, count=1)
                                            for _, _, m, _ in BRANCHES])
        self.assertEqual(plan['costs'], dict(silver_total=0, shenbing_soul=0))
        self.activate(10, 1)
        self.assertEqual(previous.stock(self.mall.store.state),
                         Counter({(SOURCE, 1): 1, (1082001, 1): 20}))
        self.assertEqual(self.mall.store.state.wallets, before.wallets)
        self.assertEqual(self.mall.store.state.receipts, before.receipts)
        self.assertEqual(len(self.mall.store.state.shenbing_history),
                         len(before.shenbing_history) + 1)
        upgrade = previous.shenbing_request(0x76c7, chapter, 2)
        # 激活已耗尽三种质料；缺对应质料时不能扣钱包或缘材。
        self.assert_missing_material(upgrade)
        ticket, box, material, _ = next(row for row in BRANCHES if row[3] == chapter)
        boxes.append(self.open_box(SOURCE, box, ticket=ticket))
        boxes.append(self.open_box(box, material))
        plan = self.shenbing_catalog.quote(previous.ROLE, self.mall.store.state.shenbing,
                                          dict(action='levelup_zhiliao', value=chapter), self.wall)
        self.assertEqual(plan['source'], dict(
            table='ZhiliaoLevelPttTable', row_id=chapter * 100 + 1))
        ack = self.upgrade(upgrade, {material: 1, 1082001: 20}, 200000, 0)
        self.assertEqual(previous.stock(self.mall.store.state), Counter())
        self.assertEqual(self.mall.store.state.shenbing['rows'][10],
                         dict(level=0, zhuhun=0,
                              zhiliao={chapter: dict(level=1, timestamp=0)}))
        self.assertEqual(self.mall.store.state.gift_pity, before.gift_pity)
        self.assertEqual(self.mall.store.state.treasure_gift_draws, before.treasure_gift_draws)
        self.assertEqual(self.mall.store.state.gift_ready_at, {box: self.now[0] + .2})
        self.assert_hot_cold_replays(boxes, [
            (0x76c1, activate, build_activate_response(10, error=0)),
            (0x76c7, upgrade, ack)])

    def test_1801183_zhishui_box_activates_and_grows_chapter_1001_then_replays(self):
        self.consume_chapter_material(1001)

    def test_1801184_shannian_box_activates_and_grows_chapter_1002_then_replays(self):
        self.consume_chapter_material(1002)

    def test_1801185_tanhua_box_activates_and_grows_chapter_1003_then_replays(self):
        self.consume_chapter_material(1003)


if __name__ == '__main__':
    unittest.main(verbosity=2)

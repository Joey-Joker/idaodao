"""Phase35仅临时已拥有2490757：固定二开后进入真实孔雀翎消费和冷热重放。"""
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


SOURCE = 2490757
BRANCHES = ((0, 1410012, 1081301, 1301),
            (2, 1410013, 1081302, 1302),
            (4, 1410014, 1081303, 1303))


class PeacockConsumersTests(unittest.TestCase):
    # 模块导入及方法借用不会把旧TestCase加入本模块的测试收集。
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
        self.assertEqual(rule['id'], SOURCE)
        self.assertEqual(rule['script'], 'LuaActorUseRandomBox(9894)')
        self.assertEqual((rule['mode'], rule['min_level'], rule['max_level'],
                          rule['batch_max'], rule['cooldown_ms'], rule['binding']),
                         ('native_cached_random', 1, 0, 1, 200, 2))
        pool, = rule['cached_pools']
        self.assertEqual(pool['pool_id'], 9894)
        group, = pool['groups']
        self.assertEqual((group['probability'], group['rounds'], group['total_weight']),
                         (dict(numerator=1, denominator=1), 1, 6))
        self.assertEqual(group['choices'], [dict(index=index, weight=2, grants=[dict(
            template_id=box, count=1, bound=True, binding=2)])
            for index, (_, box, _, _) in enumerate(BRANCHES)])
        for _, box, material, _ in BRANCHES:
            fixed = self.gift_catalog['items'][str(box)]
            self.assertEqual((fixed['min_level'], fixed['max_level'],
                              fixed['cooldown_ms'], fixed['binding']), (1, 0, 200, 2))
            self.assertEqual(fixed['script'], f'AddGoods({material},1)')
            # 原调用未传第三参数；绑定由原binding=2源继承，不能改成选奖或直接发质料。
            self.assertEqual(fixed['grants'], [dict(
                template_id=material, count=1, bound=None, binding=0)])
        self.connect([NormalItem(SOURCE, 5, 5, 7, flags=1),
                      NormalItem(1082001, 6, 100, 8, flags=1)])
        # 临时夹具资金覆盖原注解首级成本；三种孔雀翎质料均须从待测开箱取得。
        funded = deepcopy(self.mall.store.state)
        funded.wallets['bound_silver'] = 10000000
        self.mall.store._commit(funded)
        self.mall._restore()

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
            self.gifts.randbelow = Mock(return_value=ticket)
            calls = [call(6)]
        else:
            self.assertIsNone(ticket)
            self.gifts.randbelow = Mock(side_effect=AssertionError('fixed wrapper drew RNG'))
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

    def reject_invented_selection(self, box):
        self.tick += 1
        source = next(i for i in self.mall.store.state.items if i.template_id == box)
        raw = gift_wire.request(tick=self.tick, slot=source.position,
                                actor=previous.ACTOR, reward=1)
        before = self.snapshot()
        self.gifts.randbelow = Mock(side_effect=AssertionError('rejected selection drew RNG'))
        self.assertEqual(gift_wire.error(self.gifts.handle_request(0x3e80, raw)), -120008)
        self.assertEqual(self.events[-1], ('gift_use_rejected', dict(
            actor=previous.ACTOR, template_id=box, reason='unexpected_target_or_choice')))
        self.gifts.randbelow.assert_not_called()
        self.assertEqual(self.snapshot(), before)

    def consume_chapter_material(self, chapter):
        self.start(chapter)
        boxes = []
        for ticket, box, material, _ in BRANCHES:
            boxes.append(self.open_box(SOURCE, box, ticket=ticket))
            boxes.append(self.open_box(box, material))
        before = deepcopy(self.mall.store.state)
        activate = previous.shenbing_request(0x76c1, 13, 1)
        plan = self.shenbing_catalog.quote(previous.ROLE, before.shenbing,
                                          dict(action='activate_shenbing', value=13), self.wall)
        self.assertEqual(plan['source'], dict(table='ShenbingLevelPttTable', row_id=1300))
        self.assertEqual(plan['materials'], [dict(template_id=m, count=1)
                                            for _, _, m, _ in BRANCHES])
        self.assertEqual(plan['costs'], dict(silver_total=0, shenbing_soul=0))
        self.activate(13, 1)
        self.assertEqual(previous.stock(self.mall.store.state),
                         Counter({(SOURCE, 1): 2, (1082001, 1): 100}))
        self.assertEqual(self.mall.store.state.wallets, before.wallets)
        self.assertEqual(self.mall.store.state.receipts, before.receipts)
        self.assertEqual(len(self.mall.store.state.shenbing_history),
                         len(before.shenbing_history) + 1)
        upgrade = previous.shenbing_request(0x76c7, chapter, 2)
        self.assert_missing_material(upgrade)
        ticket, box, material, _ = next(row for row in BRANCHES if row[3] == chapter)
        boxes.append(self.open_box(SOURCE, box, ticket=ticket))
        self.reject_invented_selection(box)
        boxes.append(self.open_box(box, material))
        # 原表需两个对应质料；只有一个时仍拒绝且不能先扣100缘材或1000万碎银。
        self.assert_missing_material(upgrade)
        boxes.append(self.open_box(SOURCE, box, ticket=ticket))
        boxes.append(self.open_box(box, material))
        plan = self.shenbing_catalog.quote(previous.ROLE, self.mall.store.state.shenbing,
                                          dict(action='levelup_zhiliao', value=chapter), self.wall)
        self.assertEqual(plan['source'], dict(
            table='ZhiliaoLevelPttTable', row_id=chapter * 100 + 1))
        ack = self.upgrade(upgrade, {material: 2, 1082001: 100}, 10000000, 0)
        self.assertEqual(previous.stock(self.mall.store.state), Counter())
        self.assertEqual(self.mall.store.state.shenbing['rows'][13],
                         dict(level=0, zhuhun=0,
                              zhiliao={chapter: dict(level=1, timestamp=0)}))
        self.assertEqual(self.mall.store.state.gift_pity, before.gift_pity)
        self.assertEqual(self.mall.store.state.treasure_gift_draws, before.treasure_gift_draws)
        self.assertEqual(self.mall.store.state.gift_ready_at, {box: self.now[0] + .2})
        self.assert_hot_cold_replays(boxes, [
            (0x76c1, activate, build_activate_response(13, error=0)),
            (0x76c7, upgrade, ack)])

    def test_2490757_1410012_wrapper_to_peacock_1301_consumption_save_and_replay(self):
        self.consume_chapter_material(1301)

    def test_2490757_1410013_wrapper_to_peacock_1302_consumption_save_and_replay(self):
        self.consume_chapter_material(1302)

    def test_2490757_1410014_wrapper_to_peacock_1303_consumption_save_and_replay(self):
        self.consume_chapter_material(1303)


if __name__ == '__main__':
    unittest.main(verbosity=2)

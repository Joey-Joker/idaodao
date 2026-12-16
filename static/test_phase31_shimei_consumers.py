"""真实师妹残页开包、原生修炼、持久化及冷热重放；仅系统临时档。"""
from copy import deepcopy
from functools import partial
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import child_protocol as wire
from child_skill_progression import rules as skill_rules
from gift_catalog import load_catalog
from native_children import NativeChildren
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from static import test_native_gifts as fixtures


class ShimeiConsumerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mall_catalog = MallCatalog()
        catalog = load_catalog()
        cls.gift_rules = {key: catalog['items'][key] for key in
                          ('1001662', '1801200', '1083401', '1083402', '1083403')}

    def setUp(self):
        temporary = TemporaryDirectory(prefix='phase31_shimei_')
        self.addCleanup(temporary.cleanup)
        self.case = fixtures.GiftTests()
        self.case.root = Path(temporary.name)
        self.case.now = [100.]
        self.case.events = []
        self.case.catalog = self.mall_catalog
        self.case.gifts = dict(items=deepcopy(self.gift_rules), unsupported={})
        self.role = dict(fixtures.ROLE, level=160)
        self.enterContext(patch('native_mall.PurchaseStore',
                                partial(PurchaseStore, wall_clock=lambda: 1800000000.)))

    def children_for(self, mall):
        return NativeChildren(mall, self.role,
                              lambda event, **fields: self.case.events.append((event, fields)))

    def request(self, opcode, tick, body):
        return struct.pack('>IIQQI', 28 + len(body), opcode, tick,
                           self.role['actor_id'], opcode) + body

    def assert_result(self, packets, opcode, expected=0):
        self.assertIsNotNone(packets)
        packet, = [row for row in packets if fixtures.op(row) == opcode]
        self.assertEqual(struct.unpack_from('>i', packet, 13 if opcode == 0x3e81 else 12)[0],
                         expected, self.case.events)
        return packet

    def prepare_owner(self, source, count, skills):
        items = [NormalItem(source, 5, count, 7, flags=1)]
        items.extend(NormalItem(1083401 + offset, 6 + offset, 1, 8 + offset, flags=1)
                     for offset in range(len(skills)))
        mall = self.case.attach(items)
        proposed = deepcopy(mall.store.state)
        proposed.wallets['silver'] = sum(skill_rules()[0][skill][3] for skill in skills)
        mall.store._commit(proposed)
        mall._restore()
        child_handler = self.children_for(mall)
        # Use the existing native adoption/learning paths, without seeding skills.
        body = wire._text('师妹') + wire._text('师兄') + struct.pack('>3i', 3, 6, 9)
        adoption = self.request(wire.ADOPT_REQ, 1, body)
        with patch('native_children.randbelow', return_value=0):
            self.assert_result(child_handler.handle_request(wire.ADOPT_REQ, adoption), wire.ADOPT_RSP)
        gift_handler = self.case.handler_for(mall, self.role)
        uses = []
        for offset, skill in enumerate(skills):
            use = fixtures.request(tick=10 + offset, slot=8 + offset)
            self.assert_result(gift_handler.handle_request(0x3e80, use), 0x3e81)
            uses.append(use)
            self.assertIn([skill, 0, 0], mall.store.state.children['skills']['entries'])
        return mall, gift_handler, child_handler, uses

    def consume_fragment(self, mall, child_handler, skill, fragment, tick):
        rank = skill_rules()[0][skill]
        self.assertEqual((rank[2], rank[3], rank[4], rank[5]),
                         (6, 600000, [[fragment, 1]], []))
        item, = [item for item in mall.store.state.items if item.template_id == fragment]
        self.assertEqual((item.count, item.flags), (1, 1))
        before_money = mall.store.state.wallets['silver']
        request = self.request(wire.SKILL_UPGRADE_REQ, tick, struct.pack('>2i', skill, 1))
        with patch('native_children.randbelow', return_value=0) as draw, \
                patch.object(mall.store, '_consume_exchange_items',
                             wraps=mall.store._consume_exchange_items) as consume, \
                patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
            packet = self.assert_result(child_handler.handle_request(wire.SKILL_UPGRADE_REQ, request),
                                        wire.SKILL_UPGRADE_RSP)
            draw.assert_called_once_with(10000)
            self.assertEqual(consume.call_count, 1)
            self.assertEqual(consume.call_args.args[1:], (fragment, 1))
            self.assertEqual(commit.call_count, 1)
        self.assertEqual(struct.unpack_from('>i5i', packet, 16), (1, 0, skill, 1, skill, 1))
        self.assertNotIn(item.guid, {row.guid for row in mall.store.state.items})
        self.assertIn([skill, 1, 0], mall.store.state.children['skills']['entries'])
        self.assertEqual(mall.store.state.wallets['silver'], before_money - 600000)
        return request

    def assert_replays(self, mall, gifts, children, uses, upgrades):
        before = deepcopy(mall.store.state)
        saved = mall.store.path.read_bytes()
        with patch.object(mall.store, '_commit', side_effect=AssertionError('重放不得再次提交')), \
                patch.object(mall.store, '_consume_exchange_items',
                             side_effect=AssertionError('重放不得再次扣残页')), \
                patch.object(gifts, 'randbelow', side_effect=AssertionError('重放不得重新开包')), \
                patch('native_children.randbelow', side_effect=AssertionError('重放不得重新修炼')), \
                patch('child_skill_books.learn', side_effect=AssertionError('重放不得重新学习')):
            for request in uses:
                self.assert_result(gifts.handle_request(0x3e80, request), 0x3e81)
            for request in upgrades:
                packet = self.assert_result(children.handle_request(wire.SKILL_UPGRADE_REQ, request),
                                            wire.SKILL_UPGRADE_RSP)
                self.assertEqual(struct.unpack_from('>i', packet, 16)[0], 0)
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def assert_cold_replays(self, mall, uses, upgrades):
        expected = deepcopy(mall.store.state)
        saved = mall.store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=AssertionError('冷加载不得写盘')):
            loaded = self.case.attach()
        self.assertEqual(loaded.store.state, expected)
        self.assertEqual(loaded.store.path.read_bytes(), saved)
        self.assert_replays(loaded, self.case.handler_for(loaded, self.role),
                            self.children_for(loaded), uses, upgrades)

    def test_all_three_bound_fragments_train_matching_skills_and_replay(self):
        mall, gifts, children, uses = self.prepare_owner(1801200, 3, (40101, 40201, 40301))
        rule = self.gift_rules['1801200']
        self.assertEqual((rule['min_level'], rule['batch_max'], rule['cooldown_ms'], rule['binding']),
                         (1, 1, 0, 2))
        pool, = rule['cached_pools']
        self.assertEqual(pool['pool_id'], 9980)
        group, = pool['groups']
        self.assertEqual((group['probability'], group['rounds'], group['total_weight']),
                         ({'numerator': 1, 'denominator': 1}, 1, 3))
        self.assertEqual([choice['weight'] for choice in group['choices']], [1, 1, 1])
        gifts.randbelow = Mock(side_effect=(0, 1, 2))
        upgrades = []
        for index, (fragment, skill) in enumerate(zip((1084401, 1084402, 1084403),
                                                      (40101, 40201, 40301), strict=True)):
            box, = [item for item in mall.store.state.items if item.template_id == 1801200]
            use = fixtures.request(tick=20 + index, slot=box.position)
            self.assert_result(gifts.handle_request(0x3e80, use), 0x3e81)
            uses.append(use)
            upgrades.append(self.consume_fragment(mall, children, skill, fragment, 40 + index))
        self.assertEqual(gifts.randbelow.call_args_list, [call(3)] * 3)
        self.assertEqual(mall.store.state.items, [])
        self.assertEqual(mall.store.state.wallets['silver'], 0)
        self.assertEqual(len(mall.store.state.receipts), 10)
        self.assert_replays(mall, gifts, children, uses, upgrades)
        self.assert_cold_replays(mall, uses, upgrades)

    def test_parent_twenty_five_child_boxes_feed_real_skill_and_replay(self):
        mall, gifts, children, uses = self.prepare_owner(1001662, 1, (40101,))
        parent = fixtures.request(tick=20, slot=7)
        self.assert_result(gifts.handle_request(0x3e80, parent), 0x3e81)
        uses.append(parent)
        self.assertNotIn(1001662, {item.template_id for item in mall.store.state.items})
        box, = mall.store.state.items
        self.assertEqual((box.template_id, box.count, box.flags), (1801200, 25, 1))
        self.assertEqual(mall.store.state.gift_ready_at, {1001662: 100.2})
        gifts.randbelow = Mock(return_value=0)
        use = fixtures.request(tick=30, slot=box.position)
        self.assert_result(gifts.handle_request(0x3e80, use), 0x3e81)
        gifts.randbelow.assert_called_once_with(3)
        uses.append(use)
        upgrade = self.consume_fragment(mall, children, 40101, 1084401, 40)
        remaining, = mall.store.state.items
        self.assertEqual((remaining.template_id, remaining.count, remaining.flags), (1801200, 24, 1))
        self.assertEqual(mall.store.state.wallets['silver'], 0)
        self.assertEqual(mall.store.state.gift_ready_at, {1001662: 100.2})
        self.assertEqual(len(mall.store.state.receipts), 5)
        self.assert_replays(mall, gifts, children, uses, (upgrade,))
        self.assert_cold_replays(mall, uses, (upgrade,))


if __name__ == '__main__':
    unittest.main()

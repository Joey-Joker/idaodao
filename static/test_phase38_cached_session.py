"""真实会话验证已拥有师妹金色残页礼包、零冷却、重放及原生心法升阶。"""
from copy import deepcopy
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static'))

import child_protocol
from child_care import settle
from child_skill_progression import rules as skill_rules
from native_items import NormalItem
from native_purchase_store import Offer
from static import test_native_gifts as wire
from static import test_phase32_cached_session as previous
from static.companions.test_child_protocol import child

READY = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase38_READY_20261129.json'


class ShimeiGoldSessionTests(unittest.TestCase):
    setUp = previous.CachedGiftSessionTests.setUp
    count = previous.CachedGiftSessionTests.count
    assert_use_success = previous.CachedGiftSessionTests.assert_use_success

    @classmethod
    def setUpClass(cls):
        if not json.loads(READY.read_bytes())['ready']:
            raise RuntimeError('Phase38 READY 尚未确认，禁止运行业务测试')

    def relogin_and_assert(self, expected):
        old_nonce = self.session.session_nonce
        self.session.close()
        self.session = self.base.fresh()
        self.base.login(self.session)
        packets = self.base.select(self.session, self.role)
        self.assertNotEqual(self.session.session_nonce, old_nonce)
        self.assertTrue(all(int.from_bytes(packet[:4], 'big') == len(packet) for packet in packets))
        self.assertIn(child_protocol.FULL_SYNC, [wire.op(packet) for packet in packets])
        self.mall = self.session.active[2]
        self.store = self.mall.store
        self.assertTrue(self.store.path.is_relative_to(self.base.root))
        for key in ('wallets', 'receipts', 'children', 'cultivation_history',
                    'gift_pity', 'treasure_gift_draws', 'gift_ready_at'):
            self.assertEqual(getattr(self.store.state, key), getattr(expected, key), key)
        self.assertEqual(sorted(self.store.state.items, key=lambda item: item.guid),
                         sorted(expected.items, key=lambda item: item.guid))

    def assert_upgrade_success(self, packets, outcomes):
        self.assertTrue(all(int.from_bytes(packet[:4], 'big') == len(packet) for packet in packets))
        response, = [packet for packet in packets if wire.op(packet) == child_protocol.SKILL_UPGRADE_RSP]
        self.assertEqual(struct.unpack_from('>2i', response, 12), (0, len(outcomes)), self.base.events)
        self.assertEqual(list(struct.iter_unpack('>5i', response[20:])), outcomes)

    def test_owned_both_rewards_cd0_new_requests_hot_replay_cold_login_and_native_skill_ranks(self):
        rule = self.session.gifts.catalog['items']['1801033']
        self.assertEqual((rule['mode'], rule['script'], rule['min_level'], rule['max_level'],
                          rule['batch_max'], rule['cooldown_ms'], rule['binding']),
                         ('native_cached_random', 'LuaActorUseRandomBox(9950)', 1, 0, 1, 0, 2))
        pool, = rule['cached_pools']
        self.assertEqual(pool['pool_id'], 9950)
        group, = pool['groups']
        self.assertEqual((group['probability'], group['rounds'], group['total_weight']),
                         ({'numerator': 1, 'denominator': 1}, 1, 2))
        self.assertEqual(group['choices'], [
            dict(index=ticket, weight=1, grants=[dict(template_id=material, count=1, bound=True, binding=0)])
            for ticket, material in enumerate((1084401, 1084402))])

        self.assertTrue(self.store.path.is_relative_to(self.base.root))
        proposed = deepcopy(self.store.state)
        proposed.items = [item for item in proposed.items if item.container != 2]
        # 只布置临时已拥有物品、已学心法和碎银，不模拟获取、领养或购买。
        offer = Offer('test.phase38.owned.1801033', 1801033, 1, 'points', 0, 1)
        self.store._offer(offer)
        self.store._deliver(proposed, offer, 4)
        proposed.children['children'] = [child()]
        settle(proposed.children, int(self.store.wall_clock()))
        proposed.children['skills'].update(entries=[[40101, 0, 0], [40201, 0, 0]], collect_value=78)
        proposed.wallets.update(silver=3_000_000, bound_silver=42000)
        self.store._commit(proposed)
        self.mall._restore()
        original = deepcopy(self.store.state)
        clock = self.clock[0]
        openings = []
        for opened, (ticket, material) in enumerate(((0, 1084401), (1, 1084402)) * 2, 1):
            source, = [item for item in self.store.state.items if item.template_id == 1801033]
            self.assertEqual(source.flags, 1)
            self.tick += 1
            raw = wire.request(tick=self.tick, slot=source.position, actor=self.role['actor_id'])
            if openings:
                self.assertEqual(raw[28:], openings[-1][28:])
                self.assertNotEqual(raw, openings[-1])
            openings.append(raw)
            count = self.count(material)
            random = Mock(return_value=ticket)
            with patch.object(self.session.gifts, 'randbelow', random):
                self.assert_use_success(self.session.handle_request(0x3e80, raw))
            self.assertEqual(random.call_args_list, [call(2)])
            self.assertEqual(self.count(1801033), 4 - opened)
            self.assertEqual(self.count(material), count + 1)
            reward, = [item for item in self.store.state.items if item.template_id == material]
            self.assertIsInstance(reward, NormalItem)
            self.assertEqual(reward.flags, 1)
            self.assertEqual(self.clock[0], clock)
            self.assertEqual(self.store.state.gift_ready_at, original.gift_ready_at)
            self.assertEqual(self.store.state.wallets, original.wallets)
            self.assertEqual(self.store.state.children, original.children)
            state = deepcopy(self.store.state)
            saved = self.store.path.read_bytes()
            with patch.object(self.session.gifts, 'randbelow', side_effect=AssertionError('旧开箱包不得重抽')):
                for previous_raw in openings:
                    self.assert_use_success(self.session.handle_request(0x3e80, previous_raw))
            self.assertEqual(self.store.state, state)
            self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(len(self.store.state.receipts), len(original.receipts) + 4)
        self.assertEqual((self.count(1084401), self.count(1084402)), (2, 2))
        self.relogin_and_assert(deepcopy(self.store.state))

        ranks, rolls = skill_rules()
        self.assertEqual(rolls, [[1, 5000], [2, 4000], [4, 1000]])
        upgrades = []
        spent = 0
        for skill, material in ((40101, 1084401), (40201, 1084402)):
            row = ranks[skill]
            self.assertEqual((row[2], row[3], row[4], row[5]), (6, 600000, [[material, 1]], []))
            for attempt in range(2):
                self.tick += 1
                mid = child_protocol.SKILL_UPGRADE_REQ
                body = struct.pack('>2i', skill, 1)
                raw = struct.pack('>IIQQI', 28 + len(body), mid, self.tick, self.role['actor_id'], mid) + body
                upgrades.append(raw)
                outcomes = [(0, skill, 4, skill, 4)] if attempt == 0 else [(0, skill, 4, skill + 1, 2)]
                random = Mock(return_value=9000)
                with patch('native_children.randbelow', random):
                    self.assert_upgrade_success(self.session.handle_request(mid, raw), outcomes)
                self.assertEqual(random.call_args_list, [call(10000)])
                spent += row[3]
                wallets = dict(original.wallets, silver=original.wallets['silver'] - spent)
                self.assertEqual(self.store.state.wallets, wallets)
                self.assertEqual(self.count(material), 1 - attempt)
                self.assertEqual(len(self.store.state.receipts), len(original.receipts) + 4 + len(upgrades))
                state = deepcopy(self.store.state)
                saved = self.store.path.read_bytes()
                with patch('native_children.randbelow', side_effect=AssertionError('旧心法包不得重修炼')):
                    for previous_raw in upgrades:
                        self.assert_upgrade_success(self.session.handle_request(mid, previous_raw), [])
                self.assertEqual(self.store.state, state)
                self.assertEqual(self.store.path.read_bytes(), saved)

        self.assertEqual(self.store.state.children['skills']['entries'], [[40102, 2, 0], [40202, 2, 0]])
        self.assertEqual(self.store.state.children['skills']['collect_value'], 80)
        self.assertEqual((self.count(1801033), self.count(1084401), self.count(1084402)), (0, 0, 0))
        for key in ('gift_pity', 'treasure_gift_draws', 'gift_ready_at', 'cultivation_history'):
            self.assertEqual(getattr(self.store.state, key), getattr(original, key))
        expected = deepcopy(self.store.state)
        self.relogin_and_assert(expected)
        saved = self.store.path.read_bytes()
        with patch('native_children.randbelow', side_effect=AssertionError('冷登录旧心法包不得重修炼')):
            for raw in upgrades:
                self.assert_upgrade_success(self.session.handle_request(child_protocol.SKILL_UPGRADE_REQ, raw), [])
        self.assertEqual(self.store.state, expected)
        self.assertEqual(self.store.path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main()

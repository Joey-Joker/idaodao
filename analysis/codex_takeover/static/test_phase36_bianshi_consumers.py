"""两源普通砭石真实导入、原槽镶嵌与取回；只使用系统临时档。"""
from copy import deepcopy
from functools import partial
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
for search_path in (ROOT, ROOT / 'static'):
    if str(search_path) not in sys.path:
        sys.path.insert(0, str(search_path))

from cultivation_adapters import adapters
from cultivation_state import migrate_progress
from gift_catalog import load_catalog
import jingmai_catalog
import jingmai_gems
from jingmai_protocol import build_gem_attachment, build_gem_update
from native_cultivation import Cultivation
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore, VERSION
from static import test_native_gifts as fixtures


SOURCES = {1001049: (9722, 4013), 1001050: (9723, 4048)}
UNBOUND = (120703, 120803, 120903, 121003)
TICKETS = {
    1001049: {110103: 0, 120703: 834, 120803: 874, 120903: 1014, 121003: 1254},
    1001050: {110602: 26, 120703: 906, 120803: 933, 120903: 1085, 121003: 1362},
}
# 原 item ext13/type_param 与 AcupointGemTable 的双向映射及首级经验。
GEMS = {
    110103: (10301, 3000, 0),
    110602: (11701, 6000, 0),
    120703: (22101, 12000, 1),
    120803: (22401, 12000, 1),
    120903: (22701, 12000, 1),
    121003: (23001, 12000, 1),
}


def request(mid, flow, body):
    return struct.pack('>IIQQI', 28 + len(body), mid, flow, fixtures.ACTOR, mid) + body


class Phase36BianshiConsumerTests(unittest.TestCase):
    attach = fixtures.GiftTests.attach
    handler_for = fixtures.GiftTests.handler_for

    @classmethod
    def setUpClass(cls):
        cls.mall_catalog = MallCatalog()
        runtime = load_catalog()
        cls.rules = {str(source): runtime['items'][str(source)] for source in SOURCES}
        evidence = json.loads((ROOT / 'static/mall/phase35_candidate_audit_20261128.json')
                              .read_text(encoding='utf-8'))['next_family']['entries']
        cls.evidence = {row['source_id']: row for row in evidence if row['source_id'] in SOURCES}
        cls.jingmai_adapter = adapters()['jingmai']

    def setUp(self):
        temporary = TemporaryDirectory(prefix='phase36_bianshi_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.now = [100.]
        self.wall = [1800000000.]
        self.events = []
        self.catalog = self.mall_catalog
        self.gifts = dict(items=deepcopy(self.rules), unsupported={})
        self.role = dict(fixtures.ROLE, level=150)
        # 固定持久化wall_clock；原fixture的mono_clock仍由self.now驱动。
        self.enterContext(patch('native_mall.PurchaseStore',
                                partial(PurchaseStore, wall_clock=lambda: self.wall[0])))

    def engine(self, mall):
        return Cultivation(mall, self.role, 'phase36-bianshi',
                           lambda event, **fields: self.events.append((event, fields)),
                           adapters={'jingmai': self.jingmai_adapter}, clock=lambda: self.wall[0])

    def assert_success(self, packets, ack=0x3e81):
        self.assertIsNotNone(packets, self.events)
        replies = [packet for packet in packets if fixtures.op(packet) == ack]
        self.assertEqual(len(replies), 1, self.events)
        self.assertEqual(struct.unpack_from('>i', replies[0], 13 if ack == 0x3e81 else 12)[0],
                         0, self.events)
        return replies[0]

    def assert_rule(self, source):
        pool_id, total = SOURCES[source]
        rule = self.rules[str(source)]
        self.assertEqual(rule, self.evidence[source]['compile']['rule'])
        self.assertEqual((rule['min_level'], rule['max_level'], rule['batch_max'],
                          rule['cooldown_ms'], rule['binding'], rule['script']),
                         (1, 0, 1, 200, 2, f'LuaActorUseRandomBox({pool_id})'))
        self.assertEqual(rule['mode'], 'native_cached_random')
        self.assertEqual((rule['grants'], rule['wallet_grants']), ([], []))
        pool, = rule['cached_pools']
        self.assertEqual(pool['pool_id'], pool_id)
        group, = pool['groups']
        self.assertEqual((group['total_weight'], len(group['choices']), group['rounds'],
                          group['probability']),
                         (total, 52, 1, dict(numerator=1, denominator=1)))
        grants = [choice['grants'][0] for choice in group['choices']]
        self.assertTrue(all(len(choice['grants']) == 1 for choice in group['choices']))
        self.assertEqual({grant['template_id'] for grant in grants if not grant['bound']},
                         set(UNBOUND))
        self.assertEqual(sum(grant['bound'] for grant in grants), 48)
        self.assertTrue(all(grant['count'] == 1 and grant['binding'] == 0 for grant in grants))

    def open_and_import(self, mall, gifts, cultivation, source, reward, flow, *, bound):
        self.assertNotEqual(reward, 140102)
        pool_id, total = SOURCES[source]
        ticket = TICKETS[source][reward]
        before = deepcopy(mall.store.state)
        count_before = sum(item.count for item in before.items if item.template_id == source)
        open_request = fixtures.request(tick=flow, slot=7)
        gifts.randbelow = Mock(return_value=ticket)
        with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
            self.assert_success(gifts.handle_request(0x3e80, open_request))
        gifts.randbelow.assert_called_once_with(total)
        commit.assert_called_once()
        self.assertEqual(sum(item.count for item in mall.store.state.items
                             if item.template_id == source), count_before - 1)
        stone, = [item for item in mall.store.state.items if item.template_id == reward]
        self.assertEqual((stone.count, stone.flags), (1, int(bound)))
        self.assertEqual(mall.store.state.wallets, before.wallets)
        self.assertEqual(mall.store.state.gift_pity, before.gift_pity)
        self.assertEqual(mall.store.state.treasure_gift_draws, before.treasure_gift_draws)
        self.assertEqual(mall.store.state.cultivation, before.cultivation)
        self.assertEqual(mall.store.state.cultivation_history, before.cultivation_history)
        self.assertEqual(len(mall.store.state.receipts), len(before.receipts) + 1)
        self.assertEqual(mall.store.state.gift_ready_at[source], self.now[0] + .2)

        group, exp, ability = GEMS[reward]
        item = jingmai_gems.item_catalog()[str(reward)]
        row = jingmai_gems.catalog()[group, 1]
        self.assertEqual((item['kind'], item['ext_param_type'], item['type_param']),
                         ('normal', 13, group))
        self.assertEqual((int(row['m_nAcupointID']), int(row['m_nBackItemId']),
                          int(row['m_nAbilityType'])), (group, reward, ability))
        self.assertEqual(jingmai_gems.thresholds(group)[1], exp)
        before_import = deepcopy(mall.store.state)
        positions = {gem['position'] for gem in before_import.cultivation['jingmai'].get('gems', [])}
        import_request = fixtures.request(tick=flow + 1, slot=stone.position)
        with patch('jingmai_gems.import_item_quote', wraps=jingmai_gems.import_item_quote) as quote, \
                patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
            self.assert_success(cultivation.handle_request(0x3e80, import_request))
        commit.assert_called_once()
        quote.assert_called_once()
        self.assertEqual(quote.call_args.args[2], reward)
        self.assertEqual(quote.call_args.kwargs, dict(flags=int(bound), guid=stone.guid))
        self.assertNotIn(stone.guid, {item.guid for item in mall.store.state.items})
        imported, = [gem for gem in mall.store.state.cultivation['jingmai']['gems']
                     if gem['position'] not in positions]
        self.assertEqual((imported['group'], imported['level'], imported['exp'],
                          imported['trade_forbid'], imported['attachments']),
                         (group, 1, exp, 0, [[0, 0] for _ in range(10)]))
        self.assertEqual(imported.get('bound', False), bound)
        self.assertEqual(mall.store.state.wallets, before_import.wallets)
        self.assertEqual(mall.store.state.receipts, before_import.receipts)
        self.assertEqual(mall.store.state.gift_pity, before_import.gift_pity)
        self.assertEqual(mall.store.state.treasure_gift_draws, before_import.treasure_gift_draws)
        self.assertEqual(mall.store.state.gift_ready_at, before_import.gift_ready_at)
        self.assertEqual(len(mall.store.state.cultivation_history),
                         len(before_import.cultivation_history) + 1)
        return imported['position'], [('gift', 0x3e80, open_request, 0x3e81),
                                      ('cultivation', 0x3e80, import_request, 0x3e81)]

    def assert_replays(self, mall, gifts, cultivation, requests):
        before = deepcopy(mall.store.state)
        saved = mall.store.path.read_bytes()
        current_info = jingmai_catalog.initial(mall.actor, before.cultivation['jingmai'])[0]
        with patch.object(mall.store, '_commit', side_effect=AssertionError('重放不得再次提交')), \
                patch.object(cultivation, '_charge', side_effect=AssertionError('重放不得再次扣费')), \
                patch.object(self.jingmai_adapter, 'quote', side_effect=AssertionError('重放不得重新报价')), \
                patch('jingmai_gems.import_item_quote', side_effect=AssertionError('重放不得重新导入')), \
                patch.object(gifts, 'randbelow', side_effect=AssertionError('重放不得重新抽取')):
            for owner, mid, raw, ack in requests:
                with self.subTest(replay=owner, mid=hex(mid), flow=int.from_bytes(raw[8:16], 'big')):
                    handler = gifts if owner == 'gift' else cultivation
                    packets = handler.handle_request(mid, raw)
                    self.assert_success(packets, ack)
                    if owner == 'cultivation':
                        self.assertIn(current_info, packets)
                    self.assertEqual(mall.store.state, before)
                    self.assertEqual(mall.store.path.read_bytes(), saved)

    def assert_cold_replays(self, mall, requests):
        saved = mall.store.path.read_bytes()
        expected = deepcopy(mall.store.state)
        # 旧格式无selections时，真实cold load仅在内存恢复空选择页。
        expected.cultivation = migrate_progress(expected.cultivation, VERSION)
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=AssertionError('冷加载不得写盘')):
            loaded = self.attach(initial=[])
        self.assertEqual(loaded.store.state, expected)
        self.assertEqual(loaded.store.path.read_bytes(), saved)
        self.assert_replays(loaded, self.handler_for(loaded, self.role), self.engine(loaded), requests)

    def exercise_bound_slot(self, source, reward):
        self.assert_rule(source)
        mall = self.attach([NormalItem(source, 6, 1, 7, flags=1)])
        # 仅为真实冲穴成本提供1修为，不预置nodes、锁或镶嵌状态。
        draft = deepcopy(mall.store.state)
        draft.wallets['xiuwei'] = 1
        mall.store._commit(draft)
        mall._restore()
        cultivation = self.engine(mall)
        gifts = self.handler_for(mall, self.role)
        position, replay_requests = self.open_and_import(
            mall, gifts, cultivation, source, reward, 100, bound=True)
        self.assertNotIn('nodes', mall.store.state.cultivation['jingmai'])
        self.assertNotIn('unlocked_locks', mall.store.state.cultivation['jingmai'])
        wallets = deepcopy(mall.store.state.wallets)

        upgrade = request(0x458c, 110, struct.pack('>BBBBH', 0, 3, 0, 0, 0))
        unlock = request(0x458a, 111, struct.pack('>i', 245))
        place = request(0x458e, 112, struct.pack('>BHBB', 0, position, 3, 1))
        take = request(0x4590, 113, bytes([3, 1]))
        for mid, raw, ack in ((0x458c, upgrade, 0x458d), (0x458a, unlock, 0x458b)):
            with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                self.assert_success(cultivation.handle_request(mid, raw), ack)
            commit.assert_called_once()
            replay_requests.append(('cultivation', mid, raw, ack))
        self.assertEqual(mall.store.state.cultivation['jingmai']['nodes'],
                         [dict(channel=3, position=0, level=1)])
        self.assertEqual(mall.store.state.cultivation['jingmai']['unlocked_locks'], [245])
        wallets['xiuwei'] -= 1
        self.assertEqual(mall.store.state.wallets, wallets)

        for mid, raw, ack, mounted in ((0x458e, place, 0x458f, True),
                                      (0x4590, take, 0x4591, False)):
            with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                packets = cultivation.handle_request(mid, raw)
                reply = self.assert_success(packets, ack)
            commit.assert_called_once()
            gem, = mall.store.state.cultivation['jingmai']['gems']
            self.assertEqual(gem['attachments'], [[3, 1] if mounted else [0, 0]]
                             + [[0, 0] for _ in range(9)])
            self.assertTrue(gem['bound'])
            self.assertEqual((gem['position'], gem['group'], gem['level'], gem['exp']),
                             (position, GEMS[reward][0], 1, GEMS[reward][1]))
            self.assertEqual(mall.store.state.cultivation['jingmai']['selections'],
                             [[dict(channel=3, position=1, group=GEMS[reward][0])] if mounted else []])
            self.assertEqual(mall.store.state.items, [])
            self.assertEqual(mall.store.state.wallets, wallets)
            self.assertEqual(len(mall.store.state.receipts), 1)
            command = dict(action='gem_place' if mounted else 'gem_take', channel=3, position=1)
            self.assertEqual(reply, build_gem_attachment(command, GEMS[reward][0] if mounted else 0))
            update = build_gem_update(gem, 0)
            self.assertIn(update, packets)
            self.assertLess(packets.index(update), packets.index(reply))
            self.assertNotIn(0x4589, [fixtures.op(packet) for packet in packets])
            replay_requests.append(('cultivation', mid, raw, ack))
            self.assertEqual(len(mall.store.state.cultivation_history), 4 if mounted else 5)
            self.assert_replays(mall, gifts, cultivation, replay_requests)
            self.assert_cold_replays(mall, replay_requests)

    def exercise_four_unbound_imports(self, source):
        self.assert_rule(source)
        mall = self.attach([NormalItem(source, 6, 4, 7, flags=1)])
        cultivation = self.engine(mall)
        gifts = self.handler_for(mall, self.role)
        requests = []
        for index, reward in enumerate(UNBOUND):
            with self.subTest(source=source, reward=reward):
                self.now[0] = 100. + index * .25
                position, operations = self.open_and_import(
                    mall, gifts, cultivation, source, reward, 200 + 10 * index, bound=False)
                self.assertEqual(position, index)
                requests.extend(operations)
        gems = mall.store.state.cultivation['jingmai']['gems']
        self.assertEqual([(gem['group'], gem['level'], gem['exp'], gem.get('bound', False))
                          for gem in gems], [(GEMS[reward][0], 1, 12000, False) for reward in UNBOUND])
        self.assertTrue(all(gem['attachments'] == [[0, 0] for _ in range(10)] for gem in gems))
        self.assertEqual(mall.store.state.items, [])
        self.assertEqual((len(mall.store.state.receipts), len(mall.store.state.cultivation_history)),
                         (4, 4))
        self.assertEqual(mall.store.state.gift_pity, {})
        self.assertEqual(mall.store.state.treasure_gift_draws, {})
        self.assert_replays(mall, gifts, cultivation, requests)
        self.assert_cold_replays(mall, requests)

    def test_1001049_bound_attack_stone_import_place_take_and_replays(self):
        self.exercise_bound_slot(1001049, 110103)

    def test_1001050_bound_attack_stone_import_place_take_and_replays(self):
        self.exercise_bound_slot(1001050, 110602)

    def test_1001049_all_four_unbound_gold_stones_import_and_replays(self):
        self.exercise_four_unbound_imports(1001049)

    def test_1001050_all_four_unbound_gold_stones_import_and_replays(self):
        self.exercise_four_unbound_imports(1001050)


if __name__ == '__main__':
    unittest.main()


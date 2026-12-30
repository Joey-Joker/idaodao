"""Phase37两源31种砭石真实开出、导入和代表槽位操作；系统临时档。"""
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


# source: pool, original min level, original source binding, rewards in original order.
SOURCES = {
    1000723: (9516, 1, 2, (
        110102, 110202, 110302, 110402, 110502,
        120102, 120202, 120302, 120402, 120502,
        130102, 130202, 130302, 130402, 130502)),
    1000812: (9342, 10, 0, (
        110602, 110702, 110802, 110902,
        120602, 120702, 120802, 120902, 121002,
        130602, 130702, 130802, 130902, 131002, 131102, 131202)),
}
GEM_GROUPS = {
    1000723: (10201, 10501, 10801, 11101, 11401,
              20201, 20501, 20801, 21101, 21401,
              30201, 30501, 30801, 31101, 31401),
    1000812: (11701, 12001, 12301, 12601,
              21701, 22001, 22301, 22601, 22901,
              31701, 32001, 32301, 32601, 32901, 33201, 33501),
}
INITIAL_EXP = {1000723: 1500, 1000812: 6000}


def request(mid, flow, body):
    return struct.pack('>IIQQI', 28 + len(body), mid, flow, fixtures.ACTOR, mid) + body


class Phase37BianshiConsumerTests(unittest.TestCase):
    attach = fixtures.GiftTests.attach
    handler_for = fixtures.GiftTests.handler_for

    @classmethod
    def setUpClass(cls):
        cls.mall_catalog = MallCatalog()
        runtime = load_catalog()
        cls.rules = {str(source): runtime['items'][str(source)] for source in SOURCES}
        entries = json.loads((ROOT / 'static/mall/phase36_candidate_audit_20261129.json')
                             .read_text(encoding='utf-8'))['next_family']['entries']
        cls.evidence = {entry['source_id']: entry for entry in entries if entry['source_id'] in SOURCES}
        cls.jingmai_adapter = adapters()['jingmai']

    def setUp(self):
        temporary = TemporaryDirectory(prefix='phase37_bianshi_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.now = [100.]
        self.events = []
        self.catalog = self.mall_catalog
        self.gifts = dict(items=deepcopy(self.rules), unsupported={})
        self.role = dict(fixtures.ROLE, level=150)
        # 存档wall clock稳定，保留fixture的可推进mono clock和原200ms冷却。
        self.enterContext(patch('native_mall.PurchaseStore',
                                partial(PurchaseStore, wall_clock=lambda: 1800000000.)))

    def engine(self, mall):
        return Cultivation(mall, self.role, 'phase37-bianshi',
                           lambda event, **fields: self.events.append((event, fields)),
                           adapters={'jingmai': self.jingmai_adapter}, clock=lambda: 1800000000.)

    def assert_success(self, packets, ack=0x3e81):
        self.assertIsNotNone(packets, self.events)
        replies = [packet for packet in packets if fixtures.op(packet) == ack]
        self.assertEqual(len(replies), 1, self.events)
        self.assertEqual(struct.unpack_from('>i', replies[0], 13 if ack == 0x3e81 else 12)[0],
                         0, self.events)
        return replies[0]

    def assert_rule(self, source):
        pool_id, min_level, binding, rewards = SOURCES[source]
        rule = self.rules[str(source)]
        self.assertEqual(rule, self.evidence[source]['compile']['rule'])
        self.assertEqual((rule['min_level'], rule['max_level'], rule['batch_max'],
                          rule['cooldown_ms'], rule['binding'], rule['script']),
                         (min_level, 0, 1, 200, binding, f'LuaActorUseRandomBox({pool_id})'))
        self.assertEqual((rule['mode'], rule['grants'], rule['wallet_grants']),
                         ('native_cached_random', [], []))
        pool, = rule['cached_pools']
        group, = pool['groups']
        self.assertEqual(pool['pool_id'], pool_id)
        self.assertEqual((group['rounds'], group['probability'], group['total_weight']),
                         (1, dict(numerator=1, denominator=1), len(rewards)))
        self.assertEqual(group['choices'], [
            dict(index=index, weight=1, grants=[dict(template_id=reward, count=1,
                                                    bound=True, binding=0)])
            for index, reward in enumerate(rewards)])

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
                    packets = (gifts if owner == 'gift' else cultivation).handle_request(mid, raw)
                    self.assert_success(packets, ack)
                    if owner == 'cultivation':
                        self.assertIn(current_info, packets)
                    self.assertEqual(mall.store.state, before)
                    self.assertEqual(mall.store.path.read_bytes(), saved)

    def assert_cold_replays(self, mall, requests):
        saved = mall.store.path.read_bytes()
        expected = deepcopy(mall.store.state)
        expected.cultivation = migrate_progress(expected.cultivation, VERSION)
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=AssertionError('冷加载不得写盘')):
            loaded = self.attach(initial=[])
        self.assertEqual(loaded.store.state, expected)
        self.assertEqual(loaded.store.path.read_bytes(), saved)
        self.assert_replays(loaded, self.handler_for(loaded, self.role), self.engine(loaded), requests)

    def exercise_all_branches(self, source):
        self.assert_rule(source)
        pool_id, min_level, binding, rewards = SOURCES[source]
        source_flags = 1 if binding == 2 else 0
        mall = self.attach([NormalItem(source, 6, len(rewards), 7, flags=source_flags)])
        # 唯一直接seed的经脉资源为原始冲穴成本1修为；不seed节点、锁、砭石。
        draft = deepcopy(mall.store.state)
        draft.wallets['xiuwei'] = 1
        mall.store._commit(draft)
        mall._restore()
        cultivation = self.engine(mall)
        gifts = self.handler_for(mall, self.role)
        requests = []
        wallets = deepcopy(mall.store.state.wallets)
        for index, reward in enumerate(rewards):
            with self.subTest(source=source, reward=reward):
                self.now[0] = 100. + index * .25
                before = deepcopy(mall.store.state)
                owned, = [item for item in before.items if item.template_id == source]
                self.assertEqual((owned.count, owned.flags), (len(rewards) - index, source_flags))
                raw = fixtures.request(tick=100 + index * 10, slot=7)
                gifts.randbelow = Mock(return_value=index)
                with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                    self.assert_success(gifts.handle_request(0x3e80, raw))
                commit.assert_called_once()
                gifts.randbelow.assert_called_once_with(len(rewards))
                stone, = [item for item in mall.store.state.items if item.template_id == reward]
                self.assertEqual((stone.count, stone.flags), (1, 1))
                self.assertEqual(sum(item.count for item in mall.store.state.items
                                     if item.template_id == source), len(rewards) - index - 1)
                self.assertEqual(mall.store.state.cultivation, before.cultivation)
                self.assertEqual(mall.store.state.cultivation_history, before.cultivation_history)
                self.assertEqual(len(mall.store.state.receipts), index + 1)
                self.assertEqual(mall.store.state.gift_ready_at[source], self.now[0] + .2)
                requests.append(('gift', 0x3e80, raw, 0x3e81))

                group = GEM_GROUPS[source][index]
                item = jingmai_gems.item_catalog()[str(reward)]
                row = jingmai_gems.catalog()[group, 1]
                self.assertEqual((item['kind'], item['ext_param_type'], item['type_param']),
                                 ('normal', 13, group))
                self.assertEqual((int(row['m_nAcupointID']), int(row['m_nBackItemId']),
                                  int(row['m_nAcupointGroup']), int(row['m_nAcupointLevel'])),
                                 (group, reward, group, 1))
                self.assertEqual(jingmai_gems.thresholds(group)[1], INITIAL_EXP[source])
                raw = fixtures.request(tick=101 + index * 10, slot=stone.position)
                receipts = deepcopy(mall.store.state.receipts)
                ready_at = deepcopy(mall.store.state.gift_ready_at)
                with patch('jingmai_gems.import_item_quote', wraps=jingmai_gems.import_item_quote) as quote, \
                        patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                    self.assert_success(cultivation.handle_request(0x3e80, raw))
                quote.assert_called_once()
                commit.assert_called_once()
                self.assertEqual(quote.call_args.args[2], reward)
                self.assertEqual(quote.call_args.kwargs, dict(flags=1, guid=stone.guid))
                self.assertNotIn(stone.guid, {item.guid for item in mall.store.state.items})
                gem = mall.store.state.cultivation['jingmai']['gems'][index]
                self.assertEqual(gem, dict(position=index, group=group, level=1,
                                          exp=INITIAL_EXP[source], bound=True, trade_forbid=0,
                                          attachments=[[0, 0] for _ in range(10)]))
                self.assertEqual(len(mall.store.state.cultivation['jingmai']['gems']), index + 1)
                self.assertEqual(len(mall.store.state.cultivation_history), index + 1)
                self.assertEqual(mall.store.state.receipts, receipts)
                self.assertEqual(mall.store.state.gift_ready_at, ready_at)
                self.assertEqual(mall.store.state.wallets, wallets)
                self.assertEqual(mall.store.state.gift_pity, before.gift_pity)
                self.assertEqual(mall.store.state.treasure_gift_draws, before.treasure_gift_draws)
                requests.append(('cultivation', 0x3e80, raw, 0x3e81))

        self.assertEqual(mall.store.state.items, [])
        all_imported = deepcopy(mall.store.state.cultivation['jingmai']['gems'])
        self.assertEqual([gem['group'] for gem in all_imported], list(GEM_GROUPS[source]))
        self.assertNotIn('nodes', mall.store.state.cultivation['jingmai'])
        self.assertNotIn('unlocked_locks', mall.store.state.cultivation['jingmai'])
        upgrade = request(0x458c, 1000, struct.pack('>BBBBH', 0, 3, 0, 0, 0))
        unlock = request(0x458a, 1001, struct.pack('>i', 245))
        for mid, raw, ack in ((0x458c, upgrade, 0x458d), (0x458a, unlock, 0x458b)):
            with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                self.assert_success(cultivation.handle_request(mid, raw), ack)
            commit.assert_called_once()
            requests.append(('cultivation', mid, raw, ack))
        wallets['xiuwei'] -= 1
        self.assertEqual(mall.store.state.wallets, wallets)
        self.assertEqual(mall.store.state.cultivation['jingmai']['nodes'],
                         [dict(channel=3, position=0, level=1)])
        self.assertEqual(mall.store.state.cultivation['jingmai']['unlocked_locks'], [245])

        representative = all_imported[0]
        self.assertEqual(int(jingmai_gems.catalog()[representative['group'], 1]['m_nAbilityType']), 0)
        place = request(0x458e, 1002, struct.pack('>BHBB', 0, representative['position'], 3, 1))
        take = request(0x4590, 1003, bytes([3, 1]))
        for mid, raw, ack, mounted in ((0x458e, place, 0x458f, True),
                                      (0x4590, take, 0x4591, False)):
            with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                packets = cultivation.handle_request(mid, raw)
                reply = self.assert_success(packets, ack)
            commit.assert_called_once()
            expected_gems = deepcopy(all_imported)
            if mounted:
                expected_gems[0]['attachments'][0] = [3, 1]
            self.assertEqual(mall.store.state.cultivation['jingmai']['gems'], expected_gems)
            selected = [dict(channel=3, position=1, group=representative['group'])] if mounted else []
            self.assertEqual(mall.store.state.cultivation['jingmai']['selections'], [selected])
            command = dict(action='gem_place' if mounted else 'gem_take', channel=3, position=1)
            self.assertEqual(reply, build_gem_attachment(command, representative['group'] if mounted else 0))
            update = build_gem_update(expected_gems[0], 0)
            self.assertIn(update, packets)
            self.assertLess(packets.index(update), packets.index(reply))
            self.assertNotIn(0x4589, [fixtures.op(packet) for packet in packets])
            self.assertEqual(mall.store.state.items, [])
            self.assertEqual(mall.store.state.wallets, wallets)
            self.assertEqual(len(mall.store.state.receipts), len(rewards))
            self.assertEqual(len(mall.store.state.cultivation_history), len(rewards) + (3 if mounted else 4))
            requests.append(('cultivation', mid, raw, ack))
            # 挂载时回放代表请求；取回后回放全部31分支的真实请求。
            replay_requests = [*requests[:2], *requests[-3:]] if mounted else requests
            self.assert_replays(mall, gifts, cultivation, replay_requests)
            self.assert_cold_replays(mall, replay_requests)

    def test_1000723_all_15_rewards_import_and_representative_place_take_replays(self):
        self.exercise_all_branches(1000723)

    def test_1000812_all_16_rewards_import_and_representative_place_take_replays(self):
        self.exercise_all_branches(1000812)


if __name__ == '__main__':
    unittest.main()


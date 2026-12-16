"""真实会话验证绿、全紫随机砭石开箱、导入、重放及冷登录。"""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, call, patch

from jingmai_gems import catalog as gem_catalog, item_catalog
from native_purchase_store import Offer
from static import test_native_gifts as wire
from static import test_phase32_cached_session as previous

ROOT = Path(__file__).resolve().parents[1]
BOXES = {1000723: (9516, 15, 1, 2, 1), 1000812: (9342, 16, 10, 0, 0)}


class GreenPurpleSessionTests(unittest.TestCase):
    setUp = previous.CachedGiftSessionTests.setUp
    count = previous.CachedGiftSessionTests.count
    assert_use_success = previous.CachedGiftSessionTests.assert_use_success

    def test_owned_green_and_unbound_purple_first_last_bound_imports_hot_replay_and_cold_login(self):
        pools = {p['m_nId']: p for p in json.loads((ROOT /
            'static/gifts/npc401_resources_20261112/NpcDropTableClient_Retail_rows.json').read_bytes())
            if p['m_nId'] in (9516, 9342)}
        proposed = deepcopy(self.store.state)
        proposed.items = [item for item in proposed.items if item.container != 2]
        for source, (_, _, _, _, source_flags) in BOXES.items():
            offer = Offer(f'test.phase37.owned.{source}', source, 1, 'points', 0, source_flags)
            self.store._offer(offer)
            self.store._deliver(proposed, offer, 2)
        self.store._commit(proposed)
        self.mall._restore()
        original = deepcopy(self.store.state)
        for source, (pool_id, total, minimum, binding, source_flags) in BOXES.items():
            rule = self.session.gifts.catalog['items'][str(source)]
            self.assertEqual((rule['mode'], rule['min_level'], rule['max_level'],
                              rule['batch_max'], rule['cooldown_ms'], rule['binding']),
                             ('native_cached_random', minimum, 0, 1, 200, binding))
            nodes = pools[pool_id]['m_vecNpcDropParcels'][0]['m_vecNpcDropItemGroups'][0]['m_vecNpcDropItems']
            self.assertEqual(len(nodes), total)
            self.assertTrue(all(node['m_nWeight'] == 1 for node in nodes))
            for opened, (ticket, node) in enumerate(((0, nodes[0]), (total - 1, nodes[-1])), 1):
                with self.subTest(source=source, ticket=ticket):
                    self.clock[0] += 1
                    self.tick += 1
                    item = next(item for item in self.store.state.items if item.template_id == source)
                    self.assertEqual(item.flags, source_flags)
                    raw = wire.request(tick=self.tick, slot=item.position, actor=self.role['actor_id'])
                    random = Mock(return_value=ticket)
                    with patch.object(self.session.gifts, 'randbelow', random):
                        self.assert_use_success(self.session.handle_request(0x3e80, raw))
                    self.assertEqual(random.call_args_list, [call(total)])
                    self.assertEqual(self.count(source), 2 - opened)
                    target = node['m_nItemId']
                    awarded, = [item for item in self.store.state.items if item.template_id == target]
                    self.assertEqual((awarded.count, awarded.flags), (1, 1))
                    previous_positions = {gem['position'] for gem in
                        self.store.state.cultivation['jingmai'].get('gems', [])}
                    self.tick += 1
                    imported = wire.request(tick=self.tick, slot=awarded.position, actor=self.role['actor_id'])
                    self.assert_use_success(self.session.handle_request(0x3e80, imported))
                    self.assertEqual(self.count(target), 0)
                    gems = self.store.state.cultivation['jingmai']['gems']
                    self.assertEqual(len(gems), len(previous_positions) + 1)
                    gem, = [gem for gem in gems if gem['position'] not in previous_positions]
                    node_id = item_catalog()[str(target)]['type_param']
                    row, = [row for row in gem_catalog().values() if int(row['m_nAcupointID']) == node_id]
                    self.assertEqual(int(row['m_nBackItemId']), target)
                    self.assertEqual((gem['group'], gem['level'], gem.get('bound', False)),
                                     (int(row['m_nAcupointGroup']), int(row['m_nAcupointLevel']), True))
                    state = deepcopy(self.store.state)
                    saved = self.store.path.read_bytes()
                    with patch.object(self.session.gifts, 'randbelow',
                                      side_effect=AssertionError('旧开箱包不得重抽')), \
                            patch('jingmai_gems.import_item_quote',
                                  side_effect=AssertionError('旧入库包不得重导入')):
                        self.assert_use_success(self.session.handle_request(0x3e80, raw))
                        self.assert_use_success(self.session.handle_request(0x3e80, imported))
                    self.assertEqual(self.store.state, state)
                    self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(len(self.store.state.receipts), len(original.receipts) + 4)
        self.assertEqual(len(self.store.state.cultivation_history), len(original.cultivation_history) + 4)
        expected = deepcopy(self.store.state)
        self.assertEqual(expected.wallets, original.wallets)
        self.assertEqual(expected.gift_pity, original.gift_pity)
        self.assertEqual(expected.treasure_gift_draws, original.treasure_gift_draws)
        self.session.close()
        self.session = self.base.fresh()
        self.base.login(self.session)
        self.base.select(self.session, self.role)
        self.mall = self.session.active[2]
        self.store = self.mall.store
        for key in ('wallets', 'receipts', 'cultivation_history', 'gift_pity', 'treasure_gift_draws'):
            self.assertEqual(getattr(self.store.state, key), getattr(expected, key))
        self.assertEqual(self.store.state.cultivation['jingmai']['gems'],
                         expected.cultivation['jingmai']['gems'])
        self.assertEqual(sorted(self.store.state.items, key=lambda item: item.guid),
                         sorted(expected.items, key=lambda item: item.guid))


if __name__ == '__main__':
    unittest.main()

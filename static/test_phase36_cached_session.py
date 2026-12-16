"""真实CareerSession：砭石混绑开奖、入库、旧包重放和冷登录。"""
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
BOXES = {1001049: (9722, 4013), 1001050: (9723, 4048)}
GOLD = (120703, 120803, 120903, 121003)


class BianshiSessionTests(unittest.TestCase):
    setUp = previous.CachedGiftSessionTests.setUp
    count = previous.CachedGiftSessionTests.count
    assert_use_success = previous.CachedGiftSessionTests.assert_use_success

    def test_both_owned_sources_first_last_four_unbound_branches_import_hot_replay_and_cold_login(self):
        pools = {pool['m_nId']: pool for pool in json.loads((ROOT /
            'static/gifts/npc401_resources_20261112/NpcDropTableClient_Retail_rows.json').read_bytes())
            if pool['m_nId'] in (9722, 9723)}
        proposed = deepcopy(self.store.state)
        proposed.items = [item for item in proposed.items if item.container != 2]
        for source in BOXES:
            offer = Offer(f'test.phase36.owned.{source}', source, 1, 'points', 0, 1)
            self.store._offer(offer)
            self.store._deliver(proposed, offer, 6)
        self.store._commit(proposed)
        self.mall._restore()
        original = deepcopy(self.store.state)
        for source, (pool_id, total) in BOXES.items():
            rule = self.session.gifts.catalog['items'][str(source)]
            self.assertEqual((rule['mode'], rule['binding'], rule['min_level'],
                              rule['max_level'], rule['batch_max'], rule['cooldown_ms']),
                             ('native_cached_random', 2, 1, 0, 1, 200))
            nodes = pools[pool_id]['m_vecNpcDropParcels'][0]['m_vecNpcDropItemGroups'][0]['m_vecNpcDropItems']
            self.assertEqual(len(nodes), 52)
            self.assertEqual(sum(node['m_nWeight'] for node in nodes), total)
            ticket = 0
            opened = 0
            for index, node in enumerate(nodes):
                target = node['m_nItemId']
                lower = ticket
                ticket += node['m_nWeight']
                if index not in (0, 51) and target not in GOLD:
                    continue
                with self.subTest(source=source, target=target):
                    self.clock[0] += 1
                    self.tick += 1
                    item = next(item for item in self.store.state.items if item.template_id == source)
                    raw = wire.request(tick=self.tick, slot=item.position, actor=self.role['actor_id'])
                    random = Mock(return_value=lower)
                    with patch.object(self.session.gifts, 'randbelow', random):
                        self.assert_use_success(self.session.handle_request(0x3e80, raw))
                    self.assertEqual(random.call_args_list, [call(total)])
                    opened += 1
                    self.assertEqual(self.count(source), 6 - opened)
                    awarded, = [item for item in self.store.state.items if item.template_id == target]
                    flag = 0 if target in GOLD else 1
                    self.assertEqual((awarded.count, awarded.flags), (1, flag))
                    before = deepcopy(self.store.state.cultivation['jingmai'].get('gems', []))
                    positions = {gem['position'] for gem in before}
                    self.tick += 1
                    imported = wire.request(tick=self.tick, slot=awarded.position, actor=self.role['actor_id'])
                    self.assert_use_success(self.session.handle_request(0x3e80, imported))
                    self.assertEqual(self.count(target), 0)
                    gems = self.store.state.cultivation['jingmai']['gems']
                    self.assertEqual(len(gems), len(before) + 1)
                    new, = [gem for gem in gems if gem['position'] not in positions]
                    node_id = item_catalog()[str(target)]['type_param']
                    row, = [row for row in gem_catalog().values() if int(row['m_nAcupointID']) == node_id]
                    self.assertEqual(int(row['m_nBackItemId']), target)
                    self.assertEqual((new['group'], new['level'], new.get('bound', False)),
                                     (int(row['m_nAcupointGroup']), int(row['m_nAcupointLevel']), bool(flag)))
                    self.assertEqual(new['trade_forbid'], 0)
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
            self.assertEqual(opened, 6)
        self.assertEqual(len(self.store.state.receipts), len(original.receipts) + 12)
        self.assertEqual(len(self.store.state.cultivation_history), len(original.cultivation_history) + 12)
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

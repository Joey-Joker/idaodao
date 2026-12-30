"""红叶秘匣真实NativeGifts事务；只使用系统临时角色档。"""
from collections import Counter
from copy import deepcopy
from functools import partial
from pathlib import Path
import struct
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gift_catalog import load_catalog
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import MAX_MONEY, PurchaseStore
from static import test_native_gifts as fixture


SOURCE = 1300045
BRANCHES = ((0, 1080901, 901), (50, 1080902, 902), (100, 1080903, 903))


def stock(state):
    result = Counter()
    for item in state.items:
        result[item.template_id, item.flags] += item.count if isinstance(item, NormalItem) else 1
    return result


class RedleafTransactionsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.gifts = load_catalog()

    attach = fixture.GiftTests.attach
    handler_for = fixture.GiftTests.handler_for

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.temp_root = Path(self.tmp.name)
        self.now = [100.]
        self.wall = time.time()
        self.events = []
        self.rule = self.gifts['items'][str(SOURCE)]
        self.assertEqual((self.rule['mode'], self.rule['min_level'], self.rule['max_level'],
                          self.rule['batch_max'], self.rule['cooldown_ms'], self.rule['binding']),
                         ('native_league_victory', 80, 0, 1, 200, 2))
        self.assertEqual(self.rule['wallet_capacity_checks'], [dict(
            currency='shenbing_soul', required=0, maximum=10000000, min_level=1, max_level=200)])

    def start(self, label, *, chapters=None, count=2, level=80, souls=7, full_bag=False):
        self.root = self.temp_root / label
        self.root.mkdir()
        self.now[0] = 100.
        initial = [NormalItem(SOURCE, 5, count, 7, flags=1)]
        if full_bag:
            initial.extend(NormalItem(2002018, 100 + slot, 9999, slot)
                           for slot in range(32) if slot != 7)
        with patch('native_mall.PurchaseStore',
                   new=partial(PurchaseStore, wall_clock=lambda: self.wall)):
            self.mall = self.attach(initial)
        self.mall.store.state.wallets['shenbing_soul'] = souls
        if chapters is not None:
            self.mall.store.state.shenbing['rows'][9] = dict(
                level=16, zhuhun=0, zhiliao={chapter: dict(level=value, timestamp=0)
                                           for chapter, value in chapters.items()})
        self.mall.persist()
        self.handler = self.handler_for(self.mall, dict(fixture.ROLE, level=level))

    def reload(self):
        with patch('native_mall.PurchaseStore',
                   new=partial(PurchaseStore, wall_clock=lambda: self.wall)):
            mall = self.attach([])
        return mall, self.handler_for(mall, self.handler.role)

    def snapshot(self, mall=None):
        mall = self.mall if mall is None else mall
        return (deepcopy(mall.store.state), deepcopy(mall.items.bag.items),
                mall.store.path.read_bytes(), mall.store.persisted_sha256)

    def assert_money(self, packets, expected):
        money = [packet for packet in packets if fixture.op(packet) == 0x6cd]
        self.assertEqual(len(money), 1)
        self.assertEqual(struct.unpack_from('>Q', money[0], 20 + 13 * 8)[0], expected)

    def assert_success(self, raw, ticket, material, *, converted=False):
        before = deepcopy(self.mall.store.state)
        self.handler.randbelow = Mock(return_value=ticket)
        packets = self.handler.handle_request(0x3e80, raw)
        self.assertEqual(fixture.error(packets), 0)
        self.handler.randbelow.assert_called_once_with(149)
        expected = stock(before)
        expected[SOURCE, 1] -= 1
        if not converted:
            expected[material, 1] += 1
        self.assertEqual(stock(self.mall.store.state), +expected)
        wallets = dict(before.wallets)
        if converted:
            wallets['shenbing_soul'] += 25
            self.assert_money(packets, wallets['shenbing_soul'])
        self.assertEqual(self.mall.store.state.wallets, wallets)
        self.assertEqual(self.mall.store.state.shenbing, before.shenbing)
        self.assertEqual(self.mall.store.state.shenbing_history, before.shenbing_history)
        self.assertEqual(self.mall.store.state.treasure_gift_draws, before.treasure_gift_draws)
        self.assertEqual(self.mall.store.state.gift_pity, before.gift_pity)
        token = self.handler._request_token(raw)
        self.assertEqual(set(self.mall.store.state.receipts) - set(before.receipts), {token})
        for old_token, receipt in before.receipts.items():
            self.assertEqual(self.mall.store.state.receipts[old_token], receipt)
        self.assertEqual(self.mall.store.state.gift_ready_at[SOURCE], self.now[0] + .2)
        self.assertEqual(self.events[-1][0], 'gift_opened')
        self.assertEqual(self.events[-1][1]['consumed'], 1)
        self.assertEqual(self.events[-1][1]['weighted_draws'],
                         [dict(control_id=0, drop_id=0, reward_id=material)])
        if converted:
            self.assertEqual(self.events[-1][1]['rewards'], [])
            self.assertEqual(self.events[-1][1]['wallet_rewards'],
                             [dict(currency='shenbing_soul', count=25)])
        else:
            self.assertEqual(self.events[-1][1]['rewards'], [dict(
                template_id=material, count=1, pack_count=1, quantity=1, bound=1)])
            self.assertEqual(self.events[-1][1]['wallet_rewards'], [])
        return packets

    def assert_failure(self, raw, reason, *, ticket=None):
        before = self.snapshot()
        self.handler.randbelow = Mock(return_value=ticket) if ticket is not None else Mock(
            side_effect=AssertionError('rejected request entered random selection'))
        with patch.object(self.mall.store, '_commit', side_effect=AssertionError('failed use committed')):
            packets = self.handler.handle_request(0x3e80, raw)
        self.assertEqual([fixture.op(packet) for packet in packets], [0x3e81])
        self.assertEqual(fixture.error(packets), -120008)
        self.assertEqual(self.events[-1][0], 'gift_use_rejected')
        self.assertEqual(self.events[-1][1]['reason'], reason)
        self.assertEqual(self.snapshot(), before)
        if ticket is None:
            self.handler.randbelow.assert_not_called()
        else:
            self.handler.randbelow.assert_called_once_with(149)

    def test_three_material_branches_and_local_149_boundary_tickets(self):
        draw, = self.rule['weighted_draws']
        self.assertEqual(draw['total_weight'], 149)
        self.assertEqual([(choice['reward_id'], choice['weight']) for choice in draw['choices']],
                         [(1080901, 50), (1080902, 50), (1080903, 49)])
        self.assertEqual(self.rule['league_victory_chapters'],
                         {material: (9, chapter, 25) for _, material, chapter in BRANCHES})
        for ticket, material in ((0, 1080901), (49, 1080901), (50, 1080902),
                                 (99, 1080902), (100, 1080903), (148, 1080903)):
            with self.subTest(ticket=ticket):
                self.start(str(ticket))
                self.assert_success(fixture.request(), ticket, material)

    def test_only_selected_maxed_chapter_converts_each_branch_to_25_souls(self):
        for ticket, material, chapter in BRANCHES:
            with self.subTest(chapter=chapter):
                self.start(str(chapter), chapters={chapter: 16})
                self.assert_success(fixture.request(), ticket, material, converted=True)

    def test_other_maxed_chapters_do_not_convert_selected_level15_material(self):
        for ticket, material, selected in BRANCHES:
            with self.subTest(chapter=selected):
                chapters = {chapter: 15 if chapter == selected else 16
                            for _, _, chapter in BRANCHES}
                self.start(str(selected), chapters=chapters)
                self.assert_success(fixture.request(), ticket, material)

    def test_unactivated_weapon_unactivated_chapter_and_level15_still_give_items(self):
        for ticket, material, chapter in BRANCHES:
            for label, chapters in (('weapon_missing', None), ('chapter_missing', {}),
                                     ('level15', {chapter: 15})):
                with self.subTest(chapter=chapter, state=label):
                    self.start(f'{chapter}_{label}', chapters=chapters)
                    self.assert_success(fixture.request(), ticket, material)

    def test_actor_level79_rejects_before_random_and_level80_accepts_same_request(self):
        self.start('level', level=79)
        raw = fixture.request()
        self.assert_failure(raw, 'level_restricted')
        self.handler.role = dict(fixture.ROLE, level=80)
        self.assert_success(raw, 0, 1080901)

    def test_batch1_only_and_exact_200ms_cooldown(self):
        self.start('cooldown', count=3)
        self.assert_failure(fixture.request(batch=2), 'selection_batch_out_of_bounds')
        self.assert_success(fixture.request(tick=2, batch=1), 50, 1080902)
        raw = fixture.request(tick=3)
        self.assert_failure(raw, 'item_cooldown')
        self.now[0] = 100.199
        self.wall += .199
        self.assert_failure(raw, 'item_cooldown')
        self.now[0] = 100.2
        self.wall += .001
        self.assert_success(raw, 100, 1080903)
        self.assertEqual(stock(self.mall.store.state)[SOURCE, 1], 1)

    def test_soul_cap_and_i64_overflow_roll_back_without_spending_box(self):
        for label, souls in (('cap_plus_one', 10000000 - 24), ('i64_max', MAX_MONEY)):
            with self.subTest(balance=label):
                self.start(label, chapters={901: 16}, souls=souls)
                raw = fixture.request()
                self.assert_failure(raw, 'reward_currency_capacity_exceeded', ticket=0)
                self.mall.store.state.wallets['shenbing_soul'] = 10000000 - 25
                self.mall.persist()
                self.assert_success(raw, 0, 1080901, converted=True)
                self.assertEqual(self.mall.store.state.wallets['shenbing_soul'], 10000000)

    def test_full_soul_wallet_does_not_block_item_branch(self):
        for ticket, material, chapter in BRANCHES:
            with self.subTest(chapter=chapter):
                self.start(str(chapter), chapters={chapter: 15}, souls=10000000)
                self.assert_success(fixture.request(), ticket, material)
                self.assertEqual(self.mall.store.state.wallets['shenbing_soul'], 10000000)

    def test_full_bag_rolls_back_each_item_branch_and_random_receipt(self):
        for ticket, _, chapter in BRANCHES:
            with self.subTest(chapter=chapter):
                self.start(str(chapter), full_bag=True)
                self.assert_failure(fixture.request(), 'Bag is full', ticket=ticket)

    def test_full_bag_last_box_frees_slot_and_soul_conversion_needs_no_slot(self):
        self.start('last_box', count=1, full_bag=True)
        self.assert_success(fixture.request(), 0, 1080901)
        self.assertEqual(self.mall.items.bag.items[2, 7].template_id, 1080901)
        self.start('currency_only', chapters={903: 16}, full_bag=True)
        self.assert_success(fixture.request(), 100, 1080903, converted=True)
        self.assertEqual(len(self.mall.store.state.items), 32)

    def test_disk_failure_rolls_back_item_and_soul_then_same_request_can_commit(self):
        for converted in (False, True):
            with self.subTest(converted=converted):
                self.start(str(converted), chapters={902: 16} if converted else None)
                raw = fixture.request()
                before = self.snapshot()
                self.handler.randbelow = Mock(return_value=50)
                with patch('native_purchase_store.os.replace', side_effect=OSError('phase29 disk failure')):
                    packets = self.handler.handle_request(0x3e80, raw)
                self.assertEqual([fixture.op(packet) for packet in packets], [0x3e81])
                self.assertEqual(fixture.error(packets), -120008)
                self.handler.randbelow.assert_called_once_with(149)
                self.assertEqual(self.events[-1][1]['reason'], 'phase29 disk failure')
                self.assertEqual(self.snapshot(), before)
                cold, _ = self.reload()
                self.assertEqual(cold.store.state, before[0])
                self.assert_success(raw, 50, 1080902, converted=converted)

    def test_hot_cold_exact_replay_never_randomizes_commits_or_repeats_any_grant(self):
        for ticket, material, chapter in BRANCHES:
            for converted in (False, True):
                with self.subTest(chapter=chapter, converted=converted):
                    self.start(f'{chapter}_{converted}', count=1,
                               chapters={chapter: 16} if converted else None)
                    raw = fixture.request()
                    first = self.assert_success(raw, ticket, material, converted=converted)
                    non_money = [packet for packet in first if fixture.op(packet) != 0x6cd]
                    token = self.handler._request_token(raw)
                    receipt = deepcopy(self.mall.store.state.receipts[token])
                    for cold in (False, True):
                        if cold:
                            self.mall, self.handler = self.reload()
                        before = self.snapshot()
                        with patch.object(self.handler, 'randbelow', side_effect=AssertionError('replay drew')), \
                                patch.object(self.mall.store, '_commit', side_effect=AssertionError('replay wrote')):
                            for entry in (self.handler.handle_request, self.handler.replay_request):
                                packets = entry(0x3e80, raw) if entry == self.handler.handle_request else entry(raw)
                                self.assertEqual(fixture.error(packets), 0)
                                self.assert_money(packets, 32 if converted else 7)
                                self.assertEqual([packet for packet in packets if fixture.op(packet) != 0x6cd],
                                                 non_money)
                                self.assertEqual(self.snapshot(), before)
                                self.assertEqual(self.mall.store.state.receipts[token], receipt)


if __name__ == '__main__':
    unittest.main(verbosity=2)

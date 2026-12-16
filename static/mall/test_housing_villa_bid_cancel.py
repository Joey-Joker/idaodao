"""预共建退拍费用、托管退款、重拍价格和并发事务。"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import struct
import tempfile
from threading import Barrier
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import housing_villa_auction as auction
import housing_villa_bid_cancel as cancel
import housing_villa_catalog as catalog
import housing_villa_directory as directory
import housing_villa_protocol as wire
import native_purchase_store as saves
from housing_furniture import HousingFurniture
from role_appearance_store import store_path
from static.mall.emulate_empty_actor import CPU, STREAM
from static.mall.test_housing_placement_protocol import request


class VillaBidCancelTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.now = [1795840000]
        self.malls = []
        for actor in (0x10000034fa031, 0x10000034fa032, 0x10000034fa033):
            store = saves.PurchaseStore(store_path(self.root, actor), actor, {},
                initial_wallets={'silver': 10_000_000}, wall_clock=lambda: self.now[0])
            store._commit(deepcopy(store.state))
            self.malls.append(SimpleNamespace(store=store, actor=actor, role={'level': 100},
                emit=lambda *args, **kwargs: None, money=lambda: b'wallet'))
        self.land = next(iter(catalog.local_lands()))
        state = auction.world_state(self.malls[0].store, open_today=True)
        state['pre_unions'] = [dict(members=[mall.actor for mall in self.malls[:2]], created=self.now[0])]
        saves._replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(state))
        self.now[0] += catalog.bid_terms()['iShowTime']*60

    def bid(self, mall, price=500_000, land=None):
        return auction.bid(mall, self.land if land is None else land, price, level=100)

    def call(self, mall):
        housing = HousingFurniture.__new__(HousingFurniture)
        housing.mall, housing.store = mall, mall.store
        packets = housing.handle_request(wire.BID_CANCEL, request(wire.BID_CANCEL, struct.pack('>Q', self.land), actor=mall.actor))
        for packet in packets:
            cpu = CPU(packet[12:])
            cpu.reg.update(rdx=int.from_bytes(packet[4:8], 'big'), r8=STREAM, r9=1)
            self.assertEqual(cpu.run(0x3bac610), (0, len(packet)-12))
        self.assertEqual(int.from_bytes(packets[0][4:8], 'big'), wire.BID_CANCEL_REPLY)
        return struct.unpack_from('>Qi', packets[0], 12)[1], packets

    def test_withdrawal_refunds_net_escrow_once_and_rebidding_uses_the_retained_round(self):
        mall = self.malls[0]
        self.assertEqual(self.bid(mall), 0)
        state = auction.world_state(mall.store)
        group = deepcopy(state['pre_unions'][0])
        error, packets = self.call(mall)
        self.assertEqual(error, 0)
        self.assertEqual(len(packets), 2)
        saved = (self.root / auction.WORLD_FILE).read_bytes()
        self.assertEqual(self.call(mall)[0], 0)
        self.assertEqual((self.root / auction.WORLD_FILE).read_bytes(), saved)
        row, = auction.refund_rows(mall.store)
        self.assertEqual(row['money_attachments'], ((0, 400_000),))
        self.assertIn('您已退出别业竞拍', row['text'])
        self.assertEqual(mall.store.state.wallets['silver'], 9_500_000)
        mailbox = SimpleNamespace(store=mall.store, mall=mall, emit=mall.emit, role={'name': '临时退拍甲'})
        auction.update_refund(mailbox, row, self.now[0], claim=True)
        claimed = mall.store.path.read_bytes()
        auction.update_refund(mailbox, row, self.now[0], claim=True)
        self.assertEqual(mall.store.path.read_bytes(), claimed)
        self.assertEqual(mall.store.state.wallets['silver'], 9_900_000)
        state = auction.world_state(mall.store)
        self.assertNotIn(str(self.land), state['lots'])
        self.assertEqual(state['pre_unions'][0], group)
        self.assertEqual(struct.unpack_from('>Q', directory.land_row(state, self.land, self.now[0], mall.actor), 44)[0], 400_000)
        self.assertEqual(self.bid(self.malls[1], 800_000), auction.PRICE_INCREMENT)
        self.assertEqual(self.bid(self.malls[1], 900_000), 0)
        self.assertEqual(len(auction.world_state(mall.store)['refunds']), 1)
        other_district = list(catalog.local_lands())[3]
        self.assertEqual(self.bid(mall, land=other_district), -7812558)
        reopened = saves.PurchaseStore(mall.store.path, mall.actor, {}, wall_clock=lambda: self.now[0])
        self.assertEqual(auction.world_state(reopened)['withdrawals'], state['withdrawals'])

    def test_original_fee_band_boundaries(self):
        for price, expected in ((500_000, 100_000), (10_000_000, 2_000_000),
            (10_000_001, 2_500_000), (30_000_000, 7_500_000), (30_000_001, 9_000_000),
            (60_000_001, 21_000_000), (100_000_001, 40_000_000),
            (300_000_001, 135_000_000), (1_000_000_001, 500_000_000)):
            with self.subTest(price=price):
                self.assertEqual(cancel.fee(price), expected)

    def test_nonmember_nonhighest_and_settled_lands_cannot_be_cancelled(self):
        outsider = self.malls[2]
        self.assertEqual(self.bid(outsider), 0)
        before = (self.root / auction.WORLD_FILE).read_bytes()
        self.assertEqual(self.call(outsider)[0], cancel.NOT_MEMBER)
        self.assertEqual(self.call(self.malls[0])[0], cancel.NOT_HIGHEST)
        self.assertEqual((self.root / auction.WORLD_FILE).read_bytes(), before)
        self.now[0] = auction.world_state(outsider.store)['lots'][str(self.land)][3]
        self.assertEqual(self.call(outsider)[0], auction.NOT_OPEN)
        self.assertIn(self.land, auction.owned(outsider.store))

    def test_failed_save_never_removes_the_bid_or_creates_a_refund(self):
        mall = self.malls[0]
        self.assertEqual(self.bid(mall), 0)
        before = (self.root / auction.WORLD_FILE).read_bytes()
        with patch('housing_villa_bid_cancel._replace_purchase_bytes', side_effect=OSError('isolated withdrawal failure')):
            error, packets = self.call(mall)
        self.assertEqual(error, auction.SAVE_FAILED)
        self.assertEqual(len(packets), 1)
        self.assertEqual((self.root / auction.WORLD_FILE).read_bytes(), before)
        self.assertEqual(self.call(mall)[0], 0)
        self.assertEqual(len(auction.world_state(mall.store)['refunds']), 1)

    def test_outbid_and_withdrawal_race_cannot_refund_the_same_escrow_twice(self):
        mall, _, bidder = self.malls
        self.assertEqual(self.bid(mall), 0)
        barrier = Barrier(2)
        def withdraw():
            barrier.wait()
            return self.call(mall)[0]
        def outbid():
            barrier.wait()
            return self.bid(bidder, 1_000_000)
        with ThreadPoolExecutor(max_workers=2) as pool:
            left, right = pool.submit(withdraw), pool.submit(outbid)
            withdrawal, bid = left.result(), right.result()
        self.assertEqual(bid, 0)
        self.assertIn(withdrawal, (0, cancel.NOT_HIGHEST))
        state = auction.world_state(mall.store)
        self.assertEqual(state['lots'][str(self.land)][0], bidder.actor)
        refund, = state['refunds'].values()
        self.assertEqual(refund[:2], [mall.actor, 400_000 if withdrawal == 0 else 500_000])

    def test_cancelled_extended_auction_still_delays_union_and_first_release_settlement(self):
        mall = self.malls[0]
        self.assertEqual(self.bid(mall), 0)
        lot = auction.world_state(mall.store)['lots'][str(self.land)]
        base_end = lot[3]
        self.now[0] = base_end-1
        self.assertEqual(self.bid(self.malls[1], 1_000_000), 0)
        self.assertEqual(self.call(self.malls[1])[0], 0)
        self.now[0] = base_end
        state = auction.world_state(mall.store)
        self.assertTrue(state['pre_unions'])
        self.assertNotIn('0', state['rebates'])
        self.assertEqual(auction.view(state, self.land, self.now[0])[1:3], (lot[2], base_end+300))
        self.now[0] = base_end+300
        state = auction.world_state(mall.store)
        self.assertEqual(state['pre_unions'], [])
        self.assertEqual(state['rebates']['0']['pool'], 0)
        phase, begin, _, _ = auction.view(state, self.land, self.now[0])
        self.assertNotEqual(begin, lot[2])
        self.assertEqual(auction.starting_price(state, self.land, begin), 0)

    def test_legacy_migration_and_malformed_withdrawal_ledger(self):
        mall = self.malls[0]
        state = auction.world_state(mall.store)
        state.pop('withdrawals')
        saves._replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(state))
        self.assertEqual(auction.world_state(mall.store)['withdrawals'], {})
        self.assertEqual(self.bid(mall), 0)
        self.assertEqual(self.call(mall)[0], 0)
        state = auction.world_state(mall.store)
        state['withdrawals'][str(self.land)][1] += 1
        with self.assertRaisesRegex(saves.PurchaseError, '退拍与退款邮件不一致'):
            auction.encode_world(state)


if __name__ == '__main__':
    unittest.main()

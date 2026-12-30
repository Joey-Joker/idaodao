"""每日签到原入口的别业成长、原子恢复与原解码器验证。"""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime
import struct
from threading import Barrier
import unittest
from unittest.mock import patch

import housing_furniture
import housing_villa_auction as auction
import housing_villa_catalog as catalog
import housing_villa_directory as directory
import housing_villa_progression as progression
import housing_villa_protocol as villa_wire
import native_purchase_store as saves
from native_welfare import Welfare
from static.mall.test_housing_placement_protocol import request
from static.mall import test_housing_villa_auction as fixtures
from static.mall.test_housing_villa_auction import native
import welfare_protocol as wire
import welfare_state


class VillaProgressionTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaAuctionTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.mall = self.base.left
        self.store = self.mall.store
        self.mall.snapshot_packets = lambda: []
        self.mall._restore = lambda: None
        self.role = dict(level=150, career=5)
        self.service = self.service_for(self.mall)
        self.base.open()
        self.assertEqual(self.base.bid(self.mall), 0)
        self.base.now[0] = auction.world_state(self.store)['lots'][str(self.base.land)][3]
        auction.world_state(self.store)

    def service_for(self, mall, nonce='a'*32):
        return Welfare(mall, self.role, nonce, mall.emit,
                       catalog={'groups': {}, 'rewards': {}}, clock=lambda: self.base.now[0])

    def frame(self, seq=1, *, actor=None, argument=0):
        return struct.pack('>IIIIQIi', 32, wire.SIGNIN, 0, seq,
                           self.store.actor if actor is None else actor, wire.SIGNIN, argument)

    def claim(self, seq=1, *, service=None):
        return (service or self.service).handle_request(wire.SIGNIN, self.frame(seq))

    def progress(self, land=None):
        return progression.view(auction.world_state(self.store), self.base.land if land is None else land)

    def seed(self, level, supplies):
        world = auction.world_state(self.store)
        world['progression'] = {str(self.base.land): [level, supplies]}
        saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE, auction.encode_world(world))

    def expected(self, level):
        return {tid for tid in catalog.level_materials()
                if 'iUnlockInfo' in catalog.furniture()[tid]
                and int(catalog.furniture()[tid]['iUnlockInfo']) <= level}

    def assert_success(self, packets):
        replies = [p for p in packets if int.from_bytes(p[4:8], 'big') == wire.SIGNIN_RSP]
        self.assertEqual(len(replies), 1)
        self.assertEqual(struct.unpack_from('>i', replies[0], 12), (0,))

    def test_first_claim_spends_current_threshold_and_syncs_native_packets(self):
        self.assertEqual(self.progress(), (1, 0))
        packets = self.claim()
        self.assert_success(packets)
        self.assertEqual(self.progress(), (2, 400))
        self.assertEqual(set(self.store.state.furniture), self.expected(2))
        self.assertEqual(len(self.expected(2)), 25)
        self.assertTrue(all(v == 0 for v in self.store.state.furniture.values()))
        self.assertEqual(self.store.state.welfare['claimed_day'],
                         int(welfare_state.today(self.base.now[0]).strftime('%Y%m%d')))
        for packet in packets:
            mid = int.from_bytes(packet[4:8], 'big')
            if mid in (villa_wire.OWNED_REPLY, 0x72C0):
                self.assertEqual(native(mid, packet[12:]), (0, len(packet)-12))
        owned, = [p for p in packets if int.from_bytes(p[4:8], 'big') == villa_wire.OWNED_REPLY]
        self.assertEqual(struct.unpack_from('>3i', owned, 52), (2, 300, 400))

    def test_retry_new_sequence_new_login_and_reload_do_not_repeat(self):
        self.claim()
        before = self.store.path.read_bytes(), (self.base.root/auction.WORLD_FILE).read_bytes()
        for seq in (1, 2, 3):
            self.assert_success(self.claim(seq))
        self.assert_success(self.claim(service=self.service_for(self.mall, 'b'*32)))
        self.assertEqual(before, (self.store.path.read_bytes(), (self.base.root/auction.WORLD_FILE).read_bytes()))
        reopened = self.base.mall(self.mall.actor)
        self.assertEqual(reopened.store.state.welfare, self.store.state.welfare)
        self.assertEqual(reopened.store.state.furniture, self.store.state.furniture)
        self.assertEqual(progression.view(auction.world_state(reopened.store), self.base.land), (2, 400))

    def test_same_packet_next_day_can_claim_and_date_rollback_is_rejected(self):
        self.assert_success(self.claim())
        self.base.now[0] += 86400
        self.assert_success(self.claim())
        self.assertEqual(self.progress(), (3, 200))
        self.assertEqual(sum(key.startswith('a'*32+'.') for key in self.store.state.welfare['history']), 2)
        self.base.now[0] -= 86400
        before = deepcopy(self.store.state), (self.base.root/auction.WORLD_FILE).read_bytes()
        self.claim(2)
        self.assertEqual(before, (self.store.state, (self.base.root/auction.WORLD_FILE).read_bytes()))

    def test_china_midnight_cross_month_and_year_are_distinct_days(self):
        self.base.now[0] = datetime(2026, 12, 31, 23, 59, 59, tzinfo=welfare_state.ZONE).timestamp()
        self.claim()
        self.base.now[0] += 2
        self.claim()
        self.assertEqual(self.progress(), (3, 200))
        self.assertEqual(self.store.state.welfare['claimed_day'], 20270101)

    def test_insufficient_balance_and_multiple_level_thresholds(self):
        self.seed(5, 4399)
        self.claim()
        self.assertEqual(self.progress(), (5, 5399))
        self.base.now[0] += 86400
        self.claim()
        self.assertEqual(self.progress(), (6, 999))
        self.base.now[0] += 86400
        self.seed(1, 10_000)
        self.claim()
        self.assertEqual(self.progress(), (5, 2800))

    def test_maximum_level_keeps_supplies_and_unlocks_only_explicit_rows(self):
        self.seed(20, 80000)
        self.claim()
        self.assertEqual(self.progress(), (20, 81000))
        self.assertEqual(len(self.store.state.furniture), 165)
        self.assertEqual(set(self.store.state.furniture), self.expected(20))
        omitted = catalog.level_materials() - self.expected(20)
        self.assertEqual(len(omitted), 10)
        self.assertFalse(omitted & self.store.state.furniture.keys())

    def test_unlock_preserves_counts_and_unrelated_recipes(self):
        draft = deepcopy(self.store.state)
        first = next(iter(self.expected(1)))
        draft.furniture = {first: 4, 3021: 7}
        self.store._commit(draft)
        self.service.initial()
        self.assertEqual(self.store.state.furniture[first], 4)
        self.assertEqual(self.store.state.furniture[3021], 7)
        self.assertEqual(set(self.store.state.furniture), self.expected(1) | {3021})
        before = self.store.path.read_bytes()
        self.service.initial()
        self.assertEqual(before, self.store.path.read_bytes())

    def test_native_owned_query_unlocks_acquired_land_without_a_second_signin(self):
        housing = housing_furniture.HousingFurniture.__new__(housing_furniture.HousingFurniture)
        housing.mall, housing.store = self.mall, self.store
        result = housing.handle_request(villa_wire.OWNED_QUERY,
            request(villa_wire.OWNED_QUERY, struct.pack('>Q', self.store.actor), actor=self.store.actor))
        self.assertEqual(len(result), 1)
        self.assertEqual(set(self.store.state.furniture), self.expected(1))
        self.assertEqual(self.progress(), (1, 0))
        self.assertEqual(self.store.state.welfare['claimed_day'], 0)

    def test_warehouse_entry_unlocks_recipes_without_changing_owned_materials(self):
        self.seed(3, 200)
        housing = housing_furniture.HousingFurniture.__new__(housing_furniture.HousingFurniture)
        housing.mall, housing.store = self.mall, self.store
        packets = housing.handle_request(housing_furniture.OWNED_REQUEST,
            request(housing_furniture.OWNED_REQUEST, bytes(1), actor=self.store.actor))
        self.assertEqual(len(packets), 1)
        self.assertEqual(native(0x72C0, packets[0][12:]), (0, len(packets[0])-12))
        self.assertEqual(set(self.store.state.furniture), self.expected(3))
        self.assertEqual(self.progress(), (3, 200))
        self.assertEqual(self.store.state.welfare['claimed_day'], 0)

    def test_no_land_bidder_or_other_actor_gets_no_villa_reward(self):
        other = self.base.right
        other.snapshot_packets, other._restore = lambda: [], lambda: None
        service = self.service_for(other)
        self.assert_success(service.handle_request(wire.SIGNIN, self.frame(actor=other.actor)))
        self.assertEqual(other.store.state.furniture, {})
        self.assertNotIn('progression', auction.world_state(other.store))
        self.assertEqual(self.progress(), (1, 0))

    def test_original_welfare_rewards_and_full_bag_are_atomic_with_growth(self):
        from native_mall_catalog import MallCatalog
        from native_items import NormalItem
        self.store.policies.update(MallCatalog().policies)
        self.base.now[0] = datetime(2026, 12, 3, 12, tzinfo=welfare_state.ZONE).timestamp()
        service = Welfare(self.mall, self.role, 'b'*32, self.mall.emit, clock=lambda: self.base.now[0])
        service.initial()
        draft = deepcopy(self.store.state)
        policy = self.store.policies[1002392]
        draft.items = [NormalItem(1002392, 100+i, policy.stack_limit, i, flags=1) for i in range(32)]
        self.store._commit(draft)
        before = self.store.path.read_bytes(), (self.base.root/auction.WORLD_FILE).read_bytes()
        self.claim(service=service)
        self.assertEqual(before, (self.store.path.read_bytes(), (self.base.root/auction.WORLD_FILE).read_bytes()))
        draft = deepcopy(self.store.state)
        draft.items = []
        self.store._commit(draft)
        duplicate = self.base.mall(self.store.actor).store
        self.assert_success(self.claim(service=service))
        self.assertEqual(self.progress(), (2, 400))
        self.assertTrue(self.store.state.items)
        self.assertEqual(self.store.state, duplicate.state)
        fresh = saves.PurchaseStore(self.store.path, self.store.actor, self.store.policies,
                                     wall_clock=lambda: self.base.now[0])
        self.assertEqual(self.store.state, fresh.state)

    def test_transfer_keeps_land_growth_and_does_not_reset_actor_daily_claim(self):
        from static.mall import test_housing_villa_transfer as transfers
        base = transfers.VillaTransferTests()
        base.setUp()
        self.addCleanup(base.doCleanups)
        base.own_land()
        services = []
        for mall in (base.left, base.right):
            mall.snapshot_packets, mall._restore = lambda: [], lambda: None
            services.append(Welfare(mall, self.role, 'b'*32, mall.emit,
                catalog={'groups': {}, 'rewards': {}}, clock=lambda: base.now[0]))
        world = auction.world_state(base.left.store)
        world['progression'] = {str(base.land): [2, 400]}
        saves._replace_purchase_bytes(base.root/auction.WORLD_FILE, auction.encode_world(world))
        for service in services:
            frame = request(wire.SIGNIN, bytes(4), actor=service.mall.actor)
            self.assert_success(service.handle_request(wire.SIGNIN, frame))
        base.assert_result(base.call(base.left, villa_wire.TRANSFER_LIST,
            transfers.listing_body(base.land, '', 500_000)), villa_wire.TRANSFER_LIST_REPLY, base.land)
        base.assert_result(base.call(base.right, villa_wire.TRANSFER_BUY, struct.pack('>Q', base.land)),
                          villa_wire.TRANSFER_BUY_REPLY, base.land)
        world = auction.world_state(base.right.store)
        self.assertEqual(progression.view(world, base.land), (3, 200))
        services[1].initial()
        self.assertEqual(set(base.right.store.state.furniture), self.expected(3))
        before = (base.root/auction.WORLD_FILE).read_bytes()
        frame = request(wire.SIGNIN, bytes(4), actor=base.right.actor)
        self.assert_success(services[1].handle_request(wire.SIGNIN, frame))
        self.assertEqual(before, (base.root/auction.WORLD_FILE).read_bytes())
        self.assertEqual(set(base.left.store.state.furniture), self.expected(3))
        base.now[0] += 86400
        self.assert_success(services[1].handle_request(wire.SIGNIN, frame))
        self.assertEqual(progression.view(auction.world_state(base.right.store), base.land), (3, 1200))

    def test_two_connections_concurrent_claim_exactly_once_and_match_disk(self):
        other = self.base.mall(self.mall.actor)
        other.snapshot_packets, other._restore = lambda: [], lambda: None
        service = self.service_for(other, 'b'*32)
        barrier = Barrier(2)
        def run(s):
            barrier.wait()
            return self.claim(service=s)
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(run, (self.service, service)))
        for result in results:
            self.assert_success(result)
        self.assertEqual(self.progress(), (2, 400))
        self.assertEqual(self.store.state, other.store.state)
        loaded = self.base.mall(self.mall.actor).store
        self.assertEqual(loaded.state, self.store.state)

    def test_journal_failure_changes_neither_role_nor_world(self):
        before = deepcopy(self.store.state), self.store.path.read_bytes(), (self.base.root/auction.WORLD_FILE).read_bytes()
        original = saves._replace_purchase_bytes
        def fail(path, raw):
            if path.name == saves._FAMILY_JOURNAL:
                raise OSError('isolated pre-commit failure')
            return original(path, raw)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail):
            self.claim()
        self.assertEqual(before, (self.store.state, self.store.path.read_bytes(), (self.base.root/auction.WORLD_FILE).read_bytes()))
        self.assert_success(self.claim())
        self.assertEqual(self.progress(), (2, 400))

    def test_post_commit_interruption_recovers_each_file_and_does_not_repeat(self):
        for target in (self.store.path, self.base.root/auction.WORLD_FILE):
            with self.subTest(target=target.name):
                self.base.now[0] += 86400
                before_day = welfare_state.today(self.base.now[0])
                original = saves._replace_purchase_bytes
                def fail(path, raw):
                    if path == target:
                        raise OSError('isolated post-commit failure')
                    return original(path, raw)
                with patch.object(saves, '_replace_purchase_bytes', side_effect=fail):
                    packets = self.claim()
                self.assertTrue((self.base.root/saves._FAMILY_JOURNAL).exists())
                self.assertEqual(self.store.state.welfare['claimed_day'], int(before_day.strftime('%Y%m%d')))
                self.assertFalse(any(int.from_bytes(p[4:8], 'big') == wire.SIGNIN_RSP for p in packets))
                fresh = self.base.mall(self.mall.actor).store
                self.assertEqual(self.store.state, fresh.state)
                after = fresh.path.read_bytes(), (self.base.root/auction.WORLD_FILE).read_bytes()
                self.assert_success(self.claim())
                self.assertEqual(after, (fresh.path.read_bytes(), (self.base.root/auction.WORLD_FILE).read_bytes()))
                self.assertFalse((self.base.root/saves._FAMILY_JOURNAL).exists())
        self.assertEqual(self.progress(), (3, 200))

    def test_invalid_identity_reserved_field_and_overflow_preserve_state(self):
        self.assertEqual(self.service.handle_request(wire.SIGNIN, self.frame(actor=self.store.actor+1)), [])
        before = deepcopy(self.store.state), (self.base.root/auction.WORLD_FILE).read_bytes()
        self.service.handle_request(wire.SIGNIN, self.frame(argument=1))
        self.assertEqual(before, (self.store.state, (self.base.root/auction.WORLD_FILE).read_bytes()))
        self.seed(20, 2**31-500)
        before = deepcopy(self.store.state), (self.base.root/auction.WORLD_FILE).read_bytes()
        self.claim()
        self.assertEqual(before, (self.store.state, (self.base.root/auction.WORLD_FILE).read_bytes()))

    def test_invalid_world_records_rejected_and_legacy_read_does_not_write(self):
        world = auction.world_state(self.store)
        before = (self.base.root/auction.WORLD_FILE).read_bytes()
        self.assertEqual(self.progress(), (1, 0))
        self.assertEqual(before, (self.base.root/auction.WORLD_FILE).read_bytes())
        for record in ([0, 0], [21, 0], [True, 0], [1, -1], [1, 2**31], [1], {}):
            with self.subTest(record=record):
                invalid = deepcopy(world)
                invalid['progression'] = {str(self.base.land): record}
                with self.assertRaises(saves.PurchaseError):
                    auction.encode_world(invalid)
        invalid = deepcopy(world)
        invalid['progression'] = {str(self.base.other): [1, 0]}
        with self.assertRaises(saves.PurchaseError):
            auction.encode_world(invalid)

    def test_directory_detail_and_sale_show_actual_level(self):
        self.seed(10, 30)
        world = auction.world_state(self.store)
        for transfer in (False, True):
            if transfer:
                world['transfers'][str(self.base.land)] = [self.mall.actor, 500000, '', self.base.now[0]]
            row = directory.land_row(world, self.base.land, self.base.now[0], self.mall.actor)
            self.assertEqual(struct.unpack_from('>i', row, len(row)-4), (10,))


if __name__ == '__main__':
    unittest.main()

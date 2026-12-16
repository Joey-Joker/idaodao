"""Verify two original generic pools through isolated mall and inventory requests."""
from copy import deepcopy
from dataclasses import asdict
from datetime import datetime
import struct
import unittest
from unittest.mock import patch

from fashion_dye_protocol import decode_dye
from gift_generic_rules import OCEAN, SET_ITEMS, TIANYI, TIANYI_SET, available, draw, rules, weight_at
from mall_period_policy import LOCAL_TIME
from native_purchase_store import Offer
from static import test_campaign_coin_exchange as exchange
from static import test_career_session_integration as roles
from static import test_huanyi_pity_gift as pity_wire
from static import test_native_gifts as gifts
from static import test_native_market as market
from static import test_sisi_niuyin_gifts as fixture
from static.mall.emulate_empty_actor import CPU
from static.test_native_fashion_advance import collect, wardrobe_request


OCEAN_FASHIONS = {8106671: 3358, 8106663: 3319, 8106664: 3320, 8106679: 3687}


class GenericGiftTests(unittest.TestCase):
    setUp = fixture.SisiNiuyinTests.setUp
    enter = fixture.SisiNiuyinTests.enter
    buy = fixture.SisiNiuyinTests.buy
    open = fixture.SisiNiuyinTests.open

    def test_ranking_credit_receipts_preserve_generic_gifts_and_mall_history(self):
        before_pools = {tid: available(rules()[tid], self.store) for tid in (OCEAN, TIANYI)}
        mall = self.session.active[2]
        before_history = (mall.consume(), mall.personal_counts(), mall.first_bought())
        proposed = deepcopy(self.store.state)
        pure_token = f'ranking.112.1000.{self.actor}'
        mixed_token = f'ranking.65.1000.{self.actor}'
        proposed.receipts[pure_token] = dict(lines=[], ranking_credits=[
            dict(money_type='MONEY_BANGYUAN', currency='bound_points', amount=1200)])
        offer = Offer(mixed_token+'.0', 1001332, 1, 'points', 0, 1)
        self.store._deliver(proposed, offer, 1)
        proposed.receipts[mixed_token] = dict(lines=[dict(asdict(offer), quantity=1)], ranking_credits=[
            dict(money_type='MONEY_BANGYIN', currency='bound_silver', amount=5000000)])
        proposed.wallets['bound_points'] += 1200
        proposed.wallets['bound_silver'] = proposed.wallets.get('bound_silver', 0)+5000000
        self.store._commit(proposed)
        receipts = deepcopy(proposed.receipts)
        wallets = dict(proposed.wallets)
        self.enter()
        mall = self.session.active[2]
        self.assertEqual(self.store.state.receipts, receipts)
        self.assertEqual(self.store.state.wallets, wallets)
        self.assertEqual((mall.consume(), mall.personal_counts(), mall.first_bought()), before_history)
        for tid, expected in before_pools.items():
            self.assertEqual(available(rules()[tid], self.store), expected)
        self.assertEqual(self.buy(2900, [(10511, 1, 6800, 0)]), 0)
        self.session.gifts.randbelow = lambda _: 0
        raw, _ = self.open(2901, OCEAN)
        opened, choices = available(rules()[OCEAN], self.store)
        self.assertEqual((opened, len(choices)), (1, 3))
        self.assertEqual(available(rules()[TIANYI], self.store), before_pools[TIANYI])
        self.session.gifts.randbelow = lambda _: self.fail('committed gift must not draw again')
        saved = self.store.path.read_bytes()
        self.assertEqual(gifts.error(self.session.handle_request(0x3e80, raw)), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.enter()
        self.assertEqual(available(rules()[OCEAN], self.store), (opened, choices))
        for token in (pure_token, mixed_token):
            self.assertEqual(self.store.state.receipts[token], receipts[token])
        self.assertEqual(self.store.state.wallets['bound_silver'], wallets['bound_silver'])
        self.assertEqual(self.store.state.wallets['bound_points'], wallets['bound_points'])

    def test_ocean_four_distinct_drops_two_prices_and_bag_atomicity(self):
        wallets = dict(self.store.state.wallets)
        self.assertEqual(self.buy(2001, [(10511, 3, 20400, 0), (10512, 1, 6800, 1)]), 0)
        self.assertEqual(self.store.state.wallets, dict(wallets, points=wallets['points']-20400,
                                                      bound_points=wallets['bound_points']-6800))
        first = next(item for item in self.store.state.items if item.template_id == OCEAN and item.count == 3)
        raw = gifts.request(2002, first.position, self.actor, batch=2)
        saved = self.store.path.read_bytes()
        self.assertLess(gifts.error(self.session.handle_request(0x3e80, raw)), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        for n, ((template, fashion), weight) in enumerate(zip(OCEAN_FASHIONS.items(), (91, 70, 40, 10), strict=True)):
            seq = 2010+n

            def choose(total):
                self.assertEqual(total, weight)
                return 0

            self.session.gifts.randbelow = choose
            if n == 0:
                first = next(item for item in self.store.state.items if item.template_id == OCEAN)
                raw = gifts.request(seq, first.position, self.actor, batch=1)
                with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated ocean write failure')):
                    io_failed = self.session.handle_request(0x3e80, raw)
                    self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
                    self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
                self.assertEqual(self.store.path.read_bytes(), saved)
            raw, _ = self.open(seq, OCEAN)
            item = next(item for item in self.store.state.items if item.template_id == template)
            self.assertEqual(item.flags, 1)
            self.assertEqual(collect(self.session.handle_request, self.actor, item, 2020+n)[:3], (0, 1, fashion))
            self.session.gifts.randbelow = lambda _: self.fail('committed receipt must avoid a second draw')
            saved = self.store.path.read_bytes()
            self.assertEqual(gifts.error(self.session.handle_request(0x3e80, raw)), 0)
            self.assertEqual(self.store.path.read_bytes(), saved)
            self.enter()
        self.assertEqual(available(rules()[OCEAN], self.store), (4, []))
        self.assertEqual(self.store.state.fashion_owned, dict.fromkeys(OCEAN_FASHIONS.values(), 0))
        self.assertFalse(pity_wire.stock(self.store.state)[OCEAN])
        proposed = deepcopy(self.store.state)
        self.store._deliver(proposed, Offer('fixture.extra-ocean-box', OCEAN, 1, 'points', 0, 1), 1)
        self.store._commit(proposed)
        self.session.active[2]._restore()
        old = next(item for item in self.store.state.items if item.template_id == OCEAN)
        raw = gifts.request(2030, old.position, self.actor)
        saved = self.store.path.read_bytes()
        packets = self.session.handle_request(0x3e80, raw)
        self.assertLess(gifts.error(packets), 0)
        self.assertIn('礼包未消耗'.encode(), b''.join(packets))
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_ocean_checkout_reserves_only_unowned_and_unopened_slots(self):
        proposed = deepcopy(self.store.state)
        proposed.fashion_owned[3358] = 0
        self.store._deliver(proposed, Offer('fixture.held-ocean-box', OCEAN, 1, 'points', 0, 1), 1)
        self.store._commit(proposed)
        self.session.active[2]._restore()
        saved = self.store.path.read_bytes()
        self.assertEqual(self.buy(2036, [(10511, 3, 20400, 0)]), -68524)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.buy(2037, [(10511, 1, 6800, 0), (10512, 1, 6800, 1)]), 0)
        self.assertEqual(pity_wire.stock(self.store.state)[OCEAN], 3)

    def test_tianyi_both_currencies_share_50_and_240_one_time_deadlines(self):
        wallets = dict(self.store.state.wallets)
        self.assertEqual(self.buy(2100, [(8304, 49, 24500, 0)]), 0)
        rule = rules()[TIANYI]
        pool, = rule['weighted_draws']
        for opening in range(1, 50):
            self.session.gifts.randbelow = lambda n: n-1
            self.open(2100+opening, TIANYI)
        self.assertEqual(available(rule, self.store)[0], 49)
        self.enter()
        self.assertEqual(self.buy(2150, [(8305, 192, 96000, 1)]), 0)
        self.session.gifts.randbelow = lambda _: self.fail('must dispatch the due original drop')
        self.open(2151, TIANYI)
        stock = pity_wire.stock(self.store.state)
        self.assertEqual((stock[8101798], stock[TIANYI_SET]), (1, 0))
        for opening in range(51, 240):
            self.session.gifts.randbelow = lambda n: n-1
            self.open(2200+opening, TIANYI)
        self.assertEqual(available(rule, self.store)[0], 239)
        self.enter()
        self.session.gifts.randbelow = lambda _: self.fail('must dispatch the due original drop')
        self.open(2440, TIANYI)
        self.open(2441, TIANYI_SET)
        for seq, (template, fashion) in enumerate(zip(SET_ITEMS, range(3630, 3634), strict=True), 2450):
            item = next(item for item in self.store.state.items if item.template_id == template)
            self.assertEqual(item.flags, 1)
            self.assertEqual(collect(self.session.handle_request, self.actor, item, seq)[:3], (0, 1, fashion))
        self.session.gifts.randbelow = lambda _: 0
        self.open(2442, TIANYI)
        self.enter()
        self.assertEqual(available(rule, self.store), (241, pool['choices'][2:]))
        self.assertEqual(pity_wire.stock(self.store.state)[1801169], 1)
        self.assertEqual(self.store.state.wallets['bound_silver'], wallets['bound_silver'] + 238*5280000)
        self.assertEqual(self.store.state.wallets['points'], wallets['points']-24500)
        self.assertEqual(self.store.state.wallets['bound_points'], wallets['bound_points']-96000)
        self.session.handle_request(0x37de, exchange.request(self.actor, 1, 4224))
        buy = exchange.request(self.actor, 2, 4224, shelf=13261, sequence=2470)
        self.assertEqual(market.error(self.session.handle_request(0x37de, buy)), 0)
        self.open(2471, 1001332)
        self.assertEqual(pity_wire.stock(self.store.state)[1801169], 0)
        self.assertEqual(self.store.state.wallets['bound_silver'], wallets['bound_silver'] + 238*5280000 + 1000000)

    def test_tianyi_weight_steps_and_capped_currency_rejection(self):
        rule = rules()[TIANYI]
        pool, = rule['weighted_draws']
        set_drop, back_drop, *_ = pool['choices']
        self.assertEqual([weight_at(set_drop, n) for n in (1, 19, 20, 39, 40, 219, 220, 239)],
                         [1, 1, 2, 2, 3, 11, 12, 12])
        self.assertEqual([weight_at(back_drop, n) for n in (1, 19, 20, 30, 49)], [16, 16, 32, 32, 32])
        edge = 0
        for choice in pool['choices']:
            for ticket in (edge, edge+choice['weight']-1):
                grants, outcomes, wallets = draw(rule, self.store, lambda _: ticket)
                self.assertEqual(outcomes[0]['drop_id'], choice['drop_id'])
                self.assertEqual(grants, [(g, 1) for g in choice['grants']])
                self.assertEqual(wallets, choice['wallets'])
            edge += choice['weight']
        self.assertEqual(edge, 1996)
        self.assertEqual(self.buy(2500, [(8304, 1, 500, 0)]), 0)
        proposed = deepcopy(self.store.state)
        proposed.wallets['bound_silver'] = rule['wallet_capacity_checks'][0]['maximum']
        self.store._commit(proposed)
        self.session.gifts.randbelow = lambda n: n-1
        first = next(item for item in self.store.state.items if item.template_id == TIANYI)
        raw = gifts.request(2501, first.position, self.actor)
        saved = self.store.path.read_bytes()
        self.assertLess(gifts.error(self.session.handle_request(0x3e80, raw)), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(available(rule, self.store)[0], 0)

    def test_tianyi_coin_shop_all_original_prices_and_permanent_limits(self):
        # This test rewinds the mall clock to exercise original sale windows.
        patcher = patch.object(self.session, 'advance_ranking')
        patcher.start()
        self.addCleanup(patcher.stop)
        shop, coin = 4224, 1801169
        closed = exchange.request(self.actor, 2, shop, shelf=13244, sequence=2600)
        saved = self.store.path.read_bytes()
        self.assertLess(market.error(self.session.handle_request(0x37de, closed)), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        opened = self.session.handle_request(0x37de, exchange.request(self.actor, 1, shop))
        panel = opened[0]
        self.assertEqual(struct.unpack_from('>BQIi', panel, 12), (1, 0, shop, 0))
        self.assertEqual(struct.unpack_from('>I', panel, 43), (19,))
        self.assertEqual(CPU(panel[13:]).run(0x3a64010), (0, len(panel)-13))
        shelves = (
            (13242, 1083921, 25), (13243, 1083004, 25), (13244, 1082003, 125),
            (13246, 1802101, 1), (13247, 1802102, 1), (13248, 2490841, 5), (13249, 2490154, 22),
            (13250, 2490095, 22), (13251, 3000173, 10), (13252, 2490153, 8), (13253, 2490093, 8),
            (13254, 2490152, 5), (13255, 2490094, 5), (13256, 40103050, 15), (13257, 40103225, 15),
            (13258, 1001560, 25), (13259, 2410325, 25), (13260, 1801119, 1), (13261, 1001332, 1),
        )
        self.assertTrue(all(exchange.personal_limits(opened)[n] == (0, 0, 0, 0) for n, _, _ in shelves))
        proposed = deepcopy(self.store.state)
        starting_coins = sum(price for _, _, price in shelves) + 125
        self.store._deliver(proposed, Offer('fixture.tianyi-coins', coin, starting_coins, 'points', 0, 1), 1)
        self.store._commit(proposed)
        self.session.active[2]._restore()
        for n, item, price in shelves:
            before = pity_wire.stock(self.store.state)
            raw = exchange.request(self.actor, 2, shop, shelf=n, sequence=n)
            replies = self.session.handle_request(0x37de, raw)
            self.assertEqual(market.error(replies), 0, n)
            result = next(packet for packet in replies if roles.op(packet)==0x37dd and packet[12]==2)
            self.assertEqual(CPU(result[13:]).run(0x3a64820), (0, len(result)-13))
            self.assertEqual(exchange.personal_limits(replies)[n], (1, 0, 0, 0))
            after = pity_wire.stock(self.store.state)
            self.assertEqual((before[coin]-after[coin], after[item]-before[item]), (price, 1))
            self.assertTrue(all(entry.flags & 1 for entry in self.store.state.items if entry.template_id == item))
            saved = self.store.path.read_bytes()
            self.assertEqual(market.error(self.session.handle_request(0x37de, raw)), 0)
            self.assertEqual(self.store.path.read_bytes(), saved)
        self.open(2800, 1802101)
        self.open(2801, 1802102)
        self.assertEqual(pity_wire.stock(self.store.state)[150245], 2)
        self.assertEqual(pity_wire.stock(self.store.state)[150261], 2)
        self.check_dye_and_feather_exchanges()
        self.enter()
        last_dye = decode_dye(bytes.fromhex(self.store.state.fashion_dyes[4047]['current']))
        self.assertEqual(last_dye['config'], 1457+int(self.role['model'][:8], 16))
        self.session.handle_request(0x37de, exchange.request(self.actor, 1, shop))
        saved = self.store.path.read_bytes()
        self.assertLess(market.error(self.session.handle_request(0x37de, closed)), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(pity_wire.stock(self.store.state)[coin], 125)

    def check_dye_and_feather_exchanges(self):
        pigments = ((6583, 2490683), (6584, 2490684), (6585, 2490685),
                    (6586, 2490686), (6587, 2490688), (6588, 2490687))
        feathers = ((13106, 4017403, 120), (13107, 4017406, 120), (13108, 1083952, 40),
                    (13109, 1083953, 108), (13362, 4017424, 120), (13363, 4017427, 120), (16348, 1801598, 32))
        self.assertEqual(tuple(pity_wire.stock(self.store.state)[tid] for tid in (2490841, 1801119)), (1, 1))
        panel = self.session.handle_request(0x37de, exchange.request(self.actor, 1, 4194))[0]
        self.assertEqual(struct.unpack_from('>BQIi', panel, 12), (1, 0, 4194, 0))
        self.assertEqual(struct.unpack_from('>I', panel, 43), (6,))
        first = exchange.request(self.actor, 2, 4194, shelf=6583, sequence=2850)
        self.assertEqual(market.error(self.session.handle_request(0x37de, first)), 0)
        self.assertEqual(pity_wire.stock(self.store.state)[2490841], 0)
        proposed = deepcopy(self.store.state)
        self.store._deliver(proposed, Offer('fixture.tianyi-pigments', 2490841, 59, 'points', 0, 1), 1)
        needed = sum(price for _, _, price in feathers)+4*32+120+32
        self.store._deliver(proposed, Offer('fixture.tianyi-feathers', 1801119, needed-1, 'points', 0, 1), 1)
        proposed.fashion_owned[4047] = 0
        self.store._commit(proposed)
        self.session.active[2]._restore()
        base_colors = (1445, 1448, 1451, 1454, 1460, 1457)
        gender = int(self.role['model'][:8], 16)
        for seq, ((shelf, item), base_color) in enumerate(zip(pigments, base_colors, strict=True), 2851):
            raw = exchange.request(self.actor, 2, 4194, shelf=shelf, count=9 if shelf==6583 else 10, sequence=seq)
            self.assertEqual(market.error(self.session.handle_request(0x37de, raw)), 0)
            self.assertEqual(pity_wire.stock(self.store.state)[item], 10)
            dye = struct.pack('>Bi', 2, base_color+gender)+bytes(33)
            body = struct.pack('>iiiBB', 1, 4047, 0, 0, 0)+dye+struct.pack('>i', seq)
            packets = self.session.handle_request(0x48a, wardrobe_request(self.actor, 5, body, seq))
            reply = next(p for p in packets if roles.op(p) == 0x48b)
            self.assertEqual(struct.unpack_from('>iBi', reply, 12), (0, 5, 0))
            self.assertEqual(pity_wire.stock(self.store.state)[item], 0)
            self.assertEqual(self.store.state.fashion_dyes[4047]['current'], dye.hex())
        stock = pity_wire.stock(self.store.state)
        self.assertEqual(stock[2490841], 0)

        refresh = int(datetime(2026, 11, 23, 0, 1, tzinfo=LOCAL_TIME).timestamp())
        self.store.wall_clock = lambda: refresh-1
        self.session.handle_request(0x37de, exchange.request(self.actor, 1, 4215))
        for seq, (shelf, item, price) in enumerate(feathers, 2870):
            count = 5 if shelf == 16348 else 1
            before = pity_wire.stock(self.store.state)
            raw = exchange.request(self.actor, 2, 4215, shelf=shelf, count=count, sequence=seq)
            replies = self.session.handle_request(0x37de, raw)
            self.assertEqual(market.error(replies), 0, shelf)
            after = pity_wire.stock(self.store.state)
            self.assertEqual((before[1801119]-after[1801119], after[item]-before[item]), (price*count, count))
            if shelf == 16348:
                self.assertEqual(exchange.personal_limits(replies)[shelf], (5, refresh, 0, 0))
        saved = self.store.path.read_bytes()
        blocked = exchange.request(self.actor, 2, 4215, shelf=16348, sequence=2890)
        self.assertLess(market.error(self.session.handle_request(0x37de, blocked)), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.store.wall_clock = lambda: refresh
        self.assertEqual(market.error(self.session.handle_request(0x37de, blocked)), 0)
        saved = self.store.path.read_bytes()
        mount = exchange.request(self.actor, 2, 4215, shelf=13106, sequence=2891)
        self.assertLess(market.error(self.session.handle_request(0x37de, mount)), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(pity_wire.stock(self.store.state)[1801119], 120)

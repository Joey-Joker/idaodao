"""Original opening rules for three archived gift boxes."""
from copy import deepcopy
from datetime import datetime, timedelta
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from fashion_protocol import build_set_wire
from gift_pity_rules import (AFFIX_SUPPLY, COLLECTOR_GIFTS, COLLECTOR_GIFT_PITY, COLLECTOR_SILVER_VOUCHER,
                             FAME_GIFTS, FAME_GIFT_MILESTONES, SEASONAL_BOXES, draw)
from gift_weighted_rules import DRAGON_FORTUNE_BAG
from mall_period_policy import LOCAL_TIME
from native_purchase_store import Offer
from native_market import SEASONAL_COIN_CATALOG, YANNANFEI_LEVEL_NOTICE
from native_system_chat import build_system_chat
from role_fashion_projection import project_role_fashion
from static import test_campaign_coin_exchange as exchange
from static import test_huanyi_pity_gift as pity_wire
from static import test_native_fashion_advance as fashion_wire
from static import test_native_gifts as gifts
from static import test_native_market as market
from static import test_native_select_gifts as select_wire
from static import test_sisi_niuyin_gifts as fixture
from test_langwen_weekly_exchange import limit_rows


SPRING, PEACH = 2220423, 3000474
RABBIT = 2220429
BAMBOO, SWALLOW, DRAGON, AFFECTION = 2220418, 2220473, 2491202, 2491511
SOURCE = Path(__file__).resolve().parent


class SeasonalPityGiftTests(unittest.TestCase):
    setUp = fixture.SisiNiuyinTests.setUp
    enter = fixture.SisiNiuyinTests.enter
    buy = fixture.SisiNiuyinTests.buy
    open = fixture.SisiNiuyinTests.open

    def test_collectors_gift_all_weight_edges_and_one_time_guarantees(self):
        for tid, (control, first_drop) in COLLECTOR_GIFTS.items():
            with self.subTest(item=tid):
                rule = self.session.gifts.catalog['items'][str(tid)]
                pool, = rule['weighted_draws']
                self.assertEqual((pool['control_id'], pool['total_weight'], rule['batch_max']),
                                 (control, 25000, 999))
                offset = 0
                for choice in pool['choices']:
                    for ticket in (offset, offset + choice['weight'] - 1):
                        _, outcomes, _ = draw(rule, 1, {}, lambda _: ticket)
                        self.assertEqual(outcomes[0]['drop_id'], choice['drop_id'])
                    offset += choice['weight']
                self.assertEqual(offset, 25000)
                progress = {}
                _, outcomes, _ = draw(rule, 999, progress, lambda _: 0)
                guaranteed = [(n, r['drop_id']) for n, r in enumerate(outcomes, 1) if r['guaranteed']]
                self.assertEqual(guaranteed, list(zip(COLLECTOR_GIFT_PITY, range(first_drop+5, first_drop+13))))
                self.assertEqual({tuple(row) for row in progress.values()}, {(0, 1)})

                progress = {}
                early = sum(c['weight'] for c in pool['choices'][:5])
                _, first, _ = draw(rule, 1, progress, lambda _: early)
                self.assertEqual((first[0]['drop_id'], first[0]['guaranteed']), (first_drop+5, False))
                _, later, _ = draw(rule, 199, progress, lambda _: 0)
                self.assertEqual([n for n, r in enumerate(later, 2) if r['guaranteed']],
                                 list(COLLECTOR_GIFT_PITY[1:]))
                self.assertEqual(progress[str(first_drop+5)], [0, 1])

    def test_collectors_gift_old_stock_cashout_choose_and_exchange(self):
        windows = json.loads((SOURCE/'sale_windows_20261112.json').read_bytes())['windows']
        for seq, (product, gift) in enumerate(((11528, 2491662), (11559, 2491741)), 12000):
            seq *= 10
            self.store.wall_clock = lambda: windows[str(product)]['closes_at']
            saved = self.store.path.read_bytes()
            self.assertLess(self.buy(seq, [(product, 1, 600, 0)]), 0)
            self.assertEqual(self.case.events[-1][1]['reason'], 'sale_ended')
            self.assertEqual(self.store.path.read_bytes(), saved)

            fashion_wire.seed(self.session.active[2], gift, 200)
            initial = pity_wire.stock(self.store.state)
            self.session.gifts.randbelow = lambda _: 0
            self.open(seq+1, gift, 199)
            last_drop = COLLECTOR_GIFTS[gift][1] + 12
            self.enter()
            self.assertEqual(self.store.state.gift_pity[str(last_drop)], [199, 0])
            stock_before = self.store.path.read_bytes()
            loc = next(i.position for i in self.store.state.items if i.template_id == gift)
            raw = gifts.request(seq+2, loc, self.actor, batch=1)
            with patch('native_purchase_store.os.replace', side_effect=OSError('disk failure')):
                io_failed = self.session.handle_request(0x3e80, raw)
                self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
                self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
            self.assertEqual(self.store.path.read_bytes(), stock_before)
            self.assertEqual(self.store.state.gift_pity[str(last_drop)], [199, 0])
            raw, _ = self.open(seq+2, gift)
            self.assertEqual(self.store.state.gift_pity[str(last_drop)], [0, 1])
            saved = self.store.path.read_bytes()
            self.assertEqual(gifts.error(self.session.handle_request(0x3e80, raw)), 0)
            self.assertEqual(self.store.path.read_bytes(), saved)

            received = pity_wire.stock(self.store.state) - initial
            self.assertEqual(received[COLLECTOR_SILVER_VOUCHER], 200)
            self.assertEqual(received[2491427], 192)
            self.assertEqual(received[1801195], 20)
            self.assertEqual(received[2491558], 1)
            if gift == 2491662:
                self.assertEqual((received[45002801], received[1001994], received[2220501]), (100, 20, 10))
            else:
                self.assertEqual((received[2491494], received[2491675]), (70, 140))
            silver = self.store.state.wallets['bound_silver']
            self.open(seq+3, COLLECTOR_SILVER_VOUCHER, 200)
            self.assertEqual(self.store.state.wallets['bound_silver']-silver, 20000000)

        for seq, (source, index, reward, quantity) in enumerate(((2491494, 1, 1801578, 3),
                                                                 (2491675, 0, 3333051, 1)), 120030):
            self.now += 1
            pos = next(i.position for i in self.store.state.items if i.template_id == source)
            raw = select_wire.request(tick=seq, slot=pos, actor=self.actor, indices=(index,))
            before = pity_wire.stock(self.store.state)[reward]
            self.assertEqual(gifts.error(self.session.handle_request(0x3e80, raw)), 0)
            self.assertEqual(pity_wire.stock(self.store.state)[reward]-before, quantity)

        self.session.handle_request(0x37de, exchange.request(self.actor, 1, 4278, sequence=120032))
        before = pity_wire.stock(self.store.state)
        raw = exchange.request(self.actor, 2, 4278, shelf=24506, count=1, sequence=120033)
        self.assertEqual(market.error(self.session.handle_request(0x37de, raw)), 0)
        self.enter()
        self.assertEqual(pity_wire.stock(self.store.state)[3333051], before[3333051]+1)
        self.assertEqual(pity_wire.stock(self.store.state)[1801578], before[1801578]-3)

    def test_fame_gift_milestones_follow_total_opens_even_after_random_hits(self):
        for tid, (control, first_drop, ticket) in FAME_GIFTS.items():
            with self.subTest(item=tid):
                rule = self.session.gifts.catalog['items'][str(tid)]
                pool, = rule['weighted_draws']
                self.assertEqual((pool['control_id'], pool['total_weight'], rule['batch_max']),
                                 (control, 5970, 999))
                self.assertEqual(rule['grants'], [dict(template_id=ticket, count=2, bound=True, binding=0)])
                offset = 0
                for choice in pool['choices']:
                    for lottery_ticket in (offset, offset + choice['weight'] - 1):
                        _, outcomes, _ = draw(rule, 1, {}, lambda _: lottery_ticket)
                        self.assertEqual(outcomes[0]['drop_id'], choice['drop_id'])
                    offset += choice['weight']
                self.assertEqual(offset, 5970)
                early_hit = sum(c['weight'] for c in pool['choices'][:9])
                tickets = iter([early_hit] + [0] * 999)
                progress = {}
                grants, outcomes, _ = draw(rule, 999, progress, lambda _: next(tickets))
                self.assertEqual(outcomes[0]['drop_id'], first_drop + 9)
                milestones = tuple(index for index, result in enumerate(outcomes, 1) if result['guaranteed'])
                self.assertEqual(milestones, FAME_GIFT_MILESTONES)
                self.assertEqual({tuple(row) for row in progress.values()}, {(0, 1)})
                self.assertEqual(grants[0], (rule['grants'][0], 999))

    def test_fame_gift_old_stock_opens_wrappers_and_persists_independent_counts(self):
        definitions = ((11520, 18031390, 18031387, (18031393, 18031394, 18031395)),
                       (11524, 18031391, 18031388, (18031417, 18031418, 18031419)))
        for offset, (product, tid, ticket, wrappers) in enumerate(definitions):
            with self.subTest(item=tid):
                seq = 22000 + offset * 200
                saved = self.store.path.read_bytes()
                self.assertLess(self.buy(seq, [(product, 1, 600, 0)]), 0)
                self.assertEqual(self.case.events[-1][1]['reason'], 'off_sell')
                self.assertEqual(self.store.path.read_bytes(), saved)

                mall = self.session.active[2]
                fashion_wire.seed(mall, tid, 105)
                before = pity_wire.stock(self.store.state)
                wallet = self.store.state.wallets.copy()
                start = FAME_GIFTS[tid][1]
                pool, = self.session.gifts.catalog['items'][str(tid)]['weighted_draws']
                early_hit = sum(c['weight'] for c in pool['choices'][:9])
                self.session.gifts.randbelow = lambda _: early_hit
                self.open(seq + 1, tid)
                self.assertEqual(self.store.state.gift_pity[str(start + 9)], [1, 0])
                self.session.gifts.randbelow = lambda _: 0
                self.open(seq + 2, tid, 98)
                self.assertEqual(self.store.state.gift_pity[str(start + 19)], [99, 0])
                self.enter()
                saved = self.store.path.read_bytes()
                snapshot = deepcopy(self.store.state)
                slot = next(i.position for i in self.store.state.items if i.template_id == tid)
                request = gifts.request(seq + 3, slot, self.actor, batch=6)
                self.session.gifts.randbelow = lambda _: 0
                with patch('native_purchase_store.os.replace', side_effect=OSError('disk failure')):
                    io_failed = self.session.handle_request(0x3e80, request)
                    self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
                    self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
                self.assertEqual(self.store.state, snapshot)
                self.assertEqual(self.store.path.read_bytes(), saved)
                raw, packets = self.open(seq + 3, tid, 6)
                self.assertIn(0x514f, [pity_wire.roles.op(p) for p in packets])
                self.assertEqual(self.store.state.gift_pity[str(start + 19)], [0, 1])
                saved = self.store.path.read_bytes()
                self.assertEqual(gifts.error(self.session.handle_request(0x3e80, raw)), 0)
                self.assertEqual(self.store.path.read_bytes(), saved)

                stock = pity_wire.stock(self.store.state)
                self.assertEqual((stock[tid], stock[ticket] - before[ticket]), (0, 210))
                self.assertEqual([stock[k] for k in wrappers], [9, 1, 1])
                self.assertEqual(stock[1083004] - before[1083004], 1)
                self.assertEqual(stock[450013001] - before[450013001], 2)
                for index, (wrapper, qty) in enumerate(zip(wrappers, (9, 1, 1), strict=True)):
                    self.open(seq + 4 + index, wrapper, qty)
                self.enter()
                stock = pity_wire.stock(self.store.state)
                self.assertEqual(stock[ticket] - before[ticket], 405)
                self.assertEqual(self.store.state.wallets, wallet)
                self.assertTrue(all(i.flags == 1 for i in self.store.state.items if i.template_id == ticket))
                self.assertEqual([self.store.state.gift_pity[str(start + n)] for n in range(8, 20)], [[0, 1]]*12)

    def test_rabbit_legacy_stock_guarantees_red_packets_exchange_and_collection(self):
        sale = json.loads((SOURCE/'sale_windows_20261112.json').read_bytes())['windows']['9900']
        for seq, (now, reason) in enumerate(((sale['opens_at'], 'purchase_activity_reward_not_recovered'),
                                             (sale['closes_at'], 'sale_ended')), 9098):
            self.store.wall_clock = lambda: now
            saved = self.store.path.read_bytes()
            self.assertLess(self.buy(seq, [(9900, 1, 880, 0)]), 0)
            self.assertEqual(self.case.events[-1][1]['reason'], reason)
            self.assertEqual(self.store.path.read_bytes(), saved)

        fashion_wire.seed(self.session.active[2], RABBIT, 153)
        initial = pity_wire.stock(self.store.state)
        silver = self.store.state.wallets['bound_silver']
        pool, = self.session.gifts.catalog['items'][str(RABBIT)]['weighted_draws']
        starts = {}
        offset = 0
        for choice in pool['choices']:
            starts[choice['drop_id']] = offset
            offset += choice['weight']
        self.assertEqual(offset, 101500)
        empty = starts[10498]
        self.session.gifts.randbelow = lambda _: empty
        self.open(9100, RABBIT, 99)
        self.open(9101, RABBIT, 20)
        self.assertEqual(self.store.state.gift_pity['10504'], [119, 0])
        self.enter()

        def unexpected_draw(_):
            self.fail('A guaranteed opening sampled a ticket')

        self.session.gifts.randbelow = unexpected_draw
        raw, packets = self.open(9102, RABBIT)
        self.assertIn(0x514f, [pity_wire.roles.op(packet) for packet in packets])
        self.assertEqual(self.store.state.gift_pity['10504'], [0, 1])
        saved = self.store.path.read_bytes()
        self.assertEqual(gifts.error(self.session.handle_request(0x3e80, raw)), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.session.gifts.randbelow = lambda _: empty
        self.open(9103, RABBIT, 29)
        self.assertEqual(self.store.state.gift_pity['10503'], [149, 0])
        self.session.gifts.randbelow = unexpected_draw
        self.open(9104, RABBIT)
        self.assertEqual(self.store.state.gift_pity['10503'], [0, 1])

        for seq, (drop, tid, amount) in enumerate(((10505,1801656,888), (10506,1801657,1288),
                                                   (10507,1801658,1688)), 9110):
            self.session.gifts.randbelow = lambda _: starts[drop]
            self.open(seq * 2, RABBIT)
            before = self.store.state.wallets['bound_points']
            self.open(seq * 2 + 1, tid)
            self.assertEqual(self.store.state.wallets['bound_points'] - before, amount)
        stock = pity_wire.stock(self.store.state)
        self.assertEqual(stock[RABBIT], 0)
        self.assertEqual(self.store.state.wallets['bound_silver'] - silver, 153 * 2000000)
        for tid, count in ((2220213, 15), (1801653, 2), (150242, 1)):
            self.assertEqual(stock[tid] - initial[tid], count * 153)

        opened = exchange.request(self.actor, 1, 4302, sequence=9130)
        self.session.handle_request(0x37de, opened)
        purchase = exchange.request(self.actor, 2, 4302, shelf=16860, count=1, sequence=9131)
        self.assertEqual(market.error(self.session.handle_request(0x37de, purchase)), 0)
        self.assertEqual(pity_wire.stock(self.store.state)[1801653], stock[1801653] - 1)
        before = self.store.state.wallets['bound_silver']
        self.open(9132, 1801114)
        self.assertEqual(self.store.state.wallets['bound_silver'] - before, 3000000)

        for seq, (wrapper, tid, fid) in enumerate(((3000463, 8105751, 2738), (3000464, 8105750, 2737)), 9140):
            self.open(seq * 4, wrapper)
            item = next(i for i in self.store.state.items if i.template_id == tid)
            self.assertEqual(fashion_wire.collect(self.session.handle_request, self.actor, item, seq * 4 + 1)[:3],
                             (0, 1, fid))
            slots = [0] * 35
            slots[4] = fid
            for action, body in ((2, b'\x01' + build_set_wire(slots) + bytes(4)), (3, b'\x01' + bytes(4))):
                request = fashion_wire.wardrobe_request(self.actor, action, body, seq * 4 + action)
                packets = self.session.handle_request(0x48a, request)
                ack = next(p for p in packets if pity_wire.roles.op(p) == 0x48b and p[16] == action)
                self.assertEqual(struct.unpack_from('>iB', ack, 12), (0, action))
            self.assertEqual(project_role_fashion(self.store.state)['equipment'][20], tid)
        self.enter()
        self.assertTrue({2737, 2738} <= self.store.state.fashion_owned.keys())
        self.assertEqual(project_role_fashion(self.store.state)['equipment'][20], 8105750)

    def test_rabbit_original_weights_and_failed_save_leave_stock_and_pity_intact(self):
        rule = self.session.gifts.catalog['items'][str(RABBIT)]
        pool, = rule['weighted_draws']
        edge = 0
        for choice in pool['choices']:
            for ticket in (edge, edge + choice['weight'] - 1):
                grants, outcomes, _ = draw(rule, 1, {}, lambda total: ticket)
                self.assertEqual(outcomes[0]['drop_id'], choice['drop_id'])
                self.assertEqual(grants, [(grant, 1) for grant in [*rule['grants'], *choice['grants']]])
            edge += choice['weight']
        self.assertEqual(edge, 101500)

        fashion_wire.seed(self.session.active[2], RABBIT, 1)
        slot = next(i.position for i in self.store.state.items if i.template_id == RABBIT)
        saved = self.store.path.read_bytes()
        before = deepcopy(self.store.state)
        wrong_batch = gifts.request(9160, slot, self.actor, batch=2)
        self.assertLess(gifts.error(self.session.handle_request(0x3e80, wrong_batch)), 0)
        valid = gifts.request(9161, slot, self.actor, batch=1)
        with patch('native_purchase_store.os.replace', side_effect=OSError('disk failure')):
            io_failed = self.session.handle_request(0x3e80, valid)
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(gifts.error(self.session.handle_request(0x3e80, valid)), 0)

    def test_four_historical_gift_bundles_open_after_sale_and_preserve_pity(self):
        windows = json.loads((SOURCE/'sale_windows_20261112.json').read_bytes())['windows']
        cases = (
            (9872, BAMBOO, 800, 1, 150, ((150, 10423, 530000001),)),
            (9991, SWALLOW, 880, 0, 150, ((120, 10623, 1801686), (150, 10622, 1801685))),
            (10593, DRAGON, 880, 0, 20, ((10, 10839, 2491203),)),
            (11424, AFFECTION, 520, 1, 30, ((30, 11261, 3000772),)),
        )
        seq = 4000

        def saved_stock():
            return pity_wire.stock(self.store.state)

        def market_call(body):
            packet = struct.pack('>IIQQI', 28+len(body), 0x37de, seq, self.actor, 0x37de) + body
            return self.session.handle_request(0x37de, packet)

        for product, gift, unit, currency, quantity, targets in cases:
            with self.subTest(gift=gift):
                sale = windows[str(product)]
                started, closed = sale['opens_at'], sale['closes_at']
                wallet = 'points' if currency == 0 else 'bound_points'
                before_points = self.store.state.wallets[wallet]
                self.store.wall_clock = lambda: started - 1
                untouched = self.store.path.read_bytes()
                self.assertLess(self.buy(seq, [(product, 1, unit, currency)]), 0)
                self.assertEqual(self.store.path.read_bytes(), untouched)

                date = datetime.fromtimestamp(started, LOCAL_TIME)
                first_monday = date.replace(hour=0, minute=0, second=0) + timedelta(days=7-date.weekday(), minutes=1)
                if gift == DRAGON:
                    self.store.wall_clock = lambda: started
                    self.assertLess(self.buy(seq+1, [(product, 1, unit, currency)]), 0)
                    self.assertEqual(self.case.events[-1][1]['reason'], 'purchase_activity_reward_not_recovered')
                    self.assertEqual(self.store.path.read_bytes(), untouched)
                    draft = deepcopy(self.store.state)
                    self.store._deliver(draft, Offer('fixture.historical-dragon-inventory', gift, quantity, 'points', 0, 1), 1)
                    self.store._commit(draft)
                    self.session.active[2]._restore()
                else:
                    dates = (started, first_monday.timestamp(), (first_monday + timedelta(days=7)).timestamp())
                    sizes = (50, 50, 50) if gift == SWALLOW else (quantity,)
                    for index, size in enumerate(sizes):
                        self.store.wall_clock = lambda: dates[index]
                        self.assertLess(dates[index], closed)
                        self.assertEqual(self.buy(seq+1+index, [(product, size, unit*size, currency)]), 0)
                    self.assertEqual(self.store.state.wallets[wallet], before_points-quantity*unit)
                self.store.wall_clock = lambda: closed
                untouched = self.store.path.read_bytes()
                self.assertLess(self.buy(seq+4, [(product, 1, unit, currency)]), 0)
                self.assertEqual(self.store.path.read_bytes(), untouched)
                self.assertEqual(saved_stock()[gift], quantity)

                rule = self.session.gifts.catalog['items'][str(gift)]
                pool = rule['weighted_draws'][-1]
                empty_ticket = 0
                for choice in pool['choices']:
                    if choice['drop_id'] == SEASONAL_BOXES[gift].empty:
                        break
                    empty_ticket += choice['weight']
                self.session.gifts.randbelow = lambda total: 45 if total == 100 else empty_ticket
                base_stock = saved_stock()
                silver_before = self.store.state.wallets['bound_silver']
                draft = deepcopy(self.store.state)
                draft.wallets['bound_silver'] = rule['wallet_capacity_checks'][0]['maximum'] - 1
                self.store._commit(draft)
                snapshot = self.store.path.read_bytes()
                slot = next(i.position for i in self.store.state.items if i.template_id == gift)
                refused = self.session.handle_request(0x3e80, gifts.request(seq+5, slot, self.actor, batch=1))
                self.assertLess(gifts.error(refused), 0)
                self.assertEqual(self.store.path.read_bytes(), snapshot)
                draft = deepcopy(self.store.state)
                draft.wallets['bound_silver'] = silver_before
                self.store._commit(draft)

                consumed = 0
                seq += 10
                for threshold, drop, reward in targets:
                    while consumed < threshold-1:
                        batch = min(99, threshold-1-consumed)
                        self.open(seq, gift, batch)
                        seq += 1
                        consumed += batch
                    self.assertEqual(self.store.state.gift_pity[str(drop)], [threshold-1, 0])
                    self.assertEqual(saved_stock()[reward], base_stock[reward])
                    self.enter()
                    self.session.gifts.randbelow = lambda total: 45 if total == 100 else self.fail('guaranteed draw sampled a random ticket')
                    raw, packets = self.open(seq, gift)
                    seq += 1
                    consumed += 1
                    self.assertIn(0x514f, [pity_wire.roles.op(packet) for packet in packets])
                    self.assertEqual(self.store.state.gift_pity[str(drop)], [0, 1])
                    self.assertEqual(saved_stock()[reward], base_stock[reward]+1)
                    durable = self.store.path.read_bytes()
                    self.assertEqual(gifts.error(self.session.handle_request(0x3e80, raw)), 0)
                    self.assertEqual(self.store.path.read_bytes(), durable)
                    self.session.gifts.randbelow = lambda total: 45 if total == 100 else empty_ticket
                if consumed < quantity:
                    self.open(seq, gift, quantity-consumed)
                    seq += 1
                if gift == DRAGON:
                    self.assertEqual(self.store.state.gift_pity['10839'], [0, 1])
                self.assertEqual(saved_stock()[gift], 0)
                self.assertEqual(self.store.state.wallets['bound_silver']-silver_before, SEASONAL_BOXES[gift].silver*quantity)
                for tid, n in SEASONAL_BOXES[gift].fixed:
                    self.assertEqual(saved_stock()[tid]-base_stock[tid], n*quantity)
                if gift == BAMBOO:
                    self.assertEqual(saved_stock()[1801638]-base_stock[1801638], 2*quantity)
                if gift in (BAMBOO, SWALLOW, DRAGON):
                    shop, shelf, coin = {BAMBOO:(4295,16502,1801638), SWALLOW:(4313,17110,1801684),
                                         DRAGON:(4348,19931,2491201)}[gift]
                    coins_before = saved_stock()[coin]
                    self.assertGreater(coins_before, 0)
                    market_call(struct.pack('>BQI', 1, 0, shop))
                    seq += 1
                    self.assertEqual(market.error(market_call(struct.pack('>BQIiI', 2, 0, shop, shelf, 1))), 0)
                    self.assertEqual(saved_stock()[coin], coins_before-1)
                    before = self.store.state.wallets['bound_silver']
                    self.open(seq+1, 1801114)
                    self.assertEqual(self.store.state.wallets['bound_silver'], before+3000000)
                seq += 5

        self.assertEqual(saved_stock()[DRAGON_FORTUNE_BAG], 1)
        draft = deepcopy(self.store.state)
        self.store._deliver(draft, Offer('fixture.historical-dragon-bag', DRAGON_FORTUNE_BAG, 4, 'points', 0, 1), 1)
        self.store._commit(draft)
        self.session.active[2]._restore()
        tickets = iter((0, 54, 89, 97, 99))
        self.session.gifts.randbelow = lambda total: next(tickets)
        self.open(seq, DRAGON_FORTUNE_BAG, 5)
        self.assertEqual(saved_stock()[DRAGON_FORTUNE_BAG], 0)
        self.assertEqual({tid: saved_stock()[tid] for tid in fixture.VOUCHERS}, dict.fromkeys(fixture.VOUCHERS, 1))
        self.enter()
        previous = self.store.state.wallets['bound_points']
        for step, (voucher, amount) in enumerate(fixture.VOUCHERS.items(), 1):
            self.open(seq+step, voucher)
            previous += amount
            self.assertEqual(self.store.state.wallets['bound_points'], previous)
        seq += len(fixture.VOUCHERS)
        for step, (wrapper, fashion) in enumerate(((1801685,8105850), (1801686,8105851)), 1):
            self.open(seq+step, wrapper)
            self.assertEqual(saved_stock()[wrapper], 0)
            self.assertEqual(saved_stock()[fashion], 1)
        self.open(seq+3, 3000772)
        self.enter()
        self.assertIn(1077, self.store.state.fashion_tie_patterns)
        self.assertEqual(saved_stock()[3000772], 0)

    def test_four_seasonal_original_weights_bonus_order_and_reset(self):
        for tid in (BAMBOO, SWALLOW, DRAGON, AFFECTION):
            with self.subTest(gift=tid):
                rule = self.session.gifts.catalog['items'][str(tid)]
                for group_index, group in enumerate(rule['weighted_draws']):
                    cursor = 0
                    for choice in group['choices']:
                        for ticket in (cursor, cursor + choice['weight'] - 1):
                            tickets = [0] * len(rule['weighted_draws'])
                            tickets[group_index] = ticket
                            draw_tickets = iter(tickets)
                            _, results, _ = draw(rule, 1, {}, lambda _: next(draw_tickets))
                            self.assertEqual(results[group_index]['drop_id'], choice['drop_id'])
                            self.assertEqual(results[group_index]['control_id'], group['control_id'])
                        cursor += choice['weight']
                    self.assertEqual(cursor, group['total_weight'])
                counts = {}
                pool = rule['weighted_draws'][-1]
                ticket = next(i for i, choice in enumerate(pool['choices']) if choice['drop_id'] == SEASONAL_BOXES[tid].empty)
                empty_ticket = sum(choice['weight'] for choice in pool['choices'][:ticket])
                _, results, _ = draw(rule, 300, counts, lambda weight: 45 if weight == 100 else empty_ticket)
                results = [outcome for outcome in results if outcome['control_id'] == pool['control_id']]
                for drop, (limit, repeats) in rule['pity_rules'].items():
                    expected = list(range(limit, 301, limit)) if repeats else [limit]
                    self.assertEqual([i for i, row in enumerate(results, 1) if row['drop_id'] == drop], expected)

    def test_fifty_original_coin_shelves_charge_correct_items_and_preserve_permanent_limits(self):
        source = json.loads(SEASONAL_COIN_CATALOG.read_bytes())
        self.assertEqual(len(source['shelves']), 50)
        seq = 8000
        stamp = 1795120000

        def send(body):
            nonlocal seq
            seq += 1
            wire = struct.pack('>IIQQI', 28+len(body), 0x37de, seq, self.actor, 0x37de) + body
            return wire, self.session.handle_request(0x37de, wire)

        def order(shop, shelf, count=1):
            return send(struct.pack('>BQIiI', 2, 0, shop, shelf, count))

        for shop, coin in ((4295,1801638), (4313,1801684), (4348,2491201)):
            with self.subTest(shop=shop):
                self.store.wall_clock = lambda: stamp
                draft = deepcopy(self.store.state)
                draft.items = []
                self.store._deliver(draft, Offer(f'fixture.legacy-season-coin.{coin}', coin, 1500, 'points', 0, 1), 1)
                self.store._commit(draft)
                self.session.active[2]._restore()
                wallet = dict(self.store.state.wallets)
                ids = source['shops'][str(shop)]['shelf_ids']
                self.assertEqual([row.shelf_id for row in self.session.market.stocks(shop)], ids)
                _, opened = send(struct.pack('>BQI', 1, 0, shop))
                limits = limit_rows(opened)
                self.assertEqual({limits[sid][:2] for sid in ids}, {(0,0)})
                if shop == 4295:
                    saved = self.store.path.read_bytes()
                    self.session.market.role = dict(self.role, level=100)
                    _, rejected = order(shop, 16508)
                    self.assertNotEqual(market.error(rejected), 0)
                    self.assertIn(build_system_chat(YANNANFEI_LEVEL_NOTICE, server_time=stamp), rejected)
                    self.assertEqual(self.store.path.read_bytes(), saved)
                    self.session.market.role = self.role
                for sid in ids:
                    row = source['shelves'][str(sid)]
                    tid, quantity = row['item_id'], row['quantity_per_unit']
                    cost = row['costs'][0]['cost_param1']
                    before = pity_wire.stock(self.store.state)
                    raw, replies = order(shop, sid)
                    self.assertEqual(market.error(replies), 0, (sid, self.session.market.rejected.get(sid)))
                    after = pity_wire.stock(self.store.state)
                    self.assertEqual((after[coin], after[tid]), (before[coin]-cost, before[tid]+quantity))
                    self.assertTrue(all(item.flags == 1 for item in self.store.state.items if item.template_id == tid))
                    self.assertEqual(limit_rows(replies)[sid][:2], (1,0))
                    if sid == ids[0]:
                        saved = self.store.path.read_bytes()
                        self.assertEqual(market.error(self.session.handle_request(0x37de, raw)), 0)
                        self.assertEqual(self.store.path.read_bytes(), saved)
                self.assertEqual(self.store.state.wallets, wallet)
                first = ids[0]
                maximum = source['shelves'][str(first)]['source']['personal_limit']
                self.assertEqual(market.error(order(shop, first, maximum-1)[1]), 0)
                self.enter()
                stamp += 40 * 86400
                self.store.wall_clock = lambda: stamp
                _, packets = send(struct.pack('>BQI', 1, 0, shop))
                self.assertEqual(limit_rows(packets)[first][:2], (maximum,0))
                saved = self.store.path.read_bytes()
                self.assertNotEqual(market.error(order(shop, first)[1]), 0)
                self.assertEqual(self.store.path.read_bytes(), saved)

    def test_seasonal_sale_windows_old_inventory_and_fixed_payments(self):
        windows = json.loads((SOURCE/'sale_windows_20261112.json').read_bytes())['windows']
        wallet = dict(self.store.state.wallets)
        spring = windows['9893']
        self.store.wall_clock = lambda: spring['opens_at']-1
        saved = self.store.path.read_bytes()
        self.assertLess(self.buy(1001, [(9893, 1, 880, 0)]), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.store.wall_clock = lambda: spring['opens_at']
        self.assertEqual(self.buy(1002, [(9893, 150, 132000, 0)]), 0)
        self.store.wall_clock = lambda: spring['closes_at']
        saved = self.store.path.read_bytes()
        self.assertLess(self.buy(1003, [(9893, 1, 880, 0)]), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)

        peach = windows['9948']
        monday = datetime(2023, 3, 13, tzinfo=LOCAL_TIME)
        weeks = [peach['opens_at'], *((monday+timedelta(weeks=i)).timestamp() for i in range(3))]
        for index, (now, n) in enumerate(zip(weeks, (50, 50, 50, 30), strict=True), 1010):
            self.store.wall_clock = lambda: now
            self.assertEqual(self.buy(index, [(9948, n, n*880, 0)]), 0, self.case.events[-1:])
            if n == 50:
                saved = self.store.path.read_bytes()
                self.assertLess(self.buy(index+10, [(9948, 1, 880, 0)]), 0)
                self.assertEqual(self.store.path.read_bytes(), saved)
        self.store.wall_clock = lambda: peach['closes_at']
        self.assertLess(self.buy(1030, [(9948, 1, 880, 0)]), 0)
        self.assertEqual(self.store.state.wallets['points'], wallet['points']-290400)

        seq = 1035
        for source, count, drop, reward in ((SPRING, 150, 10479, 530000001), (PEACH, 180, 10531, 3000475)):
            rule = self.session.gifts.catalog['items'][str(source)]
            ceiling, = rule['wallet_capacity_checks']
            start_silver = self.store.state.wallets['bound_silver']
            proposed = deepcopy(self.store.state)
            proposed.wallets['bound_silver'] = ceiling['maximum']-1
            self.store._commit(proposed)
            item = next(i for i in self.store.state.items if i.template_id == source)
            self.session.gifts.randbelow = lambda n: n-1
            request = gifts.request(seq, item.position, self.actor)
            saved = self.store.path.read_bytes()
            self.assertLess(gifts.error(self.session.handle_request(0x3e80, request)), 0)
            self.assertEqual(self.store.path.read_bytes(), saved)
            self.assertNotIn(str(drop), self.store.state.gift_pity)
            proposed = deepcopy(self.store.state)
            proposed.wallets['bound_silver'] = start_silver
            self.store._commit(proposed)
            self.open(seq+1, source, 99)
            self.open(seq+2, source, count-100)
            self.assertEqual(self.store.state.gift_pity[str(drop)], [count-1, 0])
            self.assertEqual(pity_wire.stock(self.store.state)[reward], 0)
            self.enter()
            self.session.gifts.randbelow = lambda _: self.fail('guaranteed opening drew a random ticket')
            self.open(seq+3, source)
            self.assertEqual(self.store.state.gift_pity[str(drop)], [0, 1])
            self.assertEqual(self.store.state.wallets['bound_silver']-start_silver, 2000000*count)
            stock = pity_wire.stock(self.store.state)
            self.assertEqual(stock[source], 0)
            self.assertEqual(stock[reward], 1)
            for grant in rule['grants']:
                tid = grant['template_id']
                self.assertEqual(stock[tid], grant['count']*count)
                self.assertTrue(all(i.flags & 1 for i in self.store.state.items if i.template_id == tid))
            seq += 10
        self.open(seq, 3000475)
        self.enter()
        self.assertEqual(pity_wire.stock(self.store.state)[8103958], 1)
        self.assertEqual(self.store.state.wallets['bound_silver']-wallet['bound_silver'], 660000000)

    def test_affix_box_retired_checkout_and_old_stock(self):
        saved = self.store.path.read_bytes()
        self.assertLess(self.buy(1101, [(9827, 1, 1280, 0)]), 0)
        self.assertLess(self.buy(1102, [(9828, 1, 1480, 1)]), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        proposed = deepcopy(self.store.state)
        self.store._deliver(proposed, Offer('fixture.retired-affix-box', AFFIX_SUPPLY, 100, 'points', 0, 1), 1)
        self.store._commit(proposed)
        self.session.active[2]._restore()
        for opened in range(1, 100):
            ticket = {98: 4009, 99: 4800}.get(opened, 9)
            self.session.gifts.randbelow = lambda _: ticket
            self.open(1200+opened, AFFIX_SUPPLY)
        before = pity_wire.stock(self.store.state)
        self.assertEqual((before[1801608], before[530000001]), (104, 0))
        self.assertEqual(self.store.state.gift_pity['10396'], [99, 0])
        self.enter()
        self.session.gifts.randbelow = lambda _: self.fail('guaranteed opening drew a random ticket')
        self.open(1300, AFFIX_SUPPLY)
        self.assertEqual(self.store.state.gift_pity['10396'], [0, 1])
        self.assertEqual(pity_wire.stock(self.store.state)[530000001], 1)

    def test_original_weight_bounds_and_recurring_guarantees(self):
        for template, total, limit, drop in ((AFFIX_SUPPLY, 5000, 100, 10396),
                                              (SPRING, 100000, 150, 10479), (PEACH, 100000, 180, 10531)):
            rule = self.session.gifts.catalog['items'][str(template)]
            pool, = rule['weighted_draws']
            edge = 0
            for choice in pool['choices']:
                for ticket in (edge, edge+choice['weight']-1):
                    grants, results, wallets = draw(rule, 1, {}, lambda _: ticket)
                    self.assertEqual(results[0]['drop_id'], choice['drop_id'])
                    self.assertEqual(grants, [(g, 1) for g in [*rule['grants'], *choice['grants']]])
                    self.assertFalse(wallets)
                edge += choice['weight']
            self.assertEqual(edge, total)
            progress = {}
            _, results, _ = draw(rule, 2*limit+1, progress, lambda n: n-1)
            self.assertEqual([i for i,r in enumerate(results, 1) if r['drop_id'] == drop], [limit, 2*limit])
            self.assertEqual(progress[str(drop)], [1, 2])

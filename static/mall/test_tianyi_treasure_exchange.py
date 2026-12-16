"""Spend the original Tianyi treasure coin through its four attached shelves."""
from copy import deepcopy
from datetime import datetime
import unittest
from unittest.mock import patch

from mall_period_policy import LOCAL_TIME
from native_purchase_store import Offer
from static import test_campaign_coin_exchange as exchange
from static import test_huanyi_pity_gift as pity_wire
from static import test_native_market as market
from static import test_sisi_niuyin_gifts as fixture


SHOP, COIN, FEATHER = 4215, 1801598, 1801119


class TianyiTreasureExchangeTests(unittest.TestCase):
    setUp = fixture.SisiNiuyinTests.setUp
    enter = fixture.SisiNiuyinTests.enter
    open = fixture.SisiNiuyinTests.open

    def test_four_original_shelves_from_earned_coin_and_limit_boundaries(self):
        reset = int(datetime(2026, 12, 1, 0, 1, tzinfo=LOCAL_TIME).timestamp())
        self.store.wall_clock = lambda: reset-1
        start_wallets = dict(self.store.state.wallets)

        def transact(seq, shelf, count=1):
            raw = exchange.request(self.actor, 2, SHOP, shelf=shelf, count=count, sequence=seq)
            return self.session.handle_request(0x37de, raw)

        replies = self.session.handle_request(0x37de, exchange.request(self.actor, 1, SHOP))
        limits = exchange.personal_limits(replies)
        self.assertEqual(limits[16349], (0, 0, 0, 0))
        self.assertEqual(limits[16352], (0, reset, 0, 0))
        saved = self.store.path.read_bytes()
        self.assertLess(market.error(transact(3000, 16349)), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        proposed = deepcopy(self.store.state)
        self.store._deliver(proposed, Offer('fixture.tianyi_treasure_feathers', FEATHER, 160, 'points', 0, 1), 1)
        self.store._commit(proposed)
        self.session.active[2]._restore()
        self.assertEqual(market.error(transact(3001, 16348, 5)), 0)
        self.assertEqual((pity_wire.stock(self.store.state)[FEATHER], pity_wire.stock(self.store.state)[COIN]), (0, 5))

        for seq, (shelf, item) in enumerate(((16349, 180934), (16350, 1801599), (16351, 1801600), (16352, 1801601)), 3010):
            before = pity_wire.stock(self.store.state)
            if shelf == 16352:
                saved = self.store.path.read_bytes()
                with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated treasure write failure')):
                    with self.assertRaisesRegex(OSError, 'isolated treasure write failure'):
                        transact(seq, shelf)
                self.assertEqual(self.store.path.read_bytes(), saved)
            self.assertEqual(market.error(transact(seq, shelf)), 0)
            after = pity_wire.stock(self.store.state)
            self.assertEqual((before[COIN]-after[COIN], after[item]-before[item]), (1, 1))
            self.assertTrue(next(i for i in self.store.state.items if i.template_id == item).flags & 1)
            saved = self.store.path.read_bytes()
            self.assertEqual(market.error(transact(seq, shelf)), 0)
            self.assertEqual(self.store.path.read_bytes(), saved)
        for seq, (wrapper, item, amount) in enumerate(((1801599, 2490908, 6), (1801600, 1801584, 25),
                                                       (1801601, 3000392, 20)), 3020):
            self.open(seq, wrapper)
            stock = pity_wire.stock(self.store.state)
            self.assertEqual((stock[wrapper], stock[item]), (0, amount))
            self.assertTrue(next(i for i in self.store.state.items if i.template_id == item).flags & 1)
        self.assertEqual(pity_wire.stock(self.store.state)[COIN], 1)

        proposed = deepcopy(self.store.state)
        self.store._deliver(proposed, Offer('fixture.tianyi_treasure_coin', COIN, 38, 'points', 0, 1), 1)
        self.store._commit(proposed)
        self.session.active[2]._restore()
        permanent = transact(3030, 16349, 34)
        self.assertEqual(market.error(permanent), 0)
        self.assertEqual(exchange.personal_limits(permanent)[16349], (35, 0, 0, 0))
        monthly = transact(3031, 16352, 2)
        self.assertEqual(market.error(monthly), 0)
        self.assertEqual(exchange.personal_limits(monthly)[16352], (3, reset, 0, 0))
        saved = self.store.path.read_bytes()
        self.assertLess(market.error(transact(3032, 16349)), 0)
        self.assertLess(market.error(transact(3033, 16352)), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.enter()
        self.store.wall_clock = lambda: reset
        self.session.handle_request(0x37de, exchange.request(self.actor, 1, SHOP))
        self.assertLess(market.error(transact(3034, 16349)), 0)
        monthly = transact(3035, 16352)
        self.assertEqual(market.error(monthly), 0)
        self.assertEqual(exchange.personal_limits(monthly)[16352][0], 1)
        self.assertEqual(pity_wire.stock(self.store.state)[180934], 35)
        self.assertEqual(pity_wire.stock(self.store.state)[COIN], 2)
        self.assertEqual(self.store.state.wallets, start_wallets)

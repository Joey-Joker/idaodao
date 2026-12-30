"""Purchase, open and recycle the three original tie-dye gift boxes."""
from copy import deepcopy
import struct
import unittest
from unittest.mock import patch

from gift_pity_rules import QUERY, draw
from native_purchase_store import Offer
from static import test_career_session_integration as roles
from static import test_huanyi_pity_gift as pity_wire
from static import test_native_gifts as gifts
from static import test_sisi_niuyin_gifts as fixture
from static.mall.emulate_empty_actor import CPU


CASES = {
    2220405: ((9811, 9813), 880, 1, (150, 180, 220, 260), (3000407, 3000406, 3000408, 3000412)),
    3000445: ((9878, 9879), 780, 99, (100, 140, 180, 220, 260), (3000440, 3000439, 3000441, 3000438, 3000437)),
    2491486: ((10980, 10981), 880, 999, (150, 180, 210, 240, 270), (3000764, 3000762, 3000763, 3000765, 3000761)),
}
THREAD = 3000414


class TieDyeGiftTests(unittest.TestCase):
    setUp = fixture.SisiNiuyinTests.setUp
    enter = fixture.SisiNiuyinTests.enter
    buy = fixture.SisiNiuyinTests.buy
    open = fixture.SisiNiuyinTests.open

    def count(self, template):
        return pity_wire.stock(self.store.state)[template]

    def test_purchases_open_all_fourteen_guarantees_and_sell_the_patterns(self):
        quantity = sum(case[3][-1] for case in CASES.values())
        start = dict(self.store.state.wallets)
        lines = []
        for products, price, _, deadlines, _ in CASES.values():
            n = deadlines[-1]
            lines.extend(((products[0], 130, 130 * price, 0), (products[1], n-130, (n-130)*price, 1)))
        self.assertEqual(self.buy(300, lines), 0, self.case.events[-1:])
        self.assertEqual(start['points']-self.store.state.wallets['points'], sum(line[2] for line in lines[::2]))
        self.assertEqual(start['bound_points']-self.store.state.wallets['bound_points'], sum(line[2] for line in lines[1::2]))
        self.assertEqual(sum(self.count(template) for template in CASES), quantity)
        self.assertEqual(self.count(THREAD), 0)
        seq = 400
        for template, (_, _, maximum, deadlines, patterns) in CASES.items():
            rule = self.session.gifts.catalog['items'][str(template)]
            progress_ids = list(rule['pity_rules'])
            self.session.gifts.randbelow = lambda total: total-1
            first = next(i for i in self.store.state.items if i.template_id == template)
            invalid = gifts.request(seq, first.position, self.actor, batch=maximum+1)
            saved = self.store.path.read_bytes()
            self.assertLess(gifts.error(self.session.handle_request(0x3e80, invalid)), 0)
            self.assertEqual(self.store.path.read_bytes(), saved)
            opened = 0
            for deadline, pattern, key in zip(deadlines, patterns, progress_ids, strict=True):
                while opened < deadline-1:
                    amount = min(maximum, deadline-1-opened)
                    seq += 1
                    self.open(seq, template, amount)
                    opened += amount
                self.assertEqual(self.count(pattern), 0)
                self.assertEqual(self.store.state.gift_pity[str(key)], [deadline-1, 0])
                self.enter()
                self.session.gifts.randbelow = lambda _: self.fail('guaranteed opening drew a random ticket')
                first = next(i for i in self.store.state.items if i.template_id == template)
                seq += 1
                request = gifts.request(seq, first.position, self.actor, batch=1)
                saved = self.store.path.read_bytes()
                with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated box write failure')):
                    io_failed = self.session.handle_request(0x3e80, request)
                    self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
                    self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
                self.assertEqual(self.store.path.read_bytes(), saved)
                request, packets = self.open(seq, template)
                self.assertEqual(self.count(pattern), 1)
                self.assertTrue(next(i for i in self.store.state.items if i.template_id == pattern).flags & 1)
                self.assertEqual(self.store.state.gift_pity[str(key)], [0, 1])
                saved = self.store.path.read_bytes()
                self.assertEqual(gifts.error(self.session.handle_request(0x3e80, request)), 0)
                self.assertEqual(self.store.path.read_bytes(), saved)
                sync = pity_wire.progress(packets)
                self.assertEqual(pity_wire.progress(self.session.handle_request(QUERY, pity_wire.query(self.actor, 1))), sync)
                self.assertEqual(CPU(sync).run(0x3c579d0), (0, len(sync)))
                self.session.gifts.randbelow = lambda total: total-1
                opened += 1
            self.assertEqual(self.count(template), 0)
        self.assertEqual(self.count(THREAD), quantity)

        vendor = self.session.npc_shops
        npc = 0x2000000000123

        def request(seq, body):
            return struct.pack('>IIIIQI', 28+len(body), 0x37de, 0, seq, self.actor, 0x37de) + body

        def sale(raw):
            return next(p for p in self.session.handle_request(0x37de, raw) if roles.op(p) == 0x37dd and p[12] == 3)

        with patch.object(vendor.world, 'interaction_point',
                          side_effect=lambda actor: {'template_id': 10108085} if actor == npc else None):
            panel = request(seq+1, struct.pack('>BQI', 1, npc, 3023))
            self.assertEqual(struct.unpack_from('>i', self.session.handle_request(0x37de, panel)[0], 25), (0,))
            for seq, template in enumerate((t for row in CASES.values() for t in row[-1]), seq+2):
                item = next(i for i in self.store.state.items if i.template_id == template)
                raw = request(seq, struct.pack('>BQIIB', 3, npc, 2, item.position, 0))
                reply = sale(raw)
                self.assertEqual(struct.unpack_from('>i', reply, 29), (0,))
                self.assertEqual(CPU(reply[13:]).run(0x3a64c10), (0, len(reply)-13))
                self.assertEqual(self.count(template), 0)
                saved = self.store.path.read_bytes()
                self.assertEqual(sale(raw), reply)
                self.assertEqual(self.store.path.read_bytes(), saved)
        self.enter()
        self.assertEqual(self.count(THREAD), quantity+61)
        self.assertEqual(len(self.store.state.gift_pity), 14)

    def test_weight_boundaries_naturally_won_patterns_and_999_batch(self):
        for template in CASES:
            rule = self.session.gifts.catalog['items'][str(template)]
            pool, = rule['weighted_draws']
            edge = 0
            for choice in pool['choices']:
                for ticket in (edge, edge+choice['weight']-1):
                    progress = {}
                    granted, draws, wallets = draw(rule, 1, progress, lambda _: ticket)
                    self.assertEqual(draws[0]['drop_id'], choice['drop_id'])
                    self.assertEqual([(g['template_id'], n) for g, n in granted],
                                     [(THREAD, 1), *((g['template_id'], 1) for g in choice['grants'])])
                    self.assertFalse(wallets)
                    if str(choice['drop_id']) in progress:
                        self.assertEqual(progress[str(choice['drop_id'])], [0, 1])
                        _, draws, _ = draw(rule, 300, progress, lambda n: n-1)
                        self.assertNotIn(choice['drop_id'], (entry['drop_id'] for entry in draws))
                edge += choice['weight']
            self.assertEqual(edge, pool['total_weight'])

        template = 2491486
        proposed = deepcopy(self.store.state)
        self.store._deliver(proposed, Offer('fixture.tie-dye.stock', template, 1000, 'points', 0, 1), 1)
        self.store._commit(proposed)
        self.session.active[2]._restore()
        self.session.gifts.randbelow = lambda _: 0
        item = next(i for i in self.store.state.items if i.template_id == template)
        saved = self.store.path.read_bytes()
        too_many = gifts.request(901, item.position, self.actor, batch=1000)
        self.assertLess(gifts.error(self.session.handle_request(0x3e80, too_many)), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.open(902, template, 999)
        self.assertEqual(self.count(template), 1)
        self.assertEqual(self.count(THREAD), 1993)  # 999 fixed and 994 random, with five guaranteed patterns.
        self.assertTrue(all(self.count(pattern) == 1 for pattern in CASES[template][-1]))

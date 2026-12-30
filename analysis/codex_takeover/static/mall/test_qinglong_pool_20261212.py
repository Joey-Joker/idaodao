"""临时角色经选池、扣令、领奖和兑换请求产生真实的分期记录。"""
from collections import Counter
from copy import deepcopy
import struct
import unittest
from unittest.mock import patch

import native_qinglong_milestones as rules
import native_qinglong_pool as pool
import qinglong_activity_protocol as activity
import qinglong_pool_wire as wire
from static.mall import test_qinglong_fill_20261208 as fills
from static.mall import test_qinglong_exchange_20261212 as exchanges
from static.test_career_session_integration import op
from static.test_native_mall import request as checkout


def selection(cfg):
    return [key for grade in '1234' for key in
            [int(k) for k, (c, g, _) in rules.exchange_catalog().items() if (c, g) == (cfg, grade)][:3]]


def packet(actor, mid, seq, rows=()):
    body = struct.pack(f'>i{len(rows)}I', len(rows), *rows)
    return struct.pack('>IIQQI', 28+len(body), mid, seq, actor, mid)+body


class QinglongPools(unittest.TestCase):
    setUp = fills.QinglongFillTests.setUp
    counts = fills.QinglongFillTests.counts
    tickets = fills.QinglongFillTests.tickets
    claim = exchanges.QinglongExchangeTests.claim
    exchange = exchanges.QinglongExchangeTests.exchange

    def perform(self, mid, seq, rows=(), error=0):
        raw = packet(self.mall.actor, mid, seq, rows)
        packets = self.session.handle_request(mid, raw)
        result, = [p for p in packets if op(p) == mid+1]
        self.assertEqual(struct.unpack_from('>i', result, 12)[0], error, self.case.events[-2:])
        return result

    def active(self):
        return self.store.state.identity['activities'][rules.KEY]

    def relog(self):
        self.session = self.case.fresh()
        self.case.login(self.session)
        self.case.select(self.session, self.role)
        self.mall = self.session.active[2]
        self.store = self.mall.store
        self.store.wall_clock = lambda: self.now

    def test_full_pools_earned_milestones_and_all_cards_in_seven_periods(self):
        draft = deepcopy(self.store.state)
        draft.wallets['points'] = 3000000
        self.store._commit(draft)
        self.mall._restore()
        earned = 0
        for cfg in range(1, 8):
            rewards = [(k, v) for k, v in rules.request_catalog().items() if v['cfg'] == cfg]
            start = 100*cfg
            self.assertEqual(self.claim(rewards[0][0], start), (-120008, 0))
            expected = self.counts()
            order = checkout([(11491, 710, 355000, 0)], tick=start+60, actor=self.mall.actor)
            for _ in range(2):
                replies = self.session.handle_request(0x3a6b, order)
                reply, = [p for p in replies if op(p) == 0x3a6c]
                self.assertEqual(struct.unpack_from('>i', reply, 12)[0], 0, self.case.events[-2:])
                self.assertEqual(self.store.state.wallets['points'], 3000000-355000*cfg)
            expected[1002385, 1] += 710
            expected[1001913, 1] += 710
            self.assertEqual(self.counts(), expected)
            rows = selection(cfg)
            self.perform(wire.SELECT_REQUEST, start+1, rows)
            drawn = set()
            bonus = consumed = 0
            for index, rule in enumerate(pool.rounds()):
                result = self.perform(wire.SPIN_REQUEST, start+2+index)
                hit, tid, amount = struct.unpack_from('>III', result, 16)
                self.assertIn(hit, set(rows)-drawn)
                drawn.add(hit)
                if amount:
                    bonus += 1
                    self.assertEqual(tid, 1002385)
                    self.assertIn(amount, rule['bonus'])
                else:
                    self.assertEqual(tid, 0)
                if index == 0:
                    self.assertEqual(amount, 1)
                if index == 11:
                    self.assertEqual(amount, 0)
                consumed += rule['cost']
                expected[1002385, 1] += amount-rule['cost']
                offer = rules.exchange_catalog()[str(hit)][2]
                expected[offer.template_id, offer.flags] += offer.pack_count
                self.assertEqual(self.counts(), expected)
                self.assertEqual(self.active()['progress'], consumed)
                self.assertEqual(self.active()['bonus_count'], bonus)
                self.assertEqual(self.active()['draws']['1'], dict.fromkeys(map(str, drawn), False))
            self.assertEqual((consumed, bonus, len(drawn)), (710, 4, 12))
            saved = self.store.path.read_bytes()
            self.perform(wire.SPIN_REQUEST, start+14, error=-120008)
            self.assertEqual(self.store.path.read_bytes(), saved)
            for j, (request_id, row) in enumerate(rewards):
                self.assertEqual(self.claim(request_id, start+20+j), (0, 1))
                for tid, count, flags in row['items']:
                    expected[tid, flags] += count
                kind = str(row['card_type'])
                key = next(str(i) for i in rows if rules.exchange_catalog()[str(i)][1] == kind
                           and not self.active()['draws']['1'][str(i)])
                offer = rules.exchange_catalog()[key][2]
                raw = exchanges.QinglongExchangeTests.request(self, row=int(key), sequence=start+30+j)
                self.exchange(raw, 0)
                expected[offer.template_id, offer.flags] += offer.pack_count
                self.assertEqual(self.counts(), expected)
                self.assertEqual(self.active()['cards'][kind], 0)
                self.assertIs(self.active()['draws']['1'][key], True)
                earned += 1
        self.assertEqual(earned, 33)
        ledger = deepcopy(self.active())
        self.assertEqual(len(ledger['periods']), 7)
        self.relog()
        self.assertEqual(self.active(), ledger)
        self.assertEqual(self.counts(), expected)
        saved = self.store.path.read_bytes()
        self.exchange(raw, 0)
        self.perform(wire.SPIN_REQUEST, 713)
        self.perform(wire.SPIN_REQUEST, 113, error=-120008)
        self.assertEqual(saved, self.store.path.read_bytes())

    def test_closed_and_wrong_price_mixed_carts_leave_wallet_unchanged(self):
        saved = self.store.path.read_bytes()
        for rows in ([(11491, 2, 500, 0)], [(11491, 1, 500, 1)]):
            replies = self.session.handle_request(0x3a6b, checkout(rows, tick=60, actor=self.mall.actor))
            reply, = [p for p in replies if op(p) == 0x3a6c]
            self.assertNotEqual(struct.unpack_from('>i', reply, 12)[0], 0)
            self.assertEqual(self.store.path.read_bytes(), saved)
        draft = deepcopy(self.store.state)
        expired = rules.local_context(7, self.now-1)
        expired.update(period='expired', ends=self.now)
        draft.identity['activities'][rules.KEY] = expired
        self.store._commit(draft)
        self.mall._restore()
        saved = self.store.path.read_bytes()
        rows = [(312, 1, 8000, 0), (11491, 1, 500, 0)]
        for order in (rows, rows[::-1]):
            replies = self.session.handle_request(0x3a6b, checkout(order, tick=61, actor=self.mall.actor))
            reply, = [p for p in replies if op(p) == 0x3a6c]
            self.assertEqual(struct.unpack_from('>i', reply, 12)[0], -68520)
            self.assertEqual(self.store.path.read_bytes(), saved)

    def test_reset_preserves_old_wins_and_limits_new_pools_and_replays(self):
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        def status():
            query = packet(0, activity.STATUS_REQUEST, 450)
            saved = self.store.path.read_bytes()
            reply, = self.session.handle_request(activity.STATUS_REQUEST, query)
            self.assertEqual(saved, self.store.path.read_bytes())
            cpu = CPU(reply[8:])
            self.assertEqual(cpu.run(0x3cc80f0), (0, len(reply)-8))
            return cpu.bytes(OUTPUT+4, 0x81d)

        self.assertEqual(struct.unpack_from('<iii', status(), 0x811), (7, 1, 0x7fffffff))
        self.tickets(10)
        rows = selection(7)
        self.perform(wire.SELECT_REQUEST, 10, rows)
        with patch.object(pool, 'randbelow', return_value=0):
            for seq in (11, 12, 13):
                self.perform(wire.SPIN_REQUEST, seq)
        self.assertEqual(self.claim(701, 14), (0, 1))
        history = deepcopy(self.active()['draws']['1'])
        for number in range(2, 7):
            seq = 20*number
            self.perform(wire.RESET_REQUEST, seq)
            self.assertEqual((self.active()['pool'], self.active()['selected'], self.active()['bonus_count']),
                             (number, [], 0))
            saved = self.store.path.read_bytes()
            self.perform(wire.RESET_REQUEST, seq)
            self.perform(wire.RESET_REQUEST, seq+1, error=-120008)
            self.perform(wire.SPIN_REQUEST, 11, error=-120008)
            self.assertEqual(saved, self.store.path.read_bytes())
            self.perform(wire.SELECT_REQUEST, seq+2, rows)
            self.tickets(1)
            self.perform(wire.SPIN_REQUEST, seq+3)
            self.assertEqual(self.active()['bonus_count'], 1)
        self.assertEqual(self.active()['progress'], 15)
        self.assertEqual(self.active()['draws']['1'], history)
        self.assertEqual(self.active()['cards']['1'], 1)
        self.perform(wire.RESET_REQUEST, 155, error=-120008)
        self.assertEqual(self.active()['pool'], 6)
        self.assertEqual(struct.unpack_from('<iBB', status(), 0x621), (rows[0], 1, 0))
        request = exchanges.QinglongExchangeTests.request(self, row=rows[0], sequence=156)
        self.exchange(request, 0)
        ledger = deepcopy(self.active())
        self.assertEqual(self.claim(1002379, 157), (-120008, 0))
        self.assertNotIn('past_selections', self.active())
        ledger['periods']['1'] = rules.local_context(1, self.now)
        self.assertEqual(self.claim(702, 158), (-120008, 0))
        self.assertEqual(self.active(), ledger)
        self.relog()
        data = status()
        self.assertEqual(struct.unpack_from('<iBB', data, 0x621), (rows[0], 1, 1))
        self.assertEqual(struct.unpack_from('<ii', data, 0x615), (1, 5))
        self.assertEqual(struct.unpack_from('<ii', data, 0x20), (1, 0))
        self.assertEqual(self.active(), ledger)

    def test_invalid_selection_ticket_shortage_save_failure_and_cold_retry(self):
        saved = self.store.path.read_bytes()
        rows = selection(7)
        for bad in (rows[:-1], rows[:-1]+[rows[0]], rows[:-1]+[1], rows[:-1]+[368]):
            self.perform(wire.SELECT_REQUEST, 5, bad, error=-120008)
        self.perform(wire.SPIN_REQUEST, 6, error=-120008)
        self.perform(wire.RESET_REQUEST, 7, error=-120008)
        self.assertEqual(saved, self.store.path.read_bytes())
        self.perform(wire.SELECT_REQUEST, 10, rows)
        saved = self.store.path.read_bytes()
        self.perform(wire.SELECT_REQUEST, 10, rows)
        self.perform(wire.SELECT_REQUEST, 11, rows, error=-120008)
        self.perform(wire.SPIN_REQUEST, 12, error=-120008)
        self.assertEqual(saved, self.store.path.read_bytes())
        self.tickets(1)
        saved = self.store.path.read_bytes()
        state = deepcopy(self.store.state)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated')):
            self.perform(wire.SPIN_REQUEST, 12, error=-120008)
        with patch.object(self.mall, 'snapshot_packets', side_effect=ValueError('isolated')):
            self.perform(wire.SPIN_REQUEST, 12, error=-120008)
        with patch.object(pool, 'remaining_receipt_capacity', return_value=0):
            self.perform(wire.SPIN_REQUEST, 12, error=-120008)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.store.state, state)
        reply = self.perform(wire.SPIN_REQUEST, 12)
        self.assertEqual(self.active()['progress'], 1)
        self.assertEqual(self.counts()[1002385, 1], 1)
        self.relog()
        saved = self.store.path.read_bytes()
        with patch.object(pool, 'randbelow', side_effect=AssertionError('replay rerolled')):
            self.assertEqual(self.perform(wire.SPIN_REQUEST, 12), reply)
        self.perform(wire.SPIN_REQUEST, 13, error=-120008)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_draw_at_milestone_cap_and_bonus_delivery_failure(self):
        self.tickets(1201)
        f = fills.QinglongFillTests
        request = f.request(self, 1200)
        self.assertEqual(f.result(self, f.send(self, request)), (0, 1200))
        self.perform(wire.SELECT_REQUEST, 201, selection(7))
        saved = self.store.path.read_bytes()
        before = deepcopy(self.store.state)
        deliver = self.store._deliver
        def full_on_bonus(draft, offer, quantity):
            if offer.template_id == 1002385:
                raise ValueError('模拟返令时背包已满')
            return deliver(draft, offer, quantity)
        with patch.object(self.store, '_deliver', side_effect=full_on_bonus):
            self.perform(wire.SPIN_REQUEST, 202, error=-120008)
        self.assertEqual(saved, self.store.path.read_bytes())
        self.assertEqual(before, self.store.state)
        self.perform(wire.SPIN_REQUEST, 202)
        self.assertEqual(self.active()['progress'], 1200)
        self.assertEqual(self.active()['bonus_count'], 1)

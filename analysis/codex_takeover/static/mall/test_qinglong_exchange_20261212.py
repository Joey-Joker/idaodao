"""用临时角色和隔离的中奖记录核验青龙暴击卡兑换。"""
from collections import Counter
from copy import deepcopy
import struct
import unittest
from unittest.mock import patch

import native_qinglong_milestones as rules
import qinglong_activity_protocol as wire
from static.mall import test_qinglong_milestones_20261208 as fixtures
from static.test_career_session_integration import op


class QinglongExchangeTests(unittest.TestCase):
    setUp = fixtures.QinglongMilestoneTests.setUp
    context = fixtures.QinglongMilestoneTests.context
    counts = fixtures.QinglongMilestoneTests.counts

    def wins(self):
        self.context()
        draft = deepcopy(self.store.state)
        selected = [365, 366, 367, 351, 352, 353, 335, 336, 337, 323, 324, 325]
        draft.identity['activities'][rules.KEY].update(
            pool=2, bonus_count=1, selected=selected, past_selections=[selected[:]],
            draws={'1': {'351': False}, '2': {'351': False}})
        self.store._commit(draft)
        self.mall._restore()

    def claim(self, progress, sequence):
        request = fixtures.QinglongMilestoneTests.request(self, progress, sequence=sequence)
        reply = self.session.handle_request(wire.PROGRESS_REQUEST, request)
        return fixtures.QinglongMilestoneTests.result(self, reply)

    def request(self, row=351, pool=1, sequence=700):
        return struct.pack('>IIQQIii', 36, wire.EXCHANGE_REQUEST, sequence, self.mall.actor,
                           wire.EXCHANGE_REQUEST, row, pool)

    def exchange(self, request, expected):
        packets = self.session.handle_request(wire.EXCHANGE_REQUEST, request)
        response, = [p for p in packets if op(p) == wire.EXCHANGE_REPLY]
        self.assertEqual(struct.unpack('>i', response[12:]), (expected,))
        if expected:
            self.assertEqual(packets, [response])
        return packets

    def test_two_won_pools_charge_one_card_each_and_replay_after_relogin(self):
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        self.wins()
        self.assertEqual(self.claim(702, 1), (0, 1))
        self.assertEqual(self.claim(703, 2), (0, 1))
        before = self.counts()
        for pool, balance in ((2, 1), (1, 0)):
            request = self.request(pool=pool, sequence=pool+100)
            cpu = CPU(request[24:])
            self.assertEqual(cpu.run(0x3cc80f0), (0, 12))
            self.assertEqual((cpu.read(OUTPUT+4, 4), cpu.read(OUTPUT+8, 4)), (351, pool))
            packets = self.exchange(request, 0)
            for p in packets:
                if op(p) in (wire.EXITEM_SYNC, wire.EXCHANGE_REPLY):
                    self.assertEqual(CPU(p[8:]).run(0x3cc80f0), (0, len(p)-8))
            self.assertEqual([struct.unpack('>ii', p[12:]) for p in packets if op(p) == wire.EXITEM_SYNC],
                             [(2, balance)])
            context = self.store.state.identity['activities'][rules.KEY]
            self.assertEqual(context['cards']['2'], balance)
            self.assertIs(context['draws'][str(pool)]['351'], True)
            self.assertEqual(self.counts(), before + Counter({(3330807, 1): 60*(2-balance)}))
            saved = self.store.path.read_bytes()
            self.exchange(self.request(pool=pool, sequence=pool+200), -120008)
            self.assertEqual(self.store.path.read_bytes(), saved)
        self.session = self.case.fresh()
        self.case.login(self.session)
        self.case.select(self.session, self.role)
        self.mall = self.session.active[2]
        self.store = self.mall.store
        self.store.wall_clock = lambda: self.now
        saved = self.store.path.read_bytes()
        packets = self.exchange(self.request(pool=2, sequence=102), 0)
        self.assertIn(wire.exchange_count(2, 0), packets)
        self.assertNotIn(wire.exchange_count(2, 1), packets)
        self.assertEqual(self.counts(), before + Counter({(3330807, 1): 120}))
        self.assertEqual(saved, self.store.path.read_bytes())

    def test_missing_win_wrong_card_invalid_pool_and_time_never_charge(self):
        self.context()
        self.assertEqual(self.claim(702, 1), (0, 1))
        saved = self.store.path.read_bytes()
        self.exchange(self.request(), -120008)
        self.assertEqual(saved, self.store.path.read_bytes())
        self.wins()
        self.assertEqual(self.claim(701, 2), (0, 1))
        saved = self.store.path.read_bytes()
        self.exchange(self.request(), -120008)
        self.assertEqual(saved, self.store.path.read_bytes())
        self.assertEqual(self.claim(702, 3), (0, 1))
        saved = self.store.path.read_bytes()
        for row, pool in ((351, 0), (351, 3), (351, 7), (352, 1), (1, 1), (-1, 1)):
            self.exchange(self.request(row=row, pool=pool), -120008)
        self.now -= 1
        self.exchange(self.request(), -120008)
        self.now += 1001
        self.exchange(self.request(), -120008)
        self.assertEqual(saved, self.store.path.read_bytes())

    def test_switch_period_and_failed_save_preserve_eligibility(self):
        self.wins()
        self.assertEqual(self.claim(702, 1), (0, 1))
        self.assertEqual(self.claim(1002379, 2), (-120008, 0))
        active = self.store.state.identity['activities'][rules.KEY]
        self.assertNotIn('draws', active)
        self.exchange(self.request(), -120008)
        self.assertEqual(self.claim(701, 3), (0, 1))
        saved = self.store.path.read_bytes()
        state = deepcopy(self.store.state)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated')):
            self.exchange(self.request(), -120008)
        self.assertEqual(saved, self.store.path.read_bytes())
        self.assertEqual(state, self.store.state)
        self.exchange(self.request(), 0)
        self.assertEqual(self.claim(1002379, 4), (-120008, 0))
        self.assertEqual(self.claim(703, 5), (0, 1))
        self.exchange(self.request(sequence=701), -120008)
        self.exchange(self.request(pool=2), 0)

    def test_malformed_packet_owner_and_invalid_wins_are_rejected(self):
        self.wins()
        self.assertEqual(self.claim(702, 1), (0, 1))
        saved = self.store.path.read_bytes()
        good = self.request()
        for bad in (good[:-1], good+b'\0', good[:16]+struct.pack('>Q', self.mall.actor+1)+good[24:]):
            self.assertEqual(self.session.handle_request(wire.EXCHANGE_REQUEST, bad), [])
        self.assertEqual(self.case.fresh().handle_request(wire.EXCHANGE_REQUEST, good), [])
        for invalid in ({'0': {}}, {'7': {}}, {'1': {'351': 0}}, {'1': {'1': False}},
                        {'1': {str(i): False for i in range(351, 355)}}):
            draft = deepcopy(self.store.state)
            context = draft.identity['activities'][rules.KEY]
            context['draws'] = invalid
            rules._save_active_context(context)
            with self.assertRaisesRegex(ValueError, '青龙已抽中'):
                self.store._commit(draft)
        self.assertEqual(saved, self.store.path.read_bytes())

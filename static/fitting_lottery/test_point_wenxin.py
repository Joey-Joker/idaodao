"""Check special Wenxin draws and weekly rewards using temporary character saves."""
import copy
from datetime import datetime
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import family_drunk_mail_protocol as mail_wire
from mall_period_policy import LOCAL_TIME
from native_family_drunk_mail import FamilyDrunkMail
from native_fashion_encore import FashionEncore
from native_fitting_lottery import FittingLottery, POINT_WENXIN_WEIGHTS, market_draw_catalog
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from static.mall.emulate_empty_actor import CPU, OUTPUT
from test_transactions import ACTOR, NONCE, Mall, request


class PointWenxin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policies = MallCatalog().policies

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.now = datetime(2026, 11, 22, 23, 59, 59, tzinfo=LOCAL_TIME).timestamp()
        self.fixture('special')

    def fixture(self, name):
        self.path = self.root / f'{name}.json'
        self.store = PurchaseStore(
            self.path, ACTOR, self.policies, wall_clock=lambda: self.now,
            initial_items=[NormalItem(33350021, 100, 100, 0, flags=1)])
        self.mall = Mall(self.store)
        self.mall.role = {'level': 161}
        self.service = FittingLottery(
            self.mall, NONCE, lambda *args, **kwargs: None, clock=lambda: self.now,
            randbelow=lambda limit: 0)

    def draw(self, activity, config, sequence=1):
        packets = self.service.handle_request(0x68b2, request(0x68b2, (activity, config, 0), sequence))
        return next(packet for packet in packets if struct.unpack_from('>I', packet, 4)[0] == 0x68b3)

    def amount(self, tid, flags=0):
        return sum(item.count for item in self.store.state.items if item.template_id == tid and item.flags == flags)

    def test_all_groups_original_reward_binding_and_native_decoder(self):
        weights = POINT_WENXIN_WEIGHTS
        self.assertEqual(len(weights), 16)
        self.assertEqual(sum(weights[10:13]) * 10000, sum(weights) * 205)
        self.assertEqual(sum(weights[13:16]) * 10000, sum(weights) * 51)
        source = market_draw_catalog()
        count = 0
        for activity, config in ((20, 39), (24, 47), (30, 59)):
            self.fixture(f'activity-{activity}')
            for index, group_id in enumerate(source['configs'][str(config)]['nOutputGroupArray']):
                group = source['groups'][str(group_id)]
                reward_id = group['nRewardId']
                original = source['rewards'][str(reward_id)]
                tid, = original['nRewardParam1Array']
                amount, = original['nRewardParam2Array']
                self.assertEqual(original['nRewardParam3Array'], [0])
                before = self.amount(tid)
                self.service.randbelow = lambda limit: sum(weights[:index])
                count += 1
                reply = self.draw(activity, config, count)
                self.assertEqual(struct.unpack_from('>5i', reply, 12), (0, activity, config, 0, 1))
                self.assertEqual(struct.unpack_from('>i', reply, 32)[0], reward_id)
                self.assertEqual(struct.unpack_from('>i', reply, 44)[0], group_id)
                guid, = struct.unpack_from('>Q', reply, 60)
                item = next(item for item in self.store.state.items if item.guid == guid)
                self.assertEqual((type(item), item.template_id, item.flags), (NormalItem, tid, 0))
                self.assertEqual(self.amount(tid) - before, amount)
                cpu = CPU(reply[12:])
                self.assertEqual(cpu.run(0x3cb9ab0), (0, len(reply) - 12))
                self.assertEqual(cpu.read(OUTPUT + 48, 8), guid)
            self.assertEqual(self.amount(33350021, 1), 84)
            saved = self.path.read_bytes()
            self.assertEqual(self.draw(activity, config, count), reply)
            self.assertEqual(self.path.read_bytes(), saved)
            loaded = PurchaseStore(self.path, ACTOR, self.policies).state
            self.assertEqual(loaded.fitting_lottery, self.store.state.fitting_lottery)
        self.assertEqual(count, 48)

    def test_level_configurations_pity_and_week_limit(self):
        for seq, (activity, one, five, level) in enumerate(((20, 39, 40, 92), (24, 47, 48, 135), (30, 59, 60, 161)), 1):
            self.mall.role['level'] = level - 1
            self.assertLess(struct.unpack_from('>i', self.draw(activity, one, seq), 12)[0], 0)
            self.mall.role['level'] = level
            for config, outputs in ((one, 1), (five, 5)):
                reply = self.draw(activity, config, seq)
                self.assertEqual(struct.unpack_from('>5i', reply, 12), (0, activity, config, 0, outputs))
        pool = self.store.state.fitting_lottery['pools']['20']
        self.assertEqual(pool['weeks']['2026-11-16'], {'39': 1, '40': 5, '47': 1, '48': 5, '59': 1, '60': 5})
        pool['guarantee'][2:4] = [49, 199]
        for seq, quality in ((4, 3), (5, 2)):
            reply = self.draw(30, 59, seq)
            self.assertEqual(struct.unpack_from('>i', reply, 48)[0], quality)
            self.assertEqual(self.store.state.fitting_lottery['pools']['20']['guarantee'][quality], 0)
        pool = self.store.state.fitting_lottery['pools']['20']
        pool.update(count=9999, weeks={'2026-11-16': {'59': 9999}})
        before = copy.deepcopy(self.store.state)
        self.assertLess(struct.unpack_from('>i', self.draw(30, 60, 6), 12)[0], 0)
        self.assertEqual(self.store.state, before)
        self.assertEqual(struct.unpack_from('>i', self.draw(30, 59, 6), 12)[0], 0)
        self.assertLess(struct.unpack_from('>i', self.draw(30, 59, 7), 12)[0], 0)
        self.now += 1
        self.assertEqual(struct.unpack_from('>i', self.draw(30, 59, 8), 12)[0], 0)
        self.assertEqual(self.store.state.fitting_lottery['pools']['20']['weeks']['2026-11-23'], {'59': 1})

    def test_score_claim_rollover_and_mail_binding(self):
        self.store.state.fitting_lottery['pools']['20'] = dict(
            count=100, guarantee=[0]*5, groups={}, special=0, extra=0,
            weeks={'2026-11-16': {'39': 100}})
        encore = FashionEncore(self.mall, NONCE, lambda *args, **kwargs: None, lingshi=self.service)
        scores = encore.scores()
        cpu = CPU(scores[12:])
        self.assertEqual(cpu.run(0x3adb260), (0, len(scores) - 12))
        row = OUTPUT + 4 + 5 * 0xa8
        self.assertEqual((cpu.read(row, 8), cpu.read(row + 0xa0, 8)), (100, 40))

        def claim(stage, cycle=0):
            raw = struct.pack('>IIIIQIiiq', 44, 0x3fb, 0, 1, ACTOR, 0x3fb, 5, stage, cycle)
            ack, _ = encore.handle_request(0x3fb, raw)
            return struct.unpack_from('>iii', ack, 12)

        with patch.object(self.store, '_commit', side_effect=OSError('disk full')):
            self.assertLess(claim(1)[0], 0)
        self.assertEqual(claim(1), (0, 5, 1))
        self.assertEqual(claim(2), (0, 5, 2))
        self.assertEqual(claim(0, 60), (0, 5, 0))
        self.assertLess(claim(0, 100)[0], 0)
        self.assertLess(claim(1)[0], 0)
        self.assertEqual((self.amount(33350031), self.amount(33350021, 1)), (20, 101))
        self.now += 1
        self.assertEqual(self.service.score_record(5)[::3], (0, 40))
        row, = self.service.weekly_mail_rows(self.now, 365*86400)
        self.assertEqual(row['mail_template'], 10014)
        self.assertEqual(row['attachments'], ((33350021, 5), (33350031, 80)))
        self.assertEqual(row['attachment_flags'], {33350031: 0})
        mailbox = FamilyDrunkMail(SimpleNamespace(social=SimpleNamespace(gift_inbox=lambda now: [])),
                                  self.mall, {'name': '测试角色'}, lambda *args, **kwargs: None, lingshi=self.service)

        def mail(mid, body, reply_mid):
            raw = struct.pack('>IIIIQI', 28+len(body), mid, 0, 1, ACTOR, mid) + body
            return next(p for p in mailbox.handle_request(mid, raw) if struct.unpack_from('>I', p, 4)[0] == reply_mid)

        read = mail(mail_wire.READ_REQ, struct.pack('>iQQ', 0, 0, row['id']), mail_wire.READ_RSP)
        cpu = CPU(read[8:])
        self.assertEqual(cpu.run(0x3be7a00), (0, len(read) - 8))
        self.assertEqual(cpu.read(OUTPUT + 0x503, 1), 2)
        payload = struct.pack('>iQQi', 2, 0, row['id'], 2)
        for _ in range(2):
            ack = mail(mail_wire.CLAIM_REQ, payload, mail_wire.CLAIM_RSP)
            self.assertEqual(struct.unpack_from('>Qi', ack, 12), (row['id'], 0))
        self.assertEqual((self.amount(33350031), self.amount(33350021, 1)), (100, 106))
        self.assertEqual(self.amount(33350031, 1), 0)

    def test_full_bag_or_write_failure_keeps_ticket_and_counters(self):
        with patch.object(self.store, '_commit', side_effect=OSError('disk full')):
            self.assertLess(struct.unpack_from('>i', self.draw(20, 40), 12)[0], 0)
        self.assertEqual(self.amount(33350021, 1), 100)
        self.assertFalse(self.path.exists())
        state = self.store.state
        state.items.extend(NormalItem(33350103, 200+slot, 1, slot, flags=0) for slot in range(1, state.bag_slots))
        before = copy.deepcopy(state)
        self.assertLess(struct.unpack_from('>i', self.draw(20, 40), 12)[0], 0)
        self.assertEqual(self.store.state, before)
        self.assertFalse(self.path.exists())

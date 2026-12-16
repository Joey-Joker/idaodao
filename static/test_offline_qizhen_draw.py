"""奇珍活动15的真实临时存档、扣券、原生回包与重放。"""
import copy
import datetime
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent / 'fitting_lottery'))
import test_transactions as fixtures
from fitting_lottery_protocol import DRAW_REQ, DRAW_RSP, INFO_REQ, INFO_RSP
from mall_period_policy import LOCAL_TIME
from native_fitting_lottery import FittingLottery, qizhen_milestone_catalog
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore


class QizhenMall(fixtures.Mall):
    role = dict(level=150, career=5)


class OfflineQizhenDrawTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policies = MallCatalog().policies
        cls.source = qizhen_milestone_catalog()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'role.json'
        self.now = datetime.datetime(2026, 11, 28, 12, tzinfo=LOCAL_TIME).timestamp()
        self.events = []
        self.store = PurchaseStore(
            self.path, fixtures.ACTOR, self.policies,
            initial_items=[NormalItem(3000392, 100, 1000, 0, flags=1)],
            initial_wallets=dict(points=1000000, bound_points=1000000, score=0),
            wall_clock=lambda: self.now)
        self.store._commit(self.store.state)
        self.service = self.attach(self.store)

    def attach(self, store):
        return FittingLottery(
            QizhenMall(store), fixtures.NONCE,
            lambda kind, **fields: self.events.append((kind, fields)),
            clock=lambda: self.now, randbelow=lambda n: n - 1)

    def reload(self):
        return PurchaseStore(self.path, fixtures.ACTOR, self.policies,
                             wall_clock=lambda: self.now)

    def amount(self, template_id, store=None):
        store = self.store if store is None else store
        return sum(item.count for item in store.state.items
                   if item.template_id == template_id)

    def pool(self, store=None):
        store = self.store if store is None else store
        return store.state.fitting_lottery['pools']['15']

    def seed_pool(self, *, count=30, misses=0, guarantee=None, groups=None, daily=1):
        proposed = copy.deepcopy(self.store.state)
        proposed.fitting_lottery['pools']['15'] = dict(
            count=count, guarantee=[0] * 5 if guarantee is None else guarantee,
            groups={} if groups is None else groups, special=0, extra=0,
            offline_misses=misses, free=1, daily=daily,
            day=datetime.datetime.fromtimestamp(self.now, LOCAL_TIME).date().isoformat())
        self.store._commit(proposed)

    def draw_packet(self, replies):
        packets = [packet for packet in replies
                   if int.from_bytes(packet[4:8], 'big') == DRAW_RSP]
        self.assertEqual(len(packets), 1)
        return packets[0]

    def outputs(self, packet):
        error, activity, config, requested, count = struct.unpack_from('>5i', packet, 12)
        self.assertEqual((error, activity), (0, 15))
        rows, offset = [], 32
        for _ in range(count):
            reward, index, first, group, quality, total, kind = struct.unpack_from('>7i', packet, offset)
            offset += 28
            self.assertEqual(kind, 0)
            guid, = struct.unpack_from('>Q', packet, offset)
            offset += 8
            rows.append(dict(reward=reward, index=index, first=first, group=group,
                             quality=quality, total=total, guid=guid))
        self.assertEqual(offset, len(packet))
        return rows

    def spin(self, config=29, sequence=1, draw_num=0, activity=15, service=None):
        service = self.service if service is None else service
        request = fixtures.request(DRAW_REQ, (activity, config, draw_num), sequence)
        return self.draw_packet(service.handle_request(DRAW_REQ, request))

    def assert_rejected_without_change(self, config=29, sequence=1, draw_num=0, activity=15):
        before = copy.deepcopy(self.store.state)
        saved = self.path.read_bytes()
        rng = Mock(side_effect=AssertionError('rejected request consumed randomness'))
        self.service.randbelow = rng
        packet = self.spin(config, sequence, draw_num, activity)
        self.assertLess(struct.unpack_from('>i', packet, 12)[0], 0)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.reload().state.fitting_lottery, before.fitting_lottery)
        rng.assert_not_called()

    def test_original_activity_and_config_contract(self):
        activity = self.source['activities']['15']
        self.assertEqual((activity['nOneSSRId'], activity['nTenSSRId'], activity['nAnySSRId']), (29, 30, 0))
        single, ten = (self.source['configs'][key] for key in ('29', '30'))
        self.assertEqual((single['nPoolId'], ten['nPoolId']), (15, 15))
        self.assertEqual((single['nItemId'], ten['nItemId']), (3000392, 3000392))
        self.assertEqual((single['nItemNum'], ten['nItemNum']), (1, 10))
        self.assertEqual((single['nFreeDay'], single['nFreeNum'], ten['nFreeNum']), (1, 1, 0))
        self.assertEqual((single['nBonusReward'], ten['nBonusReward']), (0, 550))
        for config in (single, ten):
            self.assertEqual((config['nGuaranteeArray'], config['eQualityArray']), ([350], [3]))
            self.assertEqual((config['eLimitType'], config['nLimitNum']), (1, 5000))

    def test_free_first_paid_second_reload_and_exact_replay(self):
        first = self.spin()
        self.assertEqual(len(self.outputs(first)), 1)
        self.assertEqual(self.amount(3000392), 1000)
        self.assertEqual((self.pool()['count'], self.pool()['daily']), (1, 1))
        reloaded = self.reload()
        self.assertEqual(reloaded.state.fitting_lottery, self.store.state.fitting_lottery)
        self.service = self.attach(reloaded)
        self.store = reloaded
        self.service.randbelow = Mock(side_effect=AssertionError('replay redrew'))
        saved, state = self.path.read_bytes(), copy.deepcopy(self.store.state)
        self.assertEqual(self.spin(), first)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.store.state, state)
        self.service.randbelow = lambda n: n - 1
        second = self.spin(sequence=2)
        self.assertEqual(len(self.outputs(second)), 1)
        self.assertEqual(self.amount(3000392), 999)
        self.assertEqual((self.pool()['count'], self.pool()['daily']), (2, 2))
        self.assertEqual(self.reload().state.fitting_lottery, self.store.state.fitting_lottery)

    def test_cross_day_renews_free_draw_and_daily_counter_only(self):
        self.spin()
        self.spin(sequence=2)
        self.assertEqual(self.amount(3000392), 999)
        old_day = self.pool()['day']
        self.now += 86400
        self.spin(sequence=3)
        self.assertEqual(self.amount(3000392), 999)
        self.assertEqual((self.pool()['count'], self.pool()['daily']), (3, 1))
        self.assertNotEqual(self.pool()['day'], old_day)
        self.spin(sequence=4)
        self.assertEqual(self.amount(3000392), 998)
        self.assertEqual((self.pool()['count'], self.pool()['daily']), (4, 2))
        self.assertEqual(self.reload().state.fitting_lottery, self.store.state.fitting_lottery)

    def test_info_projects_persisted_daily_free_and_next_day_without_write(self):
        self.spin()
        self.store = self.reload()
        self.service = self.attach(self.store)
        saved, before = self.path.read_bytes(), copy.deepcopy(self.store.state)
        def projection():
            replies = self.service.handle_request(
                INFO_REQ, fixtures.request(INFO_REQ, (15,), sequence=100))
            packet, = [row for row in replies if int.from_bytes(row[4:8], 'big') == INFO_RSP]
            error, pools = struct.unpack_from('>ii', packet, 12)
            self.assertEqual((error, pools), (0, 1))
            offset = 20
            for _ in range(pools):
                offset += 32
                groups, = struct.unpack_from('>i', packet, offset)
                offset += 4 + 4 * groups
                records, = struct.unpack_from('>i', packet, offset)
                offset += 4 + 12 * records + 8
            count, = struct.unpack_from('>i', packet, offset)
            offset += 4
            records = {}
            for _ in range(count):
                row = struct.unpack_from('>IIHHHi', packet, offset)
                records[row[0]] = row
                offset += struct.calcsize('>IIHHHi')
            claims, = struct.unpack_from('>i', packet, offset)
            self.assertEqual(offset + 4 + 8 * claims, len(packet))
            return records
        rows = projection()
        self.assertEqual(set(rows), {29, 30})
        self.assertEqual(rows[29][2:], (1, 0, 0, 1))
        self.assertEqual(rows[30][2:], (1, 0, 0, 0))
        self.now += 86400
        rows = projection()
        self.assertEqual(rows[29][2:], (0, 0, 0, 0))
        self.assertEqual(rows[30][2:], (0, 0, 0, 0))
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.store.state, before)

    def test_ten_draw_debits_ten_grants_original_bonus_and_replays_once(self):
        packet = self.spin(config=30)
        rows = self.outputs(packet)
        main = [row for row in rows if row['group'] in self.source['configs']['30']['nOutputGroupArray']]
        bonus = [row for row in rows if row['reward'] == 550]
        self.assertEqual((len(main), len(bonus)), (10, 1))
        self.assertEqual([row['total'] for row in main], list(range(1, 11)))
        self.assertEqual(self.amount(3000392), 990)
        self.assertEqual(self.amount(2491456), 1)
        self.assertEqual((self.pool()['count'], self.pool()['daily']), (10, 10))
        self.assertEqual(self.pool()['offline_misses'], 10)
        self.assertEqual(self.pool()['free'], 0)
        self.assertEqual(self.reload().state.fitting_lottery, self.store.state.fitting_lottery)
        saved, before = self.path.read_bytes(), copy.deepcopy(self.store.state)
        self.service.randbelow = Mock(side_effect=AssertionError('ten draw replay redrew'))
        self.assertEqual(self.spin(config=30), packet)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.store.state, before)
        self.service.randbelow = lambda n: n - 1
        self.spin(sequence=2)
        self.assertEqual(self.amount(3000392), 990)
        self.assertEqual((self.pool()['count'], self.pool()['free']), (11, 1))

    def test_progressive_roll_rises_and_hit_resets_next_single(self):
        self.seed_pool()
        rng = Mock(side_effect=[500, 0, 999, 0, 500, 0])
        self.service.randbelow = rng
        expected = ((False, 1), (True, 0), (False, 1))
        for sequence, (rare, misses) in enumerate(expected, 1):
            row, = self.outputs(self.spin(sequence=sequence))
            self.assertEqual(row['quality'] >= 2, rare)
            self.assertEqual(self.pool()['offline_misses'], misses)
        self.assertEqual(rng.call_count, 6)
        self.assertEqual([args.args[0] for args in rng.call_args_list[::2]], [10000] * 3)
        self.assertEqual(self.amount(3000392), 997)
        self.assertEqual(self.reload().state.fitting_lottery, self.store.state.fitting_lottery)

    def test_twentieth_draw_forces_any_rare_and_survives_reload(self):
        probability_calls = []
        def choose(upper):
            if upper == 10000:
                probability_calls.append(upper)
            return upper - 1
        self.service.randbelow = choose
        for sequence in range(1, 21):
            row, = self.outputs(self.spin(sequence=sequence))
            self.assertEqual(row['quality'] >= 2, sequence == 20)
            self.assertEqual(self.pool()['offline_misses'], sequence if sequence < 20 else 0)
            if sequence == 19:
                self.store = self.reload()
                self.assertEqual(self.pool()['offline_misses'], 19)
                self.service = self.attach(self.store)
                self.service.randbelow = choose
        self.assertEqual(len(probability_calls), 19)
        self.assertEqual(self.pool()['count'], 20)
        self.assertEqual(self.amount(3000392), 981)
        self.assertEqual(self.reload().state.fitting_lottery, self.store.state.fitting_lottery)

    def test_group_515_local_condition_81_initial_and_repeat_interval(self):
        self.assertEqual(self.source['groups']['515']['nCondition'], 81)
        condition = self.source['conditions']['81']
        self.assertEqual((condition['eCondType'], condition['eCondRelation'],
                          condition['nConditionParam1'], condition['nConditionParam2'],
                          condition['nConditionParam3']), (5, 2, 15, 126, 515))
        # 本轮明确的本地126抽间隔规则，不宣称恢复原关系枚举的比较符。
        cases = (
            (124, {}, False), (125, {}, True),
            (400, {'515': [124, 2]}, False),
            (401, {'515': [125, 2]}, True),
        )
        for sequence, (count, groups, allowed) in enumerate(cases, 1):
            with self.subTest(count=count, groups=groups):
                self.seed_pool(count=count, groups=groups)
                self.service.randbelow = Mock(side_effect=[0, 0])
                row, = self.outputs(self.spin(sequence=sequence))
                self.assertEqual(row['group'] == 515, allowed)
                self.assertEqual(self.pool()['offline_misses'], 0)
                if allowed:
                    self.assertEqual(self.pool()['groups']['515'],
                                     [0, groups.get('515', [0, 0])[1] + 1])
        self.assertEqual(self.reload().state.fitting_lottery, self.store.state.fitting_lottery)

    def test_original_350_quality_three_guarantee_precedes_local_probability(self):
        self.seed_pool(count=349, misses=11, guarantee=[0, 0, 0, 349, 0])
        self.service.randbelow = Mock(side_effect=[0])
        row, = self.outputs(self.spin())
        self.assertEqual((row['group'], row['quality'], row['total']), (515, 3, 350))
        self.assertEqual([args.args for args in self.service.randbelow.call_args_list], [(1,)])
        self.assertEqual(self.pool()['guarantee'][3], 0)
        self.assertEqual(self.pool()['offline_misses'], 0)
        self.assertEqual(self.pool()['groups']['515'], [0, 1])
        self.assertEqual((self.amount(3000392), self.amount(2491457)), (999, 1))
        self.assertEqual(self.reload().state.fitting_lottery, self.store.state.fitting_lottery)

    def test_daily_limit_counts_free_and_rejects_whole_ten_without_debit(self):
        self.seed_pool(count=4999, daily=4999)
        self.assert_rejected_without_change(config=30)
        self.service.randbelow = lambda n: n - 1
        self.outputs(self.spin(sequence=2))
        self.assertEqual(self.pool()['daily'], 5000)
        self.assertEqual(self.amount(3000392), 999)
        self.assert_rejected_without_change(sequence=3)

    def test_insufficient_tokens_rejects_after_free_used(self):
        proposed = copy.deepcopy(self.store.state)
        proposed.items = [item for item in proposed.items if item.template_id != 3000392]
        self.store._commit(proposed)
        self.outputs(self.spin())
        self.assertEqual(self.amount(3000392), 0)
        self.assertEqual((self.pool()['count'], self.pool()['free']), (1, 1))
        self.assert_rejected_without_change(sequence=2)

    def test_wrong_config_or_draw_arguments_reject_before_debit(self):
        for sequence, (activity, config, draw_num) in enumerate(
                ((15, 0, 0), (15, 28, 0), (15, 31, 0),
                 (15, 29, -1), (15, 29, 1), (15, 29, 201),
                 (15, 30, 10), (1, 29, 0), (16, 29, 0)), 1):
            with self.subTest(activity=activity, config=config, draw_num=draw_num):
                self.assert_rejected_without_change(config, sequence, draw_num, activity)

    def test_closed_activity_rejects_before_debit(self):
        activity = self.source['activities']['15']
        for sequence, (field, offset) in enumerate((('sStartTime', -1), ('sEndTime', 1)), 1):
            with self.subTest(boundary=field):
                self.now = datetime.datetime.fromisoformat(activity[field]).replace(
                    tzinfo=LOCAL_TIME).timestamp() + offset
                self.assert_rejected_without_change(sequence=sequence)


if __name__ == '__main__':
    unittest.main()

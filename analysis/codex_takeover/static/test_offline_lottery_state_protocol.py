"""本地绘彩/奇珍存档边界、INFO用量和绘板wire；存档仅落系统临时目录。"""
from copy import deepcopy
import datetime
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import fitting_lottery_state as progress
from fitting_lottery_protocol import DRAW_REQ, DRAW_RSP, INFO_REQ, INFO_RSP
from mall_period_policy import LOCAL_TIME

ACTOR = 281475032260659
NOW = int(datetime.datetime(2026, 11, 28, 23, 59, 59, tzinfo=LOCAL_TIME).timestamp())
DAY = '2026-11-28'


def pool(**fields):
    row = dict(count=0, guarantee=[0] * 5, groups={}, special=0, extra=0)
    row.update(fields)
    return row


def state_with(pools):
    state = progress.initial()
    state['pools'] = pools
    return state


def request(mid, values, sequence=1):
    return (struct.pack('>IIIIQI', 28 + 4 * len(values), mid, 0, sequence, ACTOR, mid)
            + struct.pack('>' + 'i' * len(values), *values))


class OfflineLotteryStateTests(unittest.TestCase):
    def test_original_states_remain_valid_without_local_fields_or_mutation(self):
        for pools in ({}, {'14': pool(), '15': pool()},
                      {'16': pool(day=DAY, daily=65536),
                       '7': pool(weeks={'2026-11-23': {'13': 1}})}):
            with self.subTest(pools=pools):
                state = state_with(pools)
                before = deepcopy(state)
                progress.validate(state)
                self.assertEqual(state, before)

    def test_offline_misses_accepts_zero_and_nineteen_only_on_local_pools(self):
        for pid in ('14', '15'):
            for value in (0, 19):
                with self.subTest(pool=pid, value=value):
                    progress.validate(state_with({pid: pool(offline_misses=value)}))
            for value in (-1, 20, 2**31, True, False, 1.0, '1', None):
                with self.subTest(pool=pid, invalid=value):
                    with self.assertRaises(ValueError):
                        progress.validate(state_with({pid: pool(offline_misses=value)}))
        for pid in ('7', '13', '16', '36'):
            with self.subTest(forbidden_pool=pid):
                with self.assertRaises(ValueError):
                    progress.validate(state_with({pid: pool(offline_misses=0)}))

    def test_daily_local_limit_does_not_change_original_other_pool_range(self):
        for pid in ('14', '15'):
            for daily in (0, 1, 5000):
                with self.subTest(pool=pid, daily=daily):
                    progress.validate(state_with({pid: pool(day=DAY, daily=daily)}))
            for daily in (-1, 5001, 65535, 65536, True, 1.0, '1'):
                with self.subTest(pool=pid, invalid=daily):
                    with self.assertRaises(ValueError):
                        progress.validate(state_with({pid: pool(day=DAY, daily=daily)}))
        for daily in (5001, 65536):
            progress.validate(state_with({'16': pool(day=DAY, daily=daily)}))

    def test_free_is_used_count_bounded_by_daily_and_one(self):
        for daily, free in ((0, 0), (1, 0), (1, 1), (5000, 1)):
            with self.subTest(daily=daily, free=free):
                progress.validate(state_with({'15': pool(day=DAY, daily=daily, free=free)}))
        for daily, free in ((0, 1), (1, -1), (1, 2), (1, True), (1, False),
                            (1, 0.0), (1, '0'), (1, None)):
            with self.subTest(invalid_daily=daily, free=free):
                with self.assertRaises(ValueError):
                    progress.validate(state_with({'15': pool(day=DAY, daily=daily, free=free)}))

    def test_free_requires_pool_fifteen_and_complete_daily_period(self):
        for pid in ('7', '14', '16', '36'):
            with self.subTest(forbidden_pool=pid):
                with self.assertRaises(ValueError):
                    progress.validate(state_with({pid: pool(day=DAY, daily=1, free=0)}))
        for fields in ({'free': 0}, {'day': DAY, 'free': 0}, {'daily': 1, 'free': 0}):
            with self.subTest(incomplete=fields):
                with self.assertRaises(ValueError):
                    progress.validate(state_with({'15': pool(**fields)}))

    def test_local_daily_period_remains_canonical_and_paired(self):
        for pid in ('14', '15'):
            for fields in ({'day': DAY}, {'daily': 1}, {'day': None, 'daily': 1},
                           {'day': '2026-11-31', 'daily': 1},
                           {'day': '20261128', 'daily': 1}):
                with self.subTest(pool=pid, invalid=fields):
                    with self.assertRaises(ValueError):
                        progress.validate(state_with({pid: pool(**fields)}))

    def test_full_paint_group_capacity_is_local_to_pool_fourteen(self):
        for pid, limit in (('14', 143), ('15', 128), ('16', 128), ('7', 128)):
            groups = {str(1000 + i): [i, 1] for i in range(limit)}
            with self.subTest(pool=pid, capacity=limit):
                progress.validate(state_with({pid: pool(groups=groups)}))
                overflow = {**groups, str(1000 + limit): [0, 1]}
                with self.assertRaises(ValueError):
                    progress.validate(state_with({pid: pool(groups=overflow)}))


class TemporaryMall:
    def __init__(self, store):
        self.store, self.actor = store, store.actor
        self.role = {'level': 150}

    def snapshot_packets(self):
        return []

    def _restore(self):
        pass


class OfflineLotteryStateProtocolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from native_mall_catalog import MallCatalog
        cls.policies = MallCatalog().policies

    def setUp(self):
        from native_fitting_lottery import FittingLottery
        from native_items import NormalItem
        from native_purchase_store import PurchaseStore

        temporary = tempfile.TemporaryDirectory(prefix='offline_lottery_state_protocol_')
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'role.json'
        self.store = PurchaseStore(self.path, ACTOR, self.policies, initial_items=[
            NormalItem(3000511, 100, 20, 0, flags=1),
            NormalItem(3000392, 101, 20, 1, flags=1)])
        self.store._commit(self.store.state)
        self.service = FittingLottery(TemporaryMall(self.store), 'c' * 32,
                                      lambda *args, **kwargs: None, clock=lambda: NOW)

    def seed(self, pools):
        proposed = deepcopy(self.store.state)
        proposed.fitting_lottery = state_with(pools)
        self.store._commit(proposed)

    def reload(self):
        from native_purchase_store import PurchaseStore
        return PurchaseStore(self.path, ACTOR, self.policies)

    def info(self, packets=None):
        if packets is None:
            packets = self.service.handle_request(INFO_REQ, request(INFO_REQ, (0,)))
        raw, = [p for p in packets if int.from_bytes(p[4:8], 'big') == INFO_RSP]
        error, count = struct.unpack_from('>ii', raw, 12)
        self.assertEqual(error, 0)
        offset, pools = 20, {}
        for _ in range(count):
            header = struct.unpack_from('>8i', raw, offset)
            offset += 32
            group_count, = struct.unpack_from('>i', raw, offset)
            offset += 4
            group_ids = struct.unpack_from('>' + 'i' * group_count, raw, offset)
            offset += 4 * group_count
            record_count, = struct.unpack_from('>i', raw, offset)
            offset += 4
            group_records = tuple(struct.unpack_from('>iii', raw, offset + 12 * i)
                                  for i in range(record_count))
            offset += 12 * record_count
            special, extra = struct.unpack_from('>ii', raw, offset)
            offset += 8
            self.assertNotIn(header[0], pools)
            pools[header[0]] = (*header[1:], special, extra, group_ids, group_records)
        count, = struct.unpack_from('>i', raw, offset)
        offset += 4
        records = {}
        for _ in range(count):
            row = struct.unpack_from('>IIHHHi', raw, offset)
            offset += 18
            self.assertNotIn(row[0], records)
            records[row[0]] = row
        lucky_count, = struct.unpack_from('>i', raw, offset)
        offset += 4 + 8 * lucky_count
        self.assertEqual(offset, len(raw))
        return pools, records

    def assert_usage(self, records, paint_daily, qizhen_daily, used_free, now=NOW):
        # 这里验证用户授权的本地免费用量，不声称恢复了原服务端记账。
        self.assertEqual(records, {
            27: (27, now, paint_daily, 0, 0, 0),
            28: (28, now, paint_daily, 0, 0, 0),
            29: (29, now, qizhen_daily, 0, 0, used_free),
            30: (30, now, qizhen_daily, 0, 0, 0)})

    def test_two_pools_round_trip_and_mutation_do_not_share_progress(self):
        self.seed({'14': pool(day=DAY, daily=11, offline_misses=19),
                   '15': pool(day=DAY, daily=12, offline_misses=7, free=1)})
        original = deepcopy(self.store.state.fitting_lottery)
        self.assertEqual(self.reload().state.fitting_lottery, original)
        proposed = deepcopy(self.store.state)
        proposed.fitting_lottery['pools']['14'].update(daily=12, offline_misses=0)
        self.store._commit(proposed)
        current = self.reload().state.fitting_lottery
        self.assertEqual(current['pools']['14']['offline_misses'], 0)
        self.assertEqual(current['pools']['14']['daily'], 12)
        self.assertEqual(current['pools']['15'], original['pools']['15'])

    def test_invalid_persisted_local_boundaries_are_rejected_without_rewriting(self):
        from native_purchase_store import PurchaseError

        self.seed({'14': pool(day=DAY, daily=1, offline_misses=0),
                   '15': pool(day=DAY, daily=1, offline_misses=19, free=1)})
        good = self.path.read_bytes()
        cases = [('14', 'offline_misses', -1), ('15', 'offline_misses', 20),
                 ('14', 'offline_misses', True), ('14', 'daily', 5001),
                 ('15', 'daily', 65536), ('15', 'free', -1), ('15', 'free', 2),
                 ('15', 'free', True), ('15', 'daily', 0), ('14', 'free', 0)]
        try:
            for pid, field, value in cases:
                with self.subTest(pool=pid, field=field, invalid=value):
                    doc = json.loads(good)
                    doc['fitting_lottery']['pools'][pid][field] = value
                    bad = json.dumps(doc).encode('utf8')
                    self.path.write_bytes(bad)
                    with self.assertRaises(PurchaseError):
                        self.reload()
                    self.assertEqual(self.path.read_bytes(), bad)
            doc = json.loads(good)
            del doc['fitting_lottery']['pools']['15']['day']
            self.path.write_text(json.dumps(doc), encoding='utf8')
            with self.assertRaises(PurchaseError):
                self.reload()
        finally:
            self.path.write_bytes(good)
        self.assertEqual(self.reload().state.fitting_lottery, self.store.state.fitting_lottery)

    def test_original_pool_rows_reload_and_info_without_forced_migration(self):
        self.seed({'14': pool(), '15': pool(day=DAY, daily=2)})
        before = self.path.read_bytes(), deepcopy(self.store.state)
        self.assertEqual(self.reload().state.fitting_lottery, self.store.state.fitting_lottery)
        _, records = self.info()
        self.assert_usage(records, 0, 2, 0)
        self.assertEqual((self.path.read_bytes(), self.store.state), before)
        self.assertNotIn('offline_misses', self.store.state.fitting_lottery['pools']['14'])
        self.assertNotIn('free', self.store.state.fitting_lottery['pools']['15'])

    def test_info_shares_daily_between_configs_and_reports_used_free_only_on_29(self):
        self.seed({'14': pool(day=DAY, daily=5000, offline_misses=4),
                   '15': pool(day=DAY, daily=123, offline_misses=8, free=1)})
        before = self.path.read_bytes(), deepcopy(self.store.state)
        pools, records = self.info()
        self.assertEqual(set(pools), {14, 15})
        self.assert_usage(records, 5000, 123, 1)
        self.assertEqual((self.path.read_bytes(), self.store.state), before)

    def test_midnight_info_projects_zero_daily_and_free_without_saving(self):
        self.seed({'14': pool(day=DAY, daily=17, offline_misses=4),
                   '15': pool(day=DAY, daily=12, offline_misses=8, free=1)})
        before = self.path.read_bytes(), deepcopy(self.store.state)
        self.assert_usage(self.info()[1], 17, 12, 1)
        self.service.clock = lambda: NOW + 1
        self.assert_usage(self.info()[1], 0, 0, 0, NOW + 1)
        self.assertEqual((self.path.read_bytes(), self.store.state), before)

    def test_info_daily_rollover_is_independent_for_each_pool(self):
        for paint_day, qizhen_day, paint_daily, qizhen_daily, free in (
                ('2026-11-27', DAY, 0, 12, 1),
                (DAY, '2026-11-27', 17, 0, 0)):
            with self.subTest(paint_day=paint_day, qizhen_day=qizhen_day):
                self.seed({'14': pool(day=paint_day, daily=17, offline_misses=4),
                           '15': pool(day=qizhen_day, daily=12, offline_misses=8, free=1)})
                before = self.path.read_bytes(), deepcopy(self.store.state)
                self.assert_usage(self.info()[1], paint_daily, qizhen_daily, free)
                self.assertEqual((self.path.read_bytes(), self.store.state), before)

    def test_local_info_projects_six_roots_without_truncating_saved_leaf_history(self):
        # 本地容量方案：INFO投影六根，存档保留全部根/叶；不是原服INFO算法。
        source = json.loads((ROOT / 'static/mall/paint_lottery_original_activity14_20261120.json').read_bytes())
        roots = (534, 645, 646, 647, 648, 649)
        ids = {int(key) for key in source['groups']}
        self.assertEqual(len(ids), 143)
        self.assertEqual(set(source['configs']['27']['nOutputGroupArray']), set(roots))
        self.assertEqual(set(source['configs']['28']['nOutputGroupArray']), set(roots))
        self.assertTrue(all(row['bShowOwned'] is False for row in source['groups'].values()))
        # 六根故意排到第128项之后，直接切片会丢掉它们。
        ordered = [*sorted(ids - set(roots)), *roots]
        groups = {str(gid): [i, i + 1] for i, gid in enumerate(ordered)}
        self.seed({'14': pool(count=143, groups=groups, day=DAY, daily=143, offline_misses=4),
                   '15': pool(groups={'515': [12, 1]}, day=DAY, daily=1, free=1)})
        before = self.path.read_bytes(), deepcopy(self.store.state)
        pools, records = self.info()
        self.assertEqual(set(pools[14][-2]), set(roots))
        self.assertEqual({gid: [misses, hits] for gid, misses, hits in pools[14][-1]},
                         {str_id: groups[str(str_id)] for str_id in roots})
        self.assertEqual(len(pools[14][-2]), 6)
        self.assertEqual(len(pools[14][-1]), 6)
        self.assertEqual(pools[14][-2].count(534), 1)
        self.assertEqual(pools[15][-2:], ((515,), ((515, 12, 1),)))
        self.assert_usage(records, 143, 1, 1)
        self.assertEqual(self.reload().state.fitting_lottery['pools']['14']['groups'], groups)
        self.assertEqual((self.path.read_bytes(), self.store.state), before)

    def test_qizhen_info_tracks_real_free_then_paid_draw_and_reload(self):
        self.seed({'14': pool()})
        self.service.randbelow = lambda bound: bound - 1
        for sequence in (1, 2):
            packets = self.service.handle_request(DRAW_REQ, request(DRAW_REQ, (15, 29, 0), sequence))
            raw, = [p for p in packets if int.from_bytes(p[4:8], 'big') == DRAW_RSP]
            self.assertEqual(struct.unpack_from('>5i', raw, 12), (0, 15, 29, 0, 1))
            self.assert_usage(self.info(packets)[1], 0, sequence, 1)
            saved = self.store.state.fitting_lottery['pools']['15']
            self.assertEqual((saved['day'], saved['daily'], saved['free']), (DAY, sequence, 1))
            self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 3000392),
                             20 - (sequence - 1))
        self.assertEqual(self.reload().state.fitting_lottery, self.store.state.fitting_lottery)

    def test_type_five_has_no_union_payload_and_sync_uses_persisted_palette_id(self):
        from native_hair_palette import SYNC, boards

        # 根645累计100抽才开放；从真实门槛内选type5叶奖励。
        self.seed({'14': pool(count=100, offline_misses=19)})
        self.service.randbelow = lambda bound: min(1, bound - 1)
        packets = self.service.handle_request(DRAW_REQ, request(DRAW_REQ, (14, 27, 0)))
        raw, = [p for p in packets if int.from_bytes(p[4:8], 'big') == DRAW_RSP]
        self.assertEqual(struct.unpack_from('>5i', raw, 12), (0, 14, 27, 0, 1))
        self.assertEqual(len(raw), 60)
        reward_id, index, first, group_id, quality, count, kind = struct.unpack_from('>7i', raw, 32)
        self.assertEqual((index, first, count, kind), (0, 1, 101, 5))
        source = json.loads((ROOT / 'static/mall/paint_lottery_original_activity14_20261120.json').read_bytes())
        reward = source['rewards'][str(reward_id)]
        self.assertEqual(reward['eRewardTypeArray'], [5])
        self.assertEqual(source['groups'][str(group_id)]['nRewardId'], reward_id)
        self.assertEqual(source['groups'][str(group_id)]['eQuality'], quality)
        board, = reward['nRewardParam1Array']
        (rid, saved_board), = self.store.state.fashion_palettes.items()
        self.assertEqual(saved_board, board)
        self.assertGreater(rid, 0)
        self.assertLess(rid, self.store.state.next_guid)
        sync, = [p for p in packets if int.from_bytes(p[4:8], 'big') == SYNC]
        self.assertEqual(struct.unpack_from('>Bi', sync, 12), (1, 1))
        first_color, second_color, stars = boards()[board]
        expected = struct.pack('>QiiBiB', rid, first_color, second_color, stars, 0, 0)
        self.assertEqual(sync[17:], expected)
        self.assertEqual(self.reload().state.fashion_palettes, {rid: board})
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 3000511), 19)
        pools, records = self.info(packets)
        self.assertEqual(pools[14][0], 101)
        self.assertEqual(records, {27: (27, NOW, 1, 0, 0, 0), 28: (28, NOW, 1, 0, 0, 0)})

    def test_unreported_leaf_history_still_controls_draw_first_get_and_persists(self):
        source = json.loads((ROOT / 'static/mall/paint_lottery_original_activity14_20261120.json').read_bytes())
        groups = {key: [7, 1] for key in source['groups']}
        self.seed({'14': pool(count=200, groups=groups, offline_misses=19)})
        self.service.randbelow = lambda bound: min(1, bound - 1)
        packets = self.service.handle_request(DRAW_REQ, request(DRAW_REQ, (14, 27, 0)))
        raw, = [p for p in packets if int.from_bytes(p[4:8], 'big') == DRAW_RSP]
        self.assertEqual(struct.unpack_from('>5i', raw, 12), (0, 14, 27, 0, 1))
        reward, index, first, leaf, quality, count, kind = struct.unpack_from('>7i', raw, 32)
        self.assertEqual((index, first, count, kind), (0, 0, 201, 5))
        self.assertEqual(source['groups'][str(leaf)]['nRewardId'], reward)
        current = self.store.state.fitting_lottery['pools']['14']['groups']
        self.assertEqual(set(current), set(groups))
        self.assertEqual(current[str(leaf)], [0, 2])
        self.assertEqual(current['645'], [0, 2])
        self.assertEqual(current['534'], [8, 1])
        self.assertEqual(self.reload().state.fitting_lottery['pools']['14']['groups'], current)
        reported = self.info(packets)[0][14]
        self.assertNotIn(leaf, reported[-2])
        self.assertNotIn(leaf, [row[0] for row in reported[-1]])
        self.assertEqual(dict((gid, (misses, hits)) for gid, misses, hits in reported[-1])[645], (0, 2))


if __name__ == '__main__':
    unittest.main()

"""临时双角色存档验证旧献花入口与通用入口的实时、上期数据隔离。"""
from copy import deepcopy
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from actor_activity_state import day_start
import native_flower_gifts as flowers
import native_gongli_ranking as ranking
import native_social
from native_purchase_store import Offer
from native_ranking_catalog import catalog
from native_ranking_snapshots import RankingSnapshots
from static.mall import test_flower_gifts as fixtures
from static.mall.emulate_empty_actor import CPU
from static.mall.test_rally_session import packet, request
from weekly_calendar_state import week_start

DAY = 86400
WEEK = 7 * DAY
PERIODIC = (0x3D, 0x3E, 0x3F, 0x40)
DAILY = (0x3E, 0x40)
WEEKLY = (0x3D, 0x3F)


class FlowerRankSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.gifts = fixtures.FlowerGiftTests()
        self.addCleanup(self.gifts.doCleanups)
        self.gifts.setUp()
        gifts = self.gifts
        self.boundary = week_start(gifts.now) + WEEK
        gifts.now = self.boundary - 1
        draft = deepcopy(gifts.dest.state)
        for tid in (40103050, 40103033):
            gifts.dest._deliver(draft, Offer(f'flower.snapshot.{tid}', tid, 4, 'points', 0, 1), 1)
        gifts.dest._commit(draft)
        self._gift(gifts.left, 40103050, 920)
        self._gift(gifts.right, 40103033, 921)

    def _gift(self, session, tid, tick):
        gifts = self.gifts
        actor = session.role['actor_id']
        target = gifts.dst if actor == gifts.src else gifts.src
        raw = gifts.send([(tid, 1)], owner=actor, recipient=target, tick=tick)
        self.assertEqual(gifts.result(session.handle_request(flowers.SEND, raw))[1], 0)

    def _frozen(self, kind):
        gifts = self.gifts
        first, second = ((gifts.src, gifts.dst) if flowers.RANK_STAT[kind][0] == 'sent'
                         else (gifts.dst, gifts.src))
        return [(first, 30), (second, 1)]

    def _list(self, kind, edition, *, legacy=True, start=1, size=100, callback=0xFEDCBA9876543210):
        gifts = self.gifts
        mid = flowers.RANK if legacy else ranking.DATA
        raw = request(mid, gifts.src, struct.pack('>IIIIQ', kind, edition, start, size, callback))
        result = packet(gifts.left.handle_request(mid, raw), mid + 1)
        header = struct.unpack_from('>iIiIIII', result, 12)
        self.assertEqual(header[:4], (0, kind, gifts.now if legacy else 0, edition))
        self.assertEqual(header[5], start)
        end = 40 + 14 * header[6]
        self.assertEqual(len(result), end + 12)
        self.assertEqual(struct.unpack_from('>iQ', result, end),
                         (gifts.now if legacy or edition == 1 else 0, callback))
        wire, decoder = (result[8:], 0x3C97690) if legacy else (result[12:], 0x3A21840)
        self.assertEqual(CPU(wire).run(decoder), (0, len(wire)))
        entries = list(struct.iter_unpack('>QHi', result[40:end]))
        self.assertTrue(all(previous == 0 for _, previous, _ in entries))
        return header[4], [(actor, score) for actor, _, score in entries]

    def _self(self, session, kind, edition, *, legacy=True):
        actor = session.role['actor_id']
        mid = flowers.SELF_RANK if legacy else ranking.SELF
        raw = request(mid, actor, struct.pack('>II', kind, edition))
        result = packet(session.handle_request(mid, raw), mid + 1)
        self.assertEqual(len(result), 40)
        self.assertEqual(struct.unpack_from('>IIi', result, 12), (kind, edition, 0))
        position, owner, previous, score = struct.unpack_from('>HQHi', result, 24)
        self.assertEqual((owner, previous), (actor, 0))
        wire, decoder = (result[8:], 0x3C97690) if legacy else (result[12:], 0x3A21FB0)
        self.assertEqual(CPU(wire).run(decoder), (0, len(wire)))
        return position, score

    def _assert_board(self, kind, edition, expected):
        generic_edition = 1 if edition == 0 else edition
        self.assertEqual(self._list(kind, edition), (len(expected), expected))
        self.assertEqual(self._list(kind, generic_edition, legacy=False), (len(expected), expected))
        for session in self.gifts.sessions:
            actor = session.role['actor_id']
            personal = next(((position, score) for position, (owner, score) in enumerate(expected, 1)
                             if owner == actor), (0, 0))
            self.assertEqual(self._self(session, kind, edition), personal)
            self.assertEqual(self._self(session, kind, generic_edition, legacy=False), personal)

    def _settle(self):
        self.gifts.now = self.boundary
        # 边界上的真实赠送先结算旧统计，再写入本期的 1 分。
        self._gift(self.gifts.left, 40103033, 922)
        snapshots = self.gifts.left.ranking
        for kind in PERIODIC:
            build = snapshots.settled(kind, self.gifts.now)
            self.assertIsNotNone(build)
            self.assertEqual(build['time'], self.boundary)
            self.assertEqual(build['boards'][str(kind)],
                             [[actor, score, {}] for actor, score in self._frozen(kind)])
        return snapshots

    def _reload(self):
        old = self.gifts.left.ranking
        restored = RankingSnapshots(old.path)
        self.assertEqual(restored.doc, old.doc)
        for session in self.gifts.sessions:
            session.ranking = restored
        return restored

    def test_missing_snapshot_never_substitutes_live_day_week_or_lifetime(self):
        for kind in flowers.RANK_STAT:
            with self.subTest(kind=kind):
                self.assertIsNone(self.gifts.left.ranking.settled(kind, self.gifts.now))
                for edition in (0, 1):
                    self._assert_board(kind, edition, self._frozen(kind))
                with patch.object(flowers, 'load_roles', side_effect=AssertionError('上期读取了实时角色')), \
                        patch.object(native_social, '_read', side_effect=AssertionError('上期读取了实时积分')):
                    self._assert_board(kind, 2, [])

    def test_settled_scores_and_personal_ranks_survive_gifts_clear_reload_and_pagination(self):
        gifts = self.gifts
        snapshots = self._settle()
        frozen_file = snapshots.path.read_bytes()
        gifts.now += 1
        self._gift(gifts.right, 40103050, 923)
        for kind in PERIODIC:
            with self.subTest(kind=kind, phase='本期反超'):
                old = self._frozen(kind)
                live = [(old[1][0], 30), (old[0][0], 1)]
                for edition in (0, 1):
                    self._assert_board(kind, edition, live)
                with patch.object(flowers, 'load_roles', side_effect=AssertionError('上期读取了实时角色')), \
                        patch.object(native_social, '_read', side_effect=AssertionError('上期读取了实时积分')):
                    self._assert_board(kind, 2, old)
                for legacy in (True, False):
                    self.assertEqual(self._list(kind, 2, legacy=legacy, start=2, size=1, callback=0x123),
                                     (2, old[1:]))
                    self.assertEqual(self._list(kind, 2, legacy=legacy, start=3, size=1, callback=0),
                                     (2, []))
        self.assertEqual(snapshots.path.read_bytes(), frozen_file)

        for store in (gifts.source, gifts.dest):
            draft = deepcopy(store.state)
            for direction in ('sent', 'received'):
                draft.social['flowers'][direction] = [0, 0, week_start(gifts.now), 0, day_start(gifts.now)]
            store._commit(draft)
        self._reload()
        for kind in PERIODIC:
            with self.subTest(kind=kind, phase='清零并重载'):
                for edition in (0, 1):
                    self._assert_board(kind, edition, [])
                self._assert_board(kind, 2, self._frozen(kind))
        self.assertEqual(snapshots.path.read_bytes(), frozen_file)

    def test_missed_day_and_skipped_weeks_do_not_reuse_old_history(self):
        gifts = self.gifts
        snapshots = self._settle()
        history = {kind: deepcopy(snapshots.history(kind)) for kind in PERIODIC}
        gifts.now = self.boundary + DAY + 1
        self._gift(gifts.left, 40103050, 924)
        for kind in DAILY:
            with self.subTest(kind=kind, phase='漏日'):
                self._assert_board(kind, 1, [(self._frozen(kind)[0][0], 30)])
                self._assert_board(kind, 2, [])
                self.assertIsNone(snapshots.settled(kind, gifts.now))
        for kind in WEEKLY:
            self._assert_board(kind, 2, self._frozen(kind))

        gifts.now = self.boundary + 2 * WEEK + 1
        self._gift(gifts.left, 40103050, 925)
        snapshots = self._reload()
        for kind in PERIODIC:
            with self.subTest(kind=kind, phase='跳周并重载'):
                self.assertEqual(snapshots.history(kind), history[kind])
                self.assertIsNotNone(snapshots.latest(kind))
                self.assertIsNone(snapshots.settled(kind, gifts.now))
                for edition in (0, 1):
                    self._assert_board(kind, edition, [(self._frozen(kind)[0][0], 30)])
                self._assert_board(kind, 2, [])

    def test_runtime_catalog_capacity_excludes_101st_actor_from_list_and_self(self):
        gifts = self.gifts
        roles = [dict(gifts.sender, actor_id=gifts.src + index) for index in range(101)]
        social = {}
        for index, role in enumerate(roles):
            score = 1 if index == 0 else 102 - index
            stat = [score, score, week_start(gifts.now), score, day_start(gifts.now)]
            social[role['actor_id']] = {'flowers': {'sent': list(stat), 'received': list(stat)}}
        expected = [(gifts.src + index, 102 - index) for index in range(1, 101)]

        # 只替换角色与原始积分读取，排序、catalog 截断、个人查找和编码均走真实实现。
        with patch.object(flowers, 'load_roles', return_value=list(reversed(roles))), \
                patch.object(native_social, '_read', side_effect=lambda root, actor: social[actor]), \
                patch.object(ranking, 'load_roles', return_value=list(reversed(roles))), \
                patch.object(ranking, '_role_data', side_effect=lambda session, role, *args:
                             ({}, SimpleNamespace(social=social[role['actor_id']]))):
            for kind in flowers.RANK_STAT:
                with self.subTest(kind=kind):
                    self.assertEqual(int(catalog()[kind]['iMaxCount']), 100)
                    for edition in (0, 1):
                        self._assert_board(kind, edition, expected)
                        self.assertEqual(self._self(gifts.left, kind, edition), (0, 0))
                        self.assertEqual(self._list(kind, edition, start=100, size=2),
                                         (100, expected[-1:]))
                        self.assertEqual(self._list(kind, edition, start=101, size=1), (100, []))
                    self.assertEqual(self._self(gifts.left, kind, 1, legacy=False), (0, 0))
                    self.assertEqual(self._list(kind, 1, legacy=False, start=101, size=1), (100, []))


if __name__ == '__main__':
    unittest.main()

"""临时角色会话中的排行分发、原生解码与只读存档验证。"""
from pathlib import Path
from copy import deepcopy
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static'), str(ROOT / 'static/mall')]

from emulate_empty_actor import CPU, OUTPUT, STREAM
from static import test_career_session_integration as flows
from native_purchase_store import purchase_save_guard, transaction_lock
import shensi_state


class RankingSessionTests(unittest.TestCase):
    def setUp(self):
        self.flow = flows.CareerSessionTests()
        self.flow.setUp()
        self.addCleanup(self.flow.tearDown)
        self.session = self.flow.session
        self.addCleanup(self.session.close)

    def send(self, mid, body, *, actor=None):
        if actor is None:
            actor = self.session.role['actor_id']
        return self.session.handle_request(mid, flows.partner_request(mid, actor, body))

    def query(self, mid, body):
        packet, = self.send(mid, body)
        self.assertEqual(struct.unpack_from('>III', packet), (len(packet), mid + 1, mid + 1))
        cpu = CPU(packet[12:])
        cpu.put('rdx', mid + 1)
        cpu.put('r8', STREAM)
        self.assertEqual(cpu.run(0x3C0B350), (0, len(packet) - 12))
        return packet

    def test_captured_unscored_boards_dispatch_empty_without_changing_saves(self):
        self.flow.create(0)
        self.session.advance_ranking()
        before = {path: path.read_bytes() for path in self.flow.root.rglob('*.json')}
        for board in (35, 108, 109, 110, 111, 116, 117, 149, 200, 201):
            for period in (1, 2):
                with self.subTest(board=board, period=period):
                    count = self.query(0x38A5, struct.pack('>Ii', board, period))
                    self.assertEqual(count[12:], struct.pack('>iIiI', 0, board, period, 0))
                    listed = self.query(0x38A7, struct.pack('>IiIIQ', board, period, 1, 20, 9))
                    self.assertEqual(struct.unpack_from('>iIIiIII', listed, 12),
                                     (0, board, 0, period, 0, 1, 0))
                    personal = self.query(0x38A9, struct.pack('>Ii', board, period))
                    self.assertEqual(personal[12:26], struct.pack('>IIiH', board, period, 0, 0))
        self.assertEqual({path: path.read_bytes() for path in before}, before)

    def test_family_snapshot_dispatch_preserves_actor_rows_and_reports_membership_rank(self):
        from native_purchase_store import Offer
        from native_role_store import save_roles
        from weekly_calendar_state import week_start
        self.flow.create(0)
        self.session.role['level'] = 120
        for role in self.session.roles.roles:
            if role['actor_id'] == self.session.role['actor_id']:
                role['level'] = 120
        save_roles(self.session.roles.store, self.session.roles.roles)
        store = self.session.active[2].store
        boundary = week_start(int(store.wall_clock())) + 7 * 86400
        now = [boundary - 1]
        with patch.object(store, 'wall_clock', side_effect=lambda: now[0]):
            self.session.advance_ranking()
            self.session.social.join_alliance(self.session.role['actor_id'], 5)
            proposed = deepcopy(store.state)
            store._deliver(proposed, Offer('fixture.ranking-family', 2002063, 1, 'points', 0, flags=1), 1)
            proposed.wallets['silver'] = 150000
            store._commit(proposed)
            result = self.session.social.create_family(self.session.role['actor_id'],
                dict(name='排行会话帮派', word='', logo=1, npc=0), request_key='d' * 64)
            family = result['family']['id']
            proposed = deepcopy(store.state)
            proposed.social['owned_family']['exp'] = 7654321
            store._commit(proposed)
            now[0] = boundary
            self.session.advance_ranking()
            build = self.session.ranking.settled(112, boundary)
            self.assertEqual(build['boards']['112'][0][:2], [family, 7654321])
            self.assertNotIn(str(family), build['actors'])
            self.assertIn(str(self.session.role['actor_id']), build['actors'])
            for version in (1, 2):
                packet = self.query(0x38A9, struct.pack('>Ii', 112, version))
                self.assertEqual(struct.unpack_from('>H', packet, 24)[0], 1)
                self.assertEqual(struct.unpack_from('>Q', packet, 26)[0], family)
            self.assertEqual(self.query(0x38B5, struct.pack('>iii', 2, 112, 113))[20:],
                             struct.pack('>ihih', 112, 1, 113, 0))
            self.assertEqual(self.query(0x38BF, struct.pack('>iIi', 1, 112, 2))[16:],
                             struct.pack('>IiH', 112, 2, 1))
            versions = self.query(0x38B9, struct.pack('>ii', 1, 112))
            self.assertEqual(versions[12:], struct.pack('>iIIIiii', 0, 1, 112, 1,
                                                       boundary, boundary, 1))
            before = store.path.read_bytes()
            self.assertEqual(self.query(0x38AD, struct.pack('>i', 112))[12:], struct.pack('>ii', 112, -1))
            self.assertEqual(store.path.read_bytes(), before)
            for version in (1, 2):
                effigy = self.query(0x38BD, struct.pack('>Ii', 112, version))
                self.assertEqual(struct.unpack_from('>i', effigy, 24)[0], 0)

    def test_week_boundary_freezes_real_rows_and_appearance_across_queries(self):
        from weekly_calendar_state import week_start
        from native_ranking_snapshots import RankingSnapshots
        self.flow.create(0)
        store = self.session.active[2].store
        boundary = week_start(int(store.wall_clock())) + 7 * 86400
        now = [boundary - 1]
        with patch.object(store, 'wall_clock', side_effect=lambda: now[0]):
            self.session.advance_ranking()
            self.assertIsNone(self.session.ranking.latest(158))
            now[0] = boundary
            self.session.advance_ranking()
            build = self.session.ranking.latest(158)
            self.assertEqual(build['time'], boundary)
            self.assertEqual({row[0] for row in build['boards']['158']},
                             {role['actor_id'] for role in self.session.roles.roles})
            expected_rank = self.session.ranking.rank(158, self.session.role['actor_id'])
            self.assertGreater(expected_rank, 0)
            appearance = self.query(0x38BD, struct.pack('>Ii', 158, 2))
            personal = self.query(0x38A9, struct.pack('>Ii', 158, 2))
            self.assertEqual(struct.unpack_from('>H', personal, 24)[0], expected_rank)
            self.assertEqual(self.query(0x38BF, struct.pack('>iIi', 1, 158, 2))[16:],
                             struct.pack('>IiH', 158, 2, expected_rank))
            self.assertEqual(self.query(0x38B5, struct.pack('>ii', 1, 158))[20:],
                             struct.pack('>ih', 158, expected_rank))
            versions = self.query(0x38B9, struct.pack('>ii', 1, 158))
            self.assertEqual(versions[12:], struct.pack('>iIIIiii', 0, 1, 158, 1,
                                                       boundary, boundary, expected_rank))
            raw = self.session.ranking.path.read_bytes()
            self.session.ranking = RankingSnapshots(self.session.ranking.path)
            self.session.role['name'] = '新的显示名字'
            self.session.profile['_ratings']['gongli'] = 1
            self.assertEqual(self.query(0x38BD, struct.pack('>Ii', 158, 2)), appearance)
            self.assertEqual(self.query(0x38A9, struct.pack('>Ii', 158, 2)), personal)
            self.assertEqual(self.session.ranking.path.read_bytes(), raw)
            status = self.query(0x38AF, struct.pack('>i', 158))
            self.assertEqual(struct.unpack('>ihhBi', status[12:]), (158, expected_rank, -1, 0, 0))
            from native_ranking_reward_catalog import catalog
            rule = catalog().resolve(158, expected_rank,
                                     build['actors'][str(self.session.role['actor_id'])]['level']).rule
            reward, = rule.rewards
            before = sum(item.count for item in store.state.items
                         if (item.template_id, item.flags) == (reward.template_id, int(reward.bound)))
            wallets = dict(store.state.wallets)
            packets = self.send(0x38AD, struct.pack('>i', 158))
            self.assertGreater(len(packets), 1)
            self.assertEqual(packets[0][12:], struct.pack('>ii', 158, 0))
            cpu = CPU(packets[0][12:])
            cpu.put('rdx', 0x38AE)
            cpu.put('r8', STREAM)
            self.assertEqual(cpu.run(0x3C0B350), (0, len(packets[0]) - 12))
            mall = self.session.active[2]
            self.assertEqual(mall.items.bag.items,
                             {(item.container, item.position): item for item in store.state.items})
            self.assertEqual(sum(item.count for item in store.state.items
                                 if (item.template_id, item.flags) == (reward.template_id, int(reward.bound))),
                             before + reward.quantity)
            self.assertEqual(store.state.wallets, wallets)
            self.assertEqual(struct.unpack('>ihhBi', self.query(0x38AF, struct.pack('>i', 158))[12:]),
                             (158, expected_rank, -1, 1, 0))
            claimed = store.path.read_bytes()
            repeated = self.send(0x38AD, struct.pack('>i', 158))
            self.assertGreater(len(repeated), 1)
            self.assertEqual(repeated[0][12:], struct.pack('>ii', 158, 0))
            self.assertEqual(store.path.read_bytes(), claimed)
            self.assertEqual(self.session.ranking.path.read_bytes(), raw)

    def test_late_weekly_request_does_not_backdate_current_scores(self):
        from weekly_calendar_state import week_start
        self.flow.create(0)
        store = self.session.active[2].store
        boundary = week_start(int(store.wall_clock())) + 7 * 86400
        now = [boundary - 1]
        with patch.object(store, 'wall_clock', side_effect=lambda: now[0]):
            self.session.advance_ranking()
            now[0] = boundary + 3600
            self.session.advance_ranking()
        self.assertIsNone(self.session.ranking.latest(158))

    def test_missed_week_hides_stale_snapshot_everywhere_but_version_history(self):
        from weekly_calendar_state import week_start
        self.flow.create(0)
        store = self.session.active[2].store
        boundary = week_start(int(store.wall_clock())) + 7 * 86400
        now = [boundary - 1]
        with patch.object(store, 'wall_clock', side_effect=lambda: now[0]):
            self.session.advance_ranking()
            now[0] = boundary
            self.session.advance_ranking()
            self.assertIsNotNone(self.session.ranking.latest(158))
            now[0] += 7 * 86400 + 1
            packet = self.query(0x38A5, struct.pack('>Ii', 158, 2))
            self.assertEqual(struct.unpack('>iIiI', packet[12:]), (0, 158, 2, 0))
            self.assertEqual(self.query(0x38B5, struct.pack('>ii', 1, 158))[12:], bytes(8))
            self.assertEqual(self.query(0x38BD, struct.pack('>Ii', 158, 2))[12:],
                             struct.pack('>Iiii', 158, 2, 0, 0))
            self.assertEqual(self.query(0x38BF, struct.pack('>iIi', 1, 158, 2))[16:],
                             struct.pack('>IiH', 158, 2, 0))
            self.assertEqual(self.query(0x38AF, struct.pack('>i', 158))[12:],
                             struct.pack('>ihhBi', 158, -1, -1, 0, -1))
            self.assertEqual(struct.unpack('>23i', self.query(0x38B7, bytes(4))[12:]),
                             (0, 0, 0, *([-1] * 20)))
            raw = store.path.read_bytes()
            self.assertEqual(self.query(0x38AD, struct.pack('>i', 158))[12:], struct.pack('>ii', 158, -1))
            self.assertEqual(store.path.read_bytes(), raw)
            rank = self.session.ranking.rank(158, self.session.role['actor_id'])
            self.assertEqual(self.query(0x38B9, struct.pack('>ii', 1, 158))[12:],
                             struct.pack('>iIIIiii', 0, 1, 158, 1, boundary, boundary, rank))

    def test_weekly_summary_freezes_both_tower_modes_and_survives_live_changes(self):
        from weekly_calendar_state import week_start
        from native_ranking_snapshots import RankingSnapshots
        from tianbofu_state import ensure
        self.flow.create(0)
        store = self.session.active[2].store
        proposed = deepcopy(store.state)
        modes = ensure(proposed.travel)['modes']
        modes[0].update(cleared=7, cleared_at=int(store.wall_clock()))
        modes[1].update(cleared=11, cleared_at=int(store.wall_clock()))
        with transaction_lock(store), purchase_save_guard:
            store.assert_current_save()
            store._commit(proposed)
        boundary = week_start(int(store.wall_clock())) + 7 * 86400
        now = [boundary - 1]
        with patch.object(store, 'wall_clock', side_effect=lambda: now[0]):
            self.session.advance_ranking()
            now[0] = boundary
            self.session.advance_ranking()
            summary = self.query(0x38B7, bytes(4))
            self.assertEqual(struct.unpack('>23i', summary[12:])[15:],
                             (-1, 11, -1, 7, *([-1] * 4)))
            proposed = deepcopy(store.state)
            modes = ensure(proposed.travel)['modes']
            modes[0].update(cleared=12, cleared_at=now[0])
            modes[1].update(cleared=17, cleared_at=now[0])
            with transaction_lock(store), purchase_save_guard:
                store.assert_current_save()
                store._commit(proposed)
            self.session.role['career'] = 13
            self.session.ranking = RankingSnapshots(self.session.ranking.path)
            before = {path: path.read_bytes() for path in self.flow.root.rglob('*.json')}
            self.assertEqual(self.query(0x38B7, bytes(4)), summary)
            self.assertEqual({path: path.read_bytes() for path in self.flow.root.rglob('*.json')}, before)

    def test_shensi_runtime_effigy_uses_saved_clears_and_snapshot_stays_empty(self):
        first = self.flow.create(2)
        store = self.session.active[2].store
        proposed = deepcopy(store.state)
        shensi_state.ensure(proposed.travel)['cleared'] = 7
        with transaction_lock(store), purchase_save_guard:
            store.assert_current_save()
            store._commit(proposed)
        second = self.flow.create(1)
        self.query(0x38A9, struct.pack('>Ii', 209, 1))
        before = {path: path.read_bytes() for path in self.flow.root.rglob('*.json')}

        runtime = self.query(0x38BD, struct.pack('>Ii', 209, 1))
        self.assertEqual(struct.unpack_from('>IiiQ', runtime, 12),
                         (209, 1, 1, first['actor_id']))
        snapshot = self.query(0x38BD, struct.pack('>Ii', 209, 2))
        self.assertEqual(snapshot[12:], struct.pack('>Iiii', 209, 2, 0, 0))
        self.assertEqual(self.send(0x38BD, struct.pack('>Ii', 209, 1),
                                   actor=first['actor_id']), [])
        personal = self.query(0x38A9, struct.pack('>Ii', 209, 1))
        self.assertEqual(struct.unpack_from('>H', personal, 24)[0], 0)
        self.assertEqual(self.session.role['actor_id'], second['actor_id'])
        self.assertEqual({path: path.read_bytes() for path in self.flow.root.rglob('*.json')}, before)

    def test_queries_use_selected_role_and_do_not_change_local_saves(self):
        first = self.flow.create(2)
        second = self.flow.create(1)
        self.assertEqual(self.session.role['actor_id'], second['actor_id'])
        # 预热已有会话恢复逻辑，随后检查整组排行操作的持久化结果。
        self.query(0x38A9, struct.pack('>Ii', 158, 1))
        before = {path: path.read_bytes() for path in self.flow.root.rglob('*.json')}

        requests = (
            (0x38A5, struct.pack('>Ii', 158, 1)),
            (0x38A7, struct.pack('>IiIIQ', 106, 1, 1, 20, 0x123456789)),
            (0x38A9, struct.pack('>Ii', 123, 1)),
            (0x38AD, struct.pack('>i', 158)),
            (0x38AF, struct.pack('>i', 158)),
            (0x38B1, struct.pack('>4i', 3, 158, 159, 158)),
            (0x38B3, bytes(4)),
            (0x38B5, struct.pack('>6i', 5, 63, 158, 159, 64, 106)),
            (0x38B7, bytes.fromhex('8fe0a638')),
            (0x38B9, struct.pack('>4i', 3, 158, 106, 158)),
            (0x38BD, struct.pack('>Ii', 158, 2)),
            (0x38BF, struct.pack('>iIiIiIi', 3, 158, 1, 158, 2, 123, 1)),
        )
        packets = {}
        for mid, body in requests:
            with self.subTest(mid=hex(mid)):
                packets[mid] = self.query(mid, body)
                self.assertEqual(self.send(mid, body, actor=first['actor_id']), [])
                malformed = flows.partner_request(mid, second['actor_id'], body)[:-1]
                self.assertEqual(self.session.handle_request(mid, malformed), [])

        self.assertEqual(packets[0x38B5][12:], bytes(8))
        self.assertEqual(packets[0x38BD][12:], struct.pack('>Iiii', 158, 2, 0, 0))
        runtime_packet = self.query(0x38BD, struct.pack('>Ii', 158, 1))
        runtime = CPU(runtime_packet[12:])
        runtime.put('rdx', 0x38BE)
        runtime.put('r8', STREAM)
        self.assertEqual(runtime.run(0x3C0B350), (0, len(runtime_packet) - 12))
        count = runtime.read(OUTPUT + 8, 4)
        self.assertEqual(count, len(self.session.roles.roles))
        self.assertEqual({runtime.read(OUTPUT + 12 + index * 0x12C6, 8)
                          for index in range(count)},
                         {role['actor_id'] for role in self.session.roles.roles})
        self.assertEqual(struct.unpack('>23i', packets[0x38B7][12:]),
                         (0, 0, 0, *([-1] * 20)))
        self.assertEqual(packets[0x38AD][12:], struct.pack('>ii', 158, -1))
        self.assertEqual(tuple(struct.iter_unpack('>ihhBi', packets[0x38B1][20:])),
                         ((158, -1, -1, 0, -1), (159, -1, -1, 0, -1),
                          (158, -1, -1, 0, -1)))
        personal = self.query(0x38A9, struct.pack('>Ii', 158, 1))
        rank = struct.unpack_from('>H', personal, 24)[0]
        self.assertGreater(rank, 0)
        self.assertEqual(tuple(struct.iter_unpack('>IiH', packets[0x38BF][16:])),
                         ((158, 1, rank), (158, 2, 0), (123, 1, 0)))
        self.assertEqual({path: path.read_bytes() for path in self.flow.root.rglob('*.json')}, before)

        self.flow.select(self.session, first)
        personal = self.query(0x38A9, struct.pack('>Ii', 158, 1))
        rank = struct.unpack_from('>H', personal, 24)[0]
        self.assertEqual(struct.unpack_from('>Q', personal, 26)[0], first['actor_id'])
        batch = self.query(0x38BF, struct.pack('>iIi', 1, 158, 1))
        self.assertEqual(batch[16:], struct.pack('>IiH', 158, 1, rank))
        self.assertEqual(self.send(0x38BF, struct.pack('>iIi', 1, 158, 1),
                                   actor=second['actor_id']), [])


if __name__ == '__main__':
    unittest.main()

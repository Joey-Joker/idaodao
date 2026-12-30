from pathlib import Path
import re
import struct
import sys
import threading
import unittest
from xml.etree import ElementTree
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent / 'mall')]
from emulate_empty_actor import CPU, OUTPUT

from actor_activity_state import day_start
from achievement_catalog import catalog as achievement_catalog
from achievement_progress import levels as achievement_levels
import native_gongli_ranking as ranking
from tianbofu_state import initial as initial_tianbofu
from weekly_calendar_state import week_start
import social_actor_protocol


ACTOR = 0x123456789
ROLE = {'actor_id': ACTOR, 'career': 0}


def request(mid, body):
    length = 28 + len(body)
    return (struct.pack('>III', length, mid, 0) + struct.pack('>I', 1)
            + struct.pack('>Q', ACTOR) + struct.pack('>I', mid) + body)


class GongliRankingTests(unittest.TestCase):
    def setUp(self):
        mall_store = SimpleNamespace(wall_clock=lambda: 123.9)
        mall_store.state = SimpleNamespace(wallets={}, social={'flowers': {'sent': [0] * 5,
                                                                           'received': [0] * 5},
                                                                  'alliance_id': 0},
                                           sailing_investment={}, wardrobe_achievements={},
                                           gongli_achievements={}, sailing_achievements={},
                                           achievements={'completed': {}}, renown={})
        mall_store.policies = {}
        mall_store.mono_clock = lambda: 0
        self.session = SimpleNamespace(
            role=ROLE,
            profile={'_ratings': {'gongli': 7654321, 'zhanli': 123456}},
            active=[None, None, SimpleNamespace(store=mall_store)],
            roles=SimpleNamespace(store=Path('offline_roles.json')),
            social=SimpleNamespace(lock=threading.RLock()),
        )
        self.load_roles = patch.object(ranking, 'load_roles', return_value=[])
        self.saved_roles = self.load_roles.start()
        self.addCleanup(self.load_roles.stop)
        families = patch.object(ranking, '_family_world', return_value={})
        families.start()
        self.addCleanup(families.stop)

    def handle(self, mid, body):
        return ranking.handle(mid, request(mid, body), self.session, None, None)

    def assert_standings(self, board, rows, *, period=1):
        counted, = self.handle(ranking.COUNT, struct.pack('>Ii', board, period))
        self.assertEqual(counted[12:], struct.pack('>iIiI', 0, board, period, len(rows)))
        for start in range(1, len(rows) + 3, 2):
            listed, = self.handle(ranking.DATA, struct.pack('>IiIIQ', board, period, start, 2, 9))
            page = rows[start - 1:start + 1]
            self.assertEqual(listed[12:40], struct.pack('>iIIiIII', 0, board, 0, period, len(rows), start, len(page)))
            now = int(self.session.active[2].store.wall_clock()) if period == 1 else 0
            self.assertEqual(listed[-12:], struct.pack('>iQ', now, 9))
            cpu = CPU(listed[12:])
            self.assertEqual(cpu.run(0x3a21840), (0, len(listed) - 12))
            for index, (actor, score) in enumerate(page):
                self.assert_decoded_entry(cpu, OUTPUT + 28 + index * 0x17a, board, actor, score)
        personal, = self.handle(ranking.SELF, struct.pack('>Ii', board, period))
        rank, score = next(((i, score) for i, (actor, score) in enumerate(rows, 1)
                            if actor == ACTOR), (0, 0))
        self.assertEqual(personal[12:26], struct.pack('>IIiH', board, period, 0, rank))
        cpu = CPU(personal[12:])
        self.assertEqual(cpu.run(0x3a21fb0), (0, len(personal) - 12))
        self.assert_decoded_entry(cpu, OUTPUT + 14, board, ACTOR, score)

    def assert_decoded_entry(self, cpu, base, board, actor, score):
        self.assertEqual(cpu.read(base, 8), 0 if board in (112, 113) else actor)
        if board in (112, 113, 146):
            return
        if board in ranking.TIANBOFU_BOARDS or board == ranking.SHENSI_BOARD:
            offset, width = 10, 2
        elif board in ranking.ISLAND_INVESTMENT_BOARDS or board in (49, 50, 51, 52, 106, 236):
            offset, width = 10, 8
        elif board == ranking.YULINGONG_BOARD:
            offset, width = 20, 4
        elif board in (39, 150, 153):
            offset, width = 14, 4
        else:
            offset, width = 10, 4
        self.assertEqual(cpu.read(base + offset, width), score)

    def test_count_reply_uses_saved_roles_and_native_type(self):
        packet, = self.handle(ranking.COUNT, struct.pack('>Ii', ranking.OVERALL, 1))
        self.assertEqual(struct.unpack_from('>III', packet), (28, ranking.COUNT + 1, ranking.COUNT + 1))
        self.assertEqual(packet[12:], struct.pack('>iIiI', 0, ranking.OVERALL, 1, 1))

    def test_list_reply_contains_rank_score_and_pagination_echo(self):
        body = struct.pack('>IiIIQ', ranking.OVERALL, 1, 1, 5, 9)
        packet, = self.handle(ranking.DATA, body)
        expected = (struct.pack('>iIIiIII', 0, ranking.OVERALL, 0, 1, 1, 1, 1)
                    + struct.pack('>QHi', ACTOR, 0, 7654321)
                    + struct.pack('>iQ', 123, 9))
        self.assertEqual(struct.unpack_from('>III', packet), (12 + len(expected), ranking.DATA + 1, ranking.DATA + 1))
        self.assertEqual(packet[12:], expected)

    def test_self_rank_reply_uses_same_top_entry(self):
        packet, = self.handle(ranking.SELF, struct.pack('>II', ranking.OVERALL, 1))
        expected = (struct.pack('>IIiH', ranking.OVERALL, 1, 0, 1)
                    + struct.pack('>QHi', ACTOR, 0, 7654321))
        self.assertEqual(packet[12:], expected)

    def test_runtime_capacity_matches_catalog_for_count_pages_and_personal_rank(self):
        board = ranking.SCHOOL_BOARD
        peers = [dict(actor_id=ACTOR + index, career=0) for index in range(1, 18)]
        self.saved_roles.return_value = peers
        with patch.object(ranking, '_role_data', return_value=({}, SimpleNamespace())), \
                patch.object(ranking, 'active_selection', return_value=()), \
                patch.object(ranking, 'compose_profile', return_value={
                    '_ratings': {'gongli': 8000000, 'zhanli': 200}}):
            counted, = self.handle(ranking.COUNT, struct.pack('>Ii', board, 1))
            self.assertEqual(struct.unpack('>iIiI', counted[12:]), (0, board, 1, 16))
            listed, = self.handle(ranking.DATA, struct.pack('>IiIIQ', board, 1, 16, 2, 9))
            self.assertEqual(struct.unpack_from('>iIIiIII', listed, 12),
                             (0, board, 0, 1, 16, 16, 1))
            cpu = CPU(listed[12:])
            self.assertEqual(cpu.run(0x3a21840), (0, len(listed) - 12))
            self.assert_decoded_entry(cpu, OUTPUT + 28, board, ACTOR + 16, 8000000)
            beyond, = self.handle(ranking.DATA, struct.pack('>IiIIQ', board, 1, 17, 2, 9))
            self.assertEqual(struct.unpack_from('>iIIiIII', beyond, 12),
                             (0, board, 0, 1, 16, 17, 0))
            personal, = self.handle(ranking.SELF, struct.pack('>Ii', board, 1))
            self.assertEqual(personal[12:], struct.pack('>IIiHQHi', board, 1, 0, 0, ACTOR, 0, 0))
            from native_ranking_query_source import RankingQuerySource
            self.assertEqual(RankingQuerySource(self.session, None, None).self_rank(board, 1), 0)
            with patch('native_ranking_query_source.load_roles', return_value=peers), \
                    patch('native_ranking_appearance.encode_role',
                          side_effect=lambda session, role: struct.pack('>Q', role['actor_id'])):
                actors, stamp = RankingQuerySource(self.session, None, None).period_actors(board, 1)
            self.assertEqual(actors, tuple(struct.pack('>Q', ACTOR + index) for index in range(1, 17)))
            self.assertEqual(stamp, 123)

    def test_scored_runtime_boards_apply_capacity_after_sorting(self):
        roles = [dict(actor_id=ACTOR + index, career=0) for index in range(101)]
        state = self.session.active[2].store.state
        with patch.object(ranking, '_role_data', return_value=({}, state)), \
                patch.object(ranking, 'flower_rank_score', return_value=10):
            rows = ranking._standings(self.session, reversed(roles), 61, 123, None, None)
        self.assertEqual(rows, [(ACTOR + index, 10) for index in range(100)])

    def test_settlement_ratings_are_fresh_once_per_actor_and_shared_across_boards(self):
        peer = dict(ROLE, actor_id=ACTOR + 1)
        self.session.base_profile = {'source': 'current_base'}
        peer_base = {'source': 'peer_base'}
        saved = self.session.active[2].store.state
        saved.travel = {'instance': None, 'pending': None}
        data = {ACTOR: (self.session.profile, saved), peer['actor_id']: (peer_base, saved)}
        values = {'gongli': 100, 'zhanli': 200}
        cache = {}
        with patch.object(ranking, 'compose_profile',
                          side_effect=lambda *a, **kw: {'_ratings': dict(values)}) as compose:
            for board, expected in ((158, 100), (159, 200), (176, 100)):
                self.assertEqual(ranking._standings(self.session, (ROLE, peer), board, 100, None, None,
                                                   saved_data=data, ratings_cache=cache),
                                 [(ACTOR, expected), (peer['actor_id'], expected)])
            self.assertEqual(compose.call_count, 2)
            self.assertIs(compose.call_args_list[0].args[0], self.session.base_profile)
            self.assertIs(compose.call_args_list[1].args[0], peer_base)
            values['gongli'] = 300
            self.assertEqual(ranking._standings(self.session, (ROLE, peer), 158, 101, None, None,
                                               saved_data=data, ratings_cache={}),
                             [(ACTOR, 300), (peer['actor_id'], 300)])
            self.assertEqual(compose.call_count, 4)

    def test_previous_period_has_no_local_snapshot(self):
        packet, = self.handle(ranking.COUNT, struct.pack('>Ii', ranking.OVERALL, 2))
        self.assertEqual(packet[12:], struct.pack('>iIiI', 0, ranking.OVERALL, 2, 0))

    def test_combat_power_uses_composed_combat_rating(self):
        body = struct.pack('>IiIIQ', ranking.COMBAT_POWER, 1, 1, 5, 9)
        packet, = self.handle(ranking.DATA, body)
        self.assertEqual(struct.unpack_from('>QHi', packet, 12 + 28), (ACTOR, 0, 123456))

    def test_charm_uses_saved_charm_total(self):
        with patch('wardrobe_achievements.role_charm', return_value=9876):
            body = struct.pack('>IiIIQ', ranking.CHARM, 1, 1, 5, 9)
            packet, = self.handle(ranking.DATA, body)
        self.assertEqual(struct.unpack_from('>QHQ', packet, 12 + 28), (ACTOR, 0, 9876))

    def test_school_board_uses_current_career_and_gongli(self):
        body = struct.pack('>IiIIQ', ranking.SCHOOL_BOARD, 1, 1, 5, 9)
        packet, = self.handle(ranking.DATA, body)
        self.assertEqual(struct.unpack_from('>QHi', packet, 12 + 28), (ACTOR, 0, 7654321))

    def test_career_combat_boards_use_matching_career_and_combat_rating(self):
        for career, board in enumerate(ranking.CAREER_COMBAT_BOARDS):
            with self.subTest(career=career, board=board):
                self.session.role = {'actor_id': ACTOR, 'career': career}
                body = struct.pack('>IiIIQ', board, 1, 1, 5, 9)
                packet, = self.handle(ranking.DATA, body)
                self.assertEqual(struct.unpack_from('>QHi', packet, 12 + 28), (ACTOR, 0, 123456))

    def test_saved_role_ratings_load_its_store_and_compose_its_profile(self):
        peer = {'actor_id': ACTOR + 1, 'career': 1}
        base, state = {'id': 1}, SimpleNamespace()
        items = SimpleNamespace(save_path=Path('role_inventory_peer.json'), equipment=())
        items_type, profile_for = Mock(return_value=items), Mock(return_value=base)
        with patch.object(ranking, 'PurchaseStore', return_value=SimpleNamespace(state=state)) as purchase, \
                patch.object(ranking, 'active_selection', return_value=()) as selection, \
                patch.object(ranking, 'compose_profile', return_value={
                    '_ratings': {'gongli': 7654322, 'zhanli': 123457}}) as compose:
            rows = ranking._standings(self.session, [self.session.role, peer], 158, 123, items_type, profile_for)
        self.assertEqual(rows, [(ACTOR + 1, 7654322), (ACTOR, 7654321)])
        profile_for.assert_called_once_with(peer)
        items_type.assert_called_once_with(ACTOR + 1, None, profile=base)
        store = self.session.active[2].store
        purchase.assert_called_once_with(items.save_path.with_suffix('.mall.json'), ACTOR + 1, store.policies,
                                         initial_equipped=(), wall_clock=store.wall_clock, mono_clock=store.mono_clock)
        selection.assert_called_once_with(state, 123)
        compose.assert_called_once_with(base, state, fashion_now=123, manor_imprints=())

    def test_school_and_career_boards_filter_saved_roles_for_all_reply_types(self):
        peer = {'actor_id': ACTOR + 1, 'career': 0}
        foreign = {'actor_id': ACTOR + 2, 'career': 1}
        stale_self = {'actor_id': ACTOR, 'career': 31}
        self.saved_roles.return_value = [peer, foreign, stale_self]
        data = {ACTOR: (self.session.profile, self.session.active[2].store.state),
                ACTOR + 1: ({}, SimpleNamespace())}
        with patch.object(ranking, '_role_data', side_effect=lambda session, role, *args: data[role['actor_id']]), \
                patch.object(ranking, 'active_selection', return_value=()), \
                patch.object(ranking, 'compose_profile', return_value={
                    '_ratings': {'gongli': 7654322, 'zhanli': 123456}}):
            for career, gongli, combat in zip(range(14), (*range(176, 188), 203, 213),
                                               (*range(188, 200), 204, 214)):
                self.session.role = {'actor_id': ACTOR, 'career': career}
                peer['career'], foreign['career'] = career, (career + 1) % 14
                for board, rows in ((53, [(ACTOR + 1, 7654322), (ACTOR, 7654321)]),
                                    (gongli, [(ACTOR + 1, 7654322), (ACTOR, 7654321)]),
                                    (combat, [(ACTOR, 123456), (ACTOR + 1, 123456)])):
                    with self.subTest(career=career, board=board):
                        self.assert_standings(board, rows)
            self.saved_roles.return_value = [peer, stale_self]
            self.assert_standings(176, [])

    def test_tianbofu_boards_filter_all_fourteen_careers(self):
        self.session.role = {'actor_id': ACTOR, 'career': 13}
        current = initial_tianbofu()
        current['modes'][0].update(cleared=2, cleared_at=10, best_time=27, best_round=1)
        current['modes'][1].update(cleared=1, cleared_at=11, best_time=24, best_round=1)
        self.session.active[2].store.state.travel = {'tianbofu': current}
        self.saved_roles.return_value = [dict(actor_id=ACTOR + 1 + career, career=career)
                                         for career in range(14)]
        data = {ACTOR: self.session.active[2].store.state}
        for role in self.saved_roles.return_value:
            tower = initial_tianbofu()
            for mode, cleared in enumerate((20 + role['career'], 3 + role['career'])):
                tower['modes'][mode].update(cleared=cleared, cleared_at=10, best_time=20, best_round=1)
            data[role['actor_id']] = SimpleNamespace(travel={'tianbofu': tower})
        with patch.object(ranking, '_role_data', side_effect=lambda session, role, *args: ({}, data[role['actor_id']])):
            for career, elite, general in zip(range(14), (*range(122, 134), 207, 216),
                                                (*range(134, 146), 208, 217)):
                for board, score, own_score in ((elite, 20 + career, 2), (general, 3 + career, 1)):
                    with self.subTest(career=career, board=board):
                        rows = [(ACTOR + 1 + career, score)]
                        if career == 13:
                            rows.append((ACTOR, own_score))
                        self.assert_standings(board, rows)

    def test_tianbofu_pages_keep_score_time_and_actor_order(self):
        roles = [dict(actor_id=ACTOR + i, career=int(i == 4)) for i in range(1, 5)]
        self.saved_roles.return_value = roles
        data = {}
        for actor, cleared, seconds in ((ACTOR, 10, 25), (ACTOR + 1, 10, 15),
                                        (ACTOR + 2, 10, 25), (ACTOR + 3, 9, 1),
                                        (ACTOR + 4, 50, 1)):
            tower = initial_tianbofu()
            for mode in tower['modes'][:2]:
                mode.update(cleared=cleared, cleared_at=10, best_time=seconds, best_round=cleared)
            data[actor] = SimpleNamespace(travel={'tianbofu': tower})
        with patch.object(ranking, '_role_data', side_effect=lambda session, role, *args: ({}, data[role['actor_id']])):
            for board in (122, 134):
                with self.subTest(board=board):
                    self.assert_standings(board, [(ACTOR + 1, 10), (ACTOR, 10),
                                                  (ACTOR + 2, 10), (ACTOR + 3, 9)])
            for state in data.values():
                state.travel['tianbofu'] = initial_tianbofu()
            self.assert_standings(122, [])

    def test_tianbofu_metadata_and_sort_ignore_faster_times_from_earlier_rounds(self):
        roles = [self.session.role, dict(actor_id=ACTOR + 1, career=0),
                 dict(actor_id=ACTOR + 2, career=0), dict(actor_id=ACTOR + 3, career=1)]
        self.saved_roles.return_value = roles
        data = {}
        for role, best_round, seconds in zip(roles, (1, 10, 2, 10), (1, 30, 2, 1)):
            tower = initial_tianbofu()
            for mode in tower['modes'][:2]:
                mode.update(cleared=10, cleared_at=10, best_time=seconds, best_round=best_round)
            data[role['actor_id']] = SimpleNamespace(travel={'tianbofu': tower})
        with patch.object(ranking, '_role_data', side_effect=lambda session, role, *args: ({}, data[role['actor_id']])):
            for board in (122, 134):
                with self.subTest(board=board):
                    expected = [(ACTOR + 1, 10), (ACTOR, 10), (ACTOR + 2, 10)]
                    self.assert_standings(board, expected)
                    metadata = {}
                    rows = ranking._standings(self.session, roles, board, 123, None, None, metadata=metadata)
                    self.assertEqual(rows, expected)
                    self.assertEqual(metadata, {ACTOR: {'career': 0},
                                                ACTOR + 1: {'career': 0, 'duration': 30},
                                                ACTOR + 2: {'career': 0}})

    def test_tianbofu_board_uses_saved_clear_progress_and_best_time_tie_break(self):
        self.session.active[2].store.state.travel = {
            'tianbofu': {
                'assist_flag': 0,
                'modes': [
                    dict(cleared=2, cleared_at=10, best_time=27, best_round=1, claimed=[1]),
                    dict(cleared=1, cleared_at=11, best_time=24, best_round=1, claimed=[]),
                    dict(cleared=0, cleared_at=0, best_time=0, best_round=0, claimed=[]),
                ],
            },
        }
        count, = self.handle(ranking.COUNT, struct.pack('>Ii', 122, 1))
        self.assertEqual(count[12:], struct.pack('>iIiI', 0, 122, 1, 1))
        body = struct.pack('>IiIIQ', 134, 1, 1, 5, 9)
        packet, = self.handle(ranking.DATA, body)
        self.assertEqual(struct.unpack_from('>QHhhi', packet, 12 + 28), (ACTOR, 0, 1, 0, 24))

    def test_shensi_board_uses_saved_clear_progress(self):
        self.session.active[2].store.state.travel = {
            'shensi_progress': dict(season=2, cleared=14, experience_history={}),
        }
        self.assert_standings(ranking.SHENSI_BOARD, [(ACTOR, 14)])
        self.session.active[2].store.state.travel['shensi_progress']['cleared'] = 0
        self.assert_standings(ranking.SHENSI_BOARD, [])

    def test_yulingong_finish_time_board_does_not_score_cleared_nodes(self):
        # 原始 RankCfgTable: 151 = RANKING_BOARD_YULINGONG_FINI_TIME。
        self.session.active[2].store.state.travel = {
            'yulingong': dict(stamina=100, stamina_at=1, cleared_nodes=[1, 2, 5]),
        }
        for period in (1, 2):
            with self.subTest(period=period):
                self.assert_standings(ranking.YULINGONG_BOARD, [], period=period)

    def test_island_investment_board_uses_saved_island_totals(self):
        self.session.active[2].store.state.sailing_investment = {
            'a' * 64: {'island_id': 2, 'amount': 250},
        }
        board = 91
        count, = self.handle(ranking.COUNT, struct.pack('>Ii', board, 1))
        self.assertEqual(count[12:], struct.pack('>iIiI', 0, board, 1, 1))
        listed, = self.handle(ranking.DATA, struct.pack('>IiIIQ', board, 1, 1, 5, 9))
        self.assertEqual(struct.unpack_from('>QHQ', listed, 12 + 28), (ACTOR, 0, 250))
        personal, = self.handle(ranking.SELF, struct.pack('>II', board, 1))
        self.assertEqual(struct.unpack_from('>H', personal, 12 + 12), (1,))
        self.assertEqual(struct.unpack_from('>QHQ', personal, 12 + 14), (ACTOR, 0, 250))
        self.assertNotIn(board, ranking.LOCAL_EMPTY_BOARDS)

    def test_island_investment_combines_legacy_and_current_receipts(self):
        self.session.active[2].store.state.sailing_investment = {
            'a' * 64: 100,
            'b' * 64: {'island_id': 2, 'amount': 150},
            'c' * 64: {'island_id': 2, 'amount': 75},
        }
        self.assert_standings(91, [(ACTOR, 325)])
        for board in (90, 92, 104):
            with self.subTest(board=board):
                self.assert_standings(board, [])

    def test_achievement_boards_use_saved_scores_by_line(self):
        definitions = achievement_catalog()['definitions']
        completed = {str(aid): 1 for aid, row in (
            next((int(aid), row) for aid, row in definitions.items()
                 if row['eAchvLineType'] == line and row['dwAchvPoint'] > 0)
            for line in range(4))}
        state = SimpleNamespace(wardrobe_achievements={}, gongli_achievements={},
                               sailing_achievements={},
                               achievements={'completed': completed, 'claimed_levels': {}})
        self.session.active[2].store.state = state
        scores = achievement_levels(state)
        self.assertTrue(all(row[2] > 0 for row in scores))
        for line, board in enumerate(range(80, 84)):
            with self.subTest(board=board):
                self.assert_standings(board, [(ACTOR, scores[line][2])])
        self.assert_standings(88, [(ACTOR, sum(row[2] for row in scores))])

    def test_flower_rank_uses_current_weekly_and_daily_saved_scores(self):
        now = 1_700_000_000
        self.session.active[2].store.wall_clock = lambda: now
        self.session.active[2].store.state.social['flowers'] = {
            'sent': [50, 12, week_start(now), 4, day_start(now)],
            'received': [70, 14, week_start(now), 7, day_start(now)],
        }
        for board, score in ((61, 12), (62, 4), (63, 14), (64, 7)):
            body = struct.pack('>IiIIQ', board, 1, 1, 5, 9)
            packet, = self.handle(ranking.DATA, body)
            self.assertEqual(struct.unpack_from('>QHi', packet, 12 + 28), (ACTOR, 0, score))

    def test_flower_count_excludes_roles_without_a_current_period_score(self):
        packet, = self.handle(ranking.COUNT, struct.pack('>Ii', 64, 1))
        self.assertEqual(packet[12:], struct.pack('>iIiI', 0, 64, 1, 0))

    def test_expired_flower_periods_do_not_change_lifetime_scores(self):
        now = 1_700_000_000
        self.session.active[2].store.wall_clock = lambda: now
        self.session.active[2].store.state.social['flowers'] = {
            'sent': [50, 12, week_start(now) - 604800, 4, day_start(now) - 86400],
            'received': [70, 14, week_start(now) - 604800, 7, day_start(now) - 86400],
        }
        for board in (61, 62, 63, 64):
            with self.subTest(board=board):
                self.assert_standings(board, [])
        self.assert_standings(77, [(ACTOR, 50)])
        self.assert_standings(78, [(ACTOR, 70)])

    def test_previous_period_never_uses_current_scores_or_roles(self):
        with patch.object(ranking, '_role_data', side_effect=AssertionError('读取了当前期分数')):
            for board in (53, 61, 64, 77, 80, 81, 82, 83, 88, 90, 91, 106, 122, 134, 151, 158, 159,
                          176, 188, 203, 204, 207, 208, 209, 213, 214, 216, 217):
                with self.subTest(board=board):
                    self.assert_standings(board, [], period=2)

    def test_visible_nonlocal_boards_return_empty_current_results(self):
        for board in ranking.LOCAL_EMPTY_BOARDS:
            with self.subTest(board=board):
                packet, = self.handle(ranking.COUNT, struct.pack('>Ii', board, 1))
                self.assertEqual(packet[12:], struct.pack('>iIiI', 0, board, 1, 0))

    def test_captured_extra_boards_reply_empty_without_reading_unproven_scores(self):
        boards = (35, 108, 109, 110, 111, 116, 117, 149, 200, 201)
        with patch.object(ranking, '_role_data', side_effect=AssertionError('无来源榜读取了角色积分')):
            for board in boards:
                for period in (1, 2):
                    with self.subTest(board=board, period=period):
                        counted, = self.handle(ranking.COUNT, struct.pack('>Ii', board, period))
                        self.assertEqual(counted[12:], struct.pack('>iIiI', 0, board, period, 0))
                        listed, = self.handle(ranking.DATA, struct.pack('>IiIIQ', board, period, 1, 20, 9))
                        self.assertEqual(struct.unpack_from('>iIIiIII', listed, 12),
                                         (0, board, 0, period, 0, 1, 0))
                        personal, = self.handle(ranking.SELF, struct.pack('>Ii', board, period))
                        self.assertEqual(personal[12:26], struct.pack('>IIiH', board, period, 0, 0))
                        for packet, decoder in ((listed, 0x3a21840), (personal, 0x3a21fb0)):
                            cpu = CPU(packet[12:])
                            self.assertEqual(cpu.run(decoder), (0, len(packet) - 12))

    def test_fish_race_does_not_score_ordinary_fishing_weight(self):
        self.session.active[2].store.state.identity = {'activities': {'fishing': {
            'version': 1, 'session': {}, 'completed': 100, 'successes': 100, 'total_weight': 1_000_000,
        }}}
        for period in (1, 2):
            with self.subTest(period=period):
                self.assert_standings(65, [], period=period)

    def test_visible_nonlocal_board_returns_list_and_self_rank_packets(self):
        board = 150
        listed, = self.handle(ranking.DATA, struct.pack('>IiIIQ', board, 1, 1, 10, 0))
        self.assertEqual(listed[4:8], struct.pack('>I', ranking.DATA + 1))
        self.assertEqual(listed[12:], struct.pack('>iIIiIIIiQ', 0, board, 0, 1, 0, 1, 0, 123, 0))
        personal, = self.handle(ranking.SELF, struct.pack('>II', board, 1))
        self.assertEqual(personal[4:8], struct.pack('>I', ranking.SELF + 1))
        self.assertEqual(personal[12:], struct.pack('>IIiHQHii', board, 1, 0, 0, ACTOR, 0, 0, 0))

    def test_all_rank_summary_board_ids_have_count_list_and_self_handlers(self):
        self.assertEqual(len(ranking.RANK_SUMMARY_BOARDS), 35)
        with patch('wardrobe_achievements.role_charm', return_value=9876):
            for board in ranking.RANK_SUMMARY_BOARDS:
                with self.subTest(board=board):
                    count, = self.handle(ranking.COUNT, struct.pack('>Ii', board, 1))
                    listed, = self.handle(ranking.DATA, struct.pack('>IiIIQ', board, 1, 1, 10, 0))
                    personal, = self.handle(ranking.SELF, struct.pack('>II', board, 1))
                    self.assertEqual(count[4:8], struct.pack('>I', ranking.COUNT + 1))
                    self.assertEqual(listed[4:8], struct.pack('>I', ranking.DATA + 1))
                    self.assertEqual(personal[4:8], struct.pack('>I', ranking.SELF + 1))

    def test_all_rank_reward_table_types_have_per_board_handlers(self):
        path = Path(__file__).resolve().parents[1] / 'static/gifts/Data_Table_Rank_RankRewardTable.xml'
        source = re.sub(r'\s+\[XlsProp\]="[^"]*"', '', path.read_text(encoding='utf-8'))
        table = ElementTree.fromstring(source)
        boards = {int(row.attrib['iRankType']) for row in table.iter('m_Items')
                  if 'iRankType' in row.attrib}
        self.assertFalse(boards - ranking.SUPPORTED_BOARDS, sorted(boards - ranking.SUPPORTED_BOARDS))

        self.session.active[2].store.state.travel = {}
        with patch('wardrobe_achievements.role_charm', return_value=9876):
            for board in sorted(boards):
                with self.subTest(board=board):
                    count, = self.handle(ranking.COUNT, struct.pack('>Ii', board, 1))
                    listed, = self.handle(ranking.DATA, struct.pack('>IiIIQ', board, 1, 1, 10, 0))
                    personal, = self.handle(ranking.SELF, struct.pack('>II', board, 1))
                    self.assertEqual(count[4:8], struct.pack('>I', ranking.COUNT + 1))
                    self.assertEqual(listed[4:8], struct.pack('>I', ranking.DATA + 1))
                    self.assertEqual(personal[4:8], struct.pack('>I', ranking.SELF + 1))

    def test_unrelated_board_is_left_for_its_own_handler(self):
        self.assertIsNone(self.handle(ranking.COUNT, struct.pack('>Ii', 87, 1)))

    def test_rank_actor_detail_callback_is_supported(self):
        body = struct.pack('>iQi', 1, ACTOR, 8) + struct.pack('<ii', 0x0D, 0)
        query = request(social_actor_protocol.QUERY_REQ, body)
        decoded = social_actor_protocol.decode_request(query, ACTOR)
        self.assertEqual(decoded, {'actors': (ACTOR,), 'callback': struct.pack('<ii', 0x0D, 0)})

    def test_rank_list_actor_detail_callback_is_supported(self):
        body = struct.pack('>iQi', 1, ACTOR, 8) + struct.pack('<ii', 0x10, 0)
        query = request(social_actor_protocol.QUERY_REQ, body)
        decoded = social_actor_protocol.decode_request(query, ACTOR)
        self.assertEqual(decoded, {'actors': (ACTOR,), 'callback': struct.pack('<ii', 0x10, 0)})


if __name__ == '__main__':
    unittest.main()

"""Check extra ranking scores against saved sources and local XML tables."""
from pathlib import Path
import sys
from types import SimpleNamespace
from copy import deepcopy
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from achievement_catalog import catalog as achievement_catalog
from native_ranking_extra_scores import ACHIEVEMENT_BOARDS, UNAVAILABLE, score


TARGET_NAMES = {
    35: 'Rankboard_contest_duanwei',
    80: 'achv_score_1',
    81: 'achv_score_2',
    82: 'achv_score_3',
    83: 'achv_score_4',
    88: 'achv_score_all',
    108: 'RANK_BOARD_FAME_TOTAL_A5',
    109: 'RANK_BOARD_FAME_TOTAL_A6',
    110: 'RANK_BOARD_FAME_WEEKLY_A5',
    111: 'RANK_BOARD_FAME_WEEKLY_A6',
    116: 'RANK_BOARD_UNION_EXP_5',
    117: 'RANK_BOARD_UNION_EXP_6',
    149: 'RANKING_BOARD_BATTLEFIELD_DUANWEI_ALL_SVR',
    151: 'RANKING_BOARD_YULINGONG_FINI_TIME',
    200: 'RANKING_BOARD_SUMERU_XINLI_POINT',
    201: 'RANKING_BOARD_YULINGONG_SHENYUAN',
}


def state_with_achievements(*, general=(), wardrobe=(), gongli=(), sailing=(), renown=None, alliance=5):
    return SimpleNamespace(
        achievements={'completed': {str(aid): 1 for aid in general}},
        wardrobe_achievements={aid: 1 for aid in wardrobe},
        gongli_achievements={aid: 1 for aid in gongli},
        sailing_achievements={aid: 1 for aid in sailing},
        renown=renown or {},
        social={'alliance_id': alliance},
    )


class ExtraRankingScoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = ROOT / 'static/ranking/RankCfgTable.xml'
        root = ElementTree.fromstring(path.read_text(encoding='utf-8-sig').replace('[XlsProp]', 'XlsProp'))
        cls.rank_names = {int(row.attrib['iRankType']): row.attrib['iRankTypeName']
                          for row in root.iter('m_Items') if 'iRankType' in row.attrib}

    def test_target_board_names_match_original_rank_table(self):
        self.assertEqual({board: self.rank_names[board] for board in TARGET_NAMES}, TARGET_NAMES)
        self.assertEqual(set(TARGET_NAMES), {88} | set(ACHIEVEMENT_BOARDS) | set(UNAVAILABLE))
        self.assertEqual(ACHIEVEMENT_BOARDS, dict(enumerate(range(4), start=80)))

    def test_achievement_boards_sum_saved_local_line_points(self):
        definitions = achievement_catalog()['definitions']
        ids = {}
        for line in range(4):
            ids[line] = next(int(aid) for aid, row in definitions.items()
                             if row['eAchvLineType'] == line and row['dwAchvPoint'] > 0)
        state = state_with_achievements(general=(ids[0],), wardrobe=(ids[1],),
                                        gongli=(ids[2],), sailing=(ids[3],))
        for board, line in ACHIEVEMENT_BOARDS.items():
            with self.subTest(board=board):
                row = definitions[str(ids[line])]
                self.assertEqual(score(board, {}, state, 0), row['dwAchvPoint'])

    def test_achievement_lines_use_points_instead_of_other_achievement_score(self):
        definitions = achievement_catalog()['definitions']
        for board, aid, points, other_score in ((80, 7200, 50, 0),
                                                (82, 7296, 450, 300),
                                                (83, 14001, 10, 0)):
            with self.subTest(board=board, achievement=aid):
                row = definitions[str(aid)]
                self.assertEqual((row['dwAchvPoint'], row['iAchvScore']), (points, other_score))
                self.assertEqual(row['eAchvLineType'], ACHIEVEMENT_BOARDS[board])
                self.assertEqual(score(board, {}, state_with_achievements(general=(aid,)), 0), points)

    def test_achievement_lines_count_same_id_once_across_completion_containers(self):
        ids = (7200, 7296, 14001)
        state = state_with_achievements(general=ids, wardrobe=ids, gongli=ids, sailing=ids)
        before = deepcopy(state)
        self.assertEqual({board: score(board, {}, state, 0) for board in ACHIEVEMENT_BOARDS},
                         {80: 50, 81: 0, 82: 450, 83: 10})
        self.assertEqual(state, before)

    def test_achievement_total_counts_unique_completions_across_all_saved_sources(self):
        definitions = achievement_catalog()['definitions']
        ids = [next(int(aid) for aid, row in definitions.items()
                    if row['eAchvLineType'] == line and row['dwAchvPoint'] > 0)
               for line in range(4)]
        state = state_with_achievements(general=(ids[0], ids[1]), wardrobe=(ids[1],),
                                        gongli=(ids[2],), sailing=(ids[3],))
        before = deepcopy(state)
        expected = sum(definitions[str(aid)]['dwAchvPoint'] for aid in ids)
        self.assertEqual(score(88, {}, state, 0), expected)
        self.assertEqual(score(88, {}, state, 0),
                         sum(score(board, {}, state, 0) for board in ACHIEVEMENT_BOARDS))
        self.assertEqual(state, before)
        self.assertEqual(score(88, {}, state_with_achievements(), 0), 0)

    def test_achievement_total_uses_points_instead_of_other_achievement_score(self):
        definitions = achievement_catalog()['definitions']
        aid = 21111
        row = definitions[str(aid)]
        self.assertEqual((row['dwAchvPoint'], row['iAchvScore']), (180, 200))
        self.assertEqual(score(88, {}, state_with_achievements(general=(aid,)), 0),
                         row['dwAchvPoint'])

    def test_achievement_total_count_pages_and_self_share_ordered_saved_points(self):
        import native_gongli_ranking as ranking
        from static import test_gongli_ranking as fixtures
        fixture = fixtures.GongliRankingTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        definitions = achievement_catalog()['definitions']
        ids = [int(aid) for aid, row in definitions.items() if row['dwAchvPoint'] > 0][:2]
        actor = fixtures.ACTOR
        states = {actor: state_with_achievements(general=(ids[0],)),
                  actor + 1: state_with_achievements(general=ids),
                  actor + 2: state_with_achievements(general=(ids[0],)),
                  actor + 3: state_with_achievements()}
        before = deepcopy(states)
        fixture.saved_roles.return_value = [dict(actor_id=rid, career=0) for rid in states]
        points = definitions[str(ids[0])]['dwAchvPoint']
        total = sum(definitions[str(aid)]['dwAchvPoint'] for aid in ids)
        with patch.object(ranking, '_role_data',
                          side_effect=lambda _session, role, *_args: ({}, states[role['actor_id']])):
            fixture.assert_standings(88, [(actor + 1, total), (actor, points), (actor + 2, points)])
        self.assertEqual(states, before)
        self.assertNotIn(88, ranking.LOCAL_EMPTY_BOARDS)

    def test_unverified_cumulative_fame_does_not_use_current_balance(self):
        for board in (108, 109):
            self.assertIn(board, UNAVAILABLE)
            for alliance in (5, 6):
                for current in (0, 1234, 0xFFFFFFFF):
                    with self.subTest(board=board, alliance=alliance, current=current):
                        state = state_with_achievements(
                            renown={'dwFame_cur_value': current, 'dwFame_period_value': 56},
                            alliance=alliance)
                        before = deepcopy(state)
                        self.assertIsNone(score(board, {}, state, 0))
                        self.assertEqual(state, before)

    def test_boards_without_a_matching_saved_role_score_are_unavailable(self):
        state = state_with_achievements()
        for board, reason in UNAVAILABLE.items():
            with self.subTest(board=board):
                self.assertTrue(reason)
                self.assertIsNone(score(board, {}, state, 0))

    def test_sumeru_xml_contains_reward_amounts_not_a_saved_total(self):
        path = ROOT / 'static/gifts/Data_Table_SumeruCollect_SumeruCollectCondRewardTable.xml'
        root = ElementTree.fromstring(path.read_text(encoding='utf-8-sig').replace('[XlsProp]', 'XlsProp'))
        rewards = [row.attrib['iRewardXinliPoint'] for row in root.iter('mItems')
                   if 'iRewardXinliPoint' in row.attrib]
        self.assertTrue(rewards)
        self.assertTrue(all(int(value) > 0 for value in rewards))
        self.assertIn(200, UNAVAILABLE)

    def test_yulingong_rank_reward_table_labels_board_151_as_race(self):
        rank_path = ROOT / 'static/gifts/Data_Table_Rank_RankRewardTable.xml'
        rank_root = ElementTree.fromstring(rank_path.read_text(encoding='utf-8-sig').replace('[XlsProp]', 'XlsProp'))
        rewards = [row.attrib for row in rank_root.iter('m_Items') if row.attrib.get('iRankType') == '151']
        self.assertTrue(rewards)
        self.assertTrue(all(row['szRankName'] == '羽林宫终局排行' for row in rewards))
        show_path = ROOT / 'static/gifts/Data_Table_Rank_RankRewardShowTable.xml'
        show_root = ElementTree.fromstring(show_path.read_text(encoding='utf-8-sig').replace('[XlsProp]', 'XlsProp'))
        self.assertTrue(any(row.attrib.get('nRewardId') in {r['iId'] for r in rewards}
                            and row.attrib.get('szSubPageName') == '竞速榜排名奖励'
                            for row in show_root.iter('m_Items')))


if __name__ == '__main__':
    unittest.main()

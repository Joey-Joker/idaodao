"""核对独立排行资源的完整性、原始字段和已知榜型。"""
import hashlib
from pathlib import Path
import sys
import unittest
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from native_ranking_catalog import SOURCE, catalog


class RankingCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = SOURCE.read_bytes()
        cls.rows = catalog()

    def test_original_slice_integrity(self):
        self.assertEqual(len(self.raw), 106374)
        self.assertEqual(
            hashlib.sha256(self.raw).hexdigest(),
            '811fa4e3cd9be9432801a79e937d7aa76396f7c47ba1f5dc930f15ba0443af53')
        self.assertIn(b'[XlsProp]="1"', self.raw)

    def test_all_rows_preserve_original_attributes(self):
        root = ElementTree.fromstring(self.raw.replace(b'[XlsProp]', b'XlsProp'))
        original = [row.attrib for row in root.iter('m_Items')
                    if 'iRankType' in row.attrib]
        self.assertEqual(len(original), 249)
        self.assertEqual(len(self.rows), 249)
        self.assertEqual(set(self.rows), set(range(253)) - {22, 155, 156, 157})
        for row in original:
            with self.subTest(board=row['iRankType']):
                self.assertEqual(self.rows[int(row['iRankType'])], row)
                self.assertTrue(all(isinstance(value, str) for value in
                                    self.rows[int(row['iRankType'])].values()))

    def test_catalog_is_cached(self):
        self.assertIs(catalog(), self.rows)
        self.assertIs(catalog()[158], self.rows[158])

    def test_career_board_names(self):
        careers = ('WUDANG', 'HUASHAN', 'BADAO', 'GAIBANG', 'TANGMEN', 'WUDU',
                   'SHAOLIN', 'BAIHUA', 'SHENDAO', 'YIHUA', 'CONGLONG', 'XUEYI',
                   'CHANGSHENG', 'WANXIANG')
        for rating, boards in (('GONGLI', (*range(176, 188), 203, 213)),
                               ('ZHANLI', (*range(188, 200), 204, 214))):
            for board, career in zip(boards, careers):
                with self.subTest(board=board):
                    self.assertEqual(self.rows[board]['iRankTypeName'],
                                     f'RANKING_BOARD_HIGHEST_{rating}_{career}')
        for mode, boards in (('NORMAL', (*range(122, 134), 207, 216)),
                             ('ELITE', (*range(134, 146), 208, 217))):
            for career, board in enumerate(boards):
                with self.subTest(board=board):
                    self.assertEqual(self.rows[board]['iRankTypeName'],
                                     f'RANKING_BOARD_TOWER_{mode}_ROUND_CAREER_{career}')

    def test_island_investment_boards(self):
        actual = {board: row['iRankTypeName'] for board, row in self.rows.items()
                  if row['iRankTypeName'].startswith('RANK_BOARD_GLOBAL_ISLAND_INVEST_')}
        self.assertEqual(actual, {board: f'RANK_BOARD_GLOBAL_ISLAND_INVEST_{island}'
                                  for island, board in enumerate(range(90, 105), 1)})
        for board in actual:
            row = self.rows[board]
            with self.subTest(board=board):
                self.assertEqual(
                    tuple(row[key] for key in ('enRefreshType', 'iRefreshWeekDay',
                                               'iRefreshHour', 'iRefreshMin',
                                               'bAutoReset', 'iRewardGroupID')),
                    ('REFRESH_PERIOD_WEEKLY', '7', '23', '59', 'FALSE', '21'))

    def test_primary_refresh_fields_remain_literal(self):
        expected = {
            0: ('REFRESH_PERIOD_DAILY', '0', '0', '22', '1'),
            3: ('REFRESH_PERIOD_WEEKLY', '7', '0', '3', '3'),
            39: ('REFRESH_PERIOD_WEEKLY', '1', '0', '0', '0'),
            49: ('REFRESH_PERIOD_NONE', '0', '0', '22', '1'),
            151: ('REFRESH_PERIOD_WEEKLY', '0', '0', '22', '0'),
            209: ('REFRESH_PERIOD_WEEKLY', '0', '0', '22', '0'),
        }
        for board, values in expected.items():
            with self.subTest(board=board):
                self.assertEqual(tuple(self.rows[board][key] for key in
                                       ('enRefreshType', 'iRefreshWeekDay',
                                        'iRefreshMonthDay', 'iRefreshHour', 'iRefreshMin')),
                                 values)

    def test_secondary_refresh_and_absent_fields(self):
        fields = ('enRefreshType_1', 'iRefreshWeekDay_1', 'iRefreshMonthDay_1',
                  'iRefreshHour_1', 'iRefreshMin_1')
        for board in (37, 38):
            with self.subTest(board=board):
                self.assertEqual(tuple(self.rows[board][key] for key in fields),
                                 ('REFRESH_PERIOD_WEEKLY', '0', '0', '0', '0'))
        self.assertEqual(tuple(self.rows[151][key] for key in fields),
                         ('REFRESH_PERIOD_NONE', '1', '0', '0', '0'))
        for board in (9, 10, 11, 12, 110, 111):
            with self.subTest(board=board):
                self.assertTrue(set(fields).isdisjoint(self.rows[board]))

    def test_exact_time_strings_are_not_normalized(self):
        expected = {210: '2025-05-15,00:00:00',
                    236: '2026-06-25,23:59:59',
                    251: '2026-06-21,23:59:59'}
        self.assertEqual({board: row['strRefreshExactTime']
                          for board, row in self.rows.items()
                          if row['enRefreshType'] == 'REFRESH_PERIOD_EXACT_TIME'}, expected)
        self.assertEqual(self.rows[236]['strRefreshExactTime_Test'], '2026-06-11,23:59:59')
        self.assertEqual(self.rows[251]['strRefreshExactTime_Test'], '2026-06-7,23:59:59')

    def test_snapshot_reset_effigy_reward_and_display_fields(self):
        fields = ('bNeedSnapshot', 'bAutoReset', 'bShowSnapshot')
        self.assertEqual(tuple(self.rows[0][key] for key in fields),
                         ('FALSE', 'FALSE', 'FALSE'))
        self.assertEqual(tuple(self.rows[63][key] for key in fields),
                         ('TRUE', 'TRUE', 'TRUE'))
        self.assertEqual(self.rows[158]['bSupportEffigy'], 'TRUE')
        self.assertEqual(self.rows[158]['bHasReward'], 'TRUE')
        self.assertEqual(self.rows[158]['iRewardGroupID'], '32')
        self.assertEqual(self.rows[158]['iMaxCount'], '20000')
        self.assertEqual(self.rows[158]['iMaxShowCount'], '5000')
        self.assertEqual(self.rows[151]['iRewardGroupId'], '37')
        self.assertEqual(self.rows[151]['bBlockRewardSend'], 'TRUE')
        self.assertNotIn('iRewardGroupID', self.rows[151])
        self.assertNotIn('bSupportEffigy', self.rows[0])
        self.assertNotIn('iMaxShowCount', self.rows[0])


if __name__ == '__main__':
    unittest.main()

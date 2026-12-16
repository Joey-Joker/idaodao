"""将职业与岛屿映射直接对照原始 RankCfgTable，避免只用手写期望互证。"""
import hashlib
from pathlib import Path
import sys
import unittest
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import native_gongli_ranking as ranking


class RankingResourceContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tablebin = ROOT.parent / 'server_build/out/tablebin_decomp.bin'
        with tablebin.open('rb') as stream:
            stream.seek(1731821958)
            raw = stream.read(106374)
        if hashlib.sha256(raw).hexdigest() != '811fa4e3cd9be9432801a79e937d7aa76396f7c47ba1f5dc930f15ba0443af53':
            raise ValueError('原始 RankCfgTable 的位置或内容已改变')
        root = ElementTree.fromstring(raw.decode('utf-8').replace('[XlsProp]', 'XlsProp'))
        cls.rows = {int(row.attrib['iRankType']): row.attrib
                    for row in root.iter('m_Items') if 'iRankType' in row.attrib}

    def test_tower_board_careers_and_modes_match_original_table(self):
        expected = {}
        normal = set()
        for board, row in self.rows.items():
            name = row['iRankTypeName']
            if name.startswith(('RANKING_BOARD_TOWER_NORMAL_ROUND_CAREER_',
                                'RANKING_BOARD_TOWER_ELITE_ROUND_CAREER_')):
                expected[board] = int(name.rsplit('_', 1)[1])
                if name.startswith('RANKING_BOARD_TOWER_NORMAL_'):
                    normal.add(board)
        self.assertEqual(ranking.TIANBOFU_CAREERS, expected)
        self.assertEqual(ranking.TIANBOFU_ELITE, normal)

    def test_island_board_mapping_matches_original_table(self):
        expected = {board: int(row['iRankTypeName'].rsplit('_', 1)[1])
                    for board, row in self.rows.items()
                    if row['iRankTypeName'].startswith('RANK_BOARD_GLOBAL_ISLAND_INVEST_')}
        self.assertEqual(ranking.ISLAND_INVESTMENT_BOARDS, expected)


if __name__ == '__main__':
    unittest.main()

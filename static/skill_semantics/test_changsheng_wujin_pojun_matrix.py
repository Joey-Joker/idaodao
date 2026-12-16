"""无·烬劫破军描述、真人结算证据与矩阵映射。"""
import hashlib
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


class ChangshengWujinPojunMatrixTests(unittest.TestCase):
    def test_description_links_stable_damage_cap_and_replay_evidence(self):
        matrix = json.loads((HERE / 'changsheng_feature_matrix.json').read_text('utf8'))
        option = next(row for row in matrix['forms'] if row['group'] == 11316100)
        core_gap = next(row for row in option['features'] if row['feature'] == 'core_multipleplayers_more_damage')
        feature = next(row for row in option['features'] if row['feature'] == 'wujin_multipleplayers_more_damage')
        evidence, = [row for row in matrix['independent_player_supplemental_evidence']
                     if (row['root'], row.get('knack_group')) == (11150001, 11316100)]
        supplement = json.loads((HERE / 'changsheng_wujin_pojun_supplemental_20261124.json').read_text('utf8'))
        knack_tail = json.loads((HERE / 'knack_tail_material.json').read_text('utf8'))
        deco_tips = knack_tail['rows']['11316100']['tail']['tips']

        self.assertEqual(option['description_original'],
            '沐火归灵和无·烬劫在命中多名玩家目标时将额外恢复凤仪值')
        self.assertEqual(feature['logic_owner'], 'production')
        self.assertEqual(feature['runtime_status'], 'verified_real_player_receiver_path')
        self.assertEqual(deco_tips,
            '破军：沐火归灵和无·烬劫在命中多名玩家目标时伤害提升，命中玩家数量越多伤害越高。')
        self.assertEqual(evidence['original_description'], deco_tips.removeprefix('破军：'))
        self.assertEqual(evidence['original_description'], supplement['description'])
        self.assertIn('每额外实际命中敌对真人+10%', feature['remaining_boundary'])
        self.assertIn('最多+50%', feature['remaining_boundary'])
        self.assertEqual(core_gap['logic_owner'], 'description_gap')
        self.assertEqual(core_gap['runtime_status'], 'open_missing_base_damage_source')
        self.assertIn('仅击飞、不伤害', core_gap['remaining_boundary'])
        self.assertIn('不因“增伤”文字虚构攻击', core_gap['remaining_boundary'])
        self.assertEqual(evidence['report'], 'static/skill_semantics/changsheng_wujin_pojun_supplemental_20261124.json')
        self.assertEqual(evidence['tests'], supplement['tests'])
        self.assertEqual(evidence['tests_run'], 4)
        self.assertTrue(evidence['successful'] and evidence['source_stable'])
        self.assertEqual(evidence['source_sha256_before'], evidence['source_sha256_after'])
        self.assertFalse(evidence['client_validated'])
        self.assertEqual(evidence['source_sha256_after'], supplement['source_sha256_after'])
        self.assertEqual(matrix['sources']['static/knack/catalog.json'],
                         hashlib.sha256((ROOT / 'static/knack/catalog.json').read_bytes()).hexdigest())
        self.assertEqual(matrix['sources']['static/skill_semantics/knack_tail_material.json'],
                         hashlib.sha256((HERE / 'knack_tail_material.json').read_bytes()).hexdigest())
        self.assertEqual(matrix['sources'][evidence['report']],
                         hashlib.sha256((ROOT / evidence['report']).read_bytes()).hexdigest())


if __name__ == '__main__':
    unittest.main()

"""原52种共建地块组合与四坊本地目录的独立交叉验证。"""
from itertools import combinations
import json
from pathlib import Path
import unittest

import housing_villa_catalog as catalog
from housing_villa_union_state import connected


class VillaGeometryTests(unittest.TestCase):
    def test_connected_owned_lands_match_all_original_shapes_in_each_instance(self):
        source = Path(__file__).with_name('villa_union_geometry_contract_20261128.json')
        tables = json.loads(source.read_bytes())['tables']
        self.assertEqual(tables['VillaUnionBuildTable']['decoded_sha256'],
                         'afe2674dc0f7098f03cf9277f975b8e07deb29a91d515f38cbf85cb9685b99eb')
        expected = {frozenset(map(int, row['iSlotId'].split(';')))
                    for row in tables['VillaUnionBuildTypeTable']['rows']}
        self.assertEqual(len(expected), 52)
        by_instance = {}
        for rid, (grand, sub, tid) in catalog.local_lands().items():
            row = catalog.lands()[tid]
            district = int(row['iDistrictID'])
            by_instance.setdefault((grand, sub), {}).setdefault(district, {})[rid] = int(row['iSlotID'])
        self.assertEqual(len(by_instance), 4)
        for instance, districts in by_instance.items():
            actual = set()
            for lands in districts.values():
                for count in range(2, min(len(lands), 5)+1):
                    for group in combinations(lands, count):
                        if connected(group):
                            actual.add(frozenset(lands[rid] for rid in group))
            self.assertEqual(actual, expected, instance)


if __name__ == '__main__':
    unittest.main()

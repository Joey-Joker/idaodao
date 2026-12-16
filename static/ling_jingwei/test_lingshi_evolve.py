"""原绿、蓝低阶聚灵材料、产物和事务边界。"""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import native_lingshi_gold as evolve
from native_lingshi_catalog import RandomStream, _initial_item, enum_quality, enum_slot, tables


class LowQualityEvolveTests(unittest.TestCase):
    def role(self, quality, slot=0):
        template = next(row for row in tables()['LingshiTable']
                        if enum_quality(row['eQualityType']) == quality and enum_slot(row['eSlotType']) == slot)
        tid = int(template['iItemId'])
        items = []
        for guid in range(1, 5):
            ext, _ = _initial_item(tid, RandomStream(str(guid).encode()), lambda skills: 100)
            items.append(dict(template_id=tid, guid=guid, container=2, position=guid-1, flags=1, lingshi=ext))
        return dict(actor_id=123, level=130, inventory=items, equipped=[], lingshi_seed=b'low-evolve',
                    lingshi_power_for_skills=lambda skills: 200)

    def test_all_twelve_slots_use_original_quality_outputs(self):
        for quality in (1, 2):
            source = next(row for row in tables()['LingshiEvolveTable'] if enum_quality(row['eQualityType']) == quality)
            output_ids = list(map(int, source['iEvolveOutputId'].split(';')))
            for slot in range(12):
                with self.subTest(quality=quality, slot=slot):
                    role = self.role(quality, slot)
                    before = deepcopy(role['inventory'])
                    plan = evolve.quote(role, {}, dict(action='evolve', material_slots=[0, 1, 2, 3]), 1)
                    self.assertEqual(role['inventory'], before)
                    self.assertEqual({row['guid'] for row in plan['equipment_consumes']}, {1, 2, 3, 4})
                    self.assertEqual((plan['costs'], plan['materials']), ({}, []))
                    product = plan['grants'][0]
                    row = next(row for row in tables()['LingshiEvolveOutputTable'] if int(row['iId']) == output_ids[slot])
                    self.assertIn(product['template_id'], list(map(int, row['iItemId'].split(';'))))
                    ext = product['lingshi']
                    self.assertEqual(ext['identified'], int(quality == 1))
                    self.assertEqual(len(ext['entries']), 3 if quality == 1 else 0)
                    self.assertEqual(ext['lingli'], 200 if quality == 1 else 0)

    def test_blue_output_weight_boundaries_preserve_three_original_variants(self):
        for roll, tid in ((0, 4020503), (71, 4020503), (72, 4020504),
                          (97, 4020504), (98, 4020505), (99, 4020505)):
            with self.subTest(roll=roll):
                stream = Mock()
                stream.below.side_effect = [roll, 99]
                with patch.object(evolve, '_stream', return_value=stream):
                    plan = evolve.quote(self.role(2), {}, dict(action='evolve', material_slots=[0, 1, 2, 3]), 1)
                self.assertEqual(plan['grants'][0]['template_id'], tid)
                self.assertEqual(len(plan['grants']), 1)

    def test_mixed_quality_slot_unbound_and_unidentified_inputs_are_rejected(self):
        for case in ('quality', 'slot', 'unbound', 'unidentified', 'duplicate'):
            with self.subTest(case=case):
                role = self.role(1)
                slots = [0, 1, 2, 3]
                if case in ('quality', 'slot'):
                    role['inventory'][0] = self.role(2 if case == 'quality' else 1, int(case == 'slot'))['inventory'][0]
                elif case == 'unbound':
                    role['inventory'][0]['flags'] = 0
                elif case == 'unidentified':
                    role['inventory'][0]['lingshi'] = evolve._ext(4020501)
                else:
                    slots[-1] = 2
                before = deepcopy(role['inventory'])
                with self.assertRaises(ValueError):
                    evolve.quote(role, {}, dict(action='evolve', material_slots=slots), 1)
                self.assertEqual(role['inventory'], before)


if __name__ == '__main__':
    unittest.main()

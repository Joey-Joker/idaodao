"""融合姿态相对于家具保存；整体方案旋转不能再转一次相对姿态。"""
from copy import deepcopy
from dataclasses import replace
from math import sqrt
import unittest

import housing_villa_placement as placement
import housing_villa_scheme_apply as apply
from housing_placement_protocol import pack_create_entity
from static.mall.test_housing_villa_merged import merged_rows


class VillaMergeRotationTests(unittest.TestCase):
    def test_tilted_parent_child_and_clear_override_keep_relative_rotation(self):
        from static.mall.test_housing_villa_scheme_apply import VillaSchemeApplyTests

        base = VillaSchemeApplyTests()
        base.setUp()
        self.addCleanup(base.doCleanups)
        saved = deepcopy(base.store.state.villa_furniture)
        parent = replace(base.item, rotation=(.5, .5, .5, .5))
        half = sqrt(.5)
        child = replace(parent, rid=parent.rid+1, parent=parent.rid,
                        position=(parent.position[0]+100., *parent.position[1:]),
                        rotation=(half, 0., 0., half))
        rows = parent, child
        saved['entities'] = [pack_create_entity(row).hex() for row in rows]
        saved['merged'] = [[parent.rid, parent.template, .5, -.5, .5, -.5],
                           [child.rid, 0, 0., 0., 0., 1.]]
        before = base.store.path.read_bytes()
        deltas = ((0., 0., 0., 1.), (0., 0., -half, half),
                  (0., 0., -1., 0.), (0., 0., -half, -half))
        for rotation, delta in enumerate(deltas):
            with self.subTest(rotation=rotation):
                result = apply.transformed_layout(base.store, deepcopy(base.store.state), saved,
                    base.land, rotation, version=4, height_delta=1000.)
                transformed = tuple(placement.entities(result).values())
                self.assertEqual(transformed[1].parent, transformed[0].rid)
                for old, new, override, merged in zip(rows, transformed, saved['merged'], result['merged']):
                    self.assertEqual(merged, [new.rid, *override[1:]])
                    expected_world = placement._rotation_product(delta,
                        placement._rotation_product(old.rotation, override[2:]))
                    actual_world = placement._rotation_product(new.rotation, merged[2:])
                    for actual, expected in zip(actual_world, expected_world):
                        self.assertAlmostEqual(actual, expected, places=6)
        self.assertEqual(base.store.path.read_bytes(), before)

    def test_half_turn_group_restores_each_relative_merge_in_packets_and_saves(self):
        from static.mall.test_housing_villa_multi_transform import VillaMultiTransformTests

        base = VillaMultiTransformTests()
        base.setUp()
        self.addCleanup(base.doCleanups)
        base.measure(base.heights)
        relative = (.5, -.5, .5, -.5)
        inventories = []
        for store in (base.store, base.owner):
            draft = deepcopy(store.state)
            row, = placement.entities(draft.villa_furniture).values()
            draft.villa_furniture['merged'] = [[row.rid, row.template, *relative]]
            store._commit(draft)
            inventories.append((deepcopy(store.state.items), deepcopy(store.state.furniture),
                                deepcopy(store.state.wallets)))
        saved = base.base.save()
        packet = base.base.command(rotation=2)
        replies = base.base.submit(packet)
        received = [row for part in replies if int.from_bytes(part[4:8], 'big') == 0x7211
                    for row in merged_rows(part)]
        for store, inventory in zip((base.store, base.owner), inventories):
            row, = placement.entities(store.state.villa_furniture).values()
            expected = (row.rid, row.template, *relative)
            self.assertEqual(store.state.villa_furniture['merged'], [list(expected)])
            self.assertIn(expected, received)
            self.assertEqual((store.state.items, store.state.furniture, store.state.wallets), inventory)
        self.assertEqual(base.store.state.villa_schemes['slots']['0'], saved)
        before = base.store.path.read_bytes(), base.owner.path.read_bytes()
        self.assertEqual(base.base.submit(packet), [replies[0]])
        self.assertEqual((base.store.path.read_bytes(), base.owner.path.read_bytes()), before)


if __name__ == '__main__':
    unittest.main(verbosity=2)

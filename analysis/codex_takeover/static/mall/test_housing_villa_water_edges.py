"""水格是池边形状来源，客户端差量只负责校验预览和旧RID。"""
from copy import deepcopy
import unittest

import housing_villa_catalog as catalog
import native_purchase_store as saves
from static.mall import test_housing_villa_water as fixtures
from static.mall.test_housing_placement_protocol import native_decode

boundary = fixtures.boundary


class VillaWaterEdgeTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaWaterTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)

    def borders(self):
        return {row[0]: row for row in self.base.owner.state.villa_furniture['water']['borders']}

    def test_no_client_boundary_generates_persists_and_replays_without_extra_mapping(self):
        b = self.base
        packet = b.frame(borders=())
        inventories = [(deepcopy(s.state.items), deepcopy(s.state.furniture), deepcopy(s.state.wallets))
                       for s in (b.store, b.owner)]
        replies, rows = b.submit(packet)
        self.assertEqual(rows[0].mappings, ())
        generated = self.borders()[191]
        self.assertEqual(generated[2], 1058)
        self.assertEqual(generated[6:], [0., 0., 0., 1.])
        fresh = saves.PurchaseStore(b.owner.path, b.owner.actor, b.owner.policies)
        self.assertEqual(fresh.state.villa_furniture, b.owner.state.villa_furniture)
        before = b.snapshot()
        self.assertEqual(b.submit(packet)[0], [replies[0]])
        self.assertEqual(b.snapshot(), before)
        self.assertEqual([(s.state.items, s.state.furniture, s.state.wallets)
                          for s in (b.store, b.owner)], inventories)

    def test_neighbor_add_delete_replaces_changed_edges_and_keeps_unaffected_rids(self):
        b = self.base
        b.submit(b.frame(borders=()))
        first = self.borders()[191][1]
        b.submit(b.frame(cubes=((4, 4, 0, 1), (20, 20, 0, 1)), borders=()))
        before = self.borders()
        self.assertEqual(set(before), {191, 192, 960})
        self.assertEqual((before[191][2], before[192][2], before[960][2]), (1057, 1057, 1058))
        self.assertNotEqual(before[191][1], first)
        b.submit(b.frame(mode=0, cubes=((4, 4, 0, 0),), borders=()))
        after = self.borders()
        self.assertEqual(set(after), {191, 960})
        self.assertEqual(after[191][2], 1058)
        self.assertNotEqual(after[191][1], before[191][1])
        self.assertEqual(after[960], before[960])

    def test_fill_and_reopen_hole_changes_only_four_cardinal_edges(self):
        b = self.base
        ring = tuple((x, y, 0, 1) for y in range(3, 6) for x in range(3, 6) if (x, y) != (4, 4))
        b.submit(b.frame(cubes=ring, borders=()))
        before = self.borders()
        b.submit(b.frame(cubes=((4, 4, 0, 1),), borders=()))
        filled = self.borders()
        self.assertEqual(len(filled), 8)
        self.assertNotIn(192, filled)
        cardinals = {145, 191, 193, 239}
        self.assertEqual({idx for idx in before if before[idx][1] != filled[idx][1]}, cardinals)
        b.submit(b.frame(mode=0, cubes=((4, 4, 0, 0),), borders=()))
        reopened = self.borders()
        self.assertEqual({idx for idx in filled if filled[idx][1] != reopened[idx][1]}, cardinals)
        for idx in before:
            self.assertEqual(reopened[idx][2:], before[idx][2:])

    def test_style_change_recomputes_both_sides_and_preserves_other_style_unlock_rule(self):
        b = self.base
        b.submit(b.frame(cubes=((3, 4, 0, 1), (4, 4, 0, 1)), borders=()))
        before = b.snapshot()
        packet = b.frame(cubes=((4, 4, 0, 2),), borders=())
        b.submit(packet, error=-1)
        self.assertEqual(b.snapshot(), before)
        draft = deepcopy(b.store.state)
        draft.furniture[1063] = 0
        b.store._commit(draft)
        b.submit(packet)
        rows = self.borders()
        self.assertEqual((rows[191][2], rows[192][2]), (1058, 1067))
        b.submit(b.frame(mode=0, cubes=((4, 4, 0, 0),), borders=()))
        self.assertEqual(self.borders()[191], rows[191])

    def test_incorrect_preview_shape_or_rotation_rolls_back_without_ids_or_notifications(self):
        b = self.base
        _, observer, _ = b.base.owner_view()
        before = b.snapshot()
        cap = boundary(b.land)
        bad_rotation = (*cap[:8], 1., 0., cap[-1])
        for packet in (b.frame(cubes=((3, 4, 0, 1), (4, 4, 0, 1))),
                       b.frame(borders=(bad_rotation,))):
            b.submit(packet, error=-1)
            self.assertEqual(b.snapshot(), before)
            self.assertEqual(observer.edits, [])

    def test_client_delete_create_maps_requested_preview_and_auto_generates_other_edge(self):
        b = self.base
        b.submit()
        old = self.borders()[191][1]
        # 两格相连：左格缺上左下，右格缺右上下。
        preview = list(boundary(b.land, tid=1057))
        preview[8], preview[9] = 2**-.5, -(2**-.5)
        _, rows = b.submit(b.frame(cubes=((4, 4, 0, 1),), borders=(
            boundary(b.land, rid=old, operation=2), tuple(preview))))
        current = self.borders()
        self.assertEqual(rows[0].mappings, ((191, current[191][1]),))
        self.assertEqual(set(current), {191, 192})
        self.assertNotEqual(current[191][1], old)

    def test_large_connected_legacy_grid_generates_over_256_edges_in_full_snapshot(self):
        b = self.base
        draft = deepcopy(b.owner.state)
        cells = [[x, y, 1] for y in range(12) for x in range(47) if y == 0 or x % 2 == 0]
        draft.villa_furniture['water'] = dict(height=50117.375, cells=cells, borders=[])
        b.owner._commit(draft)
        replies, rows = b.submit(b.frame(cubes=((0, 0, 0, 1),), borders=()))
        self.assertGreater(len(self.borders()), 256)
        self.assertEqual(rows[0].mappings, ())
        self.assertEqual(native_decode(0x71BF, replies[1][12:]), (0, len(replies[1])-12))
        fresh = saves.PurchaseStore(b.owner.path, b.owner.actor, b.owner.policies)
        self.assertEqual(fresh.state.villa_furniture, b.owner.state.villa_furniture)

    def test_delete_without_client_delta_removes_boundary_and_uses_no_refund(self):
        b = self.base
        b.submit(b.frame(borders=()))
        inventory = deepcopy(b.owner.state.furniture)
        b.submit(b.frame(mode=0, cubes=((3, 4, 0, 0),), borders=()))
        self.assertNotIn('water', b.owner.state.villa_furniture)
        self.assertEqual(b.owner.state.furniture, inventory)

    def test_local_private_rectangles_do_not_share_a_water_grid_edge(self):
        # 相邻住宅间400宽公摊不是私地47格的一部分，不能偷接两块私地边格。
        rows = list(catalog.private_lands().values())
        for left in rows:
            x, y, w, h = (int(left[k]) for k in ('iPosX', 'iPosY', 'iLengthX', 'iLengthY'))
            self.assertEqual((w, h), (47*400, 47*400))
            for right in rows:
                if left is right:
                    continue
                rx, ry = int(right['iPosX']), int(right['iPosY'])
                self.assertNotIn((rx-x, ry-y), ((w, 0), (-w, 0), (0, h), (0, -h)))


if __name__ == '__main__':
    unittest.main()

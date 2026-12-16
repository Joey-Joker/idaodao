"""真实临时档的最终姿态与原移动接收器、分包和重登结果核对。"""
from copy import deepcopy
from dataclasses import replace
import struct
import unittest
from unittest.mock import patch

import housing_villa_auction as auction
import housing_villa_placement as placement
import native_purchase_store as saves
from housing_placement_protocol import CREATE_ROW, MOVE_ROW, EntityMove, VILLA_MOVE, pack_create_entity
from static.mall import test_housing_villa_placement as fixtures
from static.mall.inspect_villa_move_receiver_20261204 import NativeMoveReceiver, decode_move, rotation


class VillaMovePoseTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaPlacementTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.parent = replace(self.base.item, position=(87000., 317000., 50000.),
                              rotation=rotation((1., 2., 3.), .57), color=bytes((3, 1, 2, 3)))
        self.child = replace(self.parent, rid=self.parent.rid+1, parent=self.parent.rid,
                             position=(87100., 317150., 50070.), rotation=rotation((2., 1., 3.), .91),
                             color=bytes((5, 6, 7, 8)))
        self.grandchild = replace(self.child, rid=self.parent.rid+2, parent=self.child.rid,
                                  position=(87110., 317170., 50095.), rotation=rotation((1., 3., 2.), .83),
                                  color=bytes((9, 10, 11, 12)))

    def save(self, rows):
        draft = deepcopy(self.base.store.state)
        for row in rows:
            draft.furniture.setdefault(row.template, 0)
        draft.villa_furniture = dict(land=self.base.land, version=5, receipts={},
                                     entities=[pack_create_entity(row).hex() for row in rows])
        self.base.store._commit(draft)
        return placement.entities(self.base.store.state.villa_furniture)

    def received_rows(self, packets):
        rows = []
        for packet in packets:
            if int.from_bytes(packet[4:8], 'big') != 0x7213:
                continue
            count, = struct.unpack_from('>i', packet, 12)
            for index in range(count):
                value = MOVE_ROW.unpack_from(packet, 16+index*MOVE_ROW.size)
                rows.append(EntityMove(value[0], value[1:4], value[4:8], *value[8:]))
        return rows

    def assert_native_matches_reload(self, initial, packets):
        receiver = NativeMoveReceiver(placement.wire_entities(self.base.land, tuple(initial.values())))
        for row in self.received_rows(packets):
            receiver.apply(row)
        fresh = self.base.reopen().state.villa_furniture
        expected = {row.rid: row for row in placement.wire_entities(self.base.land, tuple(placement.entities(fresh).values()))}
        self.assertEqual(receiver.result(), expected)
        snapshot = placement.scene_snapshot(fresh, wire_parent=True)
        snapshot_rows = {}
        for packet in snapshot:
            count, = struct.unpack_from('>i', packet, 12)
            for index in range(count):
                row = placement.create_entity(CREATE_ROW.unpack_from(packet, 16+index*CREATE_ROW.size))
                snapshot_rows[row.rid] = row
        self.assertEqual(receiver.result(), snapshot_rows)

    def test_general_rotation_matches_native_receiver_and_reload_after_atomic_retry(self):
        initial = self.save((self.parent, self.child, self.grandchild))
        moved = replace(self.parent, position=(87500., 317200., 50050.),
                         rotation=rotation((3., 2., 1.), 1.13), color=bytes((4, 2, 3, 4)))
        packet = self.base.frame(VILLA_MOVE, rows=(moved,), version=5)
        before = self.base.store.path.read_bytes()
        inventory = deepcopy(self.base.store.state.furniture)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('isolated move pose failure')):
            self.base.submit(VILLA_MOVE, packet, auction.SAVE_FAILED)
        self.assertEqual(self.base.store.path.read_bytes(), before)
        packets = self.base.submit(VILLA_MOVE, packet)
        self.assert_native_matches_reload(initial, packets)
        self.assertEqual(self.base.store.state.furniture, inventory)
        saved = self.base.store.path.read_bytes()
        self.assertEqual(self.base.submit(VILLA_MOVE, packet), [packets[0]])
        self.assertEqual(self.base.store.path.read_bytes(), saved)

    def test_reparent_below_detached_child_corrects_the_final_tree_in_parent_order(self):
        initial = self.save((self.parent, self.child, self.grandchild))
        moved_parent = replace(self.parent, parent=self.child.rid, position=(87600., 317200., 50050.),
                                rotation=rotation((3., 2., 1.), 1.13))
        moved_child = replace(self.child, parent=self.base.land, position=(87500., 317300., 50100.),
                               rotation=rotation((1., 1., 3.), .74))
        packets = self.base.submit(VILLA_MOVE, self.base.frame(VILLA_MOVE, rows=(moved_parent, moved_child), version=5))
        self.assert_native_matches_reload(initial, packets)
        rows = self.received_rows(packets)
        self.assertEqual([row.rid for row in rows], [self.child.rid, self.parent.rid, self.grandchild.rid])

    def test_more_than_one_thousand_affected_entities_use_native_capacity_and_merge_last(self):
        parent = replace(self.parent, template=801)
        children = tuple(replace(parent, rid=parent.rid+index+1, parent=parent.rid,
            position=(87100.+index//50, 317150.+index%50, 50070.)) for index in range(1001))
        self.save((parent, *children))
        moved = replace(parent, position=(87500., 317200., 50050.), rotation=rotation((3., 2., 1.), 1.13))
        merge = ((parent.rid, 801, 0., 0., 0., 1.),)
        packets = placement.edit_land(self.base.housing, VILLA_MOVE,
            self.base.frame(VILLA_MOVE, rows=(moved,), version=5, merged=merge))
        self.assertEqual(struct.unpack_from('>ii', packets[0], 12), (7, 0))
        updates = [packet for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x7213]
        for packet in updates:
            self.assertEqual(decode_move(packet[12:])[:2], (0, len(packet)-12))
        counts = [struct.unpack_from('>i', packet, 12)[0] for packet in updates]
        self.assertEqual(counts, [1000, 2])
        self.assertEqual([struct.unpack_from('>i', packet, 16+count*MOVE_ROW.size)[0]
                          for packet, count in zip(updates, counts)], [0, 1])
        actual = {row.rid: row for row in self.received_rows(packets)}
        saved = placement.entities(self.base.reopen().state.villa_furniture)
        self.assertEqual(set(actual), set(saved))
        for row in placement.wire_entities(self.base.land, tuple(saved.values())):
            moved_row = actual[row.rid]
            self.assertEqual((moved_row.position, moved_row.rotation, moved_row.parent, moved_row.color),
                             (row.position, row.rotation, row.parent, row.color))


if __name__ == '__main__':
    unittest.main()

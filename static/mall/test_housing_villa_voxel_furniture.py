"""占用编辑后操作家具，存档及重载必须保留地形；全部使用临时存档。"""
from copy import deepcopy
from dataclasses import replace
import struct
import unittest
from unittest.mock import patch

from housing_furniture import HousingFurniture
from housing_placement_protocol import VILLA_CREATE, VILLA_MOVE, VILLA_RECYCLE, STATUS_ROW
import housing_villa_auction as auction
import housing_villa_dig_protocol as dig
import housing_villa_voxel_protocol as voxel
import native_purchase_store as saves
from static.mall import test_housing_villa_cross_merge as fixtures
from static.mall.test_housing_villa_dig_protocol import land_payload
from static.mall.test_housing_placement_protocol import request, native_decode


class VillaVoxelFurnitureTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaCrossMergeTests()
        self.base.setUp(); self.addCleanup(self.base.doCleanups)
        self.store, self.owner, self.housing = self.base.store, self.base.owner, self.base.housing
        self.villa, self.travel = self.housing.villa, self.base.fixture.travel
        self.sources = (self.store, self.owner)
        body = struct.pack('>i', 2)+b''.join(land_payload(
            source.state.villa_furniture['land'], version=source.state.villa_furniture['version'],
            mode=2, cubes=((3, 4, 0, 0), (46, 46, 0, 0), (3, 4, 1, 0), (46, 46, 14, 0)),
            borders=()) for source in self.sources)
        packets = HousingFurniture.handle_request(self.housing, dig.REQUEST,
            request(dig.REQUEST, body, actor=self.store.actor))
        self.assertEqual(dig.decode_reply(packets[0][12:])[0], 0)
        self.expected = {source.state.villa_furniture['land']: deepcopy(source.state.villa_furniture['voxels'])
                         for source in self.sources}
        self.world_before = (self.store.path.parent/auction.WORLD_FILE).read_bytes()

    def preserved(self):
        for source in self.sources:
            land = source.state.villa_furniture['land']
            self.assertEqual(source.state.villa_furniture.get('voxels'), self.expected[land])
            fresh = saves.PurchaseStore(source.path, source.actor, source.policies)
            self.assertEqual(fresh.state.villa_furniture['voxels'], self.expected[land])
        self.assertEqual((self.store.path.parent/auction.WORLD_FILE).read_bytes(), self.world_before)
        query = request(0x71B5, bytes(4), actor=self.store.actor)
        packets = self.villa.building_query(query)
        rows = []
        for packet in packets:
            if int.from_bytes(packet[4:8], 'big') == voxel.SYNC:
                self.assertEqual(native_decode(voxel.SYNC, packet[12:]), (0, len(packet)-12))
                rows.extend(voxel.decode_sync(packet[12:])[0])
        self.assertEqual(set(rows), {(land, *point, 2, 0) for land, points in self.expected.items() for point in points})

    def frame(self, mid, rows, source, *, merged=()):
        layout = source.state.villa_furniture
        return self.base.frame(mid, rows=rows, merged=merged, lands=((layout['land'], layout['version']),))

    def test_place_furniture_preserves_both_owners_voxels_and_full_query_replay(self):
        row = replace(self.base.local, rid=0x7500000000000031)
        self.base.submit(self.frame(VILLA_CREATE, (row,), self.store))
        self.preserved()

    def test_move_furniture_preserves_both_owners_voxels(self):
        row = replace(self.base.local, position=(self.base.local.position[0]+50, *self.base.local.position[1:]))
        self.base.submit(self.frame(VILLA_MOVE, (row,), self.store))
        self.preserved()

    def test_recycle_last_furniture_keeps_voxels_instead_of_resetting_land(self):
        self.base.submit(self.frame(VILLA_RECYCLE, (self.base.local.rid,), self.store))
        self.assertEqual(self.store.state.villa_furniture['entities'], [])
        self.preserved()

    def test_scale_partner_furniture_preserves_voxels_without_extra_water_reset(self):
        layout = self.owner.state.villa_furniture
        packet = request(0x71B3, struct.pack('>iiQBB', 7, layout['version'], self.base.remote.rid, 20, 0),
                         actor=self.store.actor)
        packets = HousingFurniture.handle_request(self.housing, 0x71B3, packet)
        self.assertEqual(struct.unpack_from('>i', packets[0], 20)[0], 0)
        self.assertNotIn(voxel.SYNC, [int.from_bytes(p[4:8], 'big') for p in packets])
        self.preserved()

    def test_change_partner_lights_and_rotation_preserves_voxels(self):
        layout = self.owner.state.villa_furniture
        body = struct.pack('>iiQ', 7, layout['version'], self.base.remote.rid)
        body += STATUS_ROW.pack(self.base.remote.rid, bytes((33, 67, 101, 135)), 37, 1)
        packets = HousingFurniture.handle_request(self.housing, 0x71B7, request(0x71B7, body, actor=self.store.actor))
        self.assertEqual(struct.unpack_from('>i', packets[0], 20)[0], 0)
        self.preserved()

    def test_all_three_merge_only_message_types_preserve_both_lands(self):
        for mid in (VILLA_CREATE, VILLA_MOVE, VILLA_RECYCLE):
            with self.subTest(mid=mid):
                self.base.submit(self.base.frame(mid))
                self.preserved()

    def test_replay_does_not_rewrite_land_or_lose_voxels(self):
        packet = self.frame(VILLA_MOVE, (self.base.local,), self.store)
        packets = self.base.submit(packet)
        before = [(source.path.read_bytes(), deepcopy(source.state)) for source in self.sources]
        self.assertEqual(self.base.submit(packet), [packets[0]])
        self.assertEqual([(source.path.read_bytes(), source.state) for source in self.sources], before)
        self.preserved()

    def test_failed_multi_owner_merge_save_preserves_voxels_and_versions(self):
        packet = self.base.frame()
        before = [(source.path.read_bytes(), deepcopy(source.state)) for source in self.sources]
        with patch('native_purchase_store.commit_family_saves', side_effect=OSError('isolated furniture-voxel save')):
            self.base.submit(packet, error=auction.SAVE_FAILED)
        self.assertEqual([(source.path.read_bytes(), source.state) for source in self.sources], before)
        self.preserved()

    def test_scene_reload_after_furniture_move_replays_both_owners_voxels(self):
        self.base.submit(self.frame(VILLA_MOVE, (self.base.local,), self.store))
        self.villa.loaded(None)
        self.assertEqual(self.villa.poll(self.travel), [])
        packets = self.villa.poll(self.travel)
        points = [row for p in packets if int.from_bytes(p[4:8], 'big') == voxel.SYNC
                  for row in voxel.decode_sync(p[12:])[0]]
        self.assertEqual(set(points), {(land, *point, 2, 0) for land, rows in self.expected.items() for point in rows})


if __name__ == '__main__':
    unittest.main()

"""三维占用的真实存档、跨地事务与方案回放；全部使用临时角色档。"""
from copy import deepcopy
import json
import struct
import unittest
from unittest.mock import patch

import housing_villa_auction as auction
import housing_villa_protocol as protocol
import housing_villa_voxels as voxels
import housing_villa_voxel_protocol as wire
import native_purchase_store as saves
from static.mall import test_housing_villa_base_voxel as fixtures
from static.mall.inspect_villa_nonwater_voxel_20261202 import cube_apply_probe
from static.mall.inspect_villa_upper_voxel_20261203 import constructor_probe
from static.mall.test_housing_placement_protocol import native_decode, request


class VillaUpperVoxelTests(unittest.TestCase):
    def setUp(self):
        self.case = fixtures.VillaBaseVoxelTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.base = self.case.base
        self.home, self.land, self.public = self.case.home, self.case.land, self.case.public
        self.store, self.owner = self.case.store, self.case.owner

    def test_original_constructor_allocates_fifteen_layers_and_zeroes_both_vectors(self):
        result = constructor_probe()
        self.assertEqual(result['dimensions'], [47, 47, 15])
        self.assertEqual(result['vector_sizes'], [4142, 2209])

    def test_same_xy_distinct_layers_save_to_both_owners_and_public_then_replay_once(self):
        before = [(deepcopy(s.state.items), deepcopy(s.state.furniture), deepcopy(s.state.wallets))
                  for s in (self.store, self.owner)]
        points = [[3, 0, z] for z in (0, 1, 14)]
        packets, _, packet = self.case.submit([self.home, self.public, self.land],
            cells=tuple((*point, 0) for point in points))
        for land in (self.home, self.public, self.land):
            self.assertEqual(self.case.layout(land)['voxels'], points)
            self.assertEqual(cube_apply_probe([r for r in self.case.cubes(packets) if r[0] == land],
                known_land=land)['voxel_bits'], [(z*47)*47+3 for z in (0, 1, 14)])
        for source in (self.store, self.owner):
            fresh = saves.PurchaseStore(source.path, source.actor, source.policies)
            self.assertEqual(fresh.state.villa_furniture, source.state.villa_furniture)
        self.assertEqual([(s.state.items, s.state.furniture, s.state.wallets)
                          for s in (self.store, self.owner)], before)
        snapshot = self.base.snapshot()
        self.assertEqual(self.base.submit(packet)[0], [packets[0]])
        self.assertEqual(self.base.snapshot(), snapshot)

    def test_upper_clear_preserves_plane_water_boundary_identity_and_lower_occupancy(self):
        self.case.submit(mode=1, cells=((3, 0, 0, 1),))
        water = deepcopy(self.case.layout(self.public)['water'])
        self.case.submit(cells=((3, 0, 0, 0), (3, 0, 1, 0), (3, 0, 14, 0)))
        self.case.submit(mode=0, cells=((3, 0, 14, 0), (3, 0, 1, 0)))
        saved = self.case.layout(self.public)
        self.assertEqual(saved['voxels'], [[3, 0, 0]])
        self.assertEqual(saved['water'], water)
        self.case.submit(mode=0)
        self.assertNotIn('water', self.case.layout(self.public))
        self.assertNotIn('voxels', self.case.layout(self.public))

    def test_zero_clear_leaves_upper_layers_and_water_edit_replays_them_after_reset(self):
        self.case.submit(cells=((3, 0, 0, 0), (3, 0, 14, 0)))
        self.case.submit(mode=1, cells=((3, 0, 0, 1),))
        self.case.submit(mode=0)
        self.assertEqual(self.case.layout(self.public)['voxels'], [[3, 0, 14]])
        packets, _, _ = self.case.submit(mode=1, cells=((5, 0, 0, 1),))
        self.assertEqual(self.case.cubes(packets), [(self.public, 3, 0, 14, 2, 0)])
        mids = [int.from_bytes(p[4:8], 'big') for p in packets]
        self.assertEqual(mids[1:4], [0x71BF, 0x7216, 0x7303])

    def test_out_of_range_layer_duplicate_xyz_and_upper_water_reject_whole_batch(self):
        for mode, cells in ((2, ((3, 0, 15, 0),)), (0, ((3, 0, 255, 0),)),
                            (2, ((3, 0, 14, 0),)*2), (1, ((3, 0, 1, 1),))):
            with self.subTest(mode=mode, cells=cells):
                before = self.base.snapshot()
                packet = self.base.frame([(self.home, ((3, 0, 1, 0),), 2, self.base.version(self.home)),
                    (self.public, cells, mode, self.base.version(self.public))])
                self.base.submit(packet, error=-1)
                self.assertEqual(self.base.snapshot(), before)
        for rows in ([[3, 0, -1]], [[3, 0, 15]], [[3, 0, True]], [[3, 0, 14]]*2):
            with self.assertRaises(ValueError):
                voxels.validate(rows, self.public)

    def test_narrow_horizontal_vertical_and_single_cell_public_areas_keep_full_depth(self):
        for slot, point in ((33, (46, 0)), (34, (0, 46)), (57, (0, 0))):
            self.base.configure_public(slot)
            self.case.home, self.case.land, self.case.public = self.base.home, self.base.land, self.base.public
            self.case.submit(cells=((*point, 14, 0),))
            self.assertEqual(self.base.saved()['voxels'], [[*point, 14]])

    def test_precommit_failure_has_no_partial_high_layers_and_exact_request_can_retry(self):
        packet = self.base.frame([(land, ((3, 0, 14, 0),), 2, self.base.version(land))
                                 for land in (self.home, self.public, self.land)])
        before = self.base.snapshot()
        replace_bytes = saves._replace_purchase_bytes
        def fail(path, data):
            if path.name == saves._FAMILY_JOURNAL:
                raise OSError('isolated upper voxel precommit')
            return replace_bytes(path, data)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail):
            self.base.submit(packet, error=-1)
        self.assertEqual(self.base.snapshot(), before)
        self.base.submit(packet)
        for land in (self.home, self.public, self.land):
            self.assertEqual(self.case.layout(land)['voxels'], [[3, 0, 14]])

    def test_durable_world_failure_recovers_high_layers_and_receipt_without_second_commit(self):
        packet = self.base.frame([(land, ((3, 0, 14, 0),), 2, self.base.version(land))
                                 for land in (self.home, self.public, self.land)])
        replace_bytes = saves._replace_purchase_bytes
        def fail(path, data):
            if path.name == auction.WORLD_FILE:
                raise OSError('isolated upper voxel world write')
            return replace_bytes(path, data)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail):
            packets, _ = self.base.submit(packet)
        self.assertTrue((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
        for land in (self.home, self.public, self.land):
            self.assertEqual(self.case.layout(land)['voxels'], [[3, 0, 14]])
        self.assertFalse((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
        before = self.base.snapshot()
        self.assertEqual(self.base.submit(packet)[0], [packets[0]])
        self.assertEqual(self.base.snapshot(), before)

    def test_revocation_and_scene_reload_clear_and_restore_every_delivered_layer(self):
        self.case.submit(cells=((3, 0, 1, 0), (3, 0, 14, 0)))
        saved = deepcopy(self.base.saved())
        self.base.union(False)
        clear = self.case.cubes(self.case.villa.poll(self.case.travel))
        self.assertEqual(set(clear), {(self.public, 3, 0, z, 0, 0) for z in (1, 14)})
        self.assertEqual(self.base.saved(), saved)
        self.base.union(True)
        self.assertEqual(self.case.villa.poll(self.case.travel), [])
        restored = self.case.cubes(self.case.villa.poll(self.case.travel))
        self.assertEqual(set(restored), {(self.public, 3, 0, z, 2, 0) for z in (1, 14)})
        self.case.villa.loaded(None)
        self.assertEqual(self.case.villa.poll(self.case.travel), [])
        self.assertEqual(self.case.cubes(self.case.villa.poll(self.case.travel)), restored)

    def test_full_33135_cells_persist_and_query_splits_into_34_native_packets(self):
        rows = [[x, y, z] for z in range(15) for y in range(47) for x in range(47)]
        draft = deepcopy(self.store.state)
        draft.villa_furniture = dict(land=self.home, version=1, entities=[], receipts={}, voxels=rows)
        self.store._commit(draft)
        fresh = saves.PurchaseStore(self.store.path, self.store.actor, self.store.policies)
        self.assertEqual(fresh.state.villa_furniture['voxels'], rows)
        query = request(protocol.BUILDING_QUERY, bytes(4), actor=self.store.actor)
        packets = self.case.villa.building_query(query)
        replay = [p for p in packets if int.from_bytes(p[4:8], 'big') == wire.SYNC]
        self.assertEqual([len(wire.decode_sync(p[12:])[0]) for p in replay], [1000]*33+[135])
        for p in replay:
            self.assertEqual(native_decode(wire.SYNC, p[12:]), (0, len(p)-12))
        self.assertEqual({r[1:4] for r in self.case.cubes(replay)}, {tuple(r) for r in rows})
        self.assertEqual(len(self.case.villa.voxels[self.home]), len(rows))
        _, observer, _ = self.base.partner()
        before = self.base.snapshot()
        with patch('native_raid_team.MAX_OUTBOX', 35):
            self.case.submit([self.home], mode=1, cells=((3, 0, 0, 1),), error=-1)
        self.assertEqual(self.base.snapshot(), before)
        self.assertEqual(observer.edits, [])

    def test_schema_275_read_is_unchanged_and_next_high_layer_commit_writes_current(self):
        document = json.loads(self.store.path.read_bytes())
        document['version'] = 275
        original = json.dumps(document, ensure_ascii=False).encode('utf8')
        self.store.path.write_bytes(original)
        fresh = saves.PurchaseStore(self.store.path, self.store.actor, self.store.policies)
        self.assertEqual(self.store.path.read_bytes(), original)
        self.base.housing.store = self.case.store = self.base.store = fresh
        self.case.submit([self.home], cells=((3, 0, 14, 0),))
        self.assertEqual(json.loads(fresh.path.read_bytes())['version'], saves.VERSION)
        self.assertGreaterEqual(saves.VERSION, 276)


class VillaUpperVoxelSchemeTests(unittest.TestCase):
    def setUp(self):
        self.case = fixtures.VillaVoxelSchemeTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.base = self.case.base

    def test_scheme_saves_all_layers_restores_and_half_turn_preserves_z(self):
        self.case.edit(2, ((46, 0, 1, 0), (46, 0, 14, 0)),
            lands=[self.base.home, self.base.public, self.base.land])
        self.base.save()
        self.base.submit(self.base.command(2))
        self.assertEqual(self.base.public_record()['voxels'], [[0, 0, 1], [0, 0, 14]])
        for source in (self.base.store, self.base.owner):
            self.assertEqual(source.state.villa_furniture['voxels'], [[0, 46, 1], [0, 46, 14]])

    def test_quarter_turn_to_vertical_strip_and_empty_scheme_clear_all_layers(self):
        empty = self.base.save()
        self.case.edit(2, ((46, 0, 1, 0), (46, 0, 14, 0)))
        self.base.submit()
        self.assertNotIn('voxels', self.base.public_record())
        self.assertEqual(self.base.store.state.villa_schemes['slots']['0'], empty)
        self.case.edit(2, ((46, 0, 1, 0), (46, 0, 14, 0)))
        self.base.save(index=1)
        self.base.change_target()
        command = bytearray(self.base.command(1))
        struct.pack_into('>Q', command, 32, 2)
        self.base.submit(bytes(command))
        self.assertEqual(self.base.public_record()['voxels'], [[0, 0, 1], [0, 0, 14]])


if __name__ == '__main__':
    unittest.main()

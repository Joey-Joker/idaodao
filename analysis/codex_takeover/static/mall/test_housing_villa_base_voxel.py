"""底层非水占用的真实事务、原通知、恢复及方案；只使用临时存档。"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import struct
import unittest
from unittest.mock import patch

from housing_furniture import HousingFurniture
import housing_villa_auction as auction
import housing_villa_dig_protocol as dig
import housing_villa_protocol as protocol
import housing_villa_shared_water as shared
import housing_villa_voxels as voxels
import housing_villa_voxel_protocol as wire
import native_purchase_store as saves
from static.mall import test_housing_villa_public_water as fixtures
from static.mall import test_housing_villa_scheme_terrain as scheme_fixtures
from static.mall.inspect_villa_base_voxel_20261202 import occupancy_probe
from static.mall.inspect_villa_nonwater_voxel_20261202 import cube_apply_probe
from static.mall.test_housing_placement_protocol import native_decode, request


class VillaBaseVoxelTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaPublicWaterTests()
        self.base.setUp(); self.addCleanup(self.base.doCleanups)
        self.store, self.owner = self.base.store, self.base.owner
        self.housing, self.villa, self.travel = self.base.housing, self.base.villa, self.base.travel
        self.home, self.land, self.public = self.base.home, self.base.land, self.base.public

    def submit(self, lands=None, *, mode=2, cells=((3, 0, 0, 0),), error=0):
        lands = [self.public] if lands is None else lands
        packet = self.base.frame([(land, cells, mode, self.base.version(land)) for land in lands])
        packets, rows = self.base.submit(packet, error=error)
        for p in packets:
            if int.from_bytes(p[4:8], 'big') == wire.SYNC:
                self.assertEqual(native_decode(wire.SYNC, p[12:]), (0, len(p)-12))
        return packets, rows, packet

    def layout(self, land):
        if land == self.public:
            return self.base.saved()
        return (self.store if land == self.home else self.owner).state.villa_furniture

    def cubes(self, packets):
        return [row for p in packets if int.from_bytes(p[4:8], 'big') == wire.SYNC
                for row in wire.decode_sync(p[12:])[0]]

    def test_actual_native_brush_consumer_reads_base_occupancy_not_upper_bits(self):
        for mode in (0, 1, 2):
            for base in (False, True):
                for upper in (False, True):
                    for water in (False, True):
                        occupancy_probe(3, 4, base=base, upper=upper, water=water, mode=mode, z=14)

    def test_public_only_persists_in_world_without_role_or_inventory_changes(self):
        before = self.base.snapshot()
        packets, rows, _ = self.submit()
        self.assertEqual(self.base.snapshot()[:2], before[:2])
        self.assertEqual(self.base.snapshot()[3:], before[3:])
        self.assertEqual((rows[0].version, self.layout(self.public)['voxels']), (1, [[3, 0, 0]]))
        self.assertNotIn('water', self.layout(self.public))
        self.assertEqual(self.layout(self.public)['next_guid'], 1)
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in packets], [0x71BA, 0x71BF, 0x7216, 0x7303])
        self.assertEqual(self.cubes(packets), [(self.public, 3, 0, 0, 2, 0)])
        self.assertEqual(cube_apply_probe(self.cubes(packets), known_land=self.public)['voxel_bits'], [3])

    def test_private_and_public_commit_atomically_to_actual_owners(self):
        self.submit([self.home, self.public, self.land])
        for land in (self.home, self.public, self.land):
            self.assertEqual(self.layout(land)['voxels'], [[3, 0, 0]])
        for source in (self.store, self.owner):
            fresh = saves.PurchaseStore(source.path, source.actor, source.policies)
            self.assertEqual(fresh.state.villa_furniture, source.state.villa_furniture)

    def test_water_snapshot_replays_existing_occupancy_even_for_water_only_edit(self):
        self.submit()
        packets, _, _ = self.submit(mode=1, cells=((5, 0, 0, 1),))
        self.assertEqual(self.layout(self.public)['voxels'], [[3, 0, 0]])
        self.assertEqual(self.layout(self.public)['water']['cells'], [[5, 0, 1]])
        self.assertEqual(self.cubes(packets), [(self.public, 3, 0, 0, 2, 0)])
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in packets][1:4], [0x71BF, 0x7216, 0x7303])

    def test_type_two_preserves_plane_water_and_type_zero_clears_both(self):
        self.submit(mode=1, cells=((3, 0, 0, 1),))
        self.submit()
        saved = self.layout(self.public)
        self.assertEqual((saved['water']['cells'], saved['voxels']), ([[3, 0, 1]], [[3, 0, 0]]))
        packets, _, _ = self.submit(mode=0)
        self.assertNotIn('water', self.layout(self.public))
        self.assertNotIn('voxels', self.layout(self.public))
        self.assertEqual(self.cubes(packets), [])
        self.assertNotIn(self.public, self.villa.voxels)

    def test_public_horizontal_vertical_and_single_cell_dimensions(self):
        for slot, point in ((33, (46, 0)), (34, (0, 46)), (57, (0, 0))):
            self.base.configure_public(slot)
            self.home, self.land, self.public = self.base.home, self.base.land, self.base.public
            self.submit(cells=((*point, 0, 0),))
            self.assertEqual(self.layout(self.public)['voxels'], [[*point, 0]])

    def test_invalid_coordinates_duplicates_and_excess_z_roll_back_mixed_batch(self):
        before = self.base.snapshot()
        for cells in (((47, 0, 0, 0),), ((0, 1, 0, 0),), ((3, 0, 15, 0),), ((3, 0, 0, 0),)*2):
            self.submit([self.home, self.public], cells=cells, error=-1)
            self.assertEqual(self.base.snapshot(), before)

    def test_snapshot_query_and_scene_reload_replay_after_each_full_water_packet(self):
        self.submit([self.home, self.public, self.land])
        query = request(protocol.BUILDING_QUERY, bytes(4), actor=self.store.actor)
        packets = self.villa.building_query(query)
        self.assertEqual(len(self.cubes(packets)), 3)
        for row in self.cubes(packets):
            land = row[0]
            mids = [(int.from_bytes(p[4:8], 'big'), p) for p in packets]
            full = next(i for i, (mid, p) in enumerate(mids) if mid == 0x71B6 and struct.unpack_from('>Q', p, 12)[0] == land)
            self.assertEqual(mids[full+1][0], wire.SYNC)
        self.villa.loaded(None)
        self.assertEqual(self.villa.poll(self.travel), [])
        packets = self.villa.poll(self.travel)
        self.assertEqual(len(self.cubes(packets)), 3)
        self.assertEqual(set(self.villa.voxels), {self.home, self.land, self.public})

    def test_revocation_clears_delivered_voxel_only_state_and_rejoin_restores_it(self):
        self.submit(); saved = deepcopy(self.base.saved())
        self.base.union(False)
        clear = self.villa.poll(self.travel)
        self.assertIn((self.public, 3, 0, 0, 0, 0), self.cubes(clear))
        self.assertEqual(self.villa.voxels, {})
        self.assertEqual(self.base.saved(), saved)
        self.base.union(True); self.assertEqual(self.villa.poll(self.travel), [])
        packets = self.villa.poll(self.travel)
        self.assertIn((self.public, 3, 0, 0, 2, 0), self.cubes(packets))

    def test_observer_once_and_exact_replay_do_not_write_or_queue_twice(self):
        _, observer, travel = self.base.partner()
        packets, _, packet = self.submit([self.home, self.public, self.land])
        pending = observer.poll(travel)
        self.assertEqual(self.cubes(pending), self.cubes(packets))
        self.assertEqual(observer.poll(travel), [])
        before = self.base.snapshot()
        self.assertEqual(self.base.submit(packet)[0], [packets[0]])
        self.assertEqual(self.base.snapshot(), before)
        self.assertEqual(observer.edits, [])

    def test_three_extra_replay_packets_count_toward_cumulative_queue_before_commit(self):
        _, observer, _ = self.base.partner()
        before = self.base.snapshot()
        with patch('native_raid_team.MAX_OUTBOX', 8):
            self.submit([self.home, self.public, self.land], error=-1)
        self.assertEqual(self.base.snapshot(), before)
        self.assertEqual(observer.edits, [])

    def test_family_journal_precommit_failure_leaves_all_state_untouched(self):
        before = self.base.snapshot(); replace_bytes = saves._replace_purchase_bytes
        def fail(path, data):
            if path.name == saves._FAMILY_JOURNAL:
                raise OSError('isolated voxel precommit')
            return replace_bytes(path, data)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail):
            self.submit([self.home, self.public, self.land], error=-1)
        self.assertEqual(self.base.snapshot(), before)

    def test_durable_world_failure_recovers_voxels_and_receipts_for_all_three_lands(self):
        replace_bytes = saves._replace_purchase_bytes
        def fail(path, data):
            if path.name == auction.WORLD_FILE:
                raise OSError('isolated voxel durable world')
            return replace_bytes(path, data)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail):
            packets, _, packet = self.submit([self.home, self.public, self.land])
        self.assertTrue((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
        self.assertEqual(self.base.saved()['voxels'], [[3, 0, 0]])
        for land in (self.home, self.land):
            self.assertEqual(self.layout(land)['voxels'], [[3, 0, 0]])
        self.assertFalse((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
        before = self.base.snapshot()
        self.assertEqual(self.base.submit(packet)[0], [packets[0]])
        self.assertEqual(self.base.snapshot(), before)

    def test_concurrent_water_and_voxel_requests_share_one_world_version(self):
        partner, _, _ = self.base.partner()
        commands = [(self.housing, self.base.frame([(self.public, ((3, 0, 0, 0),), 2, 0)])),
                    (partner, self.base.frame([(self.public, ((5, 0, 0, 1),), 1, 0)], housing=partner))]
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(HousingFurniture.handle_request, h, dig.REQUEST, p) for h, p in commands]
            results = [f.result(timeout=10) for f in futures]
        self.assertEqual(sorted(dig.decode_reply(p[0][12:])[0] for p in results), [-1, 0])
        self.assertEqual(self.base.saved()['version'], 1)

    def test_changed_holders_do_not_inherit_previous_occupancy(self):
        self.submit()
        holders = deepcopy(self.base.saved()['holders']); holders[1][1] += 100
        changed = shared.layout(self.base.world(), self.public, holders)
        self.assertNotIn('voxels', changed)
        self.assertEqual((changed['version'], changed['next_guid']), (2, 1))

    def test_implicit_neighbor_water_rebuild_replays_unchanged_public_voxels(self):
        self.base.submit(self.base.frame(self.base.seam()))
        self.submit()
        packets, _, _ = self.submit([self.home], mode=0)
        public = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x71BF
                  and struct.unpack_from('>Q', p, 12)[0] == self.public]
        self.assertEqual(len(public), 1)
        self.assertIn((self.public, 3, 0, 0, 2, 0), self.cubes(packets))
        self.assertEqual(self.base.saved()['voxels'], [[3, 0, 0]])

    def test_full_private_replay_splits_three_packets_and_preserves_inventory(self):
        draft = deepcopy(self.store.state)
        draft.villa_furniture = dict(land=self.home, version=1, entities=[], receipts={},
            voxels=[[x, y, 0] for y in range(47) for x in range(47)])
        self.store._commit(draft)
        before = deepcopy((self.store.state.items, self.store.state.furniture, self.store.state.wallets))
        packets, _, _ = self.submit([self.home], mode=1, cells=((3, 0, 0, 1),))
        replay = [p for p in packets if int.from_bytes(p[4:8], 'big') == wire.SYNC]
        self.assertEqual([len(wire.decode_sync(p[12:])[0]) for p in replay], [1000, 1000, 209])
        self.assertEqual(len(self.villa.voxels[self.home]), 2209)
        self.assertEqual((self.store.state.items, self.store.state.furniture, self.store.state.wallets), before)

    def test_scene_tracking_respects_reset_then_replay_order_and_only_clears_delivered_bits(self):
        self.submit()
        self.villa.remember([protocol.building_dig_sync(self.public), protocol.version_sync(self.public, 1)])
        self.assertNotIn(self.public, self.villa.voxels)
        self.villa.edits.extend(voxels.notifications(self.public, desired=[[4, 0, 0]], reset=True))
        clear = self.villa.clear_visible()
        self.assertEqual(self.cubes(clear), [])

    def test_persistence_validator_rejects_unknown_dimensions_duplicate_and_excess_layers(self):
        for rows in ([[47, 0, 0]], [[0, 1, 0]], [[3, 0, 15]], [[3, 0, 0]]*2, [[True, 0, 0]]):
            with self.assertRaises(ValueError):
                voxels.validate(rows, self.public)

    def test_notification_chunks_real_native_capacity_without_dummy_rows(self):
        rows = [[x, y, 0] for x in range(47) for y in range(47)]
        packets = voxels.notifications(self.home, desired=rows, reset=True)
        self.assertEqual([len(wire.decode_sync(p[12:])[0]) for p in packets], [1000, 1000, 209])
        self.assertEqual(voxels.notifications(self.home, rows, rows), [])
        self.assertEqual(voxels.notifications(self.home, reset=True), [])

    def test_legacy_schema_271_loads_read_only_and_next_edit_uses_current(self):
        document = json.loads(self.store.path.read_bytes()); document['version'] = 271
        original = json.dumps(document, ensure_ascii=False).encode()
        self.store.path.write_bytes(original)
        fresh = saves.PurchaseStore(self.store.path, self.store.actor, self.store.policies)
        self.assertEqual(self.store.path.read_bytes(), original)
        self.housing.store = self.store = self.base.store = fresh
        self.submit([self.home])
        self.assertEqual(json.loads(fresh.path.read_bytes())['version'], saves.VERSION)


class VillaVoxelSchemeTests(unittest.TestCase):
    def setUp(self):
        self.base = scheme_fixtures.VillaSchemeTerrainTests()
        self.base.setUp(); self.addCleanup(self.base.doCleanups)
        self.water = self.base.base.base

    def edit(self, mode, cells=((46, 0, 0, 0),), *, lands=None):
        lands = [self.base.public] if lands is None else lands
        return self.water.submit(self.water.frame([(land, cells, mode, self.water.version(land)) for land in lands]))[0]

    def test_voxel_only_scheme_saves_restores_and_clears_empty_public_state(self):
        empty = self.base.save()
        self.edit(2); self.base.submit()
        self.assertNotIn('voxels', self.base.public_record())
        self.assertEqual(self.base.store.state.villa_schemes['slots']['0'], empty)
        self.edit(2); saved = self.base.save(index=1)
        self.assertEqual(saved['public_terrain'][str(self.base.public)]['voxels'], [[46, 0, 0]])
        self.edit(0)
        command = bytearray(self.base.command()); struct.pack_into('>Q', command, 32, 2)
        packets = self.base.submit(bytes(command))
        self.assertEqual(self.base.public_record()['voxels'], [[46, 0, 0]])
        self.assertIn(wire.SYNC, [int.from_bytes(p[4:8], 'big') for p in packets])

    def test_public_half_turn_and_private_quarter_turn_keep_layer_zero(self):
        self.edit(2, lands=[self.base.home, self.base.public, self.base.land])
        self.base.save(); self.base.submit(self.base.command(2))
        self.assertEqual(self.base.public_record()['voxels'], [[0, 0, 0]])
        for source in (self.base.store, self.base.owner):
            self.assertEqual(source.state.villa_furniture['voxels'], [[0, 46, 0]])
        self.assertEqual(voxels.rotated([[46, 3, 0]], 1, self.base.home), [[3, 0, 0]])

    def test_real_quarter_turn_maps_public_voxels_to_target_vertical_strip(self):
        self.edit(2); self.base.save(); self.base.change_target()
        self.base.submit(self.base.command(1))
        self.assertEqual(self.base.public_record()['voxels'], [[0, 0, 0]])

    def test_water_scheme_snapshot_replays_identical_voxels_and_digest_observes_changes(self):
        self.edit(2); self.edit(1, ((3, 0, 0, 1),)); self.base.save()
        packets = self.base.submit()
        for i, p in enumerate(packets):
            if int.from_bytes(p[4:8], 'big') == 0x71B6 and struct.unpack_from('>Q', p, 12)[0] == self.base.public:
                self.assertEqual(int.from_bytes(packets[i+1][4:8], 'big'), wire.SYNC)
                break
        else:
            self.fail('missing public full water snapshot')
        self.edit(0); self.base.submit()
        self.assertEqual(self.base.public_record()['voxels'], [[46, 0, 0]])


if __name__ == '__main__':
    unittest.main()

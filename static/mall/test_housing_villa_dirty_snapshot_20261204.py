"""零地块修边拒绝增量后，用权威完整快照恢复；全部使用临时存档。"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import struct
import unittest
from unittest.mock import patch

from housing_furniture import HousingFurniture
import housing_villa_auction as auction
import housing_villa_dig_protocol as wire
import housing_villa_protocol as scene_wire
import housing_villa_scene as scene
import housing_villa_water as water
import housing_villa_water_state as water_state
import native_purchase_store as saves
from static.mall import test_housing_villa_water as fixtures
from static.mall import test_housing_villa_public_water as public_fixtures
from static.mall.test_housing_villa_dig_protocol import land_payload
from static.mall.test_housing_placement_protocol import native_decode, request


def dirty_packet(housing, **fields):
    values = dict(operation=0, version=0, dirty=1, mode=0, cubes=())
    values.update(fields)
    body = struct.pack('>i', 1)+land_payload(0, **values)
    return request(wire.REQUEST, body, actor=housing.store.actor)


def dispatch(housing, packet):
    return HousingFurniture.handle_request(housing, wire.REQUEST, packet)


class VillaDirtySnapshotTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaWaterTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.housing, self.villa = self.base.housing, self.base.villa
        self.store, self.owner = self.base.store, self.base.owner
        self.packet = dirty_packet(self.housing)

    def missing_border(self):
        self.base.submit()
        draft = deepcopy(self.owner.state)
        draft.villa_furniture['water']['borders'] = []
        self.owner._commit(draft)

    def assert_snapshots(self, packets):
        self.assertEqual(wire.decode_reply(packets[0][12:]), (-1, (wire.LandResult(0, 0, 0),)))
        for packet in packets:
            mid = int.from_bytes(packet[4:8], 'big')
            if mid in (wire.REPLY, scene_wire.BUILDING_DIG_SYNC, scene_wire.VERSION_SYNC, 0x7216):
                self.assertEqual(native_decode(mid, packet[12:]), (0, len(packet)-12), hex(mid))
        snapshots = [p for p in packets if int.from_bytes(p[4:8], 'big') == scene_wire.BUILDING_DIG_SYNC]
        self.assertEqual([int.from_bytes(p[12:20], 'big') for p in snapshots], sorted(self.villa.surfaces))
        _, layouts = water_state.load(self.store, auction.world_state(self.store), scene.area_access(self.store))
        for packet in snapshots:
            land = int.from_bytes(packet[12:20], 'big')
            self.assertEqual(packet, scene_wire.building_dig_sync(land, water=layouts[land].get('water')))
            self.assertEqual(struct.unpack_from('>i', packet, 20)[0], 0)
            self.assertIn(scene_wire.version_sync(land, layouts[land].get('version', 0)), packets)
        return snapshots

    def test_no_correlated_land_returns_failure_and_full_authoritative_snapshots(self):
        before = self.base.snapshot()
        snapshots = self.assert_snapshots(dispatch(self.housing, self.packet))
        self.assertTrue(snapshots)
        self.assertEqual(self.base.snapshot(), before)

    def test_missing_private_border_is_rebuilt_once_without_changing_cells_or_materials(self):
        self.missing_border()
        previous = deepcopy(self.owner.state.villa_furniture)
        inventory = [(deepcopy(s.state.items), deepcopy(s.state.furniture), deepcopy(s.state.wallets))
                     for s in (self.store, self.owner)]
        first = dispatch(self.housing, self.packet)
        self.assert_snapshots(first)
        current = self.owner.state.villa_furniture
        self.assertEqual(current['version'], previous['version']+1)
        self.assertEqual(current['water']['cells'], previous['water']['cells'])
        self.assertEqual(len(current['water']['borders']), 1)
        self.assertEqual([(s.state.items, s.state.furniture, s.state.wallets)
                          for s in (self.store, self.owner)], inventory)
        fresh = saves.PurchaseStore(self.owner.path, self.owner.actor, self.owner.policies)
        self.assertEqual(fresh.state.villa_furniture, current)
        before = self.base.snapshot()
        self.assertEqual(dispatch(self.housing, self.packet), first)
        self.assertEqual(self.base.snapshot(), before)

    def test_client_border_delta_is_discarded_and_does_not_supply_identity_or_geometry(self):
        self.base.submit()
        before = self.base.snapshot()
        border = fixtures.boundary(self.base.land, rid=999, tid=1067, height=50120.)
        self.assert_snapshots(dispatch(self.housing, dirty_packet(self.housing, borders=(border,))))
        self.assertEqual(self.base.snapshot(), before)
        self.assertNotEqual(self.owner.state.villa_furniture['water']['borders'][0][1], 999)

    def test_two_visible_water_lands_receive_latest_versions_without_request_land_alias(self):
        self.base.submit(self.base.multi())
        self.base.submit(self.base.frame(operation=14, cubes=((4, 4, 0, 1),), borders=()))
        before = self.base.snapshot()
        self.assertEqual(len(self.assert_snapshots(dispatch(self.housing, self.packet))), 2)
        self.assertEqual(self.base.snapshot(), before)

    def test_full_snapshot_replays_nonwater_voxels_after_water_reset(self):
        self.base.submit(self.base.frame(mode=2, cubes=((1, 2, 3, 0),), borders=()))
        self.assertIn((1, 2, 3), self.villa.voxels[self.base.land])
        before = self.base.snapshot()
        packets = dispatch(self.housing, self.packet)
        self.assert_snapshots(packets)
        self.assertIn(0x7216, [int.from_bytes(p[4:8], 'big') for p in packets])
        self.assertEqual(self.villa.voxels[self.base.land], {(1, 2, 3)})
        self.assertEqual(self.base.snapshot(), before)

    def test_stale_access_owner_and_unloaded_scene_do_not_rebuild_or_send_snapshots(self):
        self.missing_border()
        before = self.base.snapshot()
        for field, value in (('access', {}), ('owners', {}), ('ready', None)):
            with self.subTest(field=field), patch.object(self.villa, field, value):
                packets = dispatch(self.housing, self.packet)
                self.assertEqual(len(packets), 1)
                self.assertEqual(wire.decode_reply(packets[0][12:])[0], -1)
                self.assertEqual(self.base.snapshot(), before)

    def test_revoked_union_rejects_without_exposing_old_partner_water(self):
        self.missing_border()
        world = auction.world_state(self.store)
        world['formal_unions'] = []
        saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE, auction.encode_world(world))
        before = self.base.snapshot()
        packets = dispatch(self.housing, self.packet)
        self.assertEqual(len(packets), 1)
        self.assertEqual(wire.decode_reply(packets[0][12:])[0], -1)
        self.assertEqual(self.base.snapshot(), before)

    def test_noncanonical_headers_and_mixed_edit_commands_do_not_enter_snapshot_recovery(self):
        before = self.base.snapshot()
        packets = [dirty_packet(self.housing, **fields) for fields in
                   (dict(version=1), dict(operation=1), dict(dirty=-1),
                    dict(mode=1), dict(cubes=((1, 2, 0, 1),)), dict(pools=((1, 1, 1, 2),)))]
        body = struct.pack('>i', 2)+land_payload(0, dirty=1, version=0, operation=0, mode=0, cubes=())
        body += land_payload(self.base.land, version=7, cubes=((3, 4, 0, 1),))
        packets.append(request(wire.REQUEST, body, actor=self.store.actor))
        for packet in packets:
            with self.subTest(packet=packet.hex()):
                replies = dispatch(self.housing, packet)
                self.assertEqual(len(replies), 1)
                self.assertEqual(wire.decode_reply(replies[0][12:])[0], -1)
                self.assertEqual(self.base.snapshot(), before)

    def test_save_failure_leaves_missing_border_and_observer_queue_untouched(self):
        self.missing_border()
        _, observer, _ = self.base.base.owner_view()
        before = self.base.snapshot()
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('isolated repair save failure')):
            packets = dispatch(self.housing, self.packet)
        self.assertEqual(wire.decode_reply(packets[0][12:])[0], -1)
        self.assertFalse(any(int.from_bytes(p[4:8], 'big') == scene_wire.BUILDING_DIG_SYNC for p in packets))
        self.assertEqual(self.base.snapshot(), before)
        self.assertEqual(observer.edits, [])

    def test_rebuild_notifies_observer_once_and_duplicate_does_not_reallocate(self):
        self.missing_border()
        _, observer, travel = self.base.base.owner_view()
        self.assert_snapshots(dispatch(self.housing, self.packet))
        queued = list(observer.edits)
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in queued], [0x71BF, 0x7303])
        self.assertEqual(observer.poll(travel)[:len(queued)], queued)
        before = self.base.snapshot()
        dispatch(self.housing, self.packet)
        self.assertEqual(observer.edits, [])
        self.assertEqual(self.base.snapshot(), before)

    def test_concurrent_recovery_commits_missing_border_once(self):
        self.missing_border()
        version = self.owner.state.villa_furniture['version']
        with ThreadPoolExecutor(max_workers=2) as executor:
            replies = list(executor.map(lambda _: dispatch(self.housing, self.packet), range(2)))
        self.assertEqual(replies[0], replies[1])
        self.assertEqual(self.owner.state.villa_furniture['version'], version+1)
        self.assertEqual(len(self.owner.state.villa_furniture['water']['borders']), 1)

    def test_full_private_grid_keeps_all_corners_and_unique_edges(self):
        draft = deepcopy(self.owner.state)
        cells = [[x, y, 1] for y in range(47) for x in range(47)]
        draft.villa_furniture['water'] = dict(height=50117.375, cells=cells, borders=[])
        self.owner._commit(draft)
        self.assert_snapshots(dispatch(self.housing, self.packet))
        borders = self.owner.state.villa_furniture['water']['borders']
        self.assertEqual(len(borders), 184)
        self.assertEqual(len({row[0] for row in borders}), 184)
        self.assertEqual(len({row[1] for row in borders}), 184)
        self.assertTrue({0, 46, 2162, 2208}.issubset(row[0] for row in borders))

    def test_pending_notifications_precede_fresh_snapshot_and_are_drained_once(self):
        self.base.submit()
        old_snapshot = scene_wire.building_dig_sync(self.base.land)
        self.villa.edits = [old_snapshot, scene_wire.version_sync(self.base.land, 0)]
        before = self.base.snapshot()
        packets = dispatch(self.housing, self.packet)
        snapshots = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x71BF
                     and int.from_bytes(p[12:20], 'big') == self.base.land]
        self.assertEqual(snapshots[0], old_snapshot)
        self.assertEqual(snapshots[-1], scene_wire.building_dig_sync(
            self.base.land, water=self.owner.state.villa_furniture['water']))
        self.assertEqual(self.villa.edits, [])
        self.assertEqual(self.villa.water[self.base.land][1], self.owner.state.villa_furniture['version'])
        self.assertEqual(self.base.snapshot(), before)

    def test_maximum_land_version_does_not_commit_or_publish_partial_rebuild(self):
        self.missing_border()
        draft = deepcopy(self.owner.state)
        draft.villa_furniture['version'] = 2**31-1
        self.owner._commit(draft)
        before = self.base.snapshot()
        packets = dispatch(self.housing, self.packet)
        self.assertEqual(wire.decode_reply(packets[0][12:])[0], -1)
        self.assertFalse(any(int.from_bytes(p[4:8], 'big') == 0x71BF for p in packets))
        self.assertEqual(self.base.snapshot(), before)

    def test_more_than_256_edges_use_full_snapshot_without_truncation(self):
        draft = deepcopy(self.owner.state)
        cells = [[x, y, 1] for y in range(12) for x in range(47) if y == 0 or x % 2 == 0]
        draft.villa_furniture['water'] = dict(height=50117.375, cells=cells, borders=[])
        self.owner._commit(draft)
        snapshots = self.assert_snapshots(dispatch(self.housing, self.packet))
        self.assertGreater(len(self.owner.state.villa_furniture['water']['borders']), wire.MAX_BORDERS)
        self.assertEqual(self.owner.state.villa_furniture['water']['cells'], cells)
        self.assertEqual(len(snapshots), 2)


class VillaDirtyPublicSnapshotTests(unittest.TestCase):
    def test_public_recovery_covers_all_narrow_grid_sizes(self):
        for slot in (33, 34, 57):
            with self.subTest(slot=slot):
                base = public_fixtures.VillaPublicWaterTests()
                base.setUp()
                try:
                    base.configure_public(slot)
                    width, height = water.dimensions(base.public)
                    cubes = tuple((x, y, 0, 1) for y in range(height) for x in range(width))
                    base.submit(base.frame([(base.public, cubes, 1, 0)]))
                    world = base.world()
                    world['shared_water'][str(base.public)]['water']['borders'] = []
                    saves._replace_purchase_bytes(base.store.path.parent/auction.WORLD_FILE, auction.encode_world(world))
                    version = base.version(base.public)
                    before = (base.store.path.read_bytes(), base.owner.path.read_bytes())
                    packet = dirty_packet(base.housing)
                    replies = dispatch(base.housing, packet)
                    self.assertEqual(wire.decode_reply(replies[0][12:])[0], -1)
                    self.assertEqual(base.version(base.public), version+1)
                    current = base.saved()['water']
                    self.assertEqual(len(current['borders']), width*height)
                    self.assertEqual(len({row[0] for row in current['borders']}), width*height)
                    self.assertEqual(current['cells'], [[x, y, 1] for x, y, _, _ in cubes])
                    self.assertEqual((base.store.path.read_bytes(), base.owner.path.read_bytes()), before)
                    snapshots = [p for p in replies if int.from_bytes(p[4:8], 'big') == 0x71BF]
                    self.assertEqual({int.from_bytes(p[12:20], 'big') for p in snapshots}, set(base.villa.surfaces))
                    for p in snapshots:
                        self.assertEqual(native_decode(0x71BF, p[12:]), (0, len(p)-12))
                    after = base.snapshot()
                    self.assertEqual(dispatch(base.housing, packet), replies)
                    self.assertEqual(base.snapshot(), after)
                finally:
                    base.doCleanups()

    def test_private_public_private_rebuild_recovers_durable_partial_save(self):
        base = public_fixtures.VillaPublicWaterTests()
        base.setUp()
        self.addCleanup(base.doCleanups)
        base.submit(base.frame(base.seam()))
        lands = (base.home, base.public, base.land)
        versions = {land: base.version(land) for land in lands}
        for source in (base.store, base.owner):
            draft = deepcopy(source.state)
            draft.villa_furniture['water']['borders'] = []
            source._commit(draft)
        world = base.world()
        world['shared_water'][str(base.public)]['water']['borders'] = []
        world_path = base.store.path.parent/auction.WORLD_FILE
        saves._replace_purchase_bytes(world_path, auction.encode_world(world))
        replace_bytes = saves._replace_purchase_bytes

        def fail_world(path, data):
            if path == world_path:
                raise OSError('isolated durable repair world failure')
            return replace_bytes(path, data)

        packet = dirty_packet(base.housing)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail_world):
            replies = dispatch(base.housing, packet)
        self.assertEqual(wire.decode_reply(replies[0][12:])[0], -1)
        self.assertFalse(any(int.from_bytes(p[4:8], 'big') == 0x71BF for p in replies))
        self.assertTrue((base.store.path.parent/saves._FAMILY_JOURNAL).exists())
        replies = dispatch(base.housing, packet)
        self.assertFalse((base.store.path.parent/saves._FAMILY_JOURNAL).exists())
        self.assertEqual({land: base.version(land) for land in lands},
                         {land: version+1 for land, version in versions.items()})
        self.assertEqual(base.borders(base.home)[3][2], 1057)
        self.assertEqual(base.borders(base.public)[3][2], 1062)
        self.assertEqual(base.borders(base.land)[2165][2], 1057)
        after = base.snapshot()
        self.assertEqual(dispatch(base.housing, packet), replies)
        self.assertEqual(base.snapshot(), after)


if __name__ == '__main__':
    unittest.main()

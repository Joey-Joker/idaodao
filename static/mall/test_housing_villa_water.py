"""临时所有者存档验证水体增删、包边、原子恢复和原客户端快照。"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
import json
import struct
import unittest
from unittest.mock import patch

import housing_villa_auction as auction
import housing_villa_catalog as catalog
import housing_villa_dig_protocol as wire
import housing_villa_placement as placement
import housing_villa_water as water
import native_purchase_store as saves
from housing_furniture import HousingFurniture
from housing_placement_protocol import VILLA_MOVE, VILLA_RECYCLE
from static.mall import test_housing_villa_scene as fixtures
from static.mall.test_housing_villa_dig_protocol import land_payload
from static.mall.test_housing_placement_protocol import native_decode, request
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM


def boundary(land, x=3, y=4, *, rid=77, tid=1058, operation=1, height=50117.375):
    attributes = catalog.lands()[catalog.local_lands()[land][2]]
    return (y*47+x, rid, tid, float(attributes['iPosX'])+x*400+200,
        float(attributes['iPosY'])+y*400+200, height, 0., 0., 0., 1., operation)


class VillaWaterTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaSceneTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.store, self.owner = self.base.store, self.base.owner_store
        self.housing, self.villa = self.base.housing, self.base.villa
        self.housing.villa = self.villa
        self.land, self.home = self.base.land, self.base.home
        self.base.terrain.take.return_value['points'].append(
            dict(key=str(self.home), ok=True, physical_z=50118.25))
        self.assertEqual(self.villa.poll(self.base.travel), [])
        self.assertTrue(self.villa.poll(self.base.travel))

    def frame(self, *, land=None, version=None, operation=13, cubes=((3, 4, 0, 1),),
              borders=None, mode=1):
        land = self.land if land is None else land
        source = self.store if land == self.home else self.owner
        version = source.state.villa_furniture.get('version', 0) if version is None else version
        if borders is None:
            borders = (boundary(land, height=self.villa.surfaces[land]),)
        body = struct.pack('>i', 1)+land_payload(land, operation=operation, version=version,
            mode=mode, cubes=cubes, borders=borders)
        return request(wire.REQUEST, body, actor=self.store.actor)

    def submit(self, packet=None, *, error=0):
        packet = self.frame() if packet is None else packet
        replies = HousingFurniture.handle_request(self.housing, wire.REQUEST, packet)
        self.assertEqual(int.from_bytes(replies[0][4:8], 'big'), wire.REPLY)
        result, rows = wire.decode_reply(replies[0][12:])
        self.assertEqual(result, error)
        for response in replies:
            mid = int.from_bytes(response[4:8], 'big')
            if mid in (wire.REPLY, 0x71B6, 0x71BF, 0x7303):
                self.assertEqual(native_decode(mid, response[12:]), (0, len(response)-12))
        return replies, rows

    def snapshot(self):
        return tuple((store.path.read_bytes(), deepcopy(store.state)) for store in (self.store, self.owner))

    def multi(self, *, second_cubes=((3, 4, 0, 1),)):
        body = struct.pack('>i', 2)
        for land, source, height, cubes in ((self.home, self.store, 50118.25, ((1, 2, 0, 1),)),
                (self.land, self.owner, 50117.375, second_cubes)):
            x, y, *_ = cubes[0]
            body += land_payload(land, version=source.state.villa_furniture.get('version', 0),
                cubes=cubes, borders=(boundary(land, x, y, height=height),))
        return request(wire.REQUEST, body, actor=self.store.actor)

    def test_success_persists_correct_owner_native_bitmap_seed_border_and_replay(self):
        own_before = self.store.path.read_bytes()
        inventories = [(deepcopy(s.state.items), deepcopy(s.state.furniture), deepcopy(s.state.wallets))
                       for s in (self.store, self.owner)]
        packet = self.frame()
        replies, rows = self.submit(packet)
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in replies], [0x71BA, 0x71BF, 0x7303])
        self.assertEqual((rows[0].operation, rows[0].version, rows[0].land), (13, 8, self.land))
        self.assertEqual(rows[0].pools, ((192, 1, 3, 4),))
        current = self.owner.state.villa_furniture['water']
        rid = current['borders'][0][1]
        self.assertEqual(rows[0].mappings, ((191, rid),))
        self.assertEqual(current['cells'], [[3, 4, 1]])
        self.assertNotEqual(rid, 77)
        cpu = CPU(replies[1][12:]); cpu.reg.update(rdx=0x71BF, r8=STREAM)
        self.assertEqual(cpu.run(0x3BB73C0), (0, len(replies[1])-12))
        self.assertEqual(cpu.read(OUTPUT+0x10F4+145//8, 1), 1 << (145 % 8))
        self.assertEqual(cpu.read(OUTPUT+0x10F4+191//8, 1), 0)
        self.assertEqual(struct.unpack('<4H', cpu.bytes(OUTPUT+0x1216, 8)), (192, 1, 3, 4))
        self.assertEqual(cpu.read(OUTPUT+0x13A6, 4), 1)
        self.assertEqual(struct.unpack('<Qi7f', cpu.bytes(OUTPUT+0x13AA, 40)), tuple(current['borders'][0][1:]))
        self.assertEqual(self.store.path.read_bytes(), own_before)
        self.assertEqual([(s.state.items, s.state.furniture, s.state.wallets)
                          for s in (self.store, self.owner)], inventories)
        fresh = saves.PurchaseStore(self.owner.path, self.owner.actor, self.owner.policies)
        self.assertEqual(fresh.state.villa_furniture, self.owner.state.villa_furniture)
        before = self.snapshot()
        self.assertEqual(self.submit(packet)[0], [replies[0]])
        self.assertEqual(self.snapshot(), before)

    def test_delete_last_cell_and_boundary_clears_snapshot_without_inventory_refund(self):
        self.submit()
        rid = self.owner.state.villa_furniture['water']['borders'][0][1]
        inventory = deepcopy(self.owner.state.furniture)
        packet = self.frame(mode=0, cubes=((3, 4, 0, 0),),
            borders=(boundary(self.land, rid=rid, operation=2),))
        replies, rows = self.submit(packet)
        self.assertEqual(rows[0].pools, ())
        self.assertEqual(rows[0].mappings, ())
        self.assertNotIn('water', self.owner.state.villa_furniture)
        self.assertEqual(replies[1][32:309], bytes(277))
        self.assertEqual(self.owner.state.furniture, inventory)
        before = self.snapshot()
        self.assertEqual(self.submit(packet)[0], [replies[0]])
        self.assertEqual(self.snapshot(), before)

    def test_style_two_uses_unlocked_zero_quantity_and_replacement_gets_new_identity(self):
        self.submit()
        old = self.owner.state.villa_furniture['water']['borders'][0][1]
        draft = deepcopy(self.store.state); draft.furniture[1063] = 0; self.store._commit(draft)
        inventory = deepcopy(self.store.state.furniture), deepcopy(self.owner.state.furniture)
        packet = self.frame(cubes=((3, 4, 0, 2),), borders=(
            boundary(self.land, rid=old, operation=2), boundary(self.land, tid=1067)))
        _, rows = self.submit(packet)
        current = self.owner.state.villa_furniture['water']
        self.assertEqual(current['cells'], [[3, 4, 2]])
        self.assertEqual(current['borders'][0][2], 1067)
        self.assertNotEqual(current['borders'][0][1], old)
        self.assertEqual(rows[0].pools, ((192, 2, 3, 4),))
        self.assertEqual((self.store.state.furniture, self.owner.state.furniture), inventory)

    def test_split_and_rejoin_local_style_regions_round_trip(self):
        self.submit(self.frame(cubes=((3, 4, 0, 1), (4, 4, 0, 1), (5, 4, 0, 1)), borders=()))
        _, rows = self.submit(self.frame(mode=0, cubes=((4, 4, 0, 0),), borders=()))
        self.assertEqual(rows[0].pools, ((192, 1, 3, 4), (194, 1, 5, 4)))
        _, rows = self.submit(self.frame(cubes=((4, 4, 0, 1),), borders=()))
        self.assertEqual(rows[0].pools, ((192, 1, 3, 4),))
        fresh = saves.PurchaseStore(self.owner.path, self.owner.actor, self.owner.policies)
        self.assertEqual(fresh.state.villa_furniture, self.owner.state.villa_furniture)

    def test_observer_receives_water_and_version_once(self):
        _, observer, travel = self.base.owner_view()
        packet = self.frame()
        replies, _ = self.submit(packet)
        self.assertEqual(observer.poll(travel), [*replies[1:], placement.warehouse_snapshot(self.owner.state)])
        self.assertEqual(observer.poll(travel), [])
        self.submit(packet)
        self.assertEqual(observer.poll(travel), [])
        self.assertIn(self.land, observer.water)

    def test_building_refresh_and_scene_reload_restore_water_without_writes(self):
        self.submit()
        before = self.snapshot()
        packets = self.villa.building_query(request(0x71B5, bytes(4), actor=self.store.actor))
        snapshot = next(p for p in packets if int.from_bytes(p[12:20], 'big') == self.land)
        self.villa.loaded(None)
        self.assertEqual(self.villa.poll(self.base.travel), [])
        packets = self.villa.poll(self.base.travel)
        self.assertIn(snapshot, packets)
        self.assertIn(self.land, self.villa.water)
        for packet in packets:
            mid = int.from_bytes(packet[4:8], 'big')
            self.assertEqual(native_decode(mid, packet[12:]), (0, len(packet)-12))
        self.assertEqual(self.snapshot(), before)

    def test_loss_of_access_sends_empty_water_snapshot_and_clears_visible_cache(self):
        self.submit()
        rejected = self.frame(operation=14)
        before = self.snapshot()
        world = auction.world_state(self.store); world['formal_unions'] = []
        saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE, auction.encode_world(world))
        packets = self.villa.poll(self.base.travel)
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in packets], [0x71B6, 0x7212, 0x72F6, 0x7304])
        self.assertEqual(packets[0][48:325], bytes(277))
        self.assertEqual(self.villa.water, {})
        for packet in packets:
            mid = int.from_bytes(packet[4:8], 'big')
            self.assertEqual(native_decode(mid, packet[12:]), (0, len(packet)-12))
        self.assertEqual(self.snapshot(), before)
        self.submit(rejected, error=-1)
        self.assertEqual(self.snapshot(), before)

    def test_furniture_move_preserves_water_and_status(self):
        draft = deepcopy(self.owner.state)
        draft.villa_furniture['statuses'] = [[self.base.entity.rid, 30, 1]]
        self.owner._commit(draft)
        self.submit()
        original = deepcopy(self.owner.state.villa_furniture['water'])
        moved = replace(self.base.entity, position=(86500., 297600., 50117.375))
        replies = self.base.edit(self.housing, mid=VILLA_MOVE, entity=moved, version=8)
        self.assertEqual(struct.unpack_from('>ii', replies[0], 12), (7, 0))
        self.assertEqual(self.owner.state.villa_furniture['water'], original)
        self.assertEqual(self.owner.state.villa_furniture['statuses'], [[moved.rid, 30, 1]])

    def test_invalid_positions_styles_boundaries_and_stale_versions_do_not_write(self):
        before = self.snapshot()
        bad = [self.frame(version=6), self.frame(cubes=((3, 4, 1, 1),)),
            self.frame(cubes=((47, 4, 0, 1),)), self.frame(cubes=((3, 4, 0, 3),)),
            self.frame(cubes=((3, 4, 0, 2),)), self.frame(cubes=((3, 4, 0, 1),)*2),
            self.frame(borders=(boundary(self.land, tid=1067),)),
            self.frame(borders=(boundary(self.land, x=5),)),
            self.frame(borders=(boundary(self.land, height=50118.),)),
            self.frame(borders=(boundary(self.land, operation=3),))]
        for packet in bad:
            with self.subTest(body=packet[28:].hex()):
                self.submit(packet, error=-1)
                self.assertEqual(self.snapshot(), before)

    def test_unmeasured_target_and_loading_scene_do_not_write(self):
        packet = self.frame(); before = self.snapshot()
        height = self.villa.surfaces.pop(self.land)
        self.submit(packet, error=-1)
        self.villa.surfaces[self.land] = height
        self.store.state.travel['instance']['phase'] = 'loading'
        self.submit(packet, error=-1)
        self.store.state.travel['instance']['phase'] = 'active'
        self.assertEqual(self.snapshot(), before)

    def test_fifty_one_regions_exceed_native_snapshot_capacity_without_commit(self):
        cells = tuple((x, y, 0, 1) for y in range(0, 47, 2) for x in range(0, 47, 2))[:51]
        before = self.snapshot()
        self.submit(self.frame(cubes=cells, borders=()), error=-1)
        self.assertEqual(self.snapshot(), before)

    def test_two_owner_transaction_updates_both_and_replay_is_ack_only(self):
        packet = self.multi()
        inventories = [(deepcopy(s.state.items), deepcopy(s.state.furniture), deepcopy(s.state.wallets))
                       for s in (self.store, self.owner)]
        replies, rows = self.submit(packet)
        self.assertEqual([(row.land, row.version) for row in rows], [(self.home, 1), (self.land, 8)])
        self.assertEqual(self.store.state.villa_furniture['water']['cells'], [[1, 2, 1]])
        self.assertEqual(self.owner.state.villa_furniture['water']['cells'], [[3, 4, 1]])
        for store in (self.store, self.owner):
            fresh = saves.PurchaseStore(store.path, store.actor, store.policies)
            self.assertEqual(fresh.state.villa_furniture, store.state.villa_furniture)
        self.assertEqual([(s.state.items, s.state.furniture, s.state.wallets)
                          for s in (self.store, self.owner)], inventories)
        before = self.snapshot()
        self.assertEqual(self.submit(packet)[0], [replies[0]])
        self.assertEqual(self.snapshot(), before)

    def test_invalid_second_owner_rolls_back_first_draft_and_allocated_identity(self):
        before = self.snapshot()
        self.submit(self.multi(second_cubes=((47, 4, 0, 1),)), error=-1)
        self.assertEqual(self.snapshot(), before)

    def test_queue_full_or_precommit_failure_preserves_saves_and_queues(self):
        from native_raid_team import MAX_OUTBOX
        _, observer, observer_travel = self.base.owner_view()
        observer.edits = [b'pending']*(MAX_OUTBOX-1)
        before = self.snapshot()
        self.submit(error=-1)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(len(observer.edits), MAX_OUTBOX-1)
        observer.edits.clear()
        observer_travel.terrain.take.return_value['points'].append(
            dict(key=str(self.home), ok=True, physical_z=50118.25))
        observer.loaded(None)
        self.assertEqual(observer.poll(observer_travel), [])
        self.assertTrue(observer.poll(observer_travel))
        observer.edits = [b'pending']*(MAX_OUTBOX-3)
        self.submit(self.multi(), error=-1)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(len(observer.edits), MAX_OUTBOX-3)
        observer.edits.clear()
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('isolated water commit failure')):
            self.submit(error=-1)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(observer.edits, [])

    def test_durable_partial_two_owner_save_recovers_and_replays_once(self):
        replace_bytes = saves._replace_purchase_bytes
        def fail_owner(path, data):
            if path == self.owner.path:
                raise OSError('isolated durable water failure')
            return replace_bytes(path, data)
        packet = self.multi()
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail_owner):
            replies, _ = self.submit(packet)
        self.assertTrue((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
        fresh = saves.PurchaseStore(self.owner.path, self.owner.actor, self.owner.policies)
        self.assertEqual(fresh.state.villa_furniture['water']['cells'], [[3, 4, 1]])
        self.assertEqual(self.store.state.villa_furniture['water']['cells'], [[1, 2, 1]])
        before = self.snapshot()
        self.assertEqual(self.submit(packet)[0], [replies[0]])
        self.assertEqual(self.snapshot(), before)

    def test_concurrent_edits_with_same_version_have_one_winner(self):
        packets = [self.frame(operation=i, cubes=((i, 4, 0, 1),), borders=()) for i in (3, 5)]
        with ThreadPoolExecutor(max_workers=2) as executor:
            replies = list(executor.map(lambda p: HousingFurniture.handle_request(self.housing, wire.REQUEST, p), packets))
        self.assertEqual(sorted(wire.decode_reply(rows[0][12:])[0] for rows in replies), [-1, 0])
        self.assertEqual(self.owner.state.villa_furniture['version'], 8)
        self.assertEqual(len(self.owner.state.villa_furniture['water']['cells']), 1)

    def test_old_267_save_upgrades_and_corrupt_water_and_receipts_are_rejected(self):
        document = json.loads(self.owner.path.read_bytes()); document['version'] = 267
        self.owner.path.write_text(json.dumps(document, ensure_ascii=False), encoding='utf8')
        self.owner = saves.PurchaseStore(self.owner.path, self.owner.actor, self.owner.policies)
        self.base.owner_store = self.owner
        self.submit()
        self.assertEqual(json.loads(self.owner.path.read_bytes())['version'], saves.VERSION)
        original = self.owner.state.villa_furniture
        bad_cells = ([[3, 4, 1], [3, 4, 1]], [[47, 4, 1]], [[3, 4, True]], [[3, 4, 3]])
        for cells in bad_cells:
            layout = deepcopy(original); layout['water']['cells'] = cells
            with self.assertRaises(ValueError):placement.validate(layout, self.owner.state.furniture)
        for index, value in ((0, 2209), (1, self.base.entity.rid), (2, 1067), (3, float('nan'))):
            layout = deepcopy(original); layout['water']['borders'][0][index] = value
            with self.assertRaises(ValueError):placement.validate(layout, self.owner.state.furniture)
        for body in (struct.pack('>ii', 0, 1), struct.pack('>ii', 0, 12),
                     struct.pack('>iiiiQHi', 0, 1, 1, 999, self.land, 0, 0)):
            from skill_protocol import response
            layout = deepcopy(original); layout['receipts'] = {'a'*64: response(0x71BA, body).hex()}
            with self.assertRaises(ValueError):placement.validate(layout, self.owner.state.furniture)


class VillaWaterSchemeTests(unittest.TestCase):
    def test_real_two_owner_scheme_rotates_water_across_lands_with_measured_heights(self):
        from static.mall.test_housing_villa_multi_transform import VillaMultiTransformTests
        fixture = VillaMultiTransformTests(); fixture.setUp(); self.addCleanup(fixture.doCleanups)
        fixture.measure(fixture.heights)
        sources = (fixture.store, fixture.owner)
        rows = []
        for number, source in enumerate(sources):
            land = source.state.villa_furniture['land']
            x, y = 3+number*2, 4+number*2
            rows.append(land_payload(land, version=source.state.villa_furniture['version'],
                cubes=((x, y, 0, 1),), borders=(boundary(land, x, y, height=fixture.heights[land]),)))
        packet = request(wire.REQUEST, struct.pack('>i', 2)+b''.join(rows), actor=fixture.store.actor)
        replies = HousingFurniture.handle_request(fixture.housing, wire.REQUEST, packet)
        self.assertEqual(wire.decode_reply(replies[0][12:])[0], 0)
        record = fixture.base.save()
        old_ids = {row[1] for layout in record['layouts'] for row in layout['water']['borders']}
        inventory = [(deepcopy(s.state.items), deepcopy(s.state.furniture), deepcopy(s.state.wallets)) for s in sources]
        command = fixture.base.command(rotation=2)
        packets = fixture.base.submit(command)
        buildings = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x71B6]
        self.assertEqual(len(buildings), 2)
        for packet in buildings:
            self.assertEqual(native_decode(0x71B6, packet[12:]), (0, len(packet)-12))
        current_cells = {tuple(row) for source in sources for row in source.state.villa_furniture['water']['cells']}
        self.assertEqual(current_cells, {(43, 42, 1), (41, 40, 1)})
        for source in sources:
            layout = source.state.villa_furniture
            self.assertEqual(layout['water']['height'], fixture.heights[layout['land']])
            self.assertFalse({row[1] for row in layout['water']['borders']} & old_ids)
            fresh = saves.PurchaseStore(source.path, source.actor, source.policies)
            self.assertEqual(fresh.state.villa_furniture, layout)
        self.assertEqual([(s.state.items, s.state.furniture, s.state.wallets) for s in sources], inventory)
        self.assertEqual(fixture.store.state.villa_schemes['slots']['0'], record)
        before = tuple(s.path.read_bytes() for s in sources)
        self.assertEqual(fixture.base.submit(command), [packets[0]])
        self.assertEqual(tuple(s.path.read_bytes() for s in sources), before)

    def test_own_land_furniture_recycle_preserves_water(self):
        from static.mall.test_housing_villa_scheme_apply import VillaSchemeApplyTests
        fixture = VillaSchemeApplyTests(); fixture.setUp(); self.addCleanup(fixture.doCleanups)
        fixture.measure_surface(50117.375)
        store, housing, land = fixture.store, fixture.housing, fixture.land
        packet = request(wire.REQUEST, struct.pack('>i', 1)+land_payload(land,
            version=store.state.villa_furniture['version'], cubes=((3, 4, 0, 1),),
            borders=(boundary(land),)), actor=store.actor)
        replies = HousingFurniture.handle_request(housing, wire.REQUEST, packet)
        self.assertEqual(wire.decode_reply(replies[0][12:])[0], 0)
        original = deepcopy(store.state.villa_furniture['water'])
        fixture.fixture.submit(VILLA_RECYCLE, fixture.fixture.frame(VILLA_RECYCLE,
            rows=(fixture.item.rid,), version=store.state.villa_furniture['version']))
        self.assertEqual(store.state.villa_furniture['water'], original)
        self.assertEqual(placement.entities(store.state.villa_furniture), {})

    def test_real_saved_scheme_rotates_water_and_boundary_and_clears_on_empty_restore(self):
        from static.mall.test_housing_villa_scheme_apply import VillaSchemeApplyTests
        fixture = VillaSchemeApplyTests(); fixture.setUp(); self.addCleanup(fixture.doCleanups)
        fixture.measure_surface(50117.375)
        store, housing, land = fixture.store, fixture.housing, fixture.land
        packet = request(wire.REQUEST, struct.pack('>i', 1)+land_payload(land,
            version=store.state.villa_furniture['version'], cubes=((3, 4, 0, 1),),
            borders=(boundary(land),)), actor=store.actor)
        replies = HousingFurniture.handle_request(housing, wire.REQUEST, packet)
        self.assertEqual(wire.decode_reply(replies[0][12:])[0], 0)
        fixture.save()
        saved = deepcopy(store.state.villa_schemes['slots']['0'])
        old_rid = store.state.villa_furniture['water']['borders'][0][1]
        for rotation, expected in enumerate(((3, 4), (4, 43), (43, 42), (42, 3))):
            packets = fixture.submit(fixture.command(rotation=rotation))
            current = store.state.villa_furniture['water']
            self.assertEqual(current['cells'], [[*expected, 1]])
            self.assertNotEqual(current['borders'][0][1], old_rid)
            self.assertEqual(current['borders'][0][0], expected[1]*47+expected[0])
            building = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x71B6)
            self.assertEqual(native_decode(0x71B6, building[12:]), (0, len(building)-12))
            self.assertEqual(store.state.villa_schemes['slots']['0'], saved)
        draft = deepcopy(store.state); draft.villa_furniture.pop('water'); store._commit(draft)
        fixture.save(index=1)
        fixture.submit(fixture.command(pid=1))
        self.assertIn('water', store.state.villa_furniture)
        packets = fixture.submit(fixture.command(pid=2))
        self.assertNotIn('water', store.state.villa_furniture)
        building = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x71B6)
        self.assertEqual(building[48:325], bytes(277))


if __name__ == '__main__':
    unittest.main()

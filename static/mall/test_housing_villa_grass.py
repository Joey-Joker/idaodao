"""临时存档验证原草皮增减量、密度同步及跨所有者事务。"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
import json
import struct
import unittest
from unittest.mock import patch

import housing_villa_auction as auction
import housing_villa_grass as grass
import housing_villa_placement as placement
import native_purchase_store as saves
from housing_furniture import HousingFurniture
from housing_placement_protocol import VILLA_MOVE, VILLA_RECYCLE
from skill_protocol import response
from static.mall import test_housing_villa_water as fixtures
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
from static.mall.test_housing_placement_protocol import native_decode, request


def land_payload(land, version, *, style=1, add=1, slots=((3, 4, 5),)):
    return grass.LAND.pack(version, land, style, add, len(slots))+b''.join(
        grass.SLOT.pack(*row) for row in slots)


def points(layout, style):
    data = bytes.fromhex(layout.get('grass', {}).get(str(style), '00'*grass.BITMAP_BYTES))
    return {(i % grass.SIDE, i//grass.SIDE): grass.density(data, i)
            for i in range(grass.SIDE**2) if grass.density(data, i)}


class VillaGrassTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaWaterTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.store, self.owner = self.base.store, self.base.owner
        self.housing, self.villa = self.base.housing, self.base.villa
        self.land, self.home = self.base.land, self.base.home

    def frame(self, *, land=None, version=None, style=1, add=1, slots=((3, 4, 5),)):
        land = self.land if land is None else land
        source = self.store if land == self.home else self.owner
        version = source.state.villa_furniture.get('version', 0) if version is None else version
        body = struct.pack('>i', 1)+land_payload(land, version, style=style, add=add, slots=slots)
        return request(grass.REQUEST, body, actor=self.store.actor)

    def multi(self, *, second_slots=((3, 4, 5),)):
        return request(grass.REQUEST, struct.pack('>i', 2)+land_payload(self.home,
            self.store.state.villa_furniture.get('version', 0), slots=((1, 2, 7),))
            +land_payload(self.land, self.owner.state.villa_furniture['version'], slots=second_slots),
            actor=self.store.actor)

    def submit(self, packet=None, *, error=0):
        packet = self.frame() if packet is None else packet
        packets = HousingFurniture.handle_request(self.housing, grass.REQUEST, packet)
        self.assertEqual(int.from_bytes(packets[0][4:8], 'big'), grass.REPLY)
        code, rows = grass.decode_reply(packets[0][12:])
        self.assertEqual(code, error)
        return packets, rows

    def test_native_request_reply_and_full_snapshot_density_offsets(self):
        slots = ((0, 0, 1), (1, 0, 2), (93, 0, 3), (0, 1, 4), (93, 93, 15))
        packet = self.frame(slots=slots)
        self.assertEqual(native_decode(grass.REQUEST, packet[28:]), (0, len(packet)-28))
        packets, rows = self.submit(packet)
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in packets], [0x71BD, 0x71BE, 0x7303])
        self.assertEqual(rows, ((self.land, 8),))
        for packet in packets:
            mid = int.from_bytes(packet[4:8], 'big')
            self.assertEqual(native_decode(mid, packet[12:]), (0, len(packet)-12))
        cpu = CPU(packets[1][12:]); cpu.reg.update(rdx=grass.SYNC, r8=STREAM)
        self.assertEqual(cpu.run(0x3BB73C0), (0, len(packets[1])-12))
        self.assertEqual((cpu.read(OUTPUT, 8), cpu.read(OUTPUT+8, 4)), (self.land, 5))
        self.assertEqual((cpu.read(OUTPUT+12, 4), cpu.read(OUTPUT+16, 4)), (1, 4418))
        self.assertEqual(cpu.read(OUTPUT+20, 1), 0x21)
        self.assertEqual(cpu.read(OUTPUT+20+46, 1), 0x30)
        self.assertEqual(cpu.read(OUTPUT+20+47, 1), 0x04)
        self.assertEqual(cpu.read(OUTPUT+20+4417, 1), 0xF0)
        self.assertEqual(points(self.owner.state.villa_furniture, 1), {(x, y): n for x, y, n in slots})
        self.assertEqual(grass.visible(packets[1]), (self.land, True))
        self.assertEqual(grass.visible(grass.snapshot(self.land)), (self.land, False))

    def test_add_is_delta_saturates_and_preserves_other_channels(self):
        self.submit()
        self.submit(self.frame(slots=((3, 4, 7),)))
        self.assertEqual(points(self.owner.state.villa_furniture, 1), {(3, 4): 12})
        self.submit(self.frame(style=5, slots=((3, 4, 9), (4, 4, 15))))
        self.submit(self.frame(slots=((3, 4, 9), (4, 4, 0))))
        self.assertEqual(points(self.owner.state.villa_furniture, 1), {(3, 4): 15})
        self.assertEqual(points(self.owner.state.villa_furniture, 5), {(3, 4): 9, (4, 4): 15})

    def test_erase_decrements_all_channels_and_removes_zero_maps(self):
        self.submit()
        self.submit(self.frame(style=2, slots=((3, 4, 12),)))
        self.submit(self.frame(style=-1, add=0, slots=((3, 4, 7),)))
        self.assertEqual(points(self.owner.state.villa_furniture, 1), {})
        self.assertEqual(points(self.owner.state.villa_furniture, 2), {(3, 4): 5})
        packets, _ = self.submit(self.frame(style=-1, add=0, slots=((3, 4, 15),)))
        self.assertNotIn('grass', self.owner.state.villa_furniture)
        self.assertEqual(grass.visible(packets[1]), (self.land, False))
        self.assertNotIn(self.land, self.villa.grass)

    def test_owner_persistence_exact_replay_after_later_edit_and_no_material_changes(self):
        before = self.store.path.read_bytes()
        inventories = [(deepcopy(s.state.items), deepcopy(s.state.furniture),
                        deepcopy(s.state.wallets), s.state.next_guid) for s in (self.store, self.owner)]
        packet = self.frame(); packets, _ = self.submit(packet)
        self.submit(self.frame(style=3, slots=((7, 8, 11),)))
        fresh = saves.PurchaseStore(self.owner.path, self.owner.actor, self.owner.policies)
        self.assertEqual(fresh.state.villa_furniture, self.owner.state.villa_furniture)
        saved = self.base.snapshot()
        self.assertEqual(self.submit(packet)[0], [packets[0]])
        self.assertEqual(self.base.snapshot(), saved)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual([(s.state.items, s.state.furniture, s.state.wallets, s.state.next_guid)
                          for s in (self.store, self.owner)], inventories)

    def test_invalid_commands_and_stale_versions_do_not_write(self):
        before = self.base.snapshot()
        bad = [self.frame(version=6), self.frame(style=0), self.frame(style=6),
            self.frame(add=2), self.frame(add=0), self.frame(style=-1), self.frame(slots=()),
            self.frame(slots=((94, 4, 1),)), self.frame(slots=((3, 94, 1),)),
            self.frame(slots=((3, 4, 16),)), self.frame(slots=((3, 4, 5),)*2)]
        for packet in bad:
            with self.subTest(body=packet[28:].hex()):
                self.submit(packet, error=-1)
                self.assertEqual(self.base.snapshot(), before)

    def test_malformed_and_foreign_actor_packets_are_rejected_without_write(self):
        before = self.base.snapshot(); packet = self.frame()
        malformed = [packet[:-1], packet+b'\0', request(grass.REQUEST, packet[28:], actor=self.owner.actor)]
        malformed += [request(grass.REQUEST, struct.pack('>i', n), actor=self.store.actor) for n in (-1, 12)]
        malformed += [request(grass.REQUEST, struct.pack('>i', 1)+grass.LAND.pack(7,
            self.land, 1, 1, n), actor=self.store.actor) for n in (-1, 101)]
        for row in malformed:
            self.assertEqual(HousingFurniture.handle_request(self.housing, grass.REQUEST, row), [])
            self.assertEqual(self.base.snapshot(), before)
        body = struct.pack('>i', 2)+packet[32:]*2
        self.submit(request(grass.REQUEST, body, actor=self.store.actor), error=-1)
        self.assertEqual(self.base.snapshot(), before)

    def test_scene_measurements_and_current_permission_are_required(self):
        packet = self.frame(); before = self.base.snapshot()
        height = self.villa.surfaces.pop(self.land)
        self.submit(packet, error=-1); self.villa.surfaces[self.land] = height
        ready = self.villa.ready; self.villa.ready = None
        self.submit(packet, error=-1); self.villa.ready = ready
        self.store.state.travel['instance']['phase'] = 'loading'
        self.submit(packet, error=-1); self.store.state.travel['instance']['phase'] = 'active'
        world = auction.world_state(self.store); world['formal_unions'] = []
        saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE, auction.encode_world(world))
        self.submit(packet, error=-1)
        self.assertEqual(self.base.snapshot(), before)

    def test_two_owner_atomic_edit_and_replay(self):
        packet = self.multi(); packets, rows = self.submit(packet)
        self.assertEqual(rows, ((self.home, 1), (self.land, 8)))
        self.assertEqual(points(self.store.state.villa_furniture, 1), {(1, 2): 7})
        self.assertEqual(points(self.owner.state.villa_furniture, 1), {(3, 4): 5})
        for source in (self.store, self.owner):
            fresh = saves.PurchaseStore(source.path, source.actor, source.policies)
            self.assertEqual(fresh.state.villa_furniture, source.state.villa_furniture)
        before = self.base.snapshot()
        self.assertEqual(self.submit(packet)[0], [packets[0]])
        self.assertEqual(self.base.snapshot(), before)

    def test_invalid_second_owner_rolls_back_first(self):
        before = self.base.snapshot()
        self.submit(self.multi(second_slots=((94, 4, 5),)), error=-1)
        self.assertEqual(self.base.snapshot(), before)

    def test_observer_once_and_cumulative_queue_capacity_checked_before_commit(self):
        from native_raid_team import MAX_OUTBOX
        _, observer, travel = self.base.base.owner_view()
        packet = self.frame(); packets, _ = self.submit(packet)
        self.assertEqual(observer.poll(travel), [*packets[1:], placement.warehouse_snapshot(self.owner.state)])
        self.assertEqual(observer.poll(travel), [])
        self.submit(packet); self.assertEqual(observer.poll(travel), [])
        self.assertIn(self.land, observer.grass)
        observer.edits = [b'pending']*(MAX_OUTBOX-1); before = self.base.snapshot()
        self.submit(error=-1); self.assertEqual(self.base.snapshot(), before)
        self.assertEqual(len(observer.edits), MAX_OUTBOX-1)
        observer.edits.clear()
        travel.terrain.take.return_value['points'].append(dict(key=str(self.home), ok=True, physical_z=50118.25))
        observer.loaded(None); self.assertEqual(observer.poll(travel), []); self.assertTrue(observer.poll(travel))
        observer.edits = [b'pending']*(MAX_OUTBOX-3); before = self.base.snapshot()
        self.submit(self.multi(), error=-1)
        self.assertEqual(self.base.snapshot(), before)
        self.assertEqual(len(observer.edits), MAX_OUTBOX-3)

    def test_precommit_failure_keeps_states_and_observer_queue(self):
        _, observer, _ = self.base.base.owner_view(); before = self.base.snapshot()
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('isolated grass save failure')):
            self.submit(error=-1)
        self.assertEqual(self.base.snapshot(), before); self.assertEqual(observer.edits, [])

    def test_durable_partial_save_returns_committed_packets_without_world_reread(self):
        import housing_villa_scene as scene
        replace_bytes, visitable = saves._replace_purchase_bytes, scene.visitable
        durable = False
        def fail_owner(path, data):
            nonlocal durable
            if path == self.owner.path:
                durable = True
                raise OSError('isolated durable grass failure')
            return replace_bytes(path, data)
        def before_commit_only(store):
            self.assertFalse(durable, 'world reread after durable commit')
            return visitable(store)
        packet = self.multi()
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail_owner), patch.object(
                scene, 'visitable', side_effect=before_commit_only):
            packets, _ = self.submit(packet)
        self.assertTrue((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
        fresh = saves.PurchaseStore(self.owner.path, self.owner.actor, self.owner.policies)
        self.assertEqual(points(fresh.state.villa_furniture, 1), {(3, 4): 5})
        self.assertEqual(points(self.store.state.villa_furniture, 1), {(1, 2): 7})
        before = self.base.snapshot()
        self.assertEqual(self.submit(packet)[0], [packets[0]])
        self.assertEqual(self.base.snapshot(), before)

    def test_same_version_concurrency_has_one_winner(self):
        packets = [self.frame(slots=((i, 4, 5),)) for i in (3, 5)]
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda p: HousingFurniture.handle_request(self.housing, grass.REQUEST, p), packets))
        self.assertEqual(sorted(grass.decode_reply(rows[0][12:])[0] for rows in results), [-1, 0])
        self.assertEqual(self.owner.state.villa_furniture['version'], 8)
        self.assertEqual(len(points(self.owner.state.villa_furniture, 1)), 1)

    def test_schema_268_upgrade_and_invalid_density_or_receipt_rejection(self):
        document = json.loads(self.owner.path.read_bytes()); document['version'] = 268
        self.owner.path.write_text(json.dumps(document, ensure_ascii=False), encoding='utf8')
        self.owner = saves.PurchaseStore(self.owner.path, self.owner.actor, self.owner.policies)
        self.base.owner = self.owner; self.base.base.owner_store = self.owner
        self.submit()
        self.assertEqual(json.loads(self.owner.path.read_bytes())['version'], saves.VERSION)
        original = self.owner.state.villa_furniture
        for value in ({'6': '00'*4418}, {'1': '00'}, {'1': 'FF'*4418}, {'1': None}, []):
            layout = deepcopy(original); layout['grass'] = value
            with self.assertRaises(ValueError): placement.validate(layout, self.owner.state.furniture)
        for payload in (b'', struct.pack('>ii', 0, 1), struct.pack('>ii', 0, 12)):
            layout = deepcopy(original); layout['receipts'] = {'a'*64: response(grass.REPLY, payload).hex()}
            with self.assertRaises(ValueError): placement.validate(layout, self.owner.state.furniture)

    def test_water_and_furniture_updates_preserve_grass_and_status(self):
        draft = deepcopy(self.owner.state); draft.villa_furniture['statuses'] = [[self.base.base.entity.rid, 30, 1]]
        self.owner._commit(draft); self.submit()
        original = deepcopy(self.owner.state.villa_furniture['grass'])
        self.base.submit()
        water = deepcopy(self.owner.state.villa_furniture['water'])
        moved = replace(self.base.base.entity, position=(86500., 297600., 50117.375))
        self.base.base.edit(self.housing, mid=VILLA_MOVE, entity=moved,
            version=self.owner.state.villa_furniture['version'])
        self.assertEqual(self.owner.state.villa_furniture['grass'], original)
        self.assertEqual(self.owner.state.villa_furniture['water'], water)
        self.assertEqual(self.owner.state.villa_furniture['statuses'], [[moved.rid, 30, 1]])

    def test_full_query_and_scene_reload_restore_grass_without_save_writes(self):
        self.submit(); before = self.base.snapshot()
        query = request(0x71B5, bytes(4), actor=self.store.actor)
        packets = self.villa.building_query(query)
        full = [p for p in packets if int.from_bytes(p[4:8], 'big') == grass.SYNC]
        self.assertEqual(len(full), 1)
        self.villa.loaded(None); self.assertEqual(self.villa.poll(self.base.base.travel), [])
        packets = self.villa.poll(self.base.base.travel)
        self.assertIn(full[0], packets); self.assertEqual(self.villa.grass, {self.land})
        self.assertEqual(self.base.snapshot(), before)

    def test_access_revocation_clears_grass_before_entities_and_rejects_edits(self):
        self.submit(); packet = self.frame(); before = self.base.snapshot()
        world = auction.world_state(self.store); world['formal_unions'] = []
        saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE, auction.encode_world(world))
        packets = self.villa.poll(self.base.base.travel)
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in packets], [0x71BE, 0x7212, 0x72F6, 0x7304])
        self.assertEqual(grass.visible(packets[0]), (self.land, False))
        self.assertEqual(self.villa.grass, set())
        self.submit(packet, error=-1); self.assertEqual(self.base.snapshot(), before)


class VillaGrassSchemeTests(unittest.TestCase):
    def test_real_saved_scheme_four_rotations_and_empty_restore(self):
        from static.mall.test_housing_villa_scheme_apply import VillaSchemeApplyTests
        f = VillaSchemeApplyTests(); f.setUp(); self.addCleanup(f.doCleanups); f.measure_surface(50117.375)
        packet = request(grass.REQUEST, struct.pack('>i', 1)+land_payload(f.land,
            f.store.state.villa_furniture['version']), actor=f.store.actor)
        packets = HousingFurniture.handle_request(f.housing, grass.REQUEST, packet)
        self.assertEqual(grass.decode_reply(packets[0][12:])[0], 0)
        f.save(); saved = deepcopy(f.store.state.villa_schemes['slots']['0'])
        for rotation, expected in enumerate(((3, 4), (4, 90), (90, 89), (89, 3))):
            packets = f.submit(f.command(rotation=rotation))
            self.assertEqual(points(f.store.state.villa_furniture, 1), {expected: 5})
            self.assertEqual(f.store.state.villa_schemes['slots']['0'], saved)
            self.assertTrue(any(int.from_bytes(p[4:8], 'big') == grass.SYNC for p in packets))
        draft = deepcopy(f.store.state); draft.villa_furniture.pop('grass'); f.store._commit(draft)
        f.save(index=1); f.submit(f.command(pid=1))
        self.assertIn('grass', f.store.state.villa_furniture)
        packets = f.submit(f.command(pid=2))
        self.assertNotIn('grass', f.store.state.villa_furniture)
        full = next(p for p in packets if int.from_bytes(p[4:8], 'big') == grass.SYNC)
        self.assertEqual(grass.visible(full), (f.land, False))

    def test_own_land_recycling_keeps_grass(self):
        from static.mall.test_housing_villa_scheme_apply import VillaSchemeApplyTests
        f = VillaSchemeApplyTests(); f.setUp(); self.addCleanup(f.doCleanups); f.measure_surface(50117.375)
        packet = request(grass.REQUEST, struct.pack('>i', 1)+land_payload(f.land,
            f.store.state.villa_furniture['version']), actor=f.store.actor)
        HousingFurniture.handle_request(f.housing, grass.REQUEST, packet)
        before = deepcopy(f.store.state.villa_furniture['grass'])
        f.fixture.submit(VILLA_RECYCLE, f.fixture.frame(VILLA_RECYCLE,
            rows=(f.item.rid,), version=f.store.state.villa_furniture['version']))
        self.assertEqual(f.store.state.villa_furniture['grass'], before)
        self.assertEqual(placement.entities(f.store.state.villa_furniture), {})

    def test_two_owner_saved_scheme_half_turn_maps_grass_to_opposite_land(self):
        from static.mall.test_housing_villa_multi_transform import VillaMultiTransformTests
        f = VillaMultiTransformTests(); f.setUp(); self.addCleanup(f.doCleanups); f.measure(f.heights)
        sources = (f.store, f.owner)
        body = struct.pack('>i', 2)+b''.join(land_payload(source.state.villa_furniture['land'],
            source.state.villa_furniture['version'], style=i+1, slots=((3+2*i, 4+2*i, 5+i),))
            for i, source in enumerate(sources))
        packets = HousingFurniture.handle_request(f.housing, grass.REQUEST, request(grass.REQUEST, body, actor=f.store.actor))
        self.assertEqual(grass.decode_reply(packets[0][12:])[0], 0)
        saved = f.base.save(); inventories = [(deepcopy(s.state.items), deepcopy(s.state.furniture),
            deepcopy(s.state.wallets)) for s in sources]
        command = f.base.command(rotation=2); packets = f.base.submit(command)
        self.assertEqual(points(f.store.state.villa_furniture, 2), {(88, 87): 6})
        self.assertEqual(points(f.owner.state.villa_furniture, 1), {(90, 89): 5})
        self.assertEqual([(s.state.items, s.state.furniture, s.state.wallets) for s in sources], inventories)
        self.assertEqual(f.store.state.villa_schemes['slots']['0'], saved)
        before = tuple(s.path.read_bytes() for s in sources)
        self.assertEqual(f.base.submit(command), [packets[0]])
        self.assertEqual(tuple(s.path.read_bytes() for s in sources), before)


if __name__ == '__main__':
    unittest.main()

"""原71B7灯光/旋转状态、场景重载、方案和旧RID迁移的隔离验证。"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
import json
import struct
import unittest
from unittest.mock import patch

import housing_villa_auction as auction
import housing_villa_placement as place
import native_purchase_store as saves
from housing_furniture import HousingFurniture
from housing_placement_protocol import CREATE_ROW, MERGE_ROW, VILLA_RECYCLE, pack_create_entity
from static.mall import test_housing_villa_scale as fixtures
from static.mall.test_housing_placement_protocol import native_decode, request


STATUS_ROW = struct.Struct('>Q4siB')


def status_rows(packet):
    mid = int.from_bytes(packet[4:8], 'big')
    at = 12
    if mid == 0x7211:
        count, = struct.unpack_from('>i', packet, at)
        at += 4+count*CREATE_ROW.size
        count, = struct.unpack_from('>i', packet, at)
        at += 4+count*MERGE_ROW.size
    elif mid != 0x7214:
        raise ValueError('预期家具创建或状态包')
    count, = struct.unpack_from('>i', packet, at)
    return tuple(STATUS_ROW.unpack_from(packet, at+4+i*STATUS_ROW.size) for i in range(count))


class VillaStatusTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaScaleTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.store, self.owner = self.base.store, self.base.owner
        self.housing, self.villa = self.base.housing, self.base.villa
        self.scene = self.base.base
        self.row, self.local = self.scene.entity, self.base.local
        self.color = bytes((33, 67, 101, 135))

    def frame(self, *, rid=None, inner_rid=None, version=7, color=None, speed=37, direction=1, actor=None):
        rid = self.row.rid if rid is None else rid
        inner_rid = rid if inner_rid is None else inner_rid
        color = self.color if color is None else color
        actor = self.store.actor if actor is None else actor
        body = struct.pack('>iiQ', 71, version, rid)+STATUS_ROW.pack(inner_rid, color, speed, direction)
        self.assertEqual(native_decode(0x71B7, body), (0, len(body)))
        return request(0x71B7, body, actor=actor)

    def submit(self, packet=None, *, error=0):
        packet = self.frame() if packet is None else packet
        replies = HousingFurniture.handle_request(self.housing, 0x71B7, packet)
        self.assertIsNotNone(replies)
        self.assertTrue(replies)
        self.assertEqual(int.from_bytes(replies[0][4:8], 'big'), 0x71B8)
        operation, version, result, rid = struct.unpack_from('>iiiQ', replies[0], 12)
        self.assertEqual((operation, result, rid), (71, error, struct.unpack_from('>Q', packet, 36)[0]))
        for reply in replies:
            mid = int.from_bytes(reply[4:8], 'big')
            if mid in (0x71B8, 0x7214, 0x7303, 0x72C0):
                self.assertEqual(native_decode(mid, reply[12:]), (0, len(reply)-12))
        return replies, version

    def test_status_persists_correct_owner_and_replay_has_no_inventory_or_counter_effect(self):
        inventory = [(deepcopy(s.state.items), deepcopy(s.state.furniture), deepcopy(s.state.wallets),
                      s.state.next_guid) for s in (self.store, self.owner)]
        own_before = self.store.path.read_bytes()
        packet = self.frame()
        replies, version = self.submit(packet)
        self.assertEqual(version, 8)
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in replies], [0x71B8, 0x7214, 0x7303, 0x72C0])
        self.assertEqual(status_rows(replies[1]), ((self.row.rid, self.color, 37, 1),))
        self.assertEqual(place.entities(self.owner.state.villa_furniture)[self.row.rid], replace(self.row, color=self.color))
        self.assertEqual(self.owner.state.villa_furniture['statuses'], [[self.row.rid, 37, 1]])
        self.assertEqual(self.store.path.read_bytes(), own_before)
        fresh = saves.PurchaseStore(self.owner.path, self.owner.actor, self.owner.policies)
        self.assertEqual(fresh.state.villa_furniture, self.owner.state.villa_furniture)
        before = self.base.snapshot()
        self.assertEqual(self.submit(packet)[0], [replies[0]])
        self.assertEqual(self.base.snapshot(), before)
        self.assertEqual([(s.state.items, s.state.furniture, s.state.wallets, s.state.next_guid)
                          for s in (self.store, self.owner)], inventory)

    def test_visible_other_land_resolves_target_and_observer_receives_status_once(self):
        _, observer, travel = self.scene.owner_view()
        packet = self.frame()
        replies, _ = self.submit(packet)
        self.assertEqual(observer.poll(travel), [*replies[1:3], place.warehouse_snapshot(self.owner.state)])
        self.assertEqual(observer.poll(travel), [])
        self.assertEqual(len(self.submit(packet)[0]), 1)
        self.assertEqual(observer.poll(travel), [])
        partner_before = self.owner.path.read_bytes()
        replies, version = self.submit(self.frame(rid=self.local.rid, version=2))
        self.assertEqual(version, 3)
        self.assertEqual(self.store.state.villa_furniture['statuses'], [[self.local.rid, 37, 1]])
        self.assertEqual(self.owner.path.read_bytes(), partner_before)

    def test_scene_reload_carries_full_status_in_native_entity_add(self):
        self.submit()
        self.villa.loaded(None)
        self.assertEqual(self.villa.poll(self.scene.travel), [])
        packets = self.villa.poll(self.scene.travel)
        adds = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x7211]
        for packet in adds:
            self.assertEqual(native_decode(0x7211, packet[12:]), (0, len(packet)-12))
        self.assertEqual([row for packet in adds for row in status_rows(packet)],
                         [(self.row.rid, self.color, 37, 1)])

    def test_status_changes_one_entity_without_moving_or_recoloring_its_child(self):
        child = replace(self.row, rid=self.row.rid+1, parent=self.row.rid, color=bytes((4, 5, 6, 7)),
                        position=(self.row.position[0]+50, *self.row.position[1:]))
        draft = deepcopy(self.owner.state)
        draft.villa_furniture['entities'].append(pack_create_entity(child).hex())
        self.owner._commit(draft)
        self.submit()
        self.assertEqual(place.entities(self.owner.state.villa_furniture)[child.rid], child)

    def test_regular_move_preserves_rotation_and_uses_the_entities_single_color_source(self):
        packet = self.frame()
        replies, _ = self.submit(packet)
        moved = self.scene.edit(version=8)
        self.assertEqual(struct.unpack_from('>ii', moved[0], 12), (7, 0))
        current = self.owner.state.villa_furniture
        snapshot = place.scene_snapshot(current, land=self.scene.land, wire_parent=True)
        self.assertEqual(status_rows(snapshot[0]), ((self.row.rid, bytes(4), 37, 1),))
        owner_housing, _, _ = self.scene.owner_view()
        self.scene.edit(owner_housing, mid=VILLA_RECYCLE, version=9)
        self.assertNotIn('statuses', self.owner.state.villa_furniture)
        before = self.base.snapshot()
        self.assertEqual(self.submit(packet)[0], [replies[0]])
        self.assertEqual(self.base.snapshot(), before)

    def test_multi_land_scheme_save_restore_remaps_status_rids_and_keeps_colors(self):
        from static.mall import test_housing_villa_multi_apply as multi
        fixture = multi.VillaMultiApplyTests(); fixture.setUp(); self.addCleanup(fixture.doCleanups)
        original = {}
        for index, source in enumerate((fixture.store, fixture.owner)):
            draft = deepcopy(source.state)
            row, = place.entities(draft.villa_furniture).values()
            color = bytes((20+index, 40, 60, 80))
            draft.villa_furniture['entities'] = [pack_create_entity(replace(row, color=color)).hex()]
            draft.villa_furniture['statuses'] = [[row.rid, 30+index, index]]
            source._commit(draft)
            original[draft.villa_furniture['land']] = (row.rid, color, 30+index, index)
        scene_fixture = fixture.base.fixture
        scene_fixture.terrain.take.return_value = {'points': [dict(key=str(land), ok=True,
            physical_z=50117.375) for land in fixture.lands]}
        fixture.housing.villa.loaded(None)
        self.assertEqual(fixture.housing.villa.poll(scene_fixture.travel), [])
        self.assertTrue(fixture.housing.villa.poll(scene_fixture.travel))
        saved = fixture.save()
        for source in (fixture.store, fixture.owner):
            fixture.move(source)
        packets = fixture.submit()
        actual = [row for p in packets if int.from_bytes(p[4:8], 'big') == 0x7211 for row in status_rows(p)]
        self.assertEqual(len(actual), 2)
        for source in (fixture.store, fixture.owner):
            layout = source.state.villa_furniture
            row, = place.entities(layout).values()
            old_rid, color, speed, direction = original[layout['land']]
            self.assertNotEqual(row.rid, old_rid)
            self.assertEqual(layout['statuses'], [[row.rid, speed, direction]])
            self.assertEqual(row.color, color)
            self.assertIn((row.rid, color, speed, direction), actual)
        self.assertEqual(fixture.store.state.villa_schemes['slots']['0'], saved)

    def test_scene_duplicate_id_repair_remaps_status_references_once(self):
        self.submit()
        draft = deepcopy(self.store.state)
        draft.villa_furniture['entities'] = [pack_create_entity(replace(self.local, rid=self.row.rid)).hex()]
        draft.villa_furniture['statuses'] = [[self.row.rid, 11, 0]]
        self.store._commit(draft)
        self.villa.loaded(None)
        self.assertEqual(self.villa.poll(self.scene.travel), [])
        self.assertTrue(self.villa.poll(self.scene.travel))
        ids = []
        for source, expected in ((self.store, (11, 0)), (self.owner, (37, 1))):
            row, = place.entities(source.state.villa_furniture).values()
            self.assertNotEqual(row.rid, self.row.rid)
            ids.append(row.rid)
            self.assertEqual(source.state.villa_furniture['statuses'], [[row.rid, *expected]])
        self.assertEqual(len(set(ids)), 2)
        before = self.base.snapshot()
        self.assertEqual(self.villa.poll(self.scene.travel), [])
        self.assertEqual(self.base.snapshot(), before)

    def test_native_widths_round_trip_and_inconsistent_identity_or_malformed_packets_reject(self):
        for speed, direction in ((0, 0), (-2**31, 255), (2**31-1, 1)):
            version = self.owner.state.villa_furniture['version']
            self.submit(self.frame(version=version, speed=speed, direction=direction))
            self.assertEqual(self.owner.state.villa_furniture['statuses'], [[self.row.rid, speed, direction]])
        before = self.base.snapshot()
        for packet in (self.frame(inner_rid=self.local.rid), self.frame(actor=self.owner.actor),
                       request(0x71B7, bytes(32), actor=self.store.actor),
                       request(0x71B7, bytes(34), actor=self.store.actor)):
            self.assertEqual(HousingFurniture.handle_request(self.housing, 0x71B7, packet), [])
        self.assertEqual(self.base.snapshot(), before)

    def test_stale_unknown_system_unmeasured_and_revoked_targets_do_not_change_saves(self):
        before = self.base.snapshot()
        self.submit(self.frame(version=6), error=-1)
        self.submit(self.frame(rid=place.floor_rid(self.scene.land)), error=place.ENTITY_NOT_FOUND)
        self.submit(self.frame(rid=self.row.rid+555), error=place.ENTITY_NOT_FOUND)
        self.villa.surfaces.pop(self.scene.home)
        self.submit(self.frame(rid=self.local.rid, version=2), error=place.ENTITY_NOT_FOUND)
        self.assertEqual(self.base.snapshot(), before)
        world = auction.world_state(self.store); world['formal_unions'] = []
        saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE, auction.encode_world(world))
        self.submit(error=place.NOT_LOADED)
        self.assertEqual(self.base.snapshot(), before)

    def test_queue_full_and_commit_failure_leave_all_owners_unchanged(self):
        from native_raid_team import MAX_OUTBOX
        _, observer, _ = self.scene.owner_view()
        observer.edits = [b'pending']*(MAX_OUTBOX-1)
        before = self.base.snapshot()
        self.submit(error=auction.SAVE_FAILED)
        self.assertEqual(self.base.snapshot(), before)
        observer.edits.clear()
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('isolated status save failure')):
            self.submit(error=auction.SAVE_FAILED)
        self.assertEqual(self.base.snapshot(), before)
        self.assertEqual(observer.edits, [])

    def test_durable_partial_save_recovers_state_and_replay_without_reapplying(self):
        replace_bytes = saves._replace_purchase_bytes
        def fail_owner(path, data):
            if path == self.owner.path:raise OSError('isolated durable status failure')
            return replace_bytes(path, data)
        packet = self.frame()
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail_owner):
            replies, _ = self.submit(packet)
        self.assertTrue((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
        fresh = saves.PurchaseStore(self.owner.path, self.owner.actor, self.owner.policies)
        self.assertEqual(fresh.state.villa_furniture['statuses'], [[self.row.rid, 37, 1]])
        before = self.base.snapshot()
        self.assertEqual(self.submit(packet)[0], [replies[0]])
        self.assertEqual(self.base.snapshot(), before)

    def test_concurrent_requests_only_one_version_succeeds(self):
        packets = [self.frame(speed=value) for value in (30, 60)]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda p: HousingFurniture.handle_request(self.housing, 0x71B7, p), packets))
        self.assertTrue(all(result is not None for result in results))
        self.assertEqual(sorted(struct.unpack_from('>i', p[0], 20)[0] for p in results), [-1, 0])
        self.assertEqual(self.owner.state.villa_furniture['version'], 8)

    def test_version266_upgrades_and_invalid_persisted_status_references_are_rejected(self):
        document = json.loads(self.owner.path.read_bytes()); document['version'] = 266
        self.owner.path.write_text(json.dumps(document, ensure_ascii=False), encoding='utf-8')
        self.owner = saves.PurchaseStore(self.owner.path, self.owner.actor, self.owner.policies)
        self.scene.owner_store = self.owner
        self.submit()
        self.assertEqual(json.loads(self.owner.path.read_bytes())['version'], saves.VERSION)
        self.assertGreaterEqual(saves.VERSION, 267)
        for rows in ([[self.row.rid+999, 0, 0]], [[self.row.rid, 0]], [[self.row.rid, True, 0]],
                     [[self.row.rid, 2**31, 0]], [[self.row.rid, 0, 256]],
                     [[self.row.rid, 0, 0], [self.row.rid, 1, 1]]):
            layout = deepcopy(self.owner.state.villa_furniture); layout['statuses'] = rows
            with self.assertRaises(ValueError):place.validate(layout, self.owner.state.furniture)


if __name__ == '__main__':
    unittest.main()

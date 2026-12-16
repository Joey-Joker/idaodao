"""合并外观随实体保存、恢复和回收，材料始终按原家具计算。"""
from copy import deepcopy
from dataclasses import replace
import struct
import json
import unittest
from unittest.mock import patch

import housing_villa_placement as place
from housing_placement_protocol import (CREATE_ROW, MERGE_ROW, MOVE_ROW, VILLA_CREATE, VILLA_MOVE,
                                       VILLA_RECYCLE)
from housing_villa_auction import SAVE_FAILED
from native_purchase_store import PurchaseError, VERSION
from static.mall import test_housing_villa_placement as fixtures
from static.mall.test_housing_placement_protocol import native_decode, request


def merged_rows(packet):
    count, = struct.unpack_from('>i', packet, 12)
    mid = int.from_bytes(packet[4:8], 'big')
    width = {0x7211: CREATE_ROW.size, 0x7213: MOVE_ROW.size, 0x7212: 8}[mid]
    at = 16 + count * width
    size, = struct.unpack_from('>i', packet, at)
    return tuple(MERGE_ROW.unpack_from(packet, at+4+n*MERGE_ROW.size) for n in range(size))


class VillaMergedTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.VillaPlacementTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.store = self.fixture.store
        self.housing = self.fixture.housing
        self.land = self.fixture.land
        self.fixture.item = replace(self.fixture.item, template=1479)
        draft = deepcopy(self.store.state)
        draft.furniture = {1479: 4}
        self.store._commit(draft)

    def create(self, *, merged=()):
        packets = self.fixture.submit(VILLA_CREATE, self.fixture.frame(VILLA_CREATE, merged=merged))
        rid, = struct.unpack_from('>Q', packets[0], 32)
        return replace(self.fixture.item, rid=rid), packets

    def test_create_remaps_local_merge_and_snapshot_preserves_base_material(self):
        override = (self.fixture.item.rid, 1480, 0., 0., 1., 0.)
        row, packets = self.create(merged=(override,))
        expected = (row.rid, *override[1:])
        self.assertEqual(merged_rows(packets[1]), (expected,))
        reopened = self.fixture.reopen()
        layout = reopened.state.villa_furniture
        self.assertEqual(layout['merged'], [list(expected)])
        self.assertEqual(place.entities(layout)[row.rid].template, 1479)
        self.assertEqual(reopened.state.furniture, {1479: 3})
        snapshot, = place.scene_snapshot(layout, 23000.)
        self.assertEqual(merged_rows(snapshot), (expected,))

    def test_move_and_recycle_update_surviving_neighbor_merge_without_extra_materials(self):
        first, _ = self.create()
        second = replace(self.fixture.item, rid=self.fixture.item.rid+1, position=(87500., 317000., 23000.))
        merged = ((first.rid, 1481, 0., 0., 0., 1.), (second.rid, 1480, 0., 0., 1., 0.))
        packets = self.fixture.submit(VILLA_CREATE, self.fixture.frame(
            VILLA_CREATE, rows=(second,), version=1, merged=merged))
        second = replace(second, rid=struct.unpack_from('>Q', packets[0], 32)[0])
        moved = replace(first, position=(88000., 318000., 23000.))
        rotated = (first.rid, 1482, 0., 0., -1., 0.)
        self.fixture.submit(VILLA_MOVE, self.fixture.frame(
            VILLA_MOVE, rows=(moved,), version=2, merged=(rotated,)))
        self.assertEqual(self.fixture.reopen().state.villa_furniture['merged'],
                         [list(rotated), [second.rid, *merged[1][1:]]])
        reset = (first.rid, 0, 0., 0., 0., 1.)
        packets = self.fixture.submit(VILLA_RECYCLE, self.fixture.frame(
            VILLA_RECYCLE, rows=(second.rid,), version=3, merged=(reset,)))
        self.assertEqual(merged_rows(packets[1]), (reset,))
        self.assertEqual(self.fixture.reopen().state.villa_furniture['merged'], [list(reset)])
        self.assertEqual(self.store.state.furniture, {1479: 3})
        self.fixture.submit(VILLA_RECYCLE, self.fixture.frame(
            VILLA_RECYCLE, rows=(first.rid,), version=4))
        self.assertNotIn('merged', self.store.state.villa_furniture)
        self.assertEqual(self.store.state.furniture, {1479: 4})

    def test_invalid_merge_targets_templates_duplicates_and_nan_are_atomic(self):
        first, _ = self.create()
        valid = (first.rid, 1480, 0., 0., 0., 1.)
        invalid = (
            ((self.land+24, *valid[1:]),),
            ((place.floor_rid(self.land), *valid[1:]),),
            ((first.rid, 817, *valid[2:]),),
            ((first.rid, 3021, *valid[2:]),),
            (valid, valid),
            ((first.rid, 1480, float('nan'), 0., 0., 1.),),
        )
        before = self.store.path.read_bytes()
        for merged in invalid:
            with self.subTest(merged=merged):
                self.fixture.submit(VILLA_MOVE, self.fixture.frame(
                    VILLA_MOVE, rows=(first,), version=1, merged=merged), place.ENTITY_NOT_FOUND)
                self.assertEqual(self.store.path.read_bytes(), before)

    def test_failed_commit_and_replay_do_not_partially_change_merge_state(self):
        first, _ = self.create()
        override = (first.rid, 1480, 0., 0., 1., 0.)
        packet = self.fixture.frame(VILLA_MOVE, rows=(first,), version=1, merged=(override,))
        before = self.store.path.read_bytes()
        with patch.object(self.store, '_commit', side_effect=PurchaseError('test write failure')):
            self.fixture.submit(VILLA_MOVE, packet, SAVE_FAILED)
        self.assertEqual(self.store.path.read_bytes(), before)
        replies = self.fixture.submit(VILLA_MOVE, packet)
        after = self.store.path.read_bytes()
        self.assertEqual(self.fixture.submit(VILLA_MOVE, packet), [replies[0]])
        self.assertEqual(self.store.path.read_bytes(), after)
        self.assertEqual(self.fixture.reopen().state.villa_furniture['merged'], [list(override)])

    def test_merge_only_requests_for_all_edit_messages_preserve_base_layout_and_stock(self):
        row, _ = self.create()
        original = deepcopy(self.store.state.villa_furniture['entities'])
        inventory = deepcopy(self.store.state.furniture)
        for version, (mid, template) in enumerate(
                ((VILLA_CREATE, 1480), (VILLA_MOVE, 1481), (VILLA_RECYCLE, 0)), 1):
            with self.subTest(mid=hex(mid)):
                override = (row.rid, template, 0., 0., 0., 1.)
                packet = self.fixture.frame(mid, rows=(), version=version, merged=(override,))
                replies = self.fixture.submit(mid, packet)
                self.assertEqual(merged_rows(replies[1]), (override,))
                self.assertEqual(struct.unpack_from('>i', replies[1], 12)[0], 0)
                current = self.fixture.reopen().state
                self.assertEqual(current.villa_furniture['merged'], [list(override)])
                self.assertEqual(current.villa_furniture['entities'], original)
                self.assertEqual(current.furniture, inventory)
                saved = self.store.path.read_bytes()
                self.assertEqual(self.fixture.submit(mid, packet), [replies[0]])
                self.assertEqual(self.store.path.read_bytes(), saved)
        self.fixture.submit(VILLA_MOVE, self.fixture.frame(
            VILLA_MOVE, rows=(), version=4), place.ENTITY_NOT_FOUND)

    def test_saved_merge_validation_rejects_dangling_or_malformed_records(self):
        row, _ = self.create()
        layout = deepcopy(self.store.state.villa_furniture)
        layout['merged'] = [[row.rid, 1480, 0., 0., 0., 1.]]
        place.validate(layout, self.store.state.furniture)
        for value in (None, [1], [[row.rid+1, 1480, 0., 0., 0., 1.]],
                      [[row.rid, 817, 0., 0., 0., 1.]], layout['merged']*2):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    place.validate(dict(layout, merged=value), self.store.state.furniture)

    def test_scene_batches_apply_each_merge_after_its_entity_is_created(self):
        from housing_placement_protocol import pack_create_entity

        rows = [replace(self.fixture.item, rid=self.fixture.item.rid+n) for n in range(1001)]
        layout = dict(land=self.land, version=1, receipts={},
                      entities=[pack_create_entity(row).hex() for row in rows],
                      merged=[[row.rid, 1480, 0., 0., 0., 1.] for row in rows])
        packets = place.scene_snapshot(layout, 23000.)
        self.assertEqual(len(packets), 2)
        for packet in packets:
            count, = struct.unpack_from('>i', packet, 12)
            created = {CREATE_ROW.unpack_from(packet, 16+n*CREATE_ROW.size)[0] for n in range(count)}
            self.assertTrue({row[0] for row in merged_rows(packet)} <= created)
        self.assertEqual(sum(len(merged_rows(packet)) for packet in packets), 1001)
        self.assertEqual(native_decode(0x7211, packets[-1][12:]), (0, len(packets[-1])-12))

    def test_previous_schema_layout_loads_without_synthesized_merge_state(self):
        self.create()
        before = deepcopy(self.store.state.villa_furniture)
        document = json.loads(self.store.path.read_bytes())
        document['version'] = 263
        self.store.path.write_text(json.dumps(document, ensure_ascii=False), encoding='utf-8')
        reopened = self.fixture.reopen()
        self.assertEqual(reopened.state.villa_furniture, before)
        reopened._commit(deepcopy(reopened.state))
        self.assertEqual(json.loads(reopened.path.read_bytes())['version'], VERSION)


class VillaMergedSchemeTests(unittest.TestCase):
    def test_partner_merge_move_saves_owner_once_and_keeps_visitor_inventory(self):
        from static.mall.test_housing_villa_scene import VillaSceneTests
        from native_purchase_store import PurchaseStore

        base = VillaSceneTests()
        base.setUp()
        self.addCleanup(base.doCleanups)
        _, owner_scene, owner_travel = base.owner_view()
        visitor_before = base.store.path.read_bytes()
        row = replace(base.entity, position=(86800., 298000., 50117.375))
        override = (row.rid, row.template, 0., 0., 1., 0.)
        payload = (struct.pack('>ii', 7, 1)
            +MOVE_ROW.pack(row.rid, *row.position, *row.rotation, row.parent, row.mask,
                           row.scale, row.attach_index, row.mirror, row.color)
            +struct.pack('>i', 1)+MERGE_ROW.pack(*override)+struct.pack('>BQi', 1, base.land, 7))
        packet = request(VILLA_MOVE, payload, actor=base.store.actor)
        replies = place.edit_land(base.housing, VILLA_MOVE, packet)
        base.assert_edit_success(replies, 8)
        self.assertEqual(base.store.path.read_bytes(), visitor_before)
        self.assertEqual(base.owner_store.state.villa_furniture['merged'], [list(override)])
        self.assertEqual(base.owner_store.state.furniture, {3021: 2})
        fresh = PurchaseStore(base.owner_store.path, base.owner, {}, wall_clock=lambda: base.now)
        self.assertEqual(fresh.state.villa_furniture, base.owner_store.state.villa_furniture)
        self.assertEqual(owner_scene.poll(owner_travel),
                         [*replies[1:3], place.warehouse_snapshot(fresh.state)])
        self.assertEqual(owner_scene.poll(owner_travel), [])
        before = base.owner_store.path.read_bytes()
        self.assertEqual(place.edit_land(base.housing, VILLA_MOVE, packet), [replies[0]])
        self.assertEqual(base.owner_store.path.read_bytes(), before)

    def test_multi_owner_scheme_restore_keeps_each_land_merge_and_inventory(self):
        from static.mall.test_housing_villa_multi_apply import VillaMultiApplyTests

        base = VillaMultiApplyTests()
        base.setUp()
        self.addCleanup(base.doCleanups)
        fixture = base.base.fixture
        fixture.terrain.take.return_value = {'points': [dict(key=str(land), ok=True,
            physical_z=50117.375) for land in base.lands]}
        base.housing.villa.loaded(None)
        self.assertEqual(base.housing.villa.poll(fixture.travel), [])
        self.assertTrue(base.housing.villa.poll(fixture.travel))
        inventory = {}
        for store in (base.store, base.owner):
            draft = deepcopy(store.state)
            row, = place.entities(draft.villa_furniture).values()
            draft.villa_furniture['merged'] = [[row.rid, row.template, 0., 0., 1., 0.]]
            store._commit(draft)
            inventory[store.actor] = deepcopy(store.state.furniture)
        saved = base.save()
        for store in (base.store, base.owner):
            base.move(store)
        replies = base.submit()
        received = [r for p in replies if int.from_bytes(p[4:8], 'big') == 0x7211
                    for r in merged_rows(p)]
        for store in (base.store, base.owner):
            row, = place.entities(store.state.villa_furniture).values()
            expected = [row.rid, row.template, 0., 0., 1., 0.]
            self.assertEqual(store.state.villa_furniture['merged'], [expected])
            self.assertIn(tuple(expected), received)
            self.assertEqual(store.state.furniture, inventory[store.actor])
        self.assertEqual(base.store.state.villa_schemes['slots']['0'], saved)

    def test_save_restore_all_orientations_and_replay_preserve_merge_state(self):
        from static.mall.test_housing_villa_scheme_apply import VillaSchemeApplyTests

        base = VillaSchemeApplyTests()
        base.setUp()
        self.addCleanup(base.doCleanups)
        override = (base.item.rid, 3021, 0., 0., 1., 0.)
        base.fixture.submit(VILLA_MOVE, base.fixture.frame(
            VILLA_MOVE, rows=(base.item,), version=1, merged=(override,)))
        base.save()
        saved = deepcopy(base.store.state.villa_schemes['slots']['0'])
        self.assertEqual(saved['layout']['merged'], [list(override)])
        inventory = deepcopy(base.store.state.furniture)
        for rotation in range(4):
            with self.subTest(rotation=rotation):
                packet = base.command(rotation=rotation)
                replies = base.submit(packet)
                row, = place.entities(base.store.state.villa_furniture).values()
                # 合并记录是家具相对姿态，整体旋转只改变基础姿态。
                expected = (row.rid, 3021, *override[2:])
                self.assertEqual(base.store.state.villa_furniture['merged'], [list(expected)])
                snapshots = [p for p in replies if int.from_bytes(p[4:8], 'big') == 0x7211]
                self.assertEqual([r for p in snapshots for r in merged_rows(p)], [expected])
                reopened = base.fixture.reopen()
                self.assertEqual(reopened.state.villa_furniture, base.store.state.villa_furniture)
                self.assertEqual(reopened.state.villa_schemes['slots']['0'], saved)
                self.assertEqual(reopened.state.furniture, inventory)
                before = base.store.path.read_bytes()
                self.assertEqual(base.submit(packet), [replies[0]])
                self.assertEqual(base.store.path.read_bytes(), before)

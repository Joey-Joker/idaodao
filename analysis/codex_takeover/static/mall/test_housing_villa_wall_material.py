"""原斜向墙请求的材料守恒、重登与方案；全部使用临时角色档。"""
from copy import deepcopy
from dataclasses import replace
import json
import struct
import unittest
from unittest.mock import patch

import housing_villa_placement as placement
import housing_villa_scheme_apply as schemes_apply
import native_purchase_store as saves
from housing_placement_protocol import VILLA_CREATE, VILLA_MOVE, VILLA_RECYCLE, pack_create_entity
from housing_villa_auction import SAVE_FAILED
from housing_furniture import MAX_COUNT
from static.mall import test_housing_villa_placement as fixtures
from static.mall.test_housing_placement_protocol import native_decode


class VillaWallMaterialTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaPlacementTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.store, self.housing, self.land = self.base.store, self.base.housing, self.base.land
        draft = deepcopy(self.store.state)
        draft.furniture = {801: 4, 816: 4, 833: 4, 849: 4}
        self.store._commit(draft)
        self.row = replace(self.base.item, template=808, mask=3)

    def create(self, row=None, *, material=801, version=0, merged=(), error=0):
        row = self.row if row is None else row
        packet = self.base.frame(VILLA_CREATE, rows=(row,), version=version, merged=merged,
                                 sources=(struct.pack('>BHBH', 2, material, 0, 1),))
        replies = self.base.submit(VILLA_CREATE, packet, error)
        return packet, replies

    def placed(self):
        return next(iter(placement.entities(self.store.state.villa_furniture).values()))

    def test_original_diagonal_request_debits_basic_material_and_replays_once(self):
        packet, replies = self.create()
        row = self.placed()
        self.assertEqual((row.template, self.store.state.furniture[801]), (808, 3))
        self.assertNotIn(808, self.store.state.furniture)
        self.assertEqual(self.store.state.villa_furniture['warehouse_sources'], {str(row.rid): 801})
        saved = self.store.path.read_bytes()
        self.assertEqual(self.base.submit(VILLA_CREATE, packet), [replies[0]])
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.base.reopen().state.villa_furniture, self.store.state.villa_furniture)

    def test_four_original_diagonal_walls_use_their_own_basic_material(self):
        for version, (material, tid) in enumerate(((801, 808), (816, 823), (833, 840), (849, 855))):
            with self.subTest(template=tid):
                row = replace(self.row, rid=self.row.rid+version, template=tid)
                self.create(row, material=material, version=version)
                self.assertEqual(self.store.state.furniture[material], 3)
        self.assertEqual(placement.warehouse_counts(self.store.state.villa_furniture),
                         {801: 1, 816: 1, 833: 1, 849: 1})
        self.assertEqual(len(self.base.reopen().state.villa_furniture['warehouse_sources']), 4)

    def test_query_move_and_recycle_preserve_material_and_no_variant_stock(self):
        self.create()
        row = self.placed()
        packet = placement.warehouse_snapshot(self.store.state)
        self.assertEqual(native_decode(0x72C0, packet[12:]), (0, len(packet)-12))
        count = struct.unpack_from('>I', packet, 13)[0]
        rows = [struct.unpack_from('>HBII', packet, 17+i*11) for i in range(count)]
        self.assertIn((801, 0, 3, 1), rows)
        self.assertNotIn(808, [r[0] for r in rows])
        moved = replace(row, position=(88000., 318000., 23000.))
        self.base.submit(VILLA_MOVE, self.base.frame(VILLA_MOVE, rows=(moved,), version=1))
        self.assertEqual(self.base.reopen().state.villa_furniture['warehouse_sources'], {str(row.rid): 801})
        packet = self.base.frame(VILLA_RECYCLE, rows=(row.rid,), version=2)
        replies = self.base.submit(VILLA_RECYCLE, packet)
        self.assertEqual(self.store.state.furniture[801], 4)
        self.assertNotIn('warehouse_sources', self.store.state.villa_furniture)
        self.assertEqual(self.base.submit(VILLA_RECYCLE, packet), [replies[0]])
        self.assertEqual(self.base.reopen().state.furniture[801], 4)
        self.assertNotIn(808, self.store.state.furniture)

    def test_wrong_source_fengshui_and_count_do_not_change_disk_or_stock(self):
        before = self.store.path.read_bytes()
        for source in ((808, 0, 1), (816, 0, 1), (801, 1, 1), (801, 0, 2)):
            with self.subTest(source=source):
                packet = self.base.frame(VILLA_CREATE, rows=(self.row,),
                    sources=(struct.pack('>BHBH', 2, *source),))
                self.base.submit(VILLA_CREATE, packet, placement.WAREHOUSE_SHORTAGE)
                self.assertEqual(self.store.path.read_bytes(), before)

    def test_mixed_real_templates_share_one_material_stock_limit(self):
        draft = deepcopy(self.store.state); draft.furniture[801] = 1; self.store._commit(draft)
        rows = (replace(self.row, template=801), replace(self.row, rid=self.row.rid+1))
        sources = (struct.pack('>BHBH', 2, 801, 0, 1),)*2
        packet = self.base.frame(VILLA_CREATE, rows=rows, sources=sources)
        before = self.store.path.read_bytes()
        self.base.submit(VILLA_CREATE, packet, placement.WAREHOUSE_SHORTAGE)
        self.assertEqual(self.store.path.read_bytes(), before)
        draft = deepcopy(self.store.state); draft.furniture[801] = 2; self.store._commit(draft)
        self.base.submit(VILLA_CREATE, packet)
        self.assertEqual((self.store.state.furniture[801], placement.warehouse_counts(self.store.state.villa_furniture)),
                         (0, {801: 2}))

    def test_create_and_recycle_write_failures_are_atomic(self):
        before = self.store.path.read_bytes()
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('isolated material save failure')):
            self.create(error=SAVE_FAILED)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.store.state.villa_furniture, {})
        self.create()
        row = self.placed(); before = self.store.path.read_bytes()
        packet = self.base.frame(VILLA_RECYCLE, rows=(row.rid,), version=1)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('isolated refund save failure')):
            self.base.submit(VILLA_RECYCLE, packet, SAVE_FAILED)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.store.state.furniture[801], 3)
        self.assertEqual(self.store.state.villa_furniture['warehouse_sources'], {str(row.rid): 801})

    def test_recycle_capacity_checks_material_warehouse(self):
        self.create(); row = self.placed()
        draft = deepcopy(self.store.state); draft.furniture[801] = MAX_COUNT; self.store._commit(draft)
        before = self.store.path.read_bytes()
        self.base.submit(VILLA_RECYCLE, self.base.frame(VILLA_RECYCLE, rows=(row.rid,), version=1),
                         placement.WAREHOUSE_SHORTAGE)
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_fusion_variant_is_checked_against_shared_material(self):
        merged = ((self.row.rid, 802, 0., 0., 0., 1.),)
        self.create(merged=merged)
        row = self.placed()
        self.assertEqual(self.store.state.villa_furniture['merged'], [[row.rid, *merged[0][1:]]])
        packet = self.base.frame(VILLA_MOVE, rows=(row,), version=1,
            merged=((row.rid, 823, 0., 0., 0., 1.),))
        before = self.store.path.read_bytes()
        self.base.submit(VILLA_MOVE, packet, placement.ENTITY_NOT_FOUND)
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_persisted_material_cannot_reference_another_entity_or_bag_source(self):
        self.create(); row = self.placed(); original = self.store.state.villa_furniture
        for material in (816, 808, True):
            layout = deepcopy(original); layout['warehouse_sources'][str(row.rid)] = material
            with self.assertRaises(ValueError): placement.validate(layout, self.store.state.furniture)
        layout = deepcopy(original); layout['warehouse_sources']['123'] = 801
        with self.assertRaises(ValueError): placement.validate(layout, self.store.state.furniture)
        layout = deepcopy(original); layout['bag_sources'] = {str(row.rid): [123, 0]}
        with self.assertRaises(ValueError): placement.validate(layout, self.store.state.furniture)

    def test_schema_272_legacy_variant_keeps_original_debit_and_read_only_reload(self):
        row = replace(self.row, template=2224)
        draft = deepcopy(self.store.state); draft.furniture = {2224: 0}
        draft.villa_furniture = dict(land=self.land, version=1,
            entities=[pack_create_entity(row).hex()], receipts={})
        self.store._commit(draft)
        document = json.loads(self.store.path.read_bytes()); document['version'] = 272
        saves._replace_purchase_bytes(self.store.path, json.dumps(document, ensure_ascii=False).encode())
        before = self.store.path.read_bytes(); fresh = self.base.reopen()
        self.assertEqual(fresh.path.read_bytes(), before)
        self.store = self.base.store = self.housing.store = self.base.mall.store = fresh
        self.base.submit(VILLA_RECYCLE, self.base.frame(VILLA_RECYCLE, rows=(row.rid,), version=1))
        self.assertEqual(self.store.state.furniture, {2224: 1})
        self.assertEqual(json.loads(self.store.path.read_bytes())['version'], saves.VERSION)


class VillaWallMaterialSchemeTests(unittest.TestCase):
    def setUp(self):
        from static.mall.test_housing_villa_scheme_apply import VillaSchemeApplyTests
        self.base = VillaSchemeApplyTests(); self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.store = self.base.store; self.fixture = self.base.fixture
        draft = deepcopy(self.store.state); draft.furniture[801] = 4; self.store._commit(draft)
        row = replace(self.fixture.item, rid=self.fixture.item.rid+10, template=808, mask=3)
        packet = self.fixture.frame(VILLA_CREATE, rows=(row,), version=1,
            sources=(struct.pack('>BHBH', 2, 801, 0, 1),))
        self.fixture.submit(VILLA_CREATE, packet)
        self.wall = next(r for r in placement.entities(self.store.state.villa_furniture).values() if r.template == 808)
        self.base.save()

    def test_save_recycle_restore_rotation_and_replay_keep_source_after_guid_remap(self):
        self.fixture.submit(VILLA_RECYCLE, self.fixture.frame(VILLA_RECYCLE, rows=(self.wall.rid,), version=2))
        self.assertEqual(self.store.state.furniture[801], 4)
        command = self.base.command(rotation=1); replies = self.base.submit(command)
        wall = next(r for r in placement.entities(self.store.state.villa_furniture).values() if r.template == 808)
        self.assertNotEqual(wall.rid, self.wall.rid)
        self.assertEqual(self.store.state.villa_furniture['warehouse_sources'], {str(wall.rid): 801})
        self.assertEqual(self.store.state.furniture[801], 3)
        before = self.store.path.read_bytes()
        self.assertEqual(self.base.submit(command), [replies[0]])
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.fixture.reopen().state.villa_furniture, self.store.state.villa_furniture)

    def test_scheme_reuse_and_failed_apply_leave_material_and_layout_intact(self):
        before_stock = deepcopy(self.store.state.furniture)
        self.base.submit(self.base.command(rotation=2))
        self.assertEqual(self.store.state.furniture, before_stock)
        before = self.store.path.read_bytes()
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('isolated material scheme failure')):
            self.base.submit(self.base.command(rotation=3), SAVE_FAILED)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.store.state.furniture, before_stock)

    def test_scheme_shortage_uses_basic_material_and_never_creates_variant_stock(self):
        self.fixture.submit(VILLA_RECYCLE, self.fixture.frame(VILLA_RECYCLE, rows=(self.wall.rid,), version=2))
        draft = deepcopy(self.store.state); draft.furniture[801] = 0; self.store._commit(draft)
        before = self.store.path.read_bytes()
        self.base.submit(self.base.command(), SAVE_FAILED)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertNotIn(808, self.store.state.furniture)

class VillaWallMaterialUnionTests(unittest.TestCase):
    def test_two_owner_guid_repair_remaps_sources_and_keeps_inventories(self):
        from static.mall.test_housing_villa_legacy_scene_ids import VillaLegacySceneIdentityTests
        base = VillaLegacySceneIdentityTests(); base.setUp(); self.addCleanup(base.doCleanups)
        for source in (base.store, base.owner):
            draft = deepcopy(source.state)
            layout = draft.villa_furniture
            rows = list(placement.entities(layout).values())
            rows[0] = replace(rows[0], template=808)
            layout['entities'] = [pack_create_entity(r).hex() for r in rows]
            layout['warehouse_sources'] = {str(rows[0].rid): 801}
            layout['merged'][0][1] = 802
            draft.furniture[801] = 3
            source._commit(draft)
        before = [deepcopy(s.state.furniture) for s in (base.store, base.owner)]
        base.start(); base.finish()
        for source in (base.store, base.owner):
            wall = next(r for r in placement.entities(source.state.villa_furniture).values() if r.template == 808)
            self.assertNotEqual(wall.rid, base.shared_parent)
            self.assertEqual(source.state.villa_furniture['warehouse_sources'], {str(wall.rid): 801})
            fresh = saves.PurchaseStore(source.path, source.actor, source.policies)
            self.assertEqual(fresh.state.villa_furniture, source.state.villa_furniture)
        self.assertEqual([s.state.furniture for s in (base.store, base.owner)], before)

    def test_two_owner_scheme_remaps_sources_without_cross_owner_material_settlement(self):
        from static.mall.test_housing_villa_multi_apply import VillaMultiApplyTests
        base = VillaMultiApplyTests(); base.setUp(); self.addCleanup(base.doCleanups)
        for source in (base.store, base.owner):
            draft = deepcopy(source.state)
            row, = placement.entities(draft.villa_furniture).values()
            row = replace(row, template=808)
            draft.villa_furniture['entities'] = [pack_create_entity(row).hex()]
            draft.villa_furniture['warehouse_sources'] = {str(row.rid): 801}
            draft.furniture[801] = 3
            source._commit(draft)
        record = base.save()
        for source in (base.store, base.owner): base.move(source)
        before = [deepcopy(s.state.furniture) for s in (base.store, base.owner)]
        base.submit()
        for source in (base.store, base.owner):
            wall, = placement.entities(source.state.villa_furniture).values()
            self.assertEqual(source.state.villa_furniture['warehouse_sources'], {str(wall.rid): 801})
        self.assertEqual([s.state.furniture for s in (base.store, base.owner)], before)
        self.assertEqual(base.store.state.villa_schemes['slots']['0'], record)


if __name__ == '__main__':
    unittest.main()

"""原墙门融合输出进入真实隔离存档事务，验证清除、恢复、失败与重放。"""
from copy import deepcopy
from dataclasses import replace
import struct
import unittest
from unittest.mock import patch

import housing_villa_placement as placement
from housing_villa_auction import SAVE_FAILED
from housing_placement_protocol import VILLA_CREATE, VILLA_RECYCLE
from native_purchase_store import PurchaseError
from static.mall import test_housing_villa_placement as fixtures
from static.mall.test_housing_villa_merged import merged_rows
from static.mall.test_housing_placement_protocol import native_decode
from static.mall import inspect_villa_scene_merge_output_20261202 as output


class VillaNativeMergeTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaPlacementTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.evidence = []
        draft = deepcopy(self.base.store.state)
        draft.furniture = {815: 2, 801: 2}
        self.base.store._commit(draft)
        self.origin = self.base.item.position
        self.local = [replace(self.base.item, rid=self.base.item.rid+index, template=tid, mask=3,
            position=(self.origin[0]+x*50., self.origin[1], self.origin[2]))
            for index, (tid, x) in enumerate(((815, -23), (815, -23), (801, 0), (801, 2)))]
        prior = (self.local[2].rid, 802, 0., 0., 0., 1.)
        replies = self.base.submit(VILLA_CREATE, self.base.frame(VILLA_CREATE, rows=self.local, merged=(prior,)))
        count, = struct.unpack_from('>i', replies[0], 20)
        identities = dict(struct.unpack_from('>QQ', replies[0], 24+16*index) for index in range(count))
        self.rows = [replace(row, rid=identities[row.rid]) for row in self.local]
        self.assertEqual(self.base.store.state.furniture, {815: 0, 801: 0})
        self.assertEqual(self.base.store.state.villa_furniture['merged'], [[self.rows[2].rid, *prior[1:]]])
        self.wallets = deepcopy(self.base.store.state.wallets)
        self.items = deepcopy(self.base.store.state.items)

    def native_update(self, removed):
        current = placement.entities(self.base.store.state.villa_furniture)
        merged = {row[0]: row[1] for row in self.base.store.state.villa_furniture.get('merged', ())}
        records = [output.scene.record(row.rid, row.template,
            int((row.position[0]-self.origin[0])/50.), int((row.position[1]-self.origin[1])/50.),
            root=self.base.land, flags=row.mask & 3, old_merge=merged.get(row.rid, 0))
            for row in current.values()]
        # 场景fixture原点整体平移，使用上轮原投影已验证的相同根相对坐标；RID均为真实事务分配值。
        cpu, context, rebuilt = output.scene.rebuild(records, list(removed), kind='delete',
            cached=(self.base.land,), planes={self.base.land: 1})
        context['blocker_keys'] = set(map(tuple, rebuilt['blocker_keys']))
        dirty = []
        for rid in removed:
            row = next(row for row in records if row['rid'] == rid)
            covered = output.coverage.probe((0., 0., 0., 1.), (0., 0., 0., 1.), 0,
                root=self.base.land, plane=1, offset=(row['x']*50., row['y']*50., 0.))
            dirty.extend((key[0], 801, *key[2:]) for key in covered['keys'])
        output.mark_dirty(cpu, context, dirty)
        emitted = [output.emit(cpu, context, key) for key in sorted(context['nodes'])]
        actions = [row['action'] for row in emitted if row['action'] is not None]
        self.evidence.append(dict(removed=list(removed), blocker_keys=len(rebuilt['blocker_keys']), actions=actions))
        return tuple((row['rid'], row['template'], *row['relative_quaternion']) for row in actions)

    def assert_state(self, template, doors, version):
        fresh = self.base.reopen()
        layout = fresh.state.villa_furniture
        self.assertEqual(layout['merged'], [[self.rows[2].rid, template, 0., 0., 0., 1.]])
        self.assertEqual(layout['version'], version)
        self.assertEqual(fresh.state.furniture, {815: 2-doors, 801: 0})
        self.assertEqual(sum(row.template == 815 for row in placement.entities(layout).values()), doors)
        self.assertEqual({row.rid for row in placement.entities(layout).values() if row.template == 801},
                         {self.rows[2].rid, self.rows[3].rid})
        self.assertEqual(fresh.state.wallets, self.wallets)
        self.assertEqual(fresh.state.items, self.items)
        snapshots = placement.scene_snapshot(layout, self.origin[2])
        self.assertEqual([row for packet in snapshots for row in merged_rows(packet)],
                         [(self.rows[2].rid, template, 0., 0., 0., 1.)])
        for packet in snapshots:
            self.assertEqual(native_decode(0x7211, packet[12:]), (0, len(packet)-12))

    def test_original_overlap_clear_and_last_door_restore_persist(self):
        for index, expected_template in enumerate((0, 802)):
            with self.subTest(deleted_door=index+1):
                removed = (self.rows[index].rid,)
                merged = self.native_update(removed)
                self.assertEqual(merged, ((self.rows[2].rid, expected_template, 0., 0., 0., 1.),))
                packet = self.base.frame(VILLA_RECYCLE, rows=removed, version=index+1, merged=merged)
                replies = self.base.submit(VILLA_RECYCLE, packet)
                self.assertEqual(merged_rows(replies[1]), merged)
                self.assert_state(expected_template, 1-index, index+2)
                before = self.base.store.path.read_bytes()
                self.assertEqual(self.base.submit(VILLA_RECYCLE, packet), [replies[0]])
                self.assertEqual(self.base.store.path.read_bytes(), before)

    def test_original_overlap_output_failed_commit_retry_is_atomic(self):
        removed = (self.rows[0].rid,)
        merged = self.native_update(removed)
        self.assertEqual(merged[0][1], 0)
        packet = self.base.frame(VILLA_RECYCLE, rows=removed, version=1, merged=merged)
        before = self.base.store.path.read_bytes()
        state = deepcopy(self.base.store.state)
        with patch.object(self.base.store, '_commit', side_effect=PurchaseError('native-merge isolated commit failure')):
            self.base.submit(VILLA_RECYCLE, packet, SAVE_FAILED)
        self.assertEqual(self.base.store.path.read_bytes(), before)
        self.assertEqual(self.base.store.state, state)
        replies = self.base.submit(VILLA_RECYCLE, packet)
        self.assertEqual(merged_rows(replies[1]), merged)
        self.assert_state(0, 1, 2)
        committed = self.base.store.path.read_bytes()
        self.assertEqual(self.base.submit(VILLA_RECYCLE, packet), [replies[0]])
        self.assertEqual(self.base.store.path.read_bytes(), committed)


class VillaLevelMaterialCatalogTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaPlacementTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)

    def test_wall_door_gate_and_corridor_existing_stock_persist(self):
        draft = deepcopy(self.base.store.state)
        draft.furniture = {815: 2, 951: 1, 651: 0}
        self.base.store._commit(draft)
        self.assertEqual(self.base.reopen().state.furniture, draft.furniture)
        snapshot = placement.warehouse_snapshot(self.base.store.state)
        self.assertEqual(native_decode(0x72C0, snapshot[12:]), (0, len(snapshot)-12))

    def test_system_floor_hidden_variant_and_unknown_stock_stay_rejected(self):
        before = self.base.store.path.read_bytes()
        for tid in (501, 509, 510, 802, 65535):
            with self.subTest(template=tid):
                draft = deepcopy(self.base.store.state)
                draft.furniture = {tid: 1}
                with self.assertRaisesRegex(PurchaseError, 'Invalid housing furniture catalog'):
                    self.base.store._commit(draft)
                self.assertEqual(self.base.store.path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main(verbosity=2)

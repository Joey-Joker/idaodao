"""合法斜向墙完整动作经真实临时事务，核验材料、相对姿态与重试。"""
from copy import deepcopy
from dataclasses import replace
import struct
import unittest
from unittest.mock import patch

import housing_villa_catalog as catalog
import housing_villa_placement as placement
from housing_placement_protocol import VILLA_CREATE, VILLA_MOVE, VILLA_RECYCLE
from housing_villa_auction import SAVE_FAILED
from native_purchase_store import PurchaseError
from static.mall import inspect_villa_diagonal_sequence_20261203 as native
from static.mall import test_housing_villa_placement as fixtures
from static.mall.test_housing_villa_merged import merged_rows
from static.mall.test_housing_placement_protocol import native_decode


class VillaDiagonalSequenceTests(unittest.TestCase):
    def exercise(self, scenario, *, family=801, height=50117.375, fail_phase=None):
        base = fixtures.VillaPlacementTests()
        base.setUp()
        self.addCleanup(base.doCleanups)
        draft = deepcopy(base.store.state)
        draft.furniture = {family: 4}
        base.store._commit(draft)
        wallets, items = deepcopy(draft.wallets), deepcopy(draft.items)
        result = native.probe(scenario, root=base.land, family=family, height=height)
        input_tid = native.add.REAL_TIDS[family][1]
        self.assertEqual(result['input_tid'], input_tid)
        self.assertEqual(catalog.furniture_material(input_tid), family)
        identities, expected_merged = {}, {}
        origin = base.item.position
        for version, phase in enumerate(result['phases']):
            kind = phase['kind']
            mid = {0: VILLA_CREATE, 1: VILLA_MOVE, 2: VILLA_RECYCLE}[kind]
            primary = [row for row in phase['output'] if row['kind'] == kind]
            rows = []
            for row in primary:
                rid = identities.get(row['rid'], row['rid'])
                if kind == 2:
                    rows.append(rid)
                else:
                    raw = bytes.fromhex(row['bytes'])
                    pos = struct.unpack_from('<3f', raw, 0x34)
                    rows.append(replace(base.item, rid=rid,
                        template=struct.unpack_from('<i', raw, 0x10)[0],
                        parent=struct.unpack_from('<Q', raw, 0x28)[0],
                        position=(origin[0]+pos[0]-1100., origin[1]+pos[1]-1850., pos[2]),
                        rotation=struct.unpack_from('<4f', raw, 0x44),
                        mask=raw[0x68] | raw[0x69] << 1))
            merged = tuple((identities.get(row['rid'], row['rid']), row['template'], *row['quaternion'])
                           for row in phase['output'] if row['changed'])
            packet = base.frame(mid, version=version, rows=rows, merged=merged,
                sources=tuple(struct.pack('>BHBH', 2, family, 0, 1) for row in rows)
                        if kind == 0 else None)
            if version == fail_phase:
                before, state = base.store.path.read_bytes(), deepcopy(base.store.state)
                with patch.object(base.store, '_commit', side_effect=PurchaseError('isolated diagonal commit failure')):
                    base.submit(mid, packet, SAVE_FAILED)
                self.assertEqual(base.store.path.read_bytes(), before)
                self.assertEqual(base.store.state, state)
                self.assertEqual(base.reopen().state, state)
            replies = base.submit(mid, packet)
            if kind == 0:
                count, = struct.unpack_from('>i', replies[0], 20)
                self.assertEqual(count, 3)
                identities = dict(struct.unpack_from('>QQ', replies[0], 24+16*i) for i in range(count))
                self.assertEqual(set(identities), {row['rid'] for row in primary})
                self.assertTrue(set(identities).isdisjoint(identities.values()))
            expected_update = tuple((identities.get(row[0], row[0]), *row[1:]) for row in merged)
            self.assertEqual(merged_rows(replies[1]), expected_update)
            expected_merged.update((row[0], list(row)) for row in expected_update)
            expected_ids = {identities[row['rid']] for row in phase['scene']}
            expected_merged = {rid: row for rid, row in expected_merged.items() if rid in expected_ids}
            fresh = base.reopen()
            layout = fresh.state.villa_furniture
            placed = placement.entities(layout)
            self.assertEqual(set(placed), expected_ids)
            self.assertEqual(layout['version'], version+1)
            self.assertEqual(fresh.state.furniture, {family: 4-len(placed)})
            self.assertEqual(layout.get('warehouse_sources', {}), {str(rid): family for rid in expected_ids})
            self.assertEqual(dict(placement.warehouse_counts(layout)), {family: len(placed)} if placed else {})
            self.assertEqual(layout.get('bag_sources', {}), {})
            self.assertEqual(fresh.state.wallets, wallets)
            self.assertEqual(fresh.state.items, items)
            saved_merged = {row[0]: row for row in layout.get('merged', ())}
            self.assertEqual(saved_merged, expected_merged)
            for row in phase['scene']:
                rid = identities[row['rid']]
                self.assertEqual(placed[rid].position,
                    (origin[0]+row['position'][0]-1100., origin[1]+row['position'][1]-1850., row['position'][2]))
                self.assertEqual((placed[rid].template, placed[rid].parent, placed[rid].mask),
                                 (input_tid, base.land, 3))
                self.assertEqual(placed[rid].rotation, native.ROTATION)
                self.assertEqual(saved_merged.get(rid, [rid, 0])[1], row['template'])
                if row['template']:
                    self.assertEqual(tuple(saved_merged[rid][2:]), row['quaternion'])
            snapshots = placement.scene_snapshot(layout, origin[2])
            snapshot_merged = {}
            for snapshot in snapshots:
                self.assertEqual(native_decode(0x7211, snapshot[12:]), (0, len(snapshot)-12))
                snapshot_merged.update((row[0], list(row)) for row in merged_rows(snapshot))
            self.assertEqual(snapshot_merged, expected_merged)
            base.store = fresh
            base.housing.store = fresh
            base.mall.store = fresh
            saved, state = fresh.path.read_bytes(), deepcopy(fresh.state)
            self.assertEqual(base.submit(mid, packet), [replies[0]])
            self.assertEqual(fresh.path.read_bytes(), saved)
            self.assertEqual(fresh.state, state)
        self.assertEqual(placement.entities(base.store.state.villa_furniture), {})
        self.assertEqual(base.store.state.furniture, {family: 4})
        self.assertEqual(base.store.state.villa_furniture.get('merged', []), [])
        self.assertEqual(base.store.state.villa_furniture.get('warehouse_sources', {}), {})

    def test_all_families_shift_return_and_recycle(self):
        for family in native.add.REAL_TIDS:
            with self.subTest(family=family):
                self.exercise('shift_cycle', family=family)

    def test_all_families_delete_middle_updates_neighbors(self):
        for family in native.add.REAL_TIDS:
            with self.subTest(family=family):
                self.exercise('delete_middle', family=family)

    def test_high_z_all_families_batch_move_and_recycle(self):
        for family in native.add.REAL_TIDS:
            with self.subTest(family=family):
                self.exercise('batch_move', family=family, height=1000000.)

    def test_all_families_add_move_delete_failures_are_atomic_then_retry(self):
        for family in native.add.REAL_TIDS:
            for scenario, fail_phase in (('shift_cycle', 0), ('shift_cycle', 1), ('delete_middle', 1)):
                with self.subTest(family=family, scenario=scenario, fail_phase=fail_phase):
                    self.exercise(scenario, family=family, fail_phase=fail_phase)


if __name__ == '__main__':
    unittest.main(verbosity=2)

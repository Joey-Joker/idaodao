"""完整815墙门序列进入真实临时事务，验证重叠阻挡、库存和落盘。"""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
import struct
import unittest
from unittest.mock import patch

import housing_villa_placement as placement
from housing_placement_protocol import VILLA_CREATE, VILLA_MOVE, VILLA_RECYCLE
from housing_villa_auction import SAVE_FAILED
from native_purchase_store import PurchaseError
from static.mall import inspect_villa_door_sequence_20261203 as native
from static.mall import test_housing_villa_placement as fixtures
from static.mall.test_housing_villa_merged import merged_rows
from static.mall.test_housing_placement_protocol import native_decode


class VillaDoorSequenceTests(unittest.TestCase):
    def exercise(self, scenario, *, height=50117.375, fail_phase=None):
        base = fixtures.VillaPlacementTests()
        base.setUp()
        self.addCleanup(base.doCleanups)
        draft = deepcopy(base.store.state)
        stock = {801: 3, 815: 2}
        draft.furniture = dict(stock)
        base.store._commit(draft)
        wallets, items = deepcopy(draft.wallets), deepcopy(draft.items)
        result = native.probe(scenario, root=base.land, height=height)
        identities, source_templates, expected_merged = {}, {}, {}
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
                    tid = struct.unpack_from('<i', raw, 0x10)[0]
                    if kind == 0:
                        source_templates[row['rid']] = tid
                    rows.append(replace(base.item, rid=rid, template=tid,
                        parent=struct.unpack_from('<Q', raw, 0x28)[0],
                        position=(origin[0]+pos[0]-1100., origin[1]+pos[1]-1850., pos[2]),
                        rotation=struct.unpack_from('<4f', raw, 0x44),
                        mask=raw[0x68] | raw[0x69] << 1))
            merged = tuple((identities.get(row['rid'], row['rid']), row['template'], *row['quaternion'])
                           for row in phase['output'] if row['changed'])
            packet = base.frame(mid, version=version, rows=rows, merged=merged)
            if version == fail_phase:
                before, state = base.store.path.read_bytes(), deepcopy(base.store.state)
                with patch.object(base.store, '_commit', side_effect=PurchaseError('isolated door commit failure')):
                    base.submit(mid, packet, SAVE_FAILED)
                self.assertEqual(base.store.path.read_bytes(), before)
                self.assertEqual(base.store.state, state)
                self.assertEqual(base.reopen().state, state)
            replies = base.submit(mid, packet)
            if kind == 0:
                count, = struct.unpack_from('>i', replies[0], 20)
                self.assertEqual(count, len(primary))
                new_ids = dict(struct.unpack_from('>QQ', replies[0], 24+16*i) for i in range(count))
                self.assertEqual(set(new_ids), {row['rid'] for row in primary})
                self.assertTrue(set(new_ids).isdisjoint(identities))
                self.assertTrue(set(new_ids.values()).isdisjoint(identities.values()))
                identities.update(new_ids)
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
            counts = Counter(source_templates[row['rid']] for row in phase['scene'])
            self.assertEqual(fresh.state.furniture, {tid: total-counts[tid] for tid, total in stock.items()})
            self.assertEqual(placement.warehouse_counts(layout), counts)
            self.assertEqual(layout.get('warehouse_sources', {}), {})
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
                                 (source_templates[row['rid']], base.land, 3))
                self.assertEqual(placed[rid].rotation, (0., 0., 0., 1.))
                self.assertEqual(saved_merged.get(rid, [rid, 0])[1], row['template'])
                if row['template']:
                    self.assertEqual(tuple(saved_merged[rid][2:]), row['quaternion'])
            snapshot_merged = {}
            for snapshot in placement.scene_snapshot(layout, origin[2]):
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
        self.assertEqual(base.store.state.furniture, stock)
        self.assertEqual(base.store.state.villa_furniture.get('merged', []), [])

    def test_overlapping_doors_restore_wall_only_after_last_recycle(self):
        for height in (50117.375, 1000000.):
            with self.subTest(height=height):
                self.exercise('overlap_delete', height=height)

    def test_door_move_out_and_back_updates_wall_and_recycles(self):
        for height in (50117.375, 1000000.):
            with self.subTest(height=height):
                self.exercise('move_cycle', height=height)

    def test_delete_blocked_wall_before_doors_removes_saved_merge(self):
        for height in (50117.375, 1000000.):
            with self.subTest(height=height):
                self.exercise('delete_wall_first', height=height)

    def test_create_move_and_each_overlap_delete_failure_are_atomic_then_retry(self):
        for scenario, phase in (('overlap_delete', 0), ('overlap_delete', 1),
                                ('overlap_delete', 2), ('overlap_delete', 3), ('move_cycle', 2)):
            with self.subTest(scenario=scenario, phase=phase):
                self.exercise(scenario, fail_phase=phase)


if __name__ == '__main__':
    unittest.main(verbosity=2)

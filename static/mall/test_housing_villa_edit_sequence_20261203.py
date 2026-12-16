"""完整Add/Modify/Delete最终动作串联真实隔离事务、重登与失败重试。"""
from copy import deepcopy
from dataclasses import replace
import struct
import unittest
from unittest.mock import patch

import housing_villa_placement as placement
from housing_placement_protocol import VILLA_CREATE, VILLA_MOVE, VILLA_RECYCLE
from housing_villa_auction import SAVE_FAILED
from native_purchase_store import PurchaseError
from static.mall import inspect_villa_edit_sequence_20261203 as native
from static.mall import test_housing_villa_add_batch_20261203 as previous
from static.mall.test_housing_villa_merged import merged_rows
from static.mall.test_housing_placement_protocol import native_decode


class VillaEditSequenceTests(unittest.TestCase):
    def setUp(self):
        previous.VillaAddBatchTests.setUp(self)

    def exercise(self, scenario, *, fail_phase=None):
        result = native.probe(scenario, root=self.base.land)
        identities, expected_merged = {}, {}
        origin = self.base.item.position
        for version, phase in enumerate(result['phases']):
            kind = phase.get('kind', 0)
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
                    rows.append(replace(self.base.item, rid=rid,
                        template=struct.unpack_from('<i', raw, 0x10)[0],
                        parent=struct.unpack_from('<Q', raw, 0x28)[0],
                        position=tuple(a+b-c for a,b,c in zip(origin, pos, (1100.,1850.,3200.))),
                        rotation=struct.unpack_from('<4f', raw, 0x44), mask=raw[0x68] | raw[0x69]<<1))
            merged = tuple((identities.get(row['rid'], row['rid']), row['template'], *row['quaternion'])
                           for row in phase['output'] if row['changed'])
            packet = self.base.frame(mid, version=version, rows=rows, merged=merged)
            if version == fail_phase:
                before, state = self.base.store.path.read_bytes(), deepcopy(self.base.store.state)
                with patch.object(self.base.store, '_commit', side_effect=PurchaseError('isolated sequence commit failure')):
                    self.base.submit(mid, packet, SAVE_FAILED)
                self.assertEqual(self.base.store.path.read_bytes(), before)
                self.assertEqual(self.base.store.state, state)
                self.assertEqual(self.base.reopen().state, state)
            replies = self.base.submit(mid, packet)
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
            fresh = self.base.reopen()
            placed = placement.entities(fresh.state.villa_furniture)
            self.assertEqual(set(placed), expected_ids)
            self.assertEqual(fresh.state.villa_furniture['version'], version+1)
            self.assertEqual(fresh.state.furniture.get(801, 0), 4-len(placed))
            self.assertEqual(fresh.state.wallets, self.wallets)
            self.assertEqual(fresh.state.items, self.items)
            saved_merged = {row[0]: row for row in fresh.state.villa_furniture.get('merged', ())}
            self.assertEqual(saved_merged, expected_merged)
            for row in phase['scene']:
                rid = identities[row['rid']]
                self.assertEqual(placed[rid].position, tuple(a+b-c for a,b,c in
                    zip(origin, row['position'], (1100.,1850.,3200.))))
                self.assertEqual((placed[rid].template, placed[rid].parent, placed[rid].mask), (801,self.base.land,3))
                self.assertEqual(placed[rid].rotation, (0.,0.,0.,1.))
                self.assertEqual(saved_merged.get(rid, [rid,0])[1], row['template'])
                if row['template']:
                    for actual, wanted in zip(saved_merged[rid][2:], row['quaternion']):
                        self.assertAlmostEqual(actual, wanted, places=6)
            for snapshot in placement.scene_snapshot(fresh.state.villa_furniture, origin[2]):
                self.assertEqual(native_decode(0x7211, snapshot[12:]), (0, len(snapshot)-12))
            self.base.store = fresh
            self.base.housing.store = fresh
            self.base.mall.store = fresh
            saved, state = fresh.path.read_bytes(), deepcopy(fresh.state)
            self.assertEqual(self.base.submit(mid, packet), [replies[0]])
            self.assertEqual(fresh.path.read_bytes(), saved)
            self.assertEqual(fresh.state, state)
        self.assertEqual(placement.entities(self.base.store.state.villa_furniture), {})
        self.assertEqual(self.base.store.state.furniture, {801: 4})
        self.assertEqual(self.base.store.state.villa_furniture.get('merged', []), [])

    def test_shift_cycle(self):
        self.exercise('shift_cycle')

    def test_delete_middle(self):
        self.exercise('delete_middle')

    def test_delete_all(self):
        self.exercise('delete_all')

    def test_delete_outer(self):
        self.exercise('delete_outer')

    def test_batch_move(self):
        self.exercise('batch_move')

    def test_move_commit_failure_is_atomic_then_retries(self):
        self.exercise('shift_cycle', fail_phase=1)

    def test_delete_commit_failure_is_atomic_then_retries(self):
        self.exercise('delete_middle', fail_phase=1)


if __name__ == '__main__':
    unittest.main(verbosity=2)

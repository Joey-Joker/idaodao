"""四墙族完整动作进入隔离真实事务，Z不平移，验证扣还/重登/失败重试。"""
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
from static.mall import inspect_villa_wall_edit_sequence_20261203 as native
from static.mall import test_housing_villa_placement as fixtures
from static.mall.test_housing_villa_merged import merged_rows
from static.mall.test_housing_placement_protocol import native_decode


class VillaWallSequenceTests(unittest.TestCase):
    def fixture(self,family):
        self.base = fixtures.VillaPlacementTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        draft = deepcopy(self.base.store.state)
        draft.furniture = {family:4}
        self.base.store._commit(draft)
        self.wallets = deepcopy(draft.wallets)
        self.items = deepcopy(draft.items)

    def exercise(self, scenario, *, family=801, height=50117.375, fail_phase=None):
        self.fixture(family)
        result = native.probe(scenario, root=self.base.land,family=family,height=height)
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
                        position=(origin[0]+pos[0]-1100.,origin[1]+pos[1]-1850.,pos[2]),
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
            self.assertEqual(fresh.state.furniture.get(family, 0), 4-len(placed))
            self.assertEqual(fresh.state.wallets, self.wallets)
            self.assertEqual(fresh.state.items, self.items)
            saved_merged = {row[0]: row for row in fresh.state.villa_furniture.get('merged', ())}
            self.assertEqual(saved_merged, expected_merged)
            for row in phase['scene']:
                rid = identities[row['rid']]
                self.assertEqual(placed[rid].position,
                    (origin[0]+row['position'][0]-1100.,origin[1]+row['position'][1]-1850.,row['position'][2]))
                self.assertEqual((placed[rid].template, placed[rid].parent, placed[rid].mask), (family,self.base.land,3))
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
        self.assertEqual(self.base.store.state.furniture, {family: 4})
        self.assertEqual(self.base.store.state.villa_furniture.get('merged', []), [])

    def test_all_wall_families_shift_return_and_recycle(self):
        for family in native.add.REAL_TIDS:
            with self.subTest(family=family):
                self.exercise('shift_cycle',family=family)

    def test_high_z_all_families_batch_move_and_recycle(self):
        for family in native.add.REAL_TIDS:
            with self.subTest(family=family):
                self.exercise('batch_move',family=family,height=1000000.)

    def test_all_wall_families_delete_middle_and_restore_neighbors(self):
        for family in native.add.REAL_TIDS:
            with self.subTest(family=family):
                self.exercise('delete_middle',family=family)

    def test_non_sushi_move_and_delete_failures_are_atomic_then_retry(self):
        for family in (816,833,849):
            for scenario in ('shift_cycle','delete_middle'):
                with self.subTest(family=family,scenario=scenario):
                    self.exercise(scenario,family=family,fail_phase=1)

    def test_hidden_connector_add_uses_base_material_then_recycles_same_stock(self):
        for family,tids in native.add.REAL_TIDS.items():
            with self.subTest(family=family,connector=tids[1]):
                self.fixture(family)
                output = native.add.probe(family=family,input_tid=tids[1],count=3,
                                          root=self.base.land,height=1000000.)
                rows = []
                for action in output['final']['actions']:
                    raw = bytes.fromhex(action['bytes'])
                    pos = struct.unpack_from('<3f',raw,0x34)
                    rows.append(replace(self.base.item,rid=action['rid'],template=tids[1],mask=3,
                        position=(self.base.item.position[0]+pos[0]-1100.,
                                  self.base.item.position[1]+pos[1]-1850.,pos[2])))
                self.assertEqual(catalog.furniture_material(tids[1]),family)
                merged = tuple((a['rid'],a['template'],*a['quaternion'])
                               for a in output['final']['actions'] if a['changed'])
                command = self.base.frame(VILLA_CREATE,rows=rows,merged=merged,
                    sources=tuple(struct.pack('>BHBH',2,family,0,1) for row in rows))
                reply = self.base.submit(VILLA_CREATE,command)[0]
                ids = [struct.unpack_from('>Q',reply,32+i*16)[0] for i in range(3)]
                fresh = self.base.reopen()
                self.assertEqual(fresh.state.furniture,{family:1})
                self.assertEqual(fresh.state.villa_furniture['warehouse_sources'],
                                 {str(rid):family for rid in ids})
                self.assertEqual({r.template for r in placement.entities(fresh.state.villa_furniture).values()},
                                 {tids[1]})
                self.assertEqual({r.position[2] for r in placement.entities(fresh.state.villa_furniture).values()},
                                 {1000000.})
                saved = self.base.store.path.read_bytes()
                self.assertEqual(self.base.submit(VILLA_CREATE,command),[reply])
                self.assertEqual(self.base.store.path.read_bytes(),saved)
                self.base.submit(VILLA_RECYCLE,self.base.frame(VILLA_RECYCLE,rows=ids,version=1))
                self.assertEqual(self.base.reopen().state.furniture,{family:4})


if __name__ == '__main__':
    unittest.main(verbosity=2)


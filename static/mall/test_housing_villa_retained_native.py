"""真实DX12批次输出进入隔离事务，核对协议、重放及重登结果。"""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

import housing_villa_placement as placement
from housing_villa_auction import SAVE_FAILED
from housing_placement_protocol import VILLA_CREATE, VILLA_MOVE, VILLA_RECYCLE
from native_purchase_store import PurchaseError
from static.mall import test_housing_villa_placement as fixtures
from static.mall.test_housing_villa_merged import merged_rows
from static.mall.test_housing_placement_protocol import native_decode

NATIVE = Path(__file__).with_name('villa_native_edit_matrix_contract_20261202.json')
NATIVE_SHA256 = '36584e64c84baca551cc4649974948e1840207581be03a984ee9dde48761635e'


class VillaRetainedNativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = NATIVE.read_bytes()
        if sha256(data).hexdigest() != NATIVE_SHA256:
            raise ValueError('保留原生矩阵身份变化；不能把新fixture冒充原DX12输出')
        cls.native = json.loads(data)['result']
        cls.cases = {row['name']: row for row in cls.native['cases']}

    def setUp(self):
        self.base = fixtures.VillaPlacementTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        draft = deepcopy(self.base.store.state)
        draft.furniture = {801: 3}
        self.base.store._commit(draft)
        self.rows = [replace(self.base.item, rid=self.base.item.rid+index, template=row['template'],
            parent=self.base.land, position=tuple(row['position']), rotation=tuple(row['quaternion']), mask=3)
            for index, row in enumerate(self.cases['delete_all']['inputs'])]
        self.ids = dict(zip(self.native['sources'], (row.rid for row in self.rows)))
        self.wallets = deepcopy(self.base.store.state.wallets)
        self.items = deepcopy(self.base.store.state.items)

    def seed(self, count=3):
        selected = self.rows[:count]
        packets = self.base.submit(VILLA_CREATE, self.base.frame(VILLA_CREATE, rows=selected))
        mappings = dict(struct.unpack_from('>QQ', packets[0], 24+16*index) for index in range(count))
        self.rows[:count] = [replace(row, rid=mappings[row.rid]) for row in selected]
        self.ids.update(zip(self.native['sources'][:count], (row.rid for row in self.rows[:count])))

    def merged(self, name):
        return tuple((self.ids[row['rid']], row['merged'], *row['relative_quaternion'])
                     for row in self.cases[name]['actions'] if row['kind'] != 2)

    def check_state(self, remaining, merged, version):
        fresh = self.base.reopen()
        layout = fresh.state.villa_furniture
        placed = placement.entities(layout)
        self.assertEqual(fresh.state.furniture, {801: remaining})
        self.assertEqual(len(placed), 3-remaining)
        self.assertTrue(all(row.template == 801 for row in placed.values()))
        self.assertEqual(sorted(map(tuple, layout.get('merged', ()))), sorted(merged))
        self.assertEqual(layout['version'], version)
        self.assertEqual(fresh.state.wallets, self.wallets)
        self.assertEqual(fresh.state.items, self.items)
        snapshot = placement.scene_snapshot(layout, 50117.375)
        seen = []
        for packet in snapshot:
            self.assertEqual(native_decode(0x7211, packet[12:]), (0, len(packet)-12))
            seen.extend(merged_rows(packet))
        self.assertEqual(sorted(seen), sorted(merged))

    def test_live_add_variant_is_remapped_and_persists_without_extra_material(self):
        self.seed(2)
        name = 'after_cache_add_endpoint'
        packet = self.base.frame(VILLA_CREATE, version=1, rows=(self.rows[2],), merged=self.merged(name))
        replies = self.base.submit(VILLA_CREATE, packet)
        rid, = struct.unpack_from('>Q', replies[0], 32)
        self.rows[2] = replace(self.rows[2], rid=rid)
        self.ids[self.native['sources'][2]] = rid
        expected = self.merged(name)
        self.assertEqual(merged_rows(replies[1]), expected)
        self.check_state(0, expected, 2)
        before = self.base.store.path.read_bytes()
        self.assertEqual(self.base.submit(VILLA_CREATE, packet), [replies[0]])
        self.assertEqual(self.base.store.path.read_bytes(), before)

    def test_live_modify_updates_neighbor_and_preserves_zero_clear_on_reload(self):
        self.seed()
        name = 'modify_endpoint_detach'
        moved = replace(self.rows[2], position=tuple(self.cases[name]['inputs'][0]['position']))
        expected = self.merged(name)
        packet = self.base.frame(VILLA_MOVE, version=1, rows=(moved,), merged=expected)
        replies = self.base.submit(VILLA_MOVE, packet)
        self.assertEqual(merged_rows(replies[1]), expected)
        self.assertEqual(placement.entities(self.base.reopen().state.villa_furniture)[moved.rid].position,
                         moved.position)
        self.check_state(0, expected, 2)
        before = self.base.store.path.read_bytes()
        self.assertEqual(self.base.submit(VILLA_MOVE, packet), [replies[0]])
        self.assertEqual(self.base.store.path.read_bytes(), before)

    def test_live_delete_endpoint_updates_surviving_neighbor_without_recycling_it(self):
        self.seed()
        expected = self.merged('delete_endpoint')
        packet = self.base.frame(VILLA_RECYCLE, version=1, rows=(self.rows[2].rid,), merged=expected)
        replies = self.base.submit(VILLA_RECYCLE, packet)
        self.assertEqual(merged_rows(replies[1]), expected)
        self.check_state(1, expected, 2)
        self.assertNotIn(self.rows[2].rid, placement.entities(self.base.reopen().state.villa_furniture))
        before = self.base.store.path.read_bytes()
        self.assertEqual(self.base.submit(VILLA_RECYCLE, packet), [replies[0]])
        self.assertEqual(self.base.store.path.read_bytes(), before)

    def test_live_delete_middle_leaves_two_unmerged_base_walls(self):
        self.seed()
        expected = self.merged('delete_middle')
        self.base.submit(VILLA_RECYCLE, self.base.frame(VILLA_RECYCLE, version=1,
            rows=(self.rows[1].rid,), merged=expected))
        self.check_state(1, expected, 2)
        self.assertEqual(set(placement.entities(self.base.reopen().state.villa_furniture)),
                         {self.rows[0].rid, self.rows[2].rid})

    def test_live_delete_all_returns_all_three_base_materials(self):
        self.seed()
        self.base.submit(VILLA_RECYCLE, self.base.frame(VILLA_RECYCLE, version=1,
            rows=tuple(row.rid for row in self.rows), merged=self.merged('delete_all')))
        self.check_state(3, (), 2)

    def test_live_modify_commit_failure_and_retry_keep_native_merge_atomic(self):
        self.seed()
        name = 'modify_endpoint_detach'
        moved = replace(self.rows[2], position=tuple(self.cases[name]['inputs'][0]['position']))
        expected = self.merged(name)
        packet = self.base.frame(VILLA_MOVE, version=1, rows=(moved,), merged=expected)
        before = self.base.store.path.read_bytes()
        state = deepcopy(self.base.store.state)
        with patch.object(self.base.store, '_commit', side_effect=PurchaseError('isolated native matrix failure')):
            self.base.submit(VILLA_MOVE, packet, SAVE_FAILED)
        self.assertEqual(self.base.store.path.read_bytes(), before)
        self.assertEqual(self.base.store.state, state)
        self.base.submit(VILLA_MOVE, packet)
        self.check_state(0, expected, 2)


if __name__ == '__main__':
    unittest.main(verbosity=2)

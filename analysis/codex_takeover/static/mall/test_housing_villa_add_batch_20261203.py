"""原Add连续动作输出经协议编解码、真实隔离事务和重新打开存档。"""
from copy import deepcopy
from dataclasses import replace
import struct
import unittest
from unittest.mock import patch

import housing_villa_placement as placement
from housing_villa_auction import SAVE_FAILED
from housing_placement_protocol import VILLA_CREATE
from native_purchase_store import PurchaseError
from static.mall import inspect_villa_add_prepare_20261203 as native
from static.mall import test_housing_villa_placement as fixtures
from static.mall.test_housing_villa_merged import merged_rows
from static.mall.test_housing_placement_protocol import native_decode


class VillaAddBatchTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaPlacementTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        draft = deepcopy(self.base.store.state)
        draft.furniture = {801: 4}
        self.base.store._commit(draft)
        self.wallets = deepcopy(draft.wallets)
        self.items = deepcopy(draft.items)

    def test_two_new_walls_native_outputs_roundtrip_remap_and_reload(self):
        output = native.probe(dispatch=True, count=2, phase='output', root=self.base.land)
        self.assertEqual([row['template'] for row in output['input_merges']], [802, 802])
        self.assertEqual(output['generated_actions'], [])
        origin = self.base.item.position
        # 整体平移同一根下的坐标；原指令验证使用(1100,1850,3200)起点，事务使用地块内真实位置。
        rows = [replace(self.base.item, rid=native.RID+i, template=801, mask=3,
            position=(origin[0]+100.*i, origin[1], origin[2])) for i in range(2)]
        merged = tuple((row['rid'], row['template'], *row['quaternion'])
                       for row in output['input_merges'] if row['changed'])
        packet = self.base.frame(VILLA_CREATE, rows=rows, merged=merged)
        replies = self.base.submit(VILLA_CREATE, packet)
        count, = struct.unpack_from('>i', replies[0], 20)
        self.assertEqual(count, 2)
        mapping = dict(struct.unpack_from('>QQ', replies[0], 24+16*i) for i in range(count))
        expected = tuple((mapping[row[0]], *row[1:]) for row in merged)
        self.assertEqual(merged_rows(replies[1]), expected)
        fresh = self.base.reopen()
        self.assertEqual(fresh.state.villa_furniture['merged'], [list(row) for row in expected])
        self.assertEqual(set(placement.entities(fresh.state.villa_furniture)), set(mapping.values()))
        self.assertEqual(fresh.state.furniture, {801: 2})
        self.assertEqual(fresh.state.villa_furniture['version'], 1)
        for snapshot in placement.scene_snapshot(fresh.state.villa_furniture, origin[2]):
            self.assertEqual(native_decode(0x7211, snapshot[12:]), (0, len(snapshot)-12))
        saved = self.base.store.path.read_bytes()
        self.assertEqual(self.base.submit(VILLA_CREATE, packet), [replies[0]])
        self.assertEqual(self.base.store.path.read_bytes(), saved)
        self.assertEqual(fresh.state.wallets, self.wallets)
        self.assertEqual(fresh.state.items, self.items)

    def test_existing_wall_kind4_and_new_action_commit_failure_retry(self):
        origin = self.base.item.position
        prior = replace(self.base.item, template=801, mask=3,
                        position=(origin[0]+100., origin[1], origin[2]))
        seeded = self.base.submit(VILLA_CREATE, self.base.frame(VILLA_CREATE, rows=(prior,)))
        _, real = struct.unpack_from('>QQ', seeded[0], 24)
        output = native.probe(dispatch=True, count=1, existing=1, existing_rids=(real,),
                              phase='output', root=self.base.land)
        self.assertEqual([(row['rid'], row['kind'], row['template']) for row in output['generated_actions']],
                         [(real, 4, 802)])
        actions = [row for row in output['input_merges'] if row['changed']] + output['generated_actions']
        merged = tuple((row['rid'], row['template'], *row['quaternion']) for row in actions)
        new = replace(self.base.item, rid=native.RID, template=801, mask=3)
        packet = self.base.frame(VILLA_CREATE, rows=(new,), version=1, merged=merged)
        before, state = self.base.store.path.read_bytes(), deepcopy(self.base.store.state)
        with patch.object(self.base.store, '_commit', side_effect=PurchaseError('isolated Add batch commit failure')):
            self.base.submit(VILLA_CREATE, packet, SAVE_FAILED)
        self.assertEqual(self.base.store.path.read_bytes(), before)
        self.assertEqual(self.base.store.state, state)
        replies = self.base.submit(VILLA_CREATE, packet)
        _, created = struct.unpack_from('>QQ', replies[0], 24)
        expected = tuple((created if row[0] == native.RID else row[0], *row[1:]) for row in merged)
        self.assertEqual(merged_rows(replies[1]), expected)
        fresh = self.base.reopen()
        self.assertEqual(fresh.state.villa_furniture['merged'], [list(row) for row in expected])
        self.assertEqual(set(placement.entities(fresh.state.villa_furniture)), {real, created})
        self.assertEqual(fresh.state.furniture, {801: 2})
        self.assertEqual(fresh.state.villa_furniture['version'], 2)
        self.assertEqual(fresh.state.wallets, self.wallets)
        self.assertEqual(fresh.state.items, self.items)
        committed = self.base.store.path.read_bytes()
        self.assertEqual(self.base.submit(VILLA_CREATE, packet), [replies[0]])
        self.assertEqual(self.base.store.path.read_bytes(), committed)


if __name__ == '__main__':
    unittest.main(verbosity=2)

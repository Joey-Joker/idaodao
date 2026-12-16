"""完整Add最终vector进入隔离真实事务；坐标统一平移至实际地块内。"""
from copy import deepcopy
from dataclasses import replace
import struct
import unittest
from unittest.mock import patch

import housing_villa_placement as placement
from housing_villa_auction import SAVE_FAILED
from housing_placement_protocol import VILLA_CREATE
from native_purchase_store import PurchaseError
from static.mall import inspect_villa_add_complete_20261203 as native
from static.mall import test_housing_villa_add_batch_20261203 as previous
from static.mall.test_housing_villa_merged import merged_rows
from static.mall.test_housing_placement_protocol import native_decode


class VillaAddCompleteTests(unittest.TestCase):
    def setUp(self):
        previous.VillaAddBatchTests.setUp(self)

    def packet(self, output, version=0):
        origin = self.base.item.position
        final = output['final']['actions']
        rows = tuple(replace(self.base.item, rid=row['rid'], template=row['logical_template'],
            parent=row['parent'], mask=row['mask'], rotation=row['rotation'],
            position=(origin[0]+row['position'][0]-1100., origin[1], origin[2]))
            for row in final if row['kind'] == 0)
        merged = tuple((row['rid'], row['template'], *row['quaternion'])
                       for row in final if row['changed'])
        return self.base.frame(VILLA_CREATE, rows=rows, merged=merged, version=version), merged

    def test_final_new_actions_roundtrip_remap_reload_and_replay(self):
        output = native.probe(count=2, root=self.base.land)
        self.assertEqual([row['template'] for row in output['final']['actions']], [802, 802])
        self.assertEqual(output['final']['caller_cleanup_outstanding'], [])
        packet, merged = self.packet(output)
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
        for snapshot in placement.scene_snapshot(fresh.state.villa_furniture, self.base.item.position[2]):
            self.assertEqual(native_decode(0x7211, snapshot[12:]), (0, len(snapshot)-12))
        saved = self.base.store.path.read_bytes()
        self.assertEqual(self.base.submit(VILLA_CREATE, packet), [replies[0]])
        self.assertEqual(self.base.store.path.read_bytes(), saved)
        self.assertEqual(fresh.state.wallets, self.wallets)
        self.assertEqual(fresh.state.items, self.items)

    def test_tail_growth_and_fast_append_commit_failure_retry(self):
        origin = self.base.item.position
        prior = replace(self.base.item, template=801, mask=3,
                        position=(origin[0]+300., origin[1], origin[2]))
        seeded = self.base.submit(VILLA_CREATE, self.base.frame(VILLA_CREATE, rows=(prior,)))
        _, real = struct.unpack_from('>QQ', seeded[0], 24)
        growing = native.probe(count=3, existing=1, existing_rids=(real,), root=self.base.land)
        fast = native.probe(count=3, existing=1, existing_rids=(real,), root=self.base.land, spare=2)
        self.assertEqual(growing['entry_counts']['0x2e268bb'], 1)
        self.assertEqual(growing['entry_counts']['0x2e26884'], 0)
        self.assertEqual(fast['entry_counts']['0x2e268bb'], 0)
        self.assertEqual(fast['entry_counts']['0x2e26884'], 1)
        for result in (growing, fast):
            self.assertEqual(result['final']['caller_cleanup_outstanding'], [])
            self.assertEqual([row['template'] for row in result['final']['actions']], [802, 0, 0, 802])
            self.assertEqual([row['kind'] for row in result['final']['actions']], [0, 0, 0, 4])
        packet, merged = self.packet(growing, version=1)
        self.assertEqual(self.packet(fast, version=1), (packet, merged))
        before, state = self.base.store.path.read_bytes(), deepcopy(self.base.store.state)
        with patch.object(self.base.store, '_commit', side_effect=PurchaseError('isolated full Add commit failure')):
            self.base.submit(VILLA_CREATE, packet, SAVE_FAILED)
        self.assertEqual(self.base.store.path.read_bytes(), before)
        self.assertEqual(self.base.store.state, state)
        replies = self.base.submit(VILLA_CREATE, packet)
        mapping = dict(struct.unpack_from('>QQ', replies[0], 24+16*i) for i in range(3))
        expected = tuple((mapping.get(row[0], row[0]), *row[1:]) for row in merged)
        self.assertEqual(merged_rows(replies[1]), expected)
        fresh = self.base.reopen()
        self.assertEqual(fresh.state.villa_furniture['merged'], [list(row) for row in expected])
        self.assertEqual(set(placement.entities(fresh.state.villa_furniture)), {real, *mapping.values()})
        self.assertEqual(fresh.state.furniture.get(801, 0), 0)
        self.assertEqual(fresh.state.villa_furniture['version'], 2)
        self.assertEqual(fresh.state.wallets, self.wallets)
        self.assertEqual(fresh.state.items, self.items)
        committed = self.base.store.path.read_bytes()
        self.assertEqual(self.base.submit(VILLA_CREATE, packet), [replies[0]])
        self.assertEqual(self.base.store.path.read_bytes(), committed)


if __name__ == '__main__':
    unittest.main(verbosity=2)

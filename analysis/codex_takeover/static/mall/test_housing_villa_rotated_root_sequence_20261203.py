"""原旋转根动作输出经真实临时存档；核验父子、材料、姿态与原子重试。"""
from copy import deepcopy
from dataclasses import replace
import struct
import unittest
from unittest.mock import patch

import housing_villa_placement as placement
from housing_placement_protocol import VILLA_CREATE, VILLA_MOVE, VILLA_RECYCLE
from housing_villa_auction import SAVE_FAILED
from native_purchase_store import PurchaseError
from static.mall import inspect_villa_rotated_root_sequence_20261203 as native
from static.mall import inspect_villa_cross_root_sequence_20261203 as cross
from static.mall import test_housing_villa_placement as fixtures
from static.mall.test_housing_villa_merged import merged_rows
from static.mall.test_housing_placement_protocol import native_decode


class VillaRotatedRootSequenceTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaPlacementTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        draft = deepcopy(self.base.store.state)
        draft.furniture = {3021: 1, 801: 4}
        self.base.store._commit(draft)
        self.wallets, self.items = deepcopy(draft.wallets), deepcopy(draft.items)

    def seed_root(self, rotation):
        parent = replace(self.base.item, rotation=tuple(map(native.f32, native.ROTATIONS[rotation])))
        replies = self.base.submit(VILLA_CREATE, self.base.frame(VILLA_CREATE, rows=(parent,)))
        local, rid = struct.unpack_from('>QQ', replies[0], 24)
        self.assertEqual(local, parent.rid)
        return replace(parent, rid=rid)

    def exercise(self, rotation, scenario, *, fail_each=False, stop_after_add=False):
        base = self.base
        parent = self.seed_root(rotation)
        result = native.probe(scenario, rotation=rotation, root=parent.rid)
        shift = tuple(a-b for a, b in zip(parent.position, result['frame_origin']))
        identities, expected_merged = {}, {}
        for index, phase in enumerate(result['phases']):
            if stop_after_add and index:
                break
            kind, version = phase['kind'], index+1
            mid = {0: VILLA_CREATE, 1: VILLA_MOVE, 2: VILLA_RECYCLE}[kind]
            primary = [row for row in phase['output'] if row['kind'] == kind]
            rows = []
            for row in primary:
                rid = identities.get(row['rid'], row['rid'])
                if kind == 2:
                    rows.append(rid)
                else:
                    raw = bytes.fromhex(row['bytes'])
                    point = struct.unpack_from('<3f', raw, 0x34)
                    rows.append(replace(base.item, rid=rid, template=result['input_tid'],
                        parent=parent.rid, position=tuple(native.f32(a+b) for a, b in zip(point, shift)),
                        rotation=struct.unpack_from('<4f', raw, 0x44),
                        mask=raw[0x68] | raw[0x69] << 1))
            merged = tuple((identities.get(row['rid'], row['rid']), row['template'], *row['quaternion'])
                           for row in phase['output'] if row['changed'])
            packet = base.frame(mid, version=version, rows=rows, merged=merged,
                sources=tuple(struct.pack('>BHBH', 2, 801, 0, 1) for row in rows) if kind == 0 else None)
            if fail_each:
                before, state = base.store.path.read_bytes(), deepcopy(base.store.state)
                with patch.object(base.store, '_commit', side_effect=PurchaseError('isolated rotated-root save failure')):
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
            expected_update = tuple((identities.get(row[0], row[0]), *row[1:]) for row in merged)
            self.assertEqual(merged_rows(replies[1]), expected_update)
            expected_merged.update((row[0], list(row)) for row in expected_update)
            expected_ids = {identities[row['rid']] for row in phase['scene']}
            expected_merged = {rid: row for rid, row in expected_merged.items() if rid in expected_ids}
            fresh = base.reopen()
            layout = fresh.state.villa_furniture
            placed = placement.entities(layout)
            self.assertEqual(set(placed), expected_ids | {parent.rid})
            self.assertEqual(placed[parent.rid], parent)
            self.assertEqual(layout['version'], version+1)
            self.assertEqual(fresh.state.furniture, {3021: 0, 801: 4-len(expected_ids)})
            self.assertEqual(fresh.state.wallets, self.wallets)
            self.assertEqual(fresh.state.items, self.items)
            saved_merged = {row[0]: row for row in layout.get('merged', ())}
            self.assertEqual(saved_merged, expected_merged)
            for row in phase['scene']:
                rid = identities[row['rid']]
                expected_point = tuple(native.f32(a+b) for a, b in zip(row['position'], shift))
                self.assertEqual(placed[rid].position, expected_point)
                self.assertEqual(placed[rid].rotation, tuple(result['source_rotation']))
                self.assertEqual((placed[rid].template, placed[rid].parent, placed[rid].mask),
                                 (result['input_tid'], parent.rid, 3))
                self.assertEqual(saved_merged.get(rid, [rid, 0])[1], row['template'])
                if row['template']:
                    self.assertEqual(saved_merged[rid][2:], list(row['quaternion']))
            snapshot_merged = {}
            for snapshot in placement.scene_snapshot(layout, parent.position[2]):
                self.assertEqual(native_decode(0x7211, snapshot[12:]), (0, len(snapshot)-12))
                snapshot_merged.update((row[0], list(row)) for row in merged_rows(snapshot))
            self.assertEqual(snapshot_merged, expected_merged)
            base.store, base.housing.store, base.mall.store = fresh, fresh, fresh
            saved, state = fresh.path.read_bytes(), deepcopy(fresh.state)
            self.assertEqual(base.submit(mid, packet), [replies[0]])
            self.assertEqual(fresh.path.read_bytes(), saved)
            self.assertEqual(fresh.state, state)
        if not stop_after_add:
            self.assertEqual(set(placement.entities(base.store.state.villa_furniture)), {parent.rid})
            version = base.store.state.villa_furniture['version']
            base.submit(VILLA_RECYCLE, base.frame(VILLA_RECYCLE, rows=(parent.rid,), version=version))
            self.assertEqual(placement.entities(base.reopen().state.villa_furniture), {})
            self.assertEqual(base.reopen().state.furniture, {3021: 1, 801: 4})
        return parent, result

    def test_yaw_root_shift_return_and_recycle(self):
        self.exercise('yaw90', 'shift_cycle')

    def test_tilted_root_delete_middle_updates_neighbors(self):
        self.exercise('tilt90', 'delete_middle')

    def test_axis_cycle_root_all_stages_are_atomic_then_retry(self):
        self.exercise('axis_cycle', 'shift_cycle', fail_each=True)

    def test_move_attached_parent_preserves_native_relative_merge_after_reload(self):
        parent, _ = self.exercise('tilt90', 'delete_all', stop_after_add=True)
        base = self.base
        before = placement.entities(base.store.state.villa_furniture)
        overrides = deepcopy(base.store.state.villa_furniture['merged'])
        moved = replace(parent, position=tuple(a+b for a, b in zip(parent.position, (100., 100., 50.))),
                        rotation=(.5, .5, .5, .5))
        packet = base.frame(VILLA_MOVE, version=2, rows=(moved,))
        replies = base.submit(VILLA_MOVE, packet)
        fresh = base.reopen()
        placed = placement.entities(fresh.state.villa_furniture)
        self.assertEqual(placed[parent.rid], moved)
        self.assertEqual(fresh.state.villa_furniture['merged'], overrides)
        delta = placement._rotation_product(moved.rotation,
            (*(-value for value in parent.rotation[:3]), parent.rotation[3]))
        for rid, old in before.items():
            if rid == parent.rid:
                continue
            offset = placement._rotate(delta, tuple(a-b for a, b in zip(old.position, parent.position)))
            self.assertEqual(placed[rid].position, tuple(native.f32(a+b) for a, b in zip(moved.position, offset)))
            expected_rotation = tuple(map(native.f32, placement._rotation_product(delta, old.rotation)))
            self.assertEqual(placed[rid].rotation, expected_rotation)
            self.assertEqual(placed[rid].parent, parent.rid)
        for snapshot in placement.scene_snapshot(fresh.state.villa_furniture, parent.position[2]):
            self.assertEqual(native_decode(0x7211, snapshot[12:]), (0, len(snapshot)-12))
        self.assertEqual(fresh.state.furniture, {3021: 0, 801: 1})
        self.assertEqual(fresh.state.wallets, self.wallets)
        self.assertEqual(fresh.state.items, self.items)
        saved = fresh.path.read_bytes()
        self.assertEqual(base.submit(VILLA_MOVE, packet), [replies[0]])
        self.assertEqual(fresh.path.read_bytes(), saved)

    def test_cross_root_native_baseline_and_candidate_have_distinct_persisted_merges(self):
        base = self.base
        draft = deepcopy(base.store.state)
        draft.furniture[3021] = 2
        base.store._commit(draft)
        rotation = tuple(map(native.f32, native.ROTATIONS['tilt90']))
        supports = tuple(replace(base.item, rid=base.item.rid+i, rotation=rotation,
            position=(base.item.position[0]+400.*i, *base.item.position[1:])) for i in range(2))
        seeded = base.submit(VILLA_CREATE, base.frame(VILLA_CREATE, rows=supports))
        root_ids = dict(struct.unpack_from('>QQ', seeded[0], 24+16*i) for i in range(2))
        roots = {native.add.ROOT+100*i: root_ids[row.rid] for i,row in enumerate(supports)}
        baseline = cross.probe()
        candidate = cross.probe(recompute_root=True)
        origin = baseline['supports'][native.add.ROOT]
        shift = tuple(a-b for a,b in zip(base.item.position, origin))
        identities = {}
        for version, phase in enumerate((baseline['initial_phase'], candidate['phase']), 1):
            kind = phase['kind']
            mid = VILLA_CREATE if kind == 0 else VILLA_MOVE
            primary = [row for row in phase['output'] if row['kind'] == kind]
            rows = []
            for row in primary:
                raw = bytes.fromhex(row['bytes'])
                point = struct.unpack_from('<3f', raw, 0x34)
                rows.append(replace(base.item, rid=identities.get(row['rid'], row['rid']),
                    template=808, parent=roots[struct.unpack_from('<Q', raw, 0x28)[0]], mask=3,
                    position=tuple(native.f32(a+b) for a,b in zip(point,shift)),
                    rotation=struct.unpack_from('<4f', raw, 0x44)))
            merged = tuple((identities.get(row['rid'], row['rid']), row['template'], *row['quaternion'])
                           for row in phase['output'] if row['changed'])
            packet = base.frame(mid, version=version, rows=rows, merged=merged,
                sources=tuple(struct.pack('>BHBH', 2, 801, 0, 1) for _ in rows) if kind == 0 else None)
            replies = base.submit(mid, packet)
            if kind == 0:
                identities = dict(struct.unpack_from('>QQ', replies[0], 24+16*i) for i in range(3))
                # 同一存档分叉只用于对比未经修正的原输出，不提交第二次原动作。
                saved_state, saved_bytes = deepcopy(base.store.state), base.store.path.read_bytes()
                continue
            fresh = base.reopen()
            actual = {row[0]: row[1] for row in fresh.state.villa_furniture['merged']}
            middle = identities[native.add.RID+1]
            self.assertEqual(actual[middle], candidate['old_middle_expected_template'])
            moved = placement.entities(fresh.state.villa_furniture)[identities[native.add.RID+2]]
            self.assertEqual(moved.parent, roots[native.add.ROOT+100])
            self.assertEqual(fresh.state.furniture, {3021: 0, 801: 1})
            self.assertEqual(fresh.state.items, self.items)
            self.assertEqual(fresh.state.wallets, self.wallets)
            for snapshot in placement.scene_snapshot(fresh.state.villa_furniture, base.item.position[2]):
                self.assertEqual(native_decode(0x7211, snapshot[12:]), (0, len(snapshot)-12))
            # 将已保存的Add状态写入另一临时目录，验证原输出确实保留了错误外观。
            shadow = fixtures.VillaPlacementTests()
            shadow.setUp()
            self.addCleanup(shadow.doCleanups)
            shadow.store.path.write_bytes(saved_bytes)
            shadow.store = shadow.reopen()
            shadow.housing.store = shadow.mall.store = shadow.store
            self.assertEqual(shadow.store.state, saved_state)
            old_merged = tuple((identities.get(row['rid'],row['rid']),row['template'],*row['quaternion'])
                for row in baseline['phase']['output'] if row['changed'])
            old_packet = shadow.frame(VILLA_MOVE, version=version, rows=rows, merged=old_merged)
            shadow.submit(VILLA_MOVE, old_packet)
            old_saved = {row[0]:row[1] for row in shadow.reopen().state.villa_furniture['merged']}
            self.assertNotIn(middle, old_saved)
            self.assertEqual(baseline['old_middle_actual_template'], 0)
            self.assertNotEqual(baseline['old_middle_actual_template'], candidate['old_middle_expected_template'])


if __name__ == '__main__':
    unittest.main(verbosity=2)

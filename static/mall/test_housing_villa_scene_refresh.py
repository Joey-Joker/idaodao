"""按真实发送包投影客户端实体集合，验证共建权限变化时的移除与重载。"""
from copy import deepcopy
from dataclasses import replace
import struct
import unittest

import housing_villa_auction as auction
import housing_villa_placement as placement
import housing_villa_scene as scene
from housing_placement_protocol import (CREATE_ROW, MOVE_ROW, ENTITY_ADD, ENTITY_MOVE, ENTITY_REMOVE,
    VILLA_CREATE, VILLA_RECYCLE, entity_update)
from native_purchase_store import _replace_purchase_bytes
from static.mall.test_housing_placement_protocol import native_decode
from static.mall import test_housing_villa_scene as fixtures


class VillaSceneRefreshTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaSceneTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.villa, self.travel = self.base.villa, self.base.travel
        self.visible = {}
        self.templates = {}

    def receive(self, packets):
        removed = []
        for packet in packets:
            mid = int.from_bytes(packet[4:8], 'big')
            if mid not in (ENTITY_ADD, ENTITY_MOVE, ENTITY_REMOVE):
                continue
            self.assertEqual(native_decode(mid, packet[12:]), (0, len(packet)-12))
            count, = struct.unpack_from('>i', packet, 12)
            for index in range(count):
                if mid == ENTITY_ADD:
                    row = CREATE_ROW.unpack_from(packet, 16+index*CREATE_ROW.size)
                    self.assertNotIn(row[0], self.visible, '同一场景重复创建实体')
                    self.assertTrue(not row[2] or row[2] in self.visible, '父节点应先于子节点加载')
                    self.visible[row[0]] = row[2]
                    self.templates[row[0]] = row[1]
                elif mid == ENTITY_MOVE:
                    row = MOVE_ROW.unpack_from(packet, 16+index*MOVE_ROW.size)
                    self.assertIn(row[0], self.visible)
                    self.visible[row[0]] = row[8]
                else:
                    rid, = struct.unpack_from('>Q', packet, 16+index*8)
                    self.assertIn(rid, self.visible, '不能清理从未发送或已移除的实体')
                    self.assertNotIn(rid, self.visible.values(), '子节点必须先于底板移除')
                    del self.visible[rid]
                    self.templates.pop(rid, None)
                    removed.append(rid)
        return removed

    def load_home(self, *, both=True):
        draft = deepcopy(self.base.store.state)
        draft.travel['instance']['id'] = self.base.home
        self.base.store._commit(draft)
        points = [dict(key=str(self.base.home), ok=True, physical_z=50100.)]
        if both:
            points.append(dict(key=str(self.base.land), ok=True, physical_z=50117.375))
        self.base.terrain.take.return_value = {'points': points}
        self.assertEqual(self.villa.poll(self.travel), [])
        self.receive(self.villa.poll(self.travel))

    def union(self, enabled):
        world = auction.world_state(self.base.store)
        world['formal_unions'] = ([dict(members=[self.base.actor, self.base.owner],
                                        created=self.base.now)] if enabled else [])
        _replace_purchase_bytes(self.base.root / auction.WORLD_FILE, auction.encode_world(world))

    def test_revocation_removes_only_sent_entities_and_reloads_home_without_duplicates(self):
        owner_housing, _, _ = self.base.owner_view()
        self.load_home()
        expected = set(self.visible)
        created = self.base.edit(owner_housing, mid=VILLA_CREATE,
                                 entity=replace(self.base.entity, rid=self.base.entity.rid+1))
        unseen = struct.unpack_from('>QQ', created[0], 24)[1]
        self.assertNotIn(unseen, self.visible)
        self.assertTrue(self.villa.edits)
        before = self.base.store.path.read_bytes(), self.base.owner_store.path.read_bytes()
        self.union(False)
        removed = self.receive(self.villa.poll(self.travel))
        self.assertEqual(set(removed), expected)
        self.assertNotIn(unseen, removed)
        self.assertEqual(self.visible, {})
        self.assertEqual(self.villa.edits, [])
        self.assertEqual(self.villa.poll(self.travel), [])
        self.receive(self.villa.poll(self.travel))
        self.assertEqual(set(self.visible), {placement.floor_rid(self.base.home)})
        self.assertEqual((self.base.store.path.read_bytes(), self.base.owner_store.path.read_bytes()), before)

    def test_new_formal_union_refreshes_idle_home_and_loads_neighbor_once(self):
        self.union(False)
        self.load_home()
        self.assertEqual(set(self.visible), {placement.floor_rid(self.base.home)})
        self.union(True)
        self.receive(self.villa.poll(self.travel))
        self.assertEqual(self.visible, {})
        self.assertEqual(self.villa.poll(self.travel), [])
        self.receive(self.villa.poll(self.travel))
        self.assertEqual(set(self.visible), {placement.floor_rid(self.base.home),
            placement.floor_rid(self.base.land), self.base.entity.rid})
        self.assertEqual(self.villa.poll(self.travel), [])

    def test_direct_editor_create_recycle_and_parent_move_are_tracked_before_clear(self):
        housing, villa, travel = self.base.owner_view()
        self.villa = villa
        self.receive(placement.scene_snapshot(self.base.owner_store.state.villa_furniture,
                                             50117.375, land=self.base.land))
        child = replace(self.base.entity, rid=self.base.entity.rid+1, parent=self.base.entity.rid)
        created = self.base.edit(housing, mid=VILLA_CREATE, entity=child)
        self.base.assert_edit_success(created, 8)
        self.receive(created)
        rid = struct.unpack_from('>QQ', created[0], 24)[1]
        self.assertEqual(set(villa.entities), set(self.visible))
        moved = replace(self.base.entity, parent=0, position=(86900., 298100., 50119.375),
                        rotation=(0., 0., 1., 0.), mask=3, scale=7,
                        attach_index=4, mirror=1, color=bytes((9, 8, 7, 6)))
        packets = self.base.edit(housing, version=8, entity=moved)
        self.base.assert_edit_success(packets, 9)
        self.receive(packets)
        self.assertEqual(villa.entities[self.base.entity.rid].parent, 0)
        self.assertEqual(villa.entities[self.base.entity.rid].position, moved.position)
        self.assertEqual(villa.entities[self.base.entity.rid].rotation, moved.rotation)
        self.assertEqual(villa.entities[self.base.entity.rid].mask, moved.mask)
        self.assertEqual(villa.entities[self.base.entity.rid].scale, moved.scale)
        self.assertEqual(villa.entities[self.base.entity.rid].attach_index, moved.attach_index)
        self.assertEqual(villa.entities[self.base.entity.rid].mirror, moved.mirror)
        self.assertEqual(villa.entities[self.base.entity.rid].color, moved.color)
        packets = self.base.edit(housing, mid=VILLA_RECYCLE, version=9, entity=replace(child, rid=rid))
        self.base.assert_edit_success(packets, 10)
        self.receive(packets)
        self.assertNotIn(rid, villa.entities)
        self.assertEqual(set(villa.entities), set(self.visible))
        self.receive(villa.clear_visible())
        self.assertEqual(self.visible, {})

    def test_large_visible_tree_clears_in_native_batches_children_before_root(self):
        self.load_home(both=False)
        root = placement.floor_rid(self.base.home)
        rows = [replace(self.base.entity, rid=self.base.entity.rid+index, parent=root)
                for index in range(1001)]
        for start in range(0, len(rows), 100):
            packet = entity_update(ENTITY_ADD, rows[start:start+100])
            scene.sent_updates(self.base.housing, [packet])
            self.receive([packet])
        before = set(self.visible)
        packets = self.villa.clear_visible()
        self.assertEqual([struct.unpack_from('>i', packet, 12)[0] for packet in packets
                          if int.from_bytes(packet[4:8], 'big') == ENTITY_REMOVE], [1000, 2])
        removed = self.receive(packets)
        self.assertEqual(set(removed), before)
        self.assertEqual(removed[-1], root)
        self.assertEqual(self.visible, {})

    def test_failed_neighbor_measurement_does_not_cause_infinite_refresh(self):
        self.load_home(both=False)
        for _ in range(3):
            self.assertEqual(self.villa.poll(self.travel), [])
        self.assertEqual(self.base.terrain.request.call_count, 1)
        self.assertEqual(set(self.villa.entities), {placement.floor_rid(self.base.home)})

    def test_formal_union_uses_union_surface_and_single_land_uses_normal_surface(self):
        self.load_home()
        self.assertEqual({self.templates[placement.floor_rid(land)] for land in
                          (self.base.home, self.base.land)}, {509})
        self.union(False)
        self.receive(self.villa.poll(self.travel))
        self.assertEqual(self.villa.poll(self.travel), [])
        self.receive(self.villa.poll(self.travel))
        self.assertEqual(self.templates[placement.floor_rid(self.base.home)], 501)


if __name__ == '__main__':
    unittest.main()

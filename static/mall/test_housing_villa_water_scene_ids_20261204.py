"""私地旧家具避让共建水体包边；临时档、真实场景回包和事务。"""
from copy import deepcopy
from dataclasses import replace
import struct
import unittest
from unittest.mock import patch

from housing_placement_protocol import ENTITY_REMOVE, pack_create_entity
import housing_villa_placement as place
import native_purchase_store as saves
from static.mall import test_housing_villa_public_furniture_20261203 as fixtures
from static.mall.test_housing_placement_protocol import native_decode


class VillaPrivateWaterSceneIdentityTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaPublicFurnitureTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.store, self.owner = self.base.store, self.base.owner
        self.villa, self.travel = self.base.villa, self.base.travel
        water = self.base.base
        water.submit(water.frame([(self.base.land, ((3, 4, 0, 1), (5, 4, 0, 1)),
                                   1, water.version(self.base.land))]))
        self.water = deepcopy(self.owner.state.villa_furniture['water'])
        self.border = self.water['borders'][0][1]

    def install_legacy(self):
        parent = replace(self.base.row, rid=self.border, parent=self.base.home,
                         position=(87000., 317000., 50118.25))
        child = replace(parent, rid=0x7000000000abcdef, template=151, parent=parent.rid,
                        fengshui=70, position=(87020., 317000., 50118.25))
        draft = deepcopy(self.store.state)
        draft.villa_furniture = dict(land=self.base.home, version=1,
            entities=[pack_create_entity(row).hex() for row in (parent, child)], receipts={},
            bag_sources={str(child.rid): [183001, 1, 70]},
            statuses=[[parent.rid, 11, 1]], merged=[[parent.rid, parent.template, 0., 0., 0., 1.]])
        self.store._commit(draft)
        return parent, child

    def reload(self):
        self.villa.loaded(None)
        self.assertEqual(self.villa.poll(self.travel), [])
        packets = self.villa.poll(self.travel)
        self.assertTrue(any(int.from_bytes(p[4:8], 'big') == 0x7211 for p in packets))
        for packet in packets:
            mid = int.from_bytes(packet[4:8], 'big')
            if mid in (0x72f6, 0x71b6, 0x7211, 0x72c0, 0x7303):
                self.assertEqual(native_decode(mid, packet[12:]), (0, len(packet)-12))
        return packets

    def test_repairs_parent_and_references_preserves_water_and_materials_once(self):
        previous, child = self.install_legacy()
        owner_bytes = self.owner.path.read_bytes()
        inventory = deepcopy((self.store.state.furniture, self.store.state.items))
        self.reload()
        layout = self.store.state.villa_furniture
        parent, actual_child = place.entities(layout).values()
        self.assertNotEqual(parent.rid, self.border)
        self.assertEqual(replace(parent, rid=previous.rid), previous)
        self.assertEqual(actual_child, replace(child, parent=parent.rid))
        self.assertEqual(layout['bag_sources'], {str(child.rid): [183001, 1, 70]})
        self.assertEqual(layout['statuses'], [[parent.rid, 11, 1]])
        self.assertEqual(layout['merged'], [[parent.rid, parent.template, 0., 0., 0., 1.]])
        self.assertEqual(layout['version'], 2)
        self.assertEqual((self.store.state.furniture, self.store.state.items), inventory)
        self.assertEqual(self.owner.path.read_bytes(), owner_bytes)
        fresh = saves.PurchaseStore(self.store.path, self.store.actor, self.store.policies)
        self.assertEqual(fresh.state.villa_furniture, layout)
        before = self.base.base.snapshot()
        self.reload()
        self.assertEqual(self.base.base.snapshot(), before)

    def test_observer_removes_only_furniture_and_preserves_water_border_identity(self):
        _, observer, travel = self.base.partner()
        self.install_legacy()
        self.reload()
        packets = observer.poll(travel)
        self.assertTrue(packets)
        removed = []
        for packet in packets:
            mid = int.from_bytes(packet[4:8], 'big')
            if mid in (ENTITY_REMOVE, 0x7211, 0x7303, 0x72c0):
                self.assertEqual(native_decode(mid, packet[12:]), (0, len(packet)-12))
            if mid == ENTITY_REMOVE:
                count, = struct.unpack_from('>i', packet, 12)
                removed.extend(struct.unpack_from('>Q', packet, 16+i*8)[0] for i in range(count))
        self.assertNotIn(self.border, removed)
        self.assertEqual(self.owner.state.villa_furniture['water'], self.water)
        parent, child = place.entities(self.store.state.villa_furniture).values()
        self.assertEqual(observer.entities[parent.rid].rid, parent.rid)
        self.assertEqual(observer.entities[child.rid].parent, parent.rid)
        self.assertEqual(observer.poll(travel), [])

    def test_repair_allocator_skips_other_private_water_border(self):
        grand, _, tid = place.catalog.local_lands()[self.base.home]
        candidate = place.ENTITY_RID_PREFIX | ((grand*32+tid-1) << 48) | (
            self.store.state.next_guid & place.ENTITY_COUNTER_MASK)
        draft = deepcopy(self.owner.state)
        draft.villa_furniture['water']['borders'][1][1] = candidate
        self.owner._commit(draft)
        self.install_legacy()
        self.reload()
        furniture = set(place.entities(self.store.state.villa_furniture))
        borders = {row[1] for row in self.owner.state.villa_furniture['water']['borders']}
        self.assertFalse(furniture & borders)
        self.assertNotIn(candidate, furniture)
        self.assertIn(candidate, borders)

    def test_water_without_furniture_collision_does_not_write_either_role(self):
        before = self.base.base.snapshot()
        self.reload()
        self.assertEqual(self.base.base.snapshot(), before)

    def test_journal_failure_preserves_both_roles_and_observer_queue(self):
        _, observer, _ = self.base.partner()
        self.install_legacy()
        before = self.base.base.snapshot()
        self.villa.loaded(None)
        self.assertEqual(self.villa.poll(self.travel), [])
        with patch.object(saves, '_replace_purchase_bytes',
                          side_effect=OSError('isolated private water ID journal failure')):
            packets = self.villa.poll(self.travel)
        self.assertTrue(any(b'isolated private water ID journal failure' in p for p in packets))
        self.assertEqual(self.base.base.snapshot(), before)
        self.assertEqual(observer.edits, [])
        self.assertFalse((self.store.path.parent/saves._FAMILY_JOURNAL).exists())

    def test_full_observer_queue_rejects_before_renumbering(self):
        from native_raid_team import MAX_OUTBOX

        _, observer, _ = self.base.partner()
        self.install_legacy()
        observer.edits = [b'pending']*MAX_OUTBOX
        before = self.base.base.snapshot()
        self.villa.loaded(None)
        self.assertEqual(self.villa.poll(self.travel), [])
        packets = self.villa.poll(self.travel)
        self.assertTrue(any('同步队列'.encode() in p for p in packets))
        self.assertEqual(self.base.base.snapshot(), before)
        self.assertEqual(len(observer.edits), MAX_OUTBOX)


if __name__ == '__main__':
    unittest.main()

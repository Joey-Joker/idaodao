"""共建成员地形采样范围不同，新编号也须避让接收者已加载的邻地。"""
from copy import deepcopy
import struct
import unittest

import housing_template_books as templates
import housing_villa_placement as place
import housing_villa_scheme_apply as apply
from housing_placement_protocol import VILLA_CREATE, pack_create_entity
from static.mall import test_housing_villa_live_scene_ids_20261204 as fixtures
from static.mall.test_housing_placement_protocol import native_decode, request


class VillaObserverSceneIdentityTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaLiveSceneIdentityTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.store, self.owner = self.base.store, self.base.owner
        self.housing, self.villa, self.travel = self.base.base.housing, self.base.villa, self.base.travel
        self.partner, self.observer, self.observer_travel = self.base.base.partner()
        self.original = self.observer.entities[self.base.candidate]
        self.travel.terrain.take.return_value = {'points': [
            dict(key=str(self.base.base.home), ok=True, physical_z=50118.25)]}
        self.villa.loaded(None)
        self.assertEqual(self.villa.poll(self.travel), [])
        self.assertTrue(self.villa.poll(self.travel))
        self.assertEqual(set(self.villa.surfaces), {self.base.base.home})
        self.assertIn(self.base.base.home, self.observer.surfaces)
        self.assertIn(self.base.base.land, self.observer.surfaces)
        self.assertNotIn(self.base.candidate, self.villa.entities)

    def check_observer(self):
        created = place.entities(self.store.state.villa_furniture)
        self.assertNotIn(self.base.candidate, created, '新编号不能覆盖仅接收者已加载的邻地家具')
        packets = self.observer.poll(self.observer_travel)
        self.assertTrue(packets)
        for packet in packets:
            mid = int.from_bytes(packet[4:8], 'big')
            if mid in (0x7211, 0x7212, 0x7303, 0x72C0):
                self.assertEqual(native_decode(mid, packet[12:]), (0, len(packet)-12))
        self.assertEqual(self.observer.entities[self.base.candidate], self.original)
        for rid, row in created.items():
            self.assertEqual(self.observer.entities[rid].position, row.position)
        self.assertTrue(set(created) < self.observer.entities.keys())
        return packets

    def test_private_create_preserves_neighbor_seen_only_by_observer(self):
        before_neighbor = self.owner.path.read_bytes()
        packet = self.base.create_frame()
        packets = place.edit_land(self.housing, VILLA_CREATE, packet)
        self.assertEqual(struct.unpack_from('>i', packets[0], 16)[0], 0)
        self.check_observer()
        self.assertEqual(self.owner.path.read_bytes(), before_neighbor)
        self.assertEqual(self.store.state.furniture[3021], 2)
        snapshot = self.base.base.base.snapshot()
        self.assertEqual(place.edit_land(self.housing, VILLA_CREATE, packet), [packets[0]])
        self.assertEqual(self.base.base.base.snapshot(), snapshot)
        self.assertEqual(self.observer.edits, [])

    def test_single_scheme_preserves_neighbor_seen_only_by_observer(self):
        packet = self.base.save()
        before_neighbor = self.owner.path.read_bytes()
        packets = apply.handle(self.housing, packet)
        self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], 0)
        self.check_observer()
        self.assertEqual(self.owner.path.read_bytes(), before_neighbor)
        self.assertEqual(self.store.state.furniture[3021], 2)

    def test_template_preserves_neighbor_seen_only_by_observer(self):
        draft = deepcopy(self.store.state)
        draft.furniture.update({502: 1, 601: 1})
        self.store._commit(draft)
        packet = request(templates.TEMPLATE_APPLY, struct.pack('>iQiQI', 1, 1, 1, self.base.base.home, 1)+
                         b'\0'+struct.pack('>i', 0), actor=self.store.actor)
        before_neighbor = self.owner.path.read_bytes()
        packets = templates.reconstructed_request(self.store, self.housing, templates.TEMPLATE_APPLY, packet)
        self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], 0)
        self.check_observer()
        self.assertEqual(self.owner.path.read_bytes(), before_neighbor)
        self.assertEqual((self.store.state.furniture[502], self.store.state.furniture[601]), (0, 0))

    def test_neighbor_water_border_seen_only_by_observer_is_reserved(self):
        water = self.base.base.base
        water.submit(water.frame([(self.base.base.land, ((3, 4, 0, 1),), 1,
                                  water.version(self.base.base.land))], housing=self.partner),
                     housing=self.partner)
        draft = deepcopy(self.owner.state)
        draft.villa_furniture['entities'] = [pack_create_entity(self.base.original).hex()]
        draft.villa_furniture['water']['borders'][0][1] = self.base.candidate
        self.owner._commit(draft)
        self.observer.loaded(None)
        self.assertEqual(self.observer.poll(self.observer_travel), [])
        self.assertTrue(self.observer.poll(self.observer_travel))
        self.assertNotIn(self.base.candidate, self.observer.entities)
        before_neighbor = self.owner.path.read_bytes()
        packets = place.edit_land(self.housing, VILLA_CREATE, self.base.create_frame())
        self.assertEqual(struct.unpack_from('>i', packets[0], 16)[0], 0)
        self.assertNotIn(self.base.candidate, place.entities(self.store.state.villa_furniture))
        self.assertEqual(self.owner.path.read_bytes(), before_neighbor)
        self.assertTrue(self.observer.poll(self.observer_travel))

    def test_unsubscribed_observer_does_not_force_unmeasured_neighbor_read(self):
        self.observer.surfaces.pop(self.base.base.home)
        self.owner.path.unlink()
        packets = place.edit_land(self.housing, VILLA_CREATE, self.base.create_frame())
        self.assertEqual(struct.unpack_from('>i', packets[0], 16)[0], 0)
        self.assertIn(self.base.candidate, place.entities(self.store.state.villa_furniture))
        self.assertEqual(self.observer.edits, [])
        self.assertFalse(self.owner.path.exists())


if __name__ == '__main__':
    unittest.main()

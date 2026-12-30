"""公摊方案恢复不能覆盖未参与方案、仅另一成员已加载的私地旧编号。"""
from copy import deepcopy
from dataclasses import replace
import unittest
from unittest.mock import patch

import housing_villa_auction as auction
import housing_villa_catalog as catalog
import housing_villa_placement as place
import housing_villa_shared_water as shared
import housing_villa_water as water
import native_purchase_store as saves
from housing_placement_protocol import pack_create_entity
from role_appearance_store import store_path
from static.mall import test_housing_villa_public_furniture_20261203 as fixtures
from static.mall.test_housing_placement_protocol import native_decode


class VillaPublicSchemeIdentityTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaPublicFurnitureSchemeTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.store, self.owner = self.base.store, self.base.owner
        self.villa = self.base.villa
        self.base.base.create()
        world = self.base.base.base.world()
        self.land = 0x7300000000000002
        actor = self.owner.actor+1
        self.third = saves.PurchaseStore(store_path(self.store.path.parent, actor), actor, {},
            wall_clock=self.store.wall_clock, mono_clock=self.store.mono_clock)
        candidate = deepcopy(self.base.base.saved())
        self.candidate = shared.allocate(candidate, self.base.public, set())
        attributes = catalog.lands()[catalog.local_lands()[self.land][2]]
        self.original = replace(self.base.base.row, rid=self.candidate, parent=self.land,
            position=(float(attributes['iPosX'])+800., float(attributes['iPosY'])+800., 50118.))
        draft = deepcopy(self.third.state)
        draft.furniture = {3021: 2}
        draft.villa_furniture = dict(land=self.land, version=1, receipts={},
                                    entities=[pack_create_entity(self.original).hex()])
        self.third._commit(draft)
        world['lots'][str(self.land)] = [actor, *world['lots'][str(self.base.home)][1:]]
        world['formal_unions'][0]['members'].append(actor)
        saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE, auction.encode_world(world))
        self.villa.loaded(None)
        self.assertEqual(self.villa.poll(self.base.base.travel), [])
        self.assertTrue(self.villa.poll(self.base.base.travel))
        self.assertNotIn(self.land, self.villa.surfaces)
        self.base.save()
        self.partner, self.observer, self.travel = self.base.base.partner()
        points = deepcopy(self.travel.terrain.take.return_value['points'])
        points.append(dict(key=str(self.land), ok=True, physical_z=50118.))
        self.travel.terrain.take.return_value = dict(points=points)
        self.observer.loaded(None)
        self.assertEqual(self.observer.poll(self.travel), [])
        self.assertTrue(self.observer.poll(self.travel))
        self.assertIn(self.land, self.observer.surfaces)
        self.assertEqual(self.observer.entities[self.candidate].position, self.original.position)

    def test_public_restore_skips_unselected_private_neighbor_and_replays_once(self):
        third_before = self.third.path.read_bytes()
        inventories = deepcopy((self.store.state.furniture, self.owner.state.furniture))
        packets = self.base.submit()
        restored, = place.entities(self.base.base.saved()).values()
        self.assertNotEqual(restored.rid, self.candidate)
        self.assertEqual((self.store.state.furniture, self.owner.state.furniture), inventories)
        self.assertEqual(self.third.path.read_bytes(), third_before)
        for packet in self.observer.poll(self.travel):
            mid = int.from_bytes(packet[4:8], 'big')
            if mid in (0x7211, 0x7212, 0x7303, 0x72C0):
                self.assertEqual(native_decode(mid, packet[12:]), (0, len(packet)-12))
        self.assertEqual(self.observer.entities[self.candidate].position, self.original.position)
        self.assertEqual(self.observer.entities[restored.rid].position, restored.position)
        before = self.base.base.base.snapshot(), self.third.path.read_bytes()
        self.assertEqual(self.base.submit(), [packets[0]])
        self.assertEqual((self.base.base.base.snapshot(), self.third.path.read_bytes()), before)
        self.assertEqual(self.observer.edits, [])

    def test_failed_commit_preserves_scene_materials_and_retries_with_reserved_id(self):
        before = self.base.base.base.snapshot(), self.third.path.read_bytes()
        visible = deepcopy(self.observer.entities)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('public scheme ID write failure')):
            self.base.submit(error=auction.SAVE_FAILED)
        self.assertEqual((self.base.base.base.snapshot(), self.third.path.read_bytes()), before)
        self.assertEqual(self.observer.entities, visible)
        self.assertEqual(self.observer.edits, [])
        self.base.submit()
        self.assertNotIn(self.candidate, place.entities(self.base.base.saved()))

    def test_public_restore_skips_unselected_private_water_border(self):
        draft = deepcopy(self.third.state)
        row = replace(self.original, rid=self.candidate+100)
        draft.villa_furniture['entities'] = [pack_create_entity(row).hex()]
        cells = {(3, 4): 1}
        shape = water.boundary_shapes(cells, self.land, 50118.)[4*47+3]
        draft.villa_furniture['water'] = dict(height=50118., cells=[[3, 4, 1]],
            borders=[[4*47+3, self.candidate, *shape]])
        self.third._commit(draft)
        self.observer.loaded(None)
        self.assertEqual(self.observer.poll(self.travel), [])
        self.assertTrue(self.observer.poll(self.travel))
        self.assertNotIn(self.candidate, self.observer.entities)
        before = self.third.path.read_bytes()
        self.base.submit()
        self.assertNotIn(self.candidate, place.entities(self.base.base.saved()))
        self.assertEqual(self.third.path.read_bytes(), before)
        self.assertTrue(self.observer.poll(self.travel))


if __name__ == '__main__':
    unittest.main()

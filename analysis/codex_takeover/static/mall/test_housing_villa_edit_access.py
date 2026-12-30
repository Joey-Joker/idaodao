"""原7304缓存驱动的共建权限同步、撤销及重新加载；仅使用临时档。"""
from copy import deepcopy
import struct
import unittest

from housing_furniture import HousingFurniture
import housing_villa_auction as auction
import housing_villa_catalog as catalog
import housing_villa_protocol as wire
from native_purchase_store import _replace_purchase_bytes
from static.mall import test_housing_villa_scene as fixtures
from static.mall.inspect_villa_edit_access_20261202 import decode_rows, permission_probe


class VillaEditAccessTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaSceneTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.villa, self.travel = self.base.villa, self.base.travel
        self.base.housing.villa = self.villa
        self.before = self.snapshot()

    def snapshot(self):
        return (self.base.store.path.read_bytes(), self.base.owner_store.path.read_bytes(),
                (self.base.root/auction.WORLD_FILE).read_bytes())

    def rows(self, packets):
        frames = [p for p in packets if int.from_bytes(p[4:8], 'big') == wire.EDIT_ACCESS]
        self.assertEqual(len(frames), 1)
        status, consumed, rows = decode_rows(frames[0][12:])
        self.assertEqual((status, consumed), (0, len(frames[0])-12))
        return rows

    def load(self, *, both=False):
        if both:
            self.base.terrain.take.return_value = {'points': [
                dict(key=str(self.base.home), ok=True, physical_z=50100.),
                dict(key=str(self.base.land), ok=True, physical_z=50117.375)]}
        self.assertEqual(self.villa.poll(self.travel), [])
        return self.villa.poll(self.travel)

    def union(self, enabled):
        world = auction.world_state(self.base.store)
        world['formal_unions'] = ([dict(members=[self.base.actor, self.base.owner],
                                        created=self.base.now)] if enabled else [])
        _replace_purchase_bytes(self.base.root/auction.WORLD_FILE, auction.encode_world(world))

    def test_partner_land_is_editable_by_original_native_gate_after_scene_load(self):
        rows = self.rows(self.load())
        grand, sub, tid = catalog.local_lands()[self.base.land]
        attributes = catalog.lands()[tid]
        self.assertEqual(rows, [(self.base.land, self.base.owner, grand, sub, 0,
            int(attributes['iDistrictID']), int(attributes['szLandName']), tid)])
        self.assertFalse(permission_probe(self.base.land, self.base.owner, self.base.actor, ())['permitted'])
        self.assertTrue(permission_probe(self.base.land, self.base.owner, self.base.actor,
                                         tuple(row[0] for row in rows))['permitted'])
        self.assertTrue(self.villa.edit_access_sent)
        self.assertEqual(self.snapshot(), self.before)
        self.assertEqual(self.villa.poll(self.travel), [])

    def test_measured_formal_lands_keep_their_real_owners(self):
        rows = self.rows(self.load(both=True))
        self.assertEqual({row[0]: row[1] for row in rows},
                         {self.base.home:self.base.actor, self.base.land:self.base.owner})
        self.assertEqual(self.snapshot(), self.before)

    def test_unmeasured_land_is_not_granted_and_does_not_require_owner_save(self):
        draft = deepcopy(self.base.store.state)
        draft.travel['instance']['id'] = self.base.home
        self.base.store._commit(draft)
        self.base.owner_store.path.unlink()
        self.base.terrain.take.return_value = {'points': [
            dict(key=str(self.base.home), ok=True, physical_z=50100.),
            dict(key=str(self.base.land), ok=False, physical_z=None)]}
        rows = self.rows(self.load())
        self.assertEqual([(row[0], row[1]) for row in rows], [(self.base.home, self.base.actor)])
        self.assertFalse(self.base.owner_store.path.exists())

    def test_revocation_sends_empty_permission_cache_and_rejoin_restores_it(self):
        self.load()
        self.union(False)
        rows = self.rows(self.villa.poll(self.travel))
        self.assertEqual(rows, [])
        self.assertFalse(permission_probe(self.base.land, self.base.owner, self.base.actor,
                                          tuple(row[0] for row in rows))['permitted'])
        self.assertFalse(self.villa.edit_access_sent)
        self.assertIsNone(self.villa.ready)
        self.union(True)
        self.assertEqual(self.rows(self.load())[0][:2], (self.base.land, self.base.owner))
        self.assertEqual(self.snapshot(), self.before)

    def test_revocation_during_terrain_wait_does_not_grant_stale_access(self):
        self.assertEqual(self.villa.poll(self.travel), [])
        self.union(False)
        self.assertEqual(self.villa.poll(self.travel), [])
        self.assertFalse(self.villa.edit_access_sent)
        self.base.terrain.take.assert_not_called()

    def test_revocation_clears_permissions_even_when_no_entities_are_visible(self):
        self.load()
        self.villa.entities.clear()
        self.union(False)
        self.assertEqual(self.rows(self.villa.poll(self.travel)), [])
        self.assertFalse(self.villa.edit_access_sent)

    def test_map_loaded_hook_clears_permissions_once_without_changing_saves(self):
        self.load()
        self.assertEqual(self.rows(HousingFurniture.room_loaded(self.base.housing, 10001)), [])
        self.assertEqual(HousingFurniture.room_loaded(self.base.housing, 10001), [])
        self.assertFalse(self.villa.edit_access_sent)
        self.assertEqual(self.snapshot(), self.before)

    def test_pending_travel_clears_permissions_before_waiting(self):
        self.load()
        self.base.store.state.travel['pending'] = {'fixture': True}
        self.assertEqual(self.rows(self.villa.poll(self.travel)), [])
        self.assertFalse(self.villa.edit_access_sent)
        self.base.store.state.travel['pending'] = None
        self.assertEqual(self.snapshot(), self.before)

    def test_scene_change_clears_old_cache_then_registers_new_scene(self):
        self.load()
        self.travel.scene = 'villa-reloaded'
        self.assertEqual(self.rows(self.villa.poll(self.travel)), [])
        self.assertEqual(self.rows(self.load())[0][:2], (self.base.land, self.base.owner))
        self.assertEqual(self.snapshot(), self.before)

    def test_encoder_supports_full_native_capacity_and_rejects_overflow(self):
        rows = [(0x7400000000000021+i, 0, 0, 1, 0, 1, 0, 33+i) for i in range(11)]
        self.assertEqual(self.rows([wire.edit_access(rows)]), rows)
        self.assertEqual(self.rows([wire.edit_access()]), [])
        with self.assertRaises(ValueError):
            wire.edit_access(rows+[rows[0]])


if __name__ == '__main__':
    unittest.main()

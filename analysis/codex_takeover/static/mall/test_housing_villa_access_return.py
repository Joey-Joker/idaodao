"""临时存档验证别业失权后的原旅行返回和加载回滚。"""
from copy import deepcopy
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import housing_villa_auction as auction
import housing_villa_catalog as catalog
import housing_villa_scene as scene
import native_purchase_store as saves
from native_instances import Instances
from native_travel import Travel
from role_appearance_store import store_path


class VillaAccessReturnTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.actor, self.owner = 0x10000034fa031, 0x10000034fa032
        self.now, self.tick = 1795840000, 100.
        self.store = saves.PurchaseStore(store_path(self.root, self.actor), self.actor, {},
            initial_powers={0: [100, 100], 1: [100, 100]}, wall_clock=lambda: self.now)
        draft = deepcopy(self.store.state)
        draft.furniture = {3021: 3}
        self.store._commit(draft)
        lands = list(catalog.local_lands())
        self.home, self.land = lands[0], lands[2]
        world = auction.world_state(self.store, open_today=True)
        begin = self.now + catalog.bid_terms()['iShowTime']*60
        end = begin + catalog.bid_terms()['iFreeBidTime']*60
        for land, actor in ((self.home, self.actor), (self.land, self.owner)):
            world['lots'][str(land)] = [actor, 500_000, begin, end, True]
        world['formal_unions'] = [dict(members=[self.actor, self.owner], created=self.now)]
        saves._replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(world))
        self.origin = dict(map_id=10010, x=165600, y=66883, z=300, layer=0, direction=0.)
        self.target = dict(self.origin, map_id=catalog.MAP, x=86400, y=316800, z=50117)
        self.events, self.scenes = [], []
        self.mall = SimpleNamespace(store=self.store, actor=self.actor, _restore=lambda: None)
        self.emit = lambda event, **fields: self.events.append((event, fields))
        self.travel = Travel(self.mall, dict(actor_id=self.actor), 'villa-return-test', self.emit,
            self.begin_scene, self.origin, clock=lambda: self.tick)
        self.instances = Instances(self.mall, dict(actor_id=self.actor), self.travel,
            SimpleNamespace(), 'villa-return-test', self.emit)

    def begin_scene(self, target, prepare, instance_id=0):
        self.scenes.append((deepcopy(target), prepare, instance_id))
        return [b'isolated-scene'] if prepare else []

    def enter(self, *, active=True, land=None):
        land = self.land if land is None else land
        context = dict(id=land, plane_id=catalog.PLANE, map_id=catalog.MAP, origin=self.origin,
            location=self.target, created=self.now, phase='loading', session='villa-return-test',
            hp={}, dead=[], casts=[])
        self.entry_token = f'{land:064x}'
        self.travel.change_instance(self.target, context, self.entry_token)
        if active:
            self.assertTrue(self.travel.loaded(catalog.MAP, 'villa-loaded'))
        self.scenes.clear()

    def revoke(self):
        world = auction.world_state(self.store)
        world['formal_unions'] = []
        saves._replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(world))

    def stock(self):
        state = self.store.state
        return deepcopy((state.items, state.wallets, state.furniture, state.villa_furniture))

    def test_active_visitor_returns_once_and_world_load_persists_origin(self):
        self.enter()
        before = self.stock()
        housing = SimpleNamespace(store=self.store)
        villa = scene.VillaScene(housing)
        villa.ready = (self.land, self.travel.scene)
        scene._views.add(villa)
        self.addCleanup(scene._views.discard, villa)
        self.revoke()
        self.assertEqual(self.instances.return_if_family_membership_lost(), [b'isolated-scene'])
        self.assertIsNone(self.store.state.travel['instance'])
        pending = self.store.state.travel['pending']
        self.assertEqual((pending['scope'], pending['target'], pending['previous_instance']['id']),
                         ('instance_exit', self.origin, self.land))
        self.assertEqual(self.instances.return_if_family_membership_lost(), None)
        self.assertEqual(len(self.scenes), 2)
        self.assertEqual(villa.poll(self.travel), [])
        self.assertNotIn(villa, scene._views)
        self.assertIsNone(villa.ready)
        self.assertFalse(self.travel.loaded(catalog.MAP, 'stale-villa-load'))
        self.assertTrue(self.travel.loaded(self.origin['map_id'], 'world-loaded'))
        fresh = saves.PurchaseStore(self.store.path, self.actor, {}, wall_clock=lambda: self.now)
        self.assertEqual(fresh.state.travel['location'], self.origin)
        self.assertIsNone(fresh.state.travel['instance'])
        self.assertIsNone(fresh.state.travel['pending'])
        self.assertEqual(self.stock(), before)

    def test_revocation_during_entry_cancels_the_reservation_before_land_load(self):
        self.enter(active=False)
        before = self.stock()
        self.revoke()
        self.assertEqual(self.instances.return_if_family_membership_lost(), [b'isolated-scene'])
        self.assertIsNone(self.store.state.travel['instance'])
        self.assertIsNone(self.store.state.travel['pending'])
        self.assertEqual(self.store.state.travel['history'][self.entry_token], 'refunded')
        self.assertEqual(self.travel.location, self.origin)
        self.assertFalse(self.travel.loaded(catalog.MAP, 'stale-villa-load'))
        self.assertTrue(self.travel.loaded(self.origin['map_id'], 'world-loaded'))
        self.assertIsNone(self.instances.return_if_family_membership_lost())
        self.assertEqual(self.stock(), before)

    def test_formal_partner_and_owner_keep_their_admitted_scene(self):
        self.enter()
        before = self.store.path.read_bytes()
        self.assertIsNone(self.instances.return_if_family_membership_lost())
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.scenes, [])
        self.travel.change_instance(self.origin, None, 'b'*64)
        self.travel.loaded(self.origin['map_id'], 'world-loaded')
        self.enter(land=self.home)
        self.revoke()
        before = self.store.path.read_bytes()
        self.assertIsNone(self.instances.return_if_family_membership_lost())
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.scenes, [])

    def test_failed_return_save_leaves_context_and_stock_then_allows_retry(self):
        self.enter()
        self.revoke()
        before, stock = self.store.path.read_bytes(), self.stock()
        old = deepcopy(self.store.state.travel)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('isolated exit write failure')):
            self.assertEqual(self.instances.return_if_family_membership_lost(), [])
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.store.state.travel, old)
        self.assertEqual(self.stock(), stock)
        self.assertTrue(all(prepare for _, prepare, _ in self.scenes))
        self.assertEqual(self.instances.return_if_family_membership_lost(), [b'isolated-scene'])
        self.assertIsNone(self.store.state.travel['instance'])

    def test_timed_out_exit_rolls_back_then_retries_without_spending_inventory(self):
        self.enter()
        self.revoke()
        before = self.stock()
        self.assertEqual(self.instances.return_if_family_membership_lost(), [b'isolated-scene'])
        first = self.store.state.travel['pending']['token']
        self.tick += 61
        self.assertEqual(self.travel.poll_replies(), [b'isolated-scene'])
        self.assertEqual(self.store.state.travel['instance']['id'], self.land)
        self.assertEqual(self.store.state.travel['history'][first], 'refunded')
        self.assertEqual(self.instances.return_if_family_membership_lost(), [b'isolated-scene'])
        self.assertNotEqual(self.store.state.travel['pending']['token'], first)
        self.assertTrue(self.travel.loaded(self.origin['map_id'], 'world-loaded'))
        self.assertEqual(self.stock(), before)

    def test_loss_of_owned_land_also_returns_the_former_owner(self):
        self.enter(land=self.home)
        world = auction.world_state(self.store)
        world['formal_unions'] = []
        del world['lots'][str(self.home)]
        saves._replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(world))
        self.assertEqual(self.instances.return_if_family_membership_lost(), [b'isolated-scene'])
        self.assertIsNone(self.store.state.travel['instance'])
        self.assertEqual(self.store.state.travel['pending']['target'], self.origin)


if __name__ == '__main__':
    unittest.main()

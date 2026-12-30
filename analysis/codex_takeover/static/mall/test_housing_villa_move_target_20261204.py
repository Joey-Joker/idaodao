"""共建场景中按主家具所在土地移动，不依赖进场土地。"""
from copy import deepcopy
from dataclasses import replace
import unittest
from unittest.mock import patch

import housing_villa_auction as auction
import housing_villa_placement as placement
import native_purchase_store as saves
from housing_placement_protocol import VILLA_CREATE, VILLA_RECYCLE, pack_create_entity
from static.mall import test_housing_villa_cross_merge as fixtures


class VillaMoveTargetTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaCrossMergeTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.store, self.owner = self.base.store, self.base.owner

    def inventory(self):
        return [(deepcopy(source.state.furniture), deepcopy(source.state.items),
                 deepcopy(source.state.wallets), source.state.next_guid)
                for source in (self.store, self.owner)]

    def test_neighbor_parent_moves_from_home_with_children_observer_reload_and_replay(self):
        child = replace(self.base.remote, rid=self.base.remote.rid+100, parent=self.base.remote.rid,
                        position=(self.base.remote.position[0]+100, *self.base.remote.position[1:]))
        draft = deepcopy(self.owner.state)
        draft.villa_furniture['entities'].append(pack_create_entity(child).hex())
        self.owner._commit(draft)
        self.base.housing.villa.loaded(None)
        self.assertEqual(self.base.housing.villa.poll(self.base.fixture.travel), [])
        self.assertTrue(self.base.housing.villa.poll(self.base.fixture.travel))
        _, observer, travel = self.base.fixture.owner_view()
        before = self.store.path.read_bytes()
        stock = self.inventory()
        moved = replace(self.base.remote, position=(self.base.remote.position[0]+200, *self.base.remote.position[1:]))
        packet = self.base.frame(rows=(moved,), merged=(), lands=((self.base.other, 7),))
        replies = self.base.submit(packet)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.inventory(), stock)
        fresh = saves.PurchaseStore(self.owner.path, self.owner.actor, self.owner.policies)
        rows = placement.entities(fresh.state.villa_furniture)
        self.assertEqual(rows[moved.rid].position, moved.position)
        self.assertEqual(rows[child.rid].position, (child.position[0]+200, *child.position[1:]))
        self.assertEqual(fresh.state.villa_furniture['version'], 8)
        self.assertEqual(self.base.housing.villa.entities[child.rid].position, rows[child.rid].position)
        self.assertEqual(observer.poll(travel), [*replies[1:3], placement.warehouse_snapshot(fresh.state)])
        self.assertEqual(observer.entities[child.rid].position, rows[child.rid].position)
        self.assertEqual(observer.poll(travel), [])
        saved = self.base.snapshot()
        self.assertEqual(self.base.submit(packet), [replies[0]])
        self.assertEqual(self.base.snapshot(), saved)
        self.assertEqual(observer.poll(travel), [])

    def test_own_visible_land_moves_while_visiting_partner(self):
        draft = deepcopy(self.store.state)
        draft.travel['instance']['id'] = self.base.other
        self.store._commit(draft)
        self.base.housing.villa.loaded(None)
        self.assertEqual(self.base.housing.villa.poll(self.base.fixture.travel), [])
        self.assertTrue(self.base.housing.villa.poll(self.base.fixture.travel))
        before = self.owner.path.read_bytes()
        stock = self.inventory()
        moved = replace(self.base.local, position=(self.base.local.position[0]+200, *self.base.local.position[1:]))
        self.base.submit(self.base.frame(rows=(moved,), merged=(), lands=((self.base.home, 2),)))
        self.assertEqual(self.owner.path.read_bytes(), before)
        self.assertEqual(self.inventory(), stock)
        fresh = saves.PurchaseStore(self.store.path, self.store.actor, self.store.policies)
        self.assertEqual(placement.entities(fresh.state.villa_furniture)[moved.rid].position, moved.position)
        self.assertEqual(fresh.state.villa_furniture['version'], 3)

    def test_neighbor_move_and_home_merge_commit_together_after_failed_write(self):
        moved = replace(self.base.remote, position=(self.base.remote.position[0]+100, *self.base.remote.position[1:]))
        merged = ((self.base.local.rid, self.base.local.template, 0., 0., 1., 0.),)
        packet = self.base.frame(rows=(moved,), merged=merged)
        before = self.base.snapshot()
        stock = self.inventory()
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('isolated neighbor move failure')):
            self.base.submit(packet, auction.SAVE_FAILED)
        self.assertEqual(self.base.snapshot(), before)
        replies = self.base.submit(packet)
        self.assertEqual(self.inventory(), stock)
        for source, version in ((self.store, 3), (self.owner, 8)):
            fresh = saves.PurchaseStore(source.path, source.actor, source.policies)
            self.assertEqual(fresh.state.villa_furniture, source.state.villa_furniture)
            self.assertEqual(fresh.state.villa_furniture['version'], version)
        self.assertEqual(placement.entities(self.owner.state.villa_furniture)[moved.rid].position, moved.position)
        self.assertEqual(self.store.state.villa_furniture['merged'], [list(merged[0])])
        saved = self.base.snapshot()
        self.assertEqual(self.base.submit(packet), [replies[0]])
        self.assertEqual(self.base.snapshot(), saved)

    def test_stale_ambiguous_and_wrong_land_moves_preserve_all_saves(self):
        before = self.base.snapshot()
        for rows, lands, error in (
            ((self.base.remote,), ((self.base.other, 6),), placement.VERSION_MISMATCH),
            ((self.base.remote,), ((self.base.home, 2),), placement.ENTITY_NOT_FOUND),
            ((self.base.local, self.base.remote), ((self.base.home, 2), (self.base.other, 7)), placement.ENTITY_NOT_FOUND),
        ):
            self.base.submit(self.base.frame(rows=rows, lands=lands, merged=()), error)
            self.assertEqual(self.base.snapshot(), before)

    def test_neighbor_target_keeps_material_edit_and_formal_membership_permissions(self):
        before = self.base.snapshot()
        for mid, rows in ((VILLA_CREATE, (replace(self.base.remote, rid=self.base.remote.rid+100),)),
                          (VILLA_RECYCLE, (self.base.remote.rid,))):
            self.base.submit(self.base.frame(mid, rows=rows, merged=(), lands=((self.base.other, 7),)),
                             placement.VERSION_MISMATCH)
            self.assertEqual(self.base.snapshot(), before)
        packet = self.base.frame(rows=(self.base.remote,), merged=(), lands=((self.base.other, 7),))
        world = auction.world_state(self.store)
        world['formal_unions'] = []
        saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE, auction.encode_world(world))
        self.base.submit(packet, placement.VERSION_MISMATCH)
        self.assertEqual(self.base.snapshot(), before)


if __name__ == '__main__':
    unittest.main()

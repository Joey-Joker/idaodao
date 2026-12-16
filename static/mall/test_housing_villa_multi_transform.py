"""临时存档验证共建整组旋转、跨地块映射和独立测高，不改正式角色档。"""
from copy import deepcopy
from dataclasses import replace
from math import sqrt
import unittest
from unittest.mock import patch

import housing_villa_auction as auction
import housing_villa_catalog as catalog
import housing_villa_placement as placement
import native_purchase_store as saves
from housing_placement_protocol import pack_create_entity
from role_appearance_store import store_path
from static.mall import test_housing_villa_multi_apply as fixtures


class VillaMultiTransformTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaMultiApplyTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.store, self.owner = self.base.store, self.base.owner
        self.housing = self.base.housing
        self.fixture = self.base.base.fixture
        self.home, self.other = self.base.base.home, self.base.base.other
        self.heights = {self.home: 50117.375, self.other: 50000.}

    def measure(self, heights):
        villa = self.housing.villa
        villa.loaded(None)
        self.fixture.terrain.take.return_value = {'points': [
            dict(key=str(land), ok=True, physical_z=height) for land, height in heights.items()]}
        self.assertEqual(villa.poll(self.fixture.travel), [])
        packets = villa.poll(self.fixture.travel)
        self.assertTrue(packets)
        self.assertEqual(villa.surfaces, heights)
        return packets

    def saved(self):
        self.measure(self.heights)
        record = self.base.save()
        self.assertEqual(record['surfaces'], {str(land): value for land, value in self.heights.items()})
        return record

    def test_group_measurements_are_saved_and_cleared_on_scene_change(self):
        before = self.store.path.read_bytes(), self.owner.path.read_bytes()
        self.measure(self.heights)
        points = self.fixture.terrain.request.call_args.args[3]
        from housing_villa_shared_water import eligible
        public = eligible(auction.world_state(self.store), self.store.actor)
        self.assertEqual({point['key'] for point in points}, {str(land) for land in (self.home, self.other, *public)})
        self.assertEqual((self.store.path.read_bytes(), self.owner.path.read_bytes()), before)
        record = self.base.save()
        self.assertEqual(record['surfaces'], {str(land): value for land, value in self.heights.items()})
        fresh = saves.PurchaseStore(self.store.path, self.store.actor, self.store.policies)
        self.assertEqual(fresh.state.villa_schemes['slots']['0'], record)
        self.housing.villa.loaded(None)
        self.assertEqual(self.housing.villa.surfaces, {})
        self.assertIsNone(self.housing.villa.surface_z)

    def test_partner_measurement_failure_does_not_block_home_or_invent_height(self):
        self.measure({self.home: self.heights[self.home]})
        record = self.base.save()
        self.assertEqual(record['surfaces'], {str(self.home): self.heights[self.home]})
        before = self.store.path.read_bytes(), self.owner.path.read_bytes()
        self.base.submit(self.base.command(rotation=2), auction.SAVE_FAILED)
        self.assertEqual((self.store.path.read_bytes(), self.owner.path.read_bytes()), before)

    def test_half_turn_rotates_the_whole_group_and_keeps_each_owners_inventory(self):
        record = self.saved()
        inventories = [(deepcopy(s.state.items), deepcopy(s.state.furniture), deepcopy(s.state.wallets))
                       for s in (self.store, self.owner)]
        command = self.base.command(rotation=2)
        packets = self.base.submit(command)
        home, = placement.entities(self.store.state.villa_furniture).values()
        other, = placement.entities(self.owner.state.villa_furniture).values()
        self.assertEqual(home.position, (86400., 316800., 50234.75))
        self.assertEqual(other.position, (85800., 297400., 50000.))
        self.assertEqual((home.parent, other.parent), (self.home, self.other))
        self.assertEqual((home.rotation, other.rotation), ((0., 0., -1., 0.),)*2)
        self.assertEqual([(s.state.items, s.state.furniture, s.state.wallets)
                          for s in (self.store, self.owner)], inventories)
        self.assertEqual(self.store.state.villa_schemes['slots']['0'], record)
        before = self.store.path.read_bytes(), self.owner.path.read_bytes()
        self.assertEqual(self.base.submit(command), [packets[0]])
        self.assertEqual((self.store.path.read_bytes(), self.owner.path.read_bytes()), before)
        for source in (self.store, self.owner):
            fresh = saves.PurchaseStore(source.path, source.actor, source.policies)
            self.assertEqual(fresh.state.villa_furniture, source.state.villa_furniture)

    def test_half_turn_settles_different_furniture_from_each_targets_own_stock(self):
        for source, template, stock in ((self.store, 3021, {3021: 0, 3022: 1}),
                                         (self.owner, 3022, {3021: 1, 3022: 0})):
            draft = deepcopy(source.state)
            row, = placement.entities(draft.villa_furniture).values()
            draft.villa_furniture['entities'] = [pack_create_entity(replace(row, template=template)).hex()]
            draft.furniture = stock
            source._commit(draft)
        self.saved()
        possessions = [(deepcopy(source.state.items), deepcopy(source.state.wallets))
                       for source in (self.store, self.owner)]
        command = self.base.command(rotation=2)
        packets = self.base.submit(command)
        for source, template, stock in ((self.store, 3022, {3021: 1, 3022: 0}),
                                         (self.owner, 3021, {3021: 0, 3022: 1})):
            row, = placement.entities(source.state.villa_furniture).values()
            self.assertEqual(row.template, template)
            self.assertEqual(source.state.furniture, stock)
            fresh = saves.PurchaseStore(source.path, source.actor, source.policies)
            self.assertEqual(fresh.state.villa_furniture, source.state.villa_furniture)
            self.assertEqual(fresh.state.furniture, stock)
        self.assertEqual([(source.state.items, source.state.wallets)
                          for source in (self.store, self.owner)], possessions)
        before = self.store.path.read_bytes(), self.owner.path.read_bytes()
        self.assertEqual(self.base.submit(command), [packets[0]])
        self.assertEqual((self.store.path.read_bytes(), self.owner.path.read_bytes()), before)

    def test_half_turn_shortage_does_not_borrow_from_another_member_or_partially_commit(self):
        for source, template, stock in ((self.store, 3021, {3021: 9, 3022: 1}),
                                         (self.owner, 3022, {3021: 0, 3022: 0})):
            draft = deepcopy(source.state)
            row, = placement.entities(draft.villa_furniture).values()
            draft.villa_furniture['entities'] = [pack_create_entity(replace(row, template=template)).hex()]
            draft.furniture = stock
            source._commit(draft)
        self.saved()
        before = self.store.path.read_bytes(), self.owner.path.read_bytes()
        with patch('native_purchase_store.commit_family_saves') as commit:
            packets = self.base.submit(self.base.command(rotation=2), auction.SAVE_FAILED)
            commit.assert_not_called()
        self.assertIn('所需家具不足'.encode(), packets[1])
        self.assertEqual((self.store.path.read_bytes(), self.owner.path.read_bytes()), before)
        for source in (self.store, self.owner):
            fresh = saves.PurchaseStore(source.path, source.actor, source.policies)
            self.assertEqual(fresh.state.furniture, source.state.furniture)
            self.assertEqual(fresh.state.villa_furniture, source.state.villa_furniture)

    def check_cross_rotation(self, rotation):
        record = self.saved()
        slots = (6, 8) if rotation % 2 == 0 else (4, 5)
        targets = [next(land for land, (grand, _, tid) in catalog.local_lands().items()
                        if grand == 0 and int(catalog.lands()[tid]['iSlotID']) == slot) for slot in slots]
        world = auction.world_state(self.store)
        lot = world['lots'][str(self.home)]
        world['lots'] = {key: value for key, value in world['lots'].items()
                         if value[0] not in (self.store.actor, self.owner.actor)}
        for land, source in zip(targets, (self.owner, self.store)):
            world['lots'][str(land)] = [source.actor, *lot[1:]]
        saves._replace_purchase_bytes(self.store.path.parent / auction.WORLD_FILE, auction.encode_world(world))
        centers = {}
        for land, source in zip(targets, (self.owner, self.store)):
            attr = catalog.lands()[catalog.local_lands()[land][2]]
            x, y = (int(attr['iPosX'])+int(attr['iLengthX'])/2,
                    int(attr['iPosY'])+int(attr['iLengthY'])/2)
            centers[land] = (x, y)
            draft = deepcopy(source.state)
            row, = placement.entities(draft.villa_furniture).values()
            row = replace(row, parent=land, position=(x, y, 61000.))
            draft.villa_furniture = dict(land=land, version=10,
                entities=[pack_create_entity(row).hex()], receipts={})
            if source is self.store:
                draft.travel['instance']['id'] = land
            source._commit(draft)
        heights = {targets[0]: 61000., targets[1]: 62000.}
        self.measure(heights)
        inventories = [(deepcopy(s.state.items), deepcopy(s.state.furniture)) for s in (self.store, self.owner)]
        # 保存顺序是原下地块、原上地块；期望映射由原矩形方向独立给出。
        mapped = [targets[1], targets[0]] if rotation in (0, 3) else targets
        expected_delta = ((600., 200.), (200., -600.), (-600., -200.), (-200., 600.))[rotation]
        half = sqrt(.5)
        quaternion = ((0., 0., 0., 1.), (0., 0., -half, half),
                      (0., 0., -1., 0.), (0., 0., -half, -half))[rotation]
        command = self.base.command(lands=tuple(reversed(targets)), rotation=rotation)
        packets = self.base.submit(command)
        for index, land in enumerate(mapped):
            source = self.owner if land == targets[0] else self.store
            row, = placement.entities(source.state.villa_furniture).values()
            x, y = centers[land]
            z = heights[land]+117.375 if index == 0 else heights[land]
            if index == 1:
                x += expected_delta[0]
                y += expected_delta[1]
            self.assertEqual(row.position, (x, y, z))
            self.assertEqual(row.parent, land)
            for actual, expected in zip(row.rotation, quaternion):
                self.assertAlmostEqual(actual, expected)
            self.assertEqual(source.state.villa_furniture['version'], 11)
        self.assertEqual([(s.state.items, s.state.furniture) for s in (self.store, self.owner)], inventories)
        self.assertEqual(self.store.state.villa_schemes['slots']['0'], record)
        self.assertEqual(self.base.submit(command), [packets[0]])
        self.housing.villa.surfaces[targets[0]] += 50.
        self.base.submit(command)
        self.assertEqual(self.owner.state.villa_furniture['version'], 12)
        self.assertEqual(self.store.state.villa_furniture['version'], 12)

    def test_cross_group_south(self):
        self.check_cross_rotation(0)

    def test_cross_group_west(self):
        self.check_cross_rotation(1)

    def test_cross_group_north(self):
        self.check_cross_rotation(2)

    def test_cross_group_east(self):
        self.check_cross_rotation(3)

    def test_missing_height_wrong_shape_and_overflow_leave_both_saves_untouched(self):
        self.saved()
        command = self.base.command(rotation=2)
        self.housing.villa.surfaces.pop(self.other)
        before = self.store.path.read_bytes(), self.owner.path.read_bytes()
        self.base.submit(command, auction.SAVE_FAILED)
        self.assertEqual((self.store.path.read_bytes(), self.owner.path.read_bytes()), before)
        self.housing.villa.surfaces[self.other] = self.heights[self.other]
        self.base.submit(self.base.command(rotation=1), auction.SAVE_FAILED)
        self.assertEqual((self.store.path.read_bytes(), self.owner.path.read_bytes()), before)
        self.housing.villa.surfaces[self.other] = -3.4028234663852886e38
        self.housing.villa.surface_z = 3.4028234663852886e38
        with patch.object(saves, 'commit_family_saves') as commit:
            # 来源地表高度也置于相反极值，差值会在打包float32时溢出。
            draft = deepcopy(self.store.state)
            draft.villa_schemes['slots']['0']['surfaces'][str(self.home)] = 3.4028234663852886e38
            self.store._commit(draft)
            before = self.store.path.read_bytes(), self.owner.path.read_bytes()
            self.base.submit(command, auction.SAVE_FAILED)
            commit.assert_not_called()
        self.assertEqual((self.store.path.read_bytes(), self.owner.path.read_bytes()), before)

    def test_rotated_bag_child_preserves_parent_binding_and_fengshui(self):
        for source in (self.owner, self.store):
            draft = deepcopy(source.state)
            parent, = placement.entities(draft.villa_furniture).values()
            child = replace(parent, rid=parent.rid+5, template=151, parent=parent.rid,
                            fengshui=70, position=(parent.position[0]+100, *parent.position[1:]))
            draft.villa_furniture['entities'].append(pack_create_entity(child).hex())
            draft.villa_furniture['bag_sources'] = {str(child.rid): [183001, 1, 70]}
            source._commit(draft)
        self.saved()
        self.base.submit(self.base.command(rotation=2))
        for source in (self.owner, self.store):
            parent, child = placement.entities(source.state.villa_furniture).values()
            self.assertEqual(child.parent, parent.rid)
            self.assertEqual(child.position, (parent.position[0]-100, *parent.position[1:]))
            self.assertEqual(source.state.villa_furniture['bag_sources'], {str(child.rid): [183001, 1, 70]})

    def check_large_group(self, source_slots, target_slots, rotation, mapped_slots, target_grand=0):
        def plots(slots, grand):
            return [next(land for land, (g, _, tid) in catalog.local_lands().items()
                         if g == grand and int(catalog.lands()[tid]['iSlotID']) == slot) for slot in slots]

        source_lands, target_lands = plots(source_slots, 0), plots(target_slots, target_grand)
        mapped_lands = plots(mapped_slots, target_grand)
        stores = [self.store, self.owner]+[saves.PurchaseStore(
            store_path(self.store.path.parent, self.owner.actor+i), self.owner.actor+i, {},
            wall_clock=self.store.wall_clock) for i in range(1, len(source_slots)-1)]
        actors = [source.actor for source in stores]
        world = auction.world_state(self.store)
        lot = world['lots'][str(self.home)]
        world['lots'] = {key: value for key, value in world['lots'].items() if value[0] not in actors}
        world['formal_unions'] = [dict(members=actors, created=self.fixture.now)]

        def move_group(lands, heights):
            world['lots'] = {key: value for key, value in world['lots'].items() if value[0] not in actors}
            for index, (land, source) in enumerate(zip(lands, stores)):
                world['lots'][str(land)] = [source.actor, *lot[1:]]
                attr = catalog.lands()[catalog.local_lands()[land][2]]
                x, y = (int(attr['iPosX'])+int(attr['iLengthX'])/2,
                        int(attr['iPosY'])+int(attr['iLengthY'])/2)
                row = replace(self.fixture.entity, rid=self.fixture.entity.rid+index*8,
                    parent=land, position=(x+100*(index+1), y+200, heights[land]+10+index))
                draft = deepcopy(source.state)
                draft.furniture = {3021: 4}
                draft.villa_furniture = dict(land=land, version=10+index,
                    entities=[pack_create_entity(row).hex()], receipts={})
                if source is self.store:
                    draft.travel['instance']['id'] = land
                source._commit(draft)
            saves._replace_purchase_bytes(self.store.path.parent / auction.WORLD_FILE, auction.encode_world(world))
            self.measure(heights)

        source_heights = {land: 40000.+index*100 for index, land in enumerate(source_lands)}
        move_group(source_lands, source_heights)
        self.base.base.submit(self.base.base.command(lands=source_lands))
        record = deepcopy(self.store.state.villa_schemes['slots']['0'])
        self.assertEqual(record['surfaces'], {str(land): h for land, h in source_heights.items()})
        target_heights = {land: 60000.+index*200 for index, land in enumerate(target_lands)}
        move_group(target_lands, target_heights)
        inventories = [(deepcopy(s.state.items), deepcopy(s.state.furniture)) for s in stores]
        command = self.base.command(lands=tuple(reversed(target_lands)), rotation=rotation)
        packets = self.base.submit(command)
        for index, land in enumerate(mapped_lands):
            source = stores[target_lands.index(land)]
            current, = placement.entities(source.state.villa_furniture).values()
            attr = catalog.lands()[catalog.local_lands()[land][2]]
            x, y = (int(attr['iPosX'])+int(attr['iLengthX'])/2,
                    int(attr['iPosY'])+int(attr['iLengthY'])/2)
            dx, dy = (100*(index+1), 200) if rotation == 0 else (200, -100*(index+1))
            self.assertEqual(current.position, (x+dx, y+dy, target_heights[land]+10+index))
            self.assertEqual(current.parent, land)
            self.assertEqual(source.state.villa_furniture['version'], 11+target_lands.index(land))
            fresh = saves.PurchaseStore(source.path, source.actor, source.policies)
            self.assertEqual(fresh.state.villa_furniture, source.state.villa_furniture)
        self.assertEqual([(s.state.items, s.state.furniture) for s in stores], inventories)
        self.assertEqual(self.base.submit(command), [packets[0]])

    def test_three_owner_corner_rotates_and_maps_as_one_shape(self):
        self.check_large_group((6, 7, 8), (23, 24, 26), 1, (24, 26, 23))

    def test_four_owner_square_rotates_across_groups(self):
        self.check_large_group((6, 7, 8, 9), (23, 24, 25, 26), 1, (24, 26, 23, 25))

    def test_five_owner_group_maps_to_another_ward_with_each_measured_height(self):
        self.check_large_group((6, 7, 8, 9, 10), (6, 7, 8, 9, 10), 0, (6, 7, 8, 9, 10), 1)


if __name__ == '__main__':
    unittest.main()

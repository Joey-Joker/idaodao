"""共建互访使用土地所有者布局，隔离存档验证进场和地形回包。"""
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import housing_villa_auction as auction
import housing_villa_catalog as catalog
import housing_villa_placement as placement
import housing_villa_scene as scene
import native_purchase_store as saves
from housing_placement_protocol import (EntityCreate, MOVE_ROW, VILLA_CREATE, VILLA_ENTER, VILLA_MOVE,
                                        VILLA_RECYCLE, pack_create_entity)
from native_purchase_store import PurchaseStore, _replace_purchase_bytes
from role_appearance_store import store_path
from static.mall.test_housing_placement_protocol import native_decode, request
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM


class VillaSceneTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.now = 1795840000
        self.actor, self.owner = 0x10000034fa031, 0x10000034fa032
        self.store = PurchaseStore(store_path(self.root, self.actor), self.actor, {},
            initial_powers={0: [100, 100], 1: [100, 100]}, wall_clock=lambda: self.now)
        self.owner_store = PurchaseStore(store_path(self.root, self.owner), self.owner, {}, wall_clock=lambda: self.now)
        lands = list(catalog.local_lands())
        self.home, self.land = lands[0], lands[2]
        state = auction.world_state(self.store, open_today=True)
        begin = self.now + catalog.bid_terms()['iShowTime']*60
        end = begin + catalog.bid_terms()['iFreeBidTime']*60
        for land, actor in ((self.home, self.actor), (self.land, self.owner)):
            state['lots'][str(land)] = [actor, 500_000, begin, end, True]
        state['formal_unions'] = [dict(members=[self.actor, self.owner], created=self.now)]
        _replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(state))
        self.entity = EntityCreate(0x70000000000000a1, 3021, self.land, (86400., 297600., 50117.375),
            (0., 0., 0., 1.), 0, 10, 0, 0, 0, bytes(4))
        draft = deepcopy(self.owner_store.state)
        draft.furniture = {3021: 2}
        draft.villa_furniture = dict(land=self.land, version=7, entities=[pack_create_entity(self.entity).hex()], receipts={})
        self.owner_store._commit(draft)
        self.origin = dict(map_id=10010, x=165600, y=66883, z=300, layer=0, direction=0.)
        self.target = dict(self.origin, map_id=catalog.MAP, x=86400, y=297600, z=50117)
        draft = deepcopy(self.store.state)
        draft.furniture = {3021: 3}
        draft.travel.update(location=self.origin, instance=dict(id=self.land, plane_id=catalog.PLANE,
            map_id=catalog.MAP, origin=self.origin, location=self.target, created=self.now, phase='active',
            session='villa-visit-test', hp={}, dead=[], casts=[]))
        self.store._commit(draft)
        self.housing = SimpleNamespace(store=self.store, nonce='villa-visit-test', emit=lambda *args, **kwargs: None)
        self.villa = scene.VillaScene(self.housing)
        self.terrain = SimpleNamespace(
            player_sample=Mock(return_value={'position': (86400, 297600, 50117)}),
            request=Mock(return_value='villa-terrain-request'),
            take=Mock(return_value={'points': [dict(key=str(self.land), ok=True, physical_z=50117.375)]}))
        self.travel = SimpleNamespace(scene='loaded-villa', terrain=self.terrain,
            current_location=lambda: self.origin, change_instance=Mock(return_value=[b'changed']))

    def enter(self, land):
        return self.villa.enter(request(VILLA_ENTER, struct.pack('>QI', land, 0), actor=self.actor), self.travel)

    def edit(self, housing=None, *, mid=VILLA_MOVE, version=7, entity=None, operation=7):
        housing = self.housing if housing is None else housing
        entity = replace(self.entity, position=(86800., 298000., 50117.375)) if entity is None else entity
        body = struct.pack('>ii', operation, 1)
        if mid == VILLA_MOVE:
            body += MOVE_ROW.pack(entity.rid, *entity.position, *entity.rotation, entity.parent,
                entity.mask, entity.scale, entity.attach_index, entity.mirror, entity.color)
        elif mid == VILLA_CREATE:
            body += pack_create_entity(entity) + struct.pack('>BHBH', 2, entity.template, 0, 1)
        else:
            body += struct.pack('>Q', entity.rid)
        body += bytes(6 if mid == VILLA_CREATE else 4) + struct.pack('>BQi', 1, self.land, version)
        self.assertEqual(native_decode(mid, body), (0, len(body)))
        return placement.edit_land(housing, mid, request(mid, body, actor=housing.store.actor))

    def owner_view(self, *, land=None):
        land = self.land if land is None else land
        draft = deepcopy(self.owner_store.state)
        draft.travel = deepcopy(self.store.state.travel)
        draft.travel['instance']['session'] = 'villa-owner-test'
        draft.travel['instance']['id'] = land
        self.owner_store._commit(draft)
        housing = SimpleNamespace(store=self.owner_store, nonce='villa-owner-test', emit=self.housing.emit)
        villa = scene.VillaScene(housing)
        terrain = SimpleNamespace(player_sample=self.terrain.player_sample, request=self.terrain.request,
            take=Mock(return_value={'points': [dict(key=str(land), ok=True, physical_z=50117.375)]}))
        travel = SimpleNamespace(scene='loaded-owner-villa', terrain=terrain)
        self.assertEqual(villa.poll(travel), [])
        self.assertTrue(villa.poll(travel))
        return housing, villa, travel

    def assert_edit_success(self, packets, version):
        self.assertEqual(struct.unpack_from('>ii', packets[0], 12), (7, 0))
        self.assertEqual(struct.unpack_from('>BQi', packets[0], len(packets[0])-13), (1, self.land, version))
        for packet in packets:
            mid = int.from_bytes(packet[4:8], 'big')
            self.assertEqual(native_decode(mid, packet[12:]), (0, len(packet)-12), hex(mid))

    def assert_scene_cleared(self, packets, rids):
        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in packets], [0x7212, 0x72F6, 0x7304])
        self.assertEqual(native_decode(0x7212, packets[0][12:]), (0, len(packets[0])-12))
        count, = struct.unpack_from('>i', packets[0], 12)
        removed = struct.unpack_from(f'>{count}Q', packets[0], 16)
        self.assertEqual(set(removed), rids)
        self.assertLess(removed.index(self.entity.rid), removed.index(placement.floor_rid(self.land)))
        cpu = CPU(packets[1][12:])
        cpu.reg.update(rdx=0x72F6, r8=STREAM)
        self.assertEqual(cpu.run(0x3bac610), (0, len(packets[1])-12))
        self.assertEqual(struct.unpack_from('>i', packets[1], 24)[0], 0)

    def test_confirmed_partner_can_enter_the_land_using_normal_travel(self):
        draft = deepcopy(self.store.state)
        draft.travel['instance'] = None
        self.store._commit(draft)
        before = self.store.path.read_bytes()
        tid = catalog.local_lands()[self.land][2]
        transfer = int(catalog.lands()[tid]['iTransferId'])
        with (patch('native_travel_catalog.tables', return_value=(None, {transfer: {'target': True}})),
              patch('native_travel_catalog.transfer_location', return_value=self.target)):
            self.assertEqual(self.enter(self.land), [b'changed'])
        target, context, token, acknowledgements = self.travel.change_instance.call_args.args
        self.assertEqual(target, self.target)
        self.assertEqual((context['id'], context['plane_id'], context['phase']), (self.land, catalog.PLANE, 'loading'))
        self.assertEqual(struct.unpack_from('>i', acknowledgements[0], 12)[0], 0)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(len(token), 64)

    def test_partner_scene_uses_owner_entities_and_keeps_visitors_warehouse(self):
        visitor_before, owner_before = self.store.path.read_bytes(), self.owner_store.path.read_bytes()
        self.assertEqual(self.villa.poll(self.travel), [])
        packets = self.villa.poll(self.travel)
        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in packets],
                         [0x72F6, 0x71B6, 0x7211, 0x72C0, 0x7304])
        for packet in packets:
            mid = int.from_bytes(packet[4:8], 'big')
            if mid in (0x72F6, 0x72C0):
                cpu = CPU(packet[12:])
                cpu.reg.update(rdx=mid, r8=STREAM, r9=1)
                result = cpu.run(0x3bac610)
            else:
                result = native_decode(mid, packet[12:])
            self.assertEqual(result, (0, len(packet)-12), hex(mid))
        self.assertEqual(struct.unpack_from('>Q', packets[0], 40)[0], self.owner)
        self.assertEqual(struct.unpack_from('>QQi', packets[1], 12), (self.land, self.owner, 7))
        self.assertEqual(packets[2], placement.scene_snapshot(self.owner_store.state.villa_furniture,
                         50117.375, land=self.land, union_surface=True)[0])
        cpu = CPU(packets[2][12:])
        cpu.reg.update(rdx=0x7211, r8=STREAM, r9=1)
        self.assertEqual(cpu.run(0x3bba900), (0, len(packets[2])-12))
        self.assertEqual(cpu.read(OUTPUT, 4), 2)
        self.assertIn(struct.pack('>Q', placement.floor_rid(self.land)), packets[2])
        self.assertEqual(packets[3], placement.warehouse_snapshot(self.store.state))
        self.assertEqual(self.villa.surface_z, 50117.375)
        self.assertEqual(self.store.path.read_bytes(), visitor_before)
        self.assertEqual(self.owner_store.path.read_bytes(), owner_before)
        self.assertEqual(self.villa.poll(self.travel), [])

    def test_leaving_formal_union_revokes_partner_entry_and_pending_scene_snapshot(self):
        self.assertEqual(self.villa.poll(self.travel), [])
        self.assertIsNotNone(self.villa.pending)
        state = auction.world_state(self.store)
        state['formal_unions'] = []
        state['pre_unions'] = [dict(members=[self.actor, self.owner], created=self.now)]
        _replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(state))
        self.assertEqual(scene.visitable(self.store), {self.home: self.actor})
        self.assertEqual(self.villa.poll(self.travel), [])
        self.assertIsNone(self.villa.pending)
        self.assertIsNone(self.villa.ready)
        self.assertIsNone(self.villa.surface_z)
        self.assertNotIn(self.villa, scene._views)
        self.terrain.take.assert_not_called()
        packet, = self.enter(self.land)
        self.assertEqual(struct.unpack_from('>i', packet, 12)[0], auction.LAND_NOT_FOUND)
        self.travel.change_instance.assert_not_called()

    def test_loaded_neighbor_receives_owner_edits_while_standing_on_own_land(self):
        owner_housing, _, _ = self.owner_view()
        draft = deepcopy(self.store.state)
        draft.travel['instance']['id'] = self.home
        self.store._commit(draft)
        self.terrain.take.return_value = {'points': [
            dict(key=str(self.home), ok=True, physical_z=50100.),
            dict(key=str(self.land), ok=True, physical_z=50117.375)]}
        self.assertEqual(self.villa.poll(self.travel), [])
        snapshot = self.villa.poll(self.travel)
        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in snapshot],
                         [0x72F6, 0x71B6, 0x7211, 0x71B6, 0x7211, 0x72C0, 0x7304])
        self.assertEqual(self.villa.ready[0], self.home)
        packets = self.edit(owner_housing)
        self.assert_edit_success(packets, 8)
        self.assertEqual(self.villa.poll(self.travel),
                         [*packets[1:3], placement.warehouse_snapshot(self.store.state)])
        self.assertEqual(self.villa.poll(self.travel), [])

    def test_unmeasured_neighbor_does_not_require_its_save_or_receive_updates(self):
        draft = deepcopy(self.store.state)
        draft.travel['instance']['id'] = self.home
        self.store._commit(draft)
        self.owner_store.path.unlink()
        self.terrain.take.return_value = {'points': [
            dict(key=str(self.home), ok=True, physical_z=50100.),
            dict(key=str(self.land), ok=False, physical_z=None)]}
        self.assertEqual(self.villa.poll(self.travel), [])
        packets = self.villa.poll(self.travel)
        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in packets],
                         [0x72F6, 0x71B6, 0x7211, 0x72C0, 0x7304])
        self.assertEqual(scene.edit_observers(self.housing, self.land, {self.actor, self.owner}), [])
        self.assertFalse(self.owner_store.path.exists())

    def test_revoked_neighbor_cannot_be_sent_from_pending_terrain_result(self):
        draft = deepcopy(self.store.state)
        draft.travel['instance']['id'] = self.home
        self.store._commit(draft)
        self.terrain.take.return_value = {'points': [
            dict(key=str(self.home), ok=True, physical_z=50100.),
            dict(key=str(self.land), ok=True, physical_z=50117.375)]}
        self.assertEqual(self.villa.poll(self.travel), [])
        world = auction.world_state(self.store)
        world['formal_unions'] = []
        _replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(world))
        packets = self.villa.poll(self.travel)
        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in packets],
                         [0x72F6, 0x71B6, 0x7211, 0x72C0, 0x7304])
        self.assertEqual(struct.unpack_from('>i', packets[0], 24)[0], 1)
        self.assertEqual(set(self.villa.surfaces), {self.home})

    def test_neighbor_revocation_discards_queued_edits_while_home_remains_accessible(self):
        owner_housing, _, _ = self.owner_view()
        draft = deepcopy(self.store.state)
        draft.travel['instance']['id'] = self.home
        self.store._commit(draft)
        self.terrain.take.return_value = {'points': [
            dict(key=str(self.home), ok=True, physical_z=50100.),
            dict(key=str(self.land), ok=True, physical_z=50117.375)]}
        self.villa.poll(self.travel)
        self.villa.poll(self.travel)
        self.edit(owner_housing)
        self.assertEqual(len(self.villa.edits), 2)
        world = auction.world_state(self.store)
        world['formal_unions'] = []
        _replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(world))
        self.assert_scene_cleared(self.villa.poll(self.travel),
            {self.entity.rid, placement.floor_rid(self.home), placement.floor_rid(self.land)})
        self.assertEqual(self.villa.edits, [])
        self.assertEqual(self.villa.owners, {})
        self.assertNotIn(self.villa, scene._views)
        self.assertEqual(self.villa.poll(self.travel), [])
        packets = self.villa.poll(self.travel)
        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in packets],
                         [0x72F6, 0x71B6, 0x7211, 0x72C0, 0x7304])

    def test_idle_partner_revocation_clears_subscription_and_rejoin_loads_latest_snapshot(self):
        owner_housing, owner_villa, owner_travel = self.owner_view()
        self.assertEqual(self.villa.poll(self.travel), [])
        self.assertTrue(self.villa.poll(self.travel))
        self.assertIn(self.villa, scene._views)
        self.assertEqual(self.villa.edits, [])
        before = self.store.path.read_bytes(), self.owner_store.path.read_bytes()
        state = auction.world_state(self.store)
        state['formal_unions'] = []
        _replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(state))
        self.assert_scene_cleared(self.villa.poll(self.travel),
                                 {self.entity.rid, placement.floor_rid(self.land)})
        self.assertIsNone(self.villa.ready)
        self.assertIsNone(self.villa.surface_z)
        self.assertIsNone(self.villa.pending)
        self.assertNotIn(self.villa, scene._views)
        self.assertEqual((self.store.path.read_bytes(), self.owner_store.path.read_bytes()), before)

        changed = self.edit(owner_housing)
        self.assert_edit_success(changed, 8)
        self.assertEqual(self.villa.edits, [])
        state = auction.world_state(self.store)
        state['formal_unions'] = [dict(members=[self.actor, self.owner], created=self.now)]
        _replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(state))
        self.assertEqual(self.villa.poll(self.travel), [])
        snapshot = self.villa.poll(self.travel)
        self.assertEqual(struct.unpack_from('>QQi', snapshot[1], 12), (self.land, self.owner, 8))
        self.assertEqual(snapshot[2], placement.scene_snapshot(self.owner_store.state.villa_furniture,
                         50117.375, land=self.land, union_surface=True)[0])
        self.assertIn(self.villa, scene._views)
        self.assertEqual(self.villa.poll(self.travel), [])

    def test_missing_owner_save_is_reported_instead_of_syncing_an_empty_layout(self):
        self.owner_store.path.unlink()
        self.assertEqual(self.villa.poll(self.travel), [])
        packet, = self.villa.poll(self.travel)
        self.assertNotIn(int.from_bytes(packet[4:8], 'big'), (0x72F6, 0x71B6, 0x7211))
        self.assertIn('共建地皮所有者存档缺失'.encode(), packet)
        self.assertIsNone(self.villa.surface_z)
        self.assertFalse(self.owner_store.path.exists())

    def test_partner_cannot_spend_either_warehouse_or_recycle_owner_furniture(self):
        body = struct.pack('>ii', 7, 1) + pack_create_entity(self.entity)
        body += struct.pack('>BHBH', 2, self.entity.template, 0, 1) + bytes(6)
        body += struct.pack('>BQi', 1, self.land, 7)
        before = self.store.path.read_bytes(), self.owner_store.path.read_bytes()
        packet, = placement.edit_land(self.housing, VILLA_CREATE, request(VILLA_CREATE, body, actor=self.actor))
        self.assertEqual(struct.unpack_from('>ii', packet, 12), (7, placement.NOT_LOADED))
        self.assertEqual((self.store.path.read_bytes(), self.owner_store.path.read_bytes()), before)
        packet, = self.edit(mid=VILLA_RECYCLE)
        self.assertEqual(struct.unpack_from('>ii', packet, 12), (7, placement.NOT_LOADED))
        self.assertEqual((self.store.path.read_bytes(), self.owner_store.path.read_bytes()), before)

    def test_partner_move_updates_persisted_owner_and_live_owner_without_spending_inventory(self):
        owner_housing, owner_villa, owner_travel = self.owner_view()
        visitor_before = self.store.path.read_bytes()
        owner_travel_before = deepcopy(self.owner_store.state.travel)
        packets = self.edit()
        self.assert_edit_success(packets, 8)
        self.assertEqual(self.store.path.read_bytes(), visitor_before)
        self.assertEqual(self.owner_store.state.travel, owner_travel_before)
        self.assertEqual(self.owner_store.state.furniture, {3021: 2})
        self.assertEqual(self.store.state.furniture, {3021: 3})
        self.assertEqual(self.store.state.villa_furniture, {})
        fresh = PurchaseStore(self.owner_store.path, self.owner, {}, wall_clock=lambda: self.now)
        self.assertEqual(fresh.state.villa_furniture, self.owner_store.state.villa_furniture)
        self.assertEqual(placement.entities(fresh.state.villa_furniture)[self.entity.rid].position,
                         (86800., 298000., 50117.375))
        self.assertEqual(owner_villa.poll(owner_travel), [*packets[1:3], placement.warehouse_snapshot(fresh.state)])
        self.assertEqual(owner_villa.poll(owner_travel), [])
        owner_saved = self.owner_store.path.read_bytes()
        self.assertEqual(self.edit(), [packets[0]])
        self.assertEqual(self.owner_store.path.read_bytes(), owner_saved)
        self.assertEqual(owner_villa.poll(owner_travel), [])

    def test_partner_parent_move_persists_children_and_sends_one_move_to_the_owner(self):
        child = replace(self.entity, rid=self.entity.rid+1, parent=self.entity.rid,
                        position=(86500., 297600., 50117.375))
        draft = deepcopy(self.owner_store.state)
        draft.furniture[3021] -= 1
        draft.villa_furniture['entities'].append(pack_create_entity(child).hex())
        self.owner_store._commit(draft)
        owner_housing, owner_villa, owner_travel = self.owner_view()
        self.assertEqual(self.villa.poll(self.travel), [])
        self.assertTrue(self.villa.poll(self.travel))
        visitor_before = self.store.path.read_bytes()
        inventories = deepcopy(self.store.state.furniture), deepcopy(self.owner_store.state.furniture)
        packets = self.edit()
        self.assert_edit_success(packets, 8)
        self.assertEqual(struct.unpack_from('>i', packets[1], 12), (2,))
        fresh = PurchaseStore(self.owner_store.path, self.owner, {}, wall_clock=lambda: self.now)
        self.assertEqual(placement.entities(fresh.state.villa_furniture)[child.rid].position,
                         (86900., 298000., 50117.375))
        self.assertEqual(self.owner_store.state.villa_furniture, fresh.state.villa_furniture)
        self.assertEqual((self.store.state.furniture, self.owner_store.state.furniture), inventories)
        self.assertEqual(self.store.path.read_bytes(), visitor_before)
        self.assertEqual(owner_villa.poll(owner_travel),
                         [*packets[1:3], placement.warehouse_snapshot(fresh.state)])
        self.assertEqual(owner_villa.poll(owner_travel), [])

    def test_late_scene_load_uses_latest_snapshot_and_no_queued_duplicate(self):
        self.assertEqual(self.villa.poll(self.travel), [])
        packets = self.edit()
        self.assert_edit_success(packets, 8)
        snapshot = self.villa.poll(self.travel)
        self.assertEqual(struct.unpack_from('>QQi', snapshot[1], 12), (self.land, self.owner, 8))
        self.assertEqual(snapshot[2], placement.scene_snapshot(self.owner_store.state.villa_furniture,
                         50117.375, land=self.land, union_surface=True)[0])
        self.assertEqual(self.villa.poll(self.travel), [])

    def test_both_editors_receive_ordered_updates_when_previous_move_is_still_pending(self):
        owner_housing, owner_villa, owner_travel = self.owner_view()
        self.villa.poll(self.travel)
        self.villa.poll(self.travel)
        first = self.edit(owner_housing)
        self.assert_edit_success(first, 8)
        second = self.edit(version=8, entity=replace(self.entity, position=(87200., 298400., 50117.375)))
        self.assert_edit_success(second, 9)
        self.assertEqual(second[1:3], first[1:3])
        self.assertEqual(len(second), 6)
        self.assertEqual(self.villa.poll(self.travel), [])
        self.assertEqual(owner_villa.poll(owner_travel),
                         [*second[3:5], placement.warehouse_snapshot(self.owner_store.state)])

    def test_owner_create_and_recycle_are_also_visible_to_loaded_partner(self):
        owner_housing, owner_villa, owner_travel = self.owner_view()
        self.villa.poll(self.travel)
        self.villa.poll(self.travel)
        created = self.edit(owner_housing, mid=VILLA_CREATE, entity=replace(self.entity, rid=self.entity.rid+1))
        self.assert_edit_success(created, 8)
        real_rid = struct.unpack_from('>QQ', created[0], 24)[1]
        removed = self.edit(owner_housing, mid=VILLA_RECYCLE, version=8, entity=replace(self.entity, rid=real_rid))
        self.assert_edit_success(removed, 9)
        updates = self.villa.poll(self.travel)
        self.assertEqual(updates, [*created[1:3], *removed[1:3], placement.warehouse_snapshot(self.store.state)])
        self.assertEqual(self.owner_store.state.furniture, {3021: 2})
        self.assertEqual(self.store.state.furniture, {3021: 3})
        self.assertEqual(owner_villa.poll(owner_travel), [])

    def test_partner_move_rejects_bad_version_entity_position_parent_and_revoked_membership(self):
        before = self.store.path.read_bytes(), self.owner_store.path.read_bytes()
        for version, entity, error in (
            (6, self.entity, placement.VERSION_MISMATCH),
            (7, replace(self.entity, rid=self.entity.rid+1), placement.ENTITY_NOT_FOUND),
            (7, replace(self.entity, position=(0., 0., 0.)), placement.INVALID_POSITION),
            (7, replace(self.entity, position=(float('nan'), 298000., 50117.375)), placement.INVALID_POSITION),
            (7, replace(self.entity, parent=self.entity.rid), placement.INVALID_PARENT),
        ):
            packet, = self.edit(version=version, entity=entity)
            self.assertEqual(struct.unpack_from('>ii', packet, 12), (7, error))
            self.assertEqual((self.store.path.read_bytes(), self.owner_store.path.read_bytes()), before)
        self.villa.poll(self.travel)
        self.villa.poll(self.travel)
        owner_housing, owner_villa, owner_travel = self.owner_view()
        self.edit(owner_housing)
        state = auction.world_state(self.store)
        state['formal_unions'] = []
        _replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(state))
        self.assert_scene_cleared(self.villa.poll(self.travel),
                                 {self.entity.rid, placement.floor_rid(self.land)})
        packet, = self.edit(version=8)
        self.assertEqual(struct.unpack_from('>ii', packet, 12), (7, placement.NOT_LOADED))
        state['formal_unions'] = [dict(members=[self.actor, self.owner], created=self.now)]
        _replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(state))
        self.assertEqual(self.villa.poll(self.travel), [])
        snapshot = self.villa.poll(self.travel)
        self.assertEqual(struct.unpack_from('>QQi', snapshot[1], 12), (self.land, self.owner, 8))

    def test_other_land_observer_does_not_receive_this_lands_changes(self):
        owner_housing, owner_villa, owner_travel = self.owner_view(land=self.home)
        self.assert_edit_success(self.edit(), 8)
        self.assertEqual(owner_villa.poll(owner_travel), [])

    def test_missing_or_corrupt_owner_save_and_stale_visitor_cannot_partially_move(self):
        before = self.owner_store.path.read_bytes()
        visitor_before = self.store.path.read_bytes()
        self.owner_store.path.unlink()
        packets = self.edit()
        self.assertEqual(struct.unpack_from('>ii', packets[0], 12), (7, auction.SAVE_FAILED))
        self.assertIn('共建地皮所有者存档缺失'.encode(), packets[1])
        self.assertFalse(self.owner_store.path.exists())
        self.owner_store.path.write_bytes(b'corrupt owner save')
        packets = self.edit()
        self.assertEqual(struct.unpack_from('>ii', packets[0], 12), (7, auction.SAVE_FAILED))
        self.assertEqual(self.owner_store.path.read_bytes(), b'corrupt owner save')
        self.assertEqual(self.store.path.read_bytes(), visitor_before)
        self.owner_store.path.write_bytes(before)
        other = PurchaseStore(self.store.path, self.actor, {}, wall_clock=lambda: self.now)
        draft = deepcopy(other.state)
        draft.furniture[3021] -= 1
        other._commit(draft)
        packets = self.edit()
        self.assertEqual(struct.unpack_from('>ii', packets[0], 12), (7, auction.SAVE_FAILED))
        self.assertEqual(self.owner_store.path.read_bytes(), before)

    def test_failed_journal_leaves_both_saves_and_online_notifications_unchanged(self):
        owner_housing, owner_villa, owner_travel = self.owner_view()
        before = self.store.path.read_bytes(), self.owner_store.path.read_bytes()
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('isolated journal failure')):
            packets = self.edit()
        self.assertEqual(struct.unpack_from('>ii', packets[0], 12), (7, auction.SAVE_FAILED))
        self.assertEqual((self.store.path.read_bytes(), self.owner_store.path.read_bytes()), before)
        self.assertEqual(self.owner_store.state.villa_furniture['version'], 7)
        self.assertEqual(owner_villa.poll(owner_travel), [])
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.assert_edit_success(self.edit(), 8)

    def test_committed_move_with_failed_owner_write_recovers_once_and_notifies_online_owner(self):
        owner_housing, owner_villa, owner_travel = self.owner_view()
        before = self.owner_store.path.read_bytes()
        def fail_owner(path, data):
            if path == self.owner_store.path:
                raise OSError('isolated owner write failure after journal')
            return _replace_purchase_bytes(path, data)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail_owner):
            packets = self.edit()
        self.assertEqual(struct.unpack_from('>ii', packets[0], 12), (7, 0))
        self.assertEqual(self.owner_store.path.read_bytes(), before)
        self.assertTrue((self.root / saves._FAMILY_JOURNAL).exists())
        self.assertEqual(self.owner_store.state.villa_furniture['version'], 8)
        updates = owner_villa.poll(owner_travel)
        self.assertEqual(updates[:2], packets[1:3])
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.assertEqual(self.edit(), [packets[0]])
        self.assertEqual(owner_villa.poll(owner_travel), [])
        fresh = PurchaseStore(self.owner_store.path, self.owner, {}, wall_clock=lambda: self.now)
        self.assertEqual(fresh.state.villa_furniture, self.owner_store.state.villa_furniture)

    def test_concurrent_owner_and_partner_moves_commit_only_one_version(self):
        owner_housing, owner_villa, owner_travel = self.owner_view()
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(self.edit)
            second = pool.submit(self.edit, owner_housing, entity=replace(self.entity, position=(87200., 298400., 50117.375)))
            replies = [future.result(timeout=10) for future in (first, second)]
        errors = sorted(struct.unpack_from('>i', packets[0], 16)[0] for packets in replies)
        self.assertEqual(errors, [placement.VERSION_MISMATCH, 0])
        self.assertEqual(self.owner_store.state.villa_furniture['version'], 8)
        self.assertEqual(self.owner_store.state.furniture, {3021: 2})
        self.assertEqual(self.store.state.furniture, {3021: 3})

    def test_scene_change_discards_old_notifications_and_reloads_current_snapshot(self):
        owner_housing, owner_villa, owner_travel = self.owner_view()
        self.edit()
        owner_travel.scene = 'owner-reentered-villa'
        cleared = owner_villa.poll(owner_travel)
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in cleared], [0x7304])
        self.assertEqual(owner_villa.poll(owner_travel), [])
        snapshot = owner_villa.poll(owner_travel)
        self.assertEqual(struct.unpack_from('>QQi', snapshot[1], 12), (self.land, self.owner, 8))
        self.assertEqual(owner_villa.poll(owner_travel), [])

    def test_full_observer_queue_rejects_before_commit_and_allows_retry_after_poll(self):
        owner_housing, owner_villa, owner_travel = self.owner_view()
        with patch('native_raid_team.MAX_OUTBOX', 2):
            self.assert_edit_success(self.edit(), 8)
            before = self.owner_store.path.read_bytes()
            packets = self.edit(version=8)
            self.assertEqual(struct.unpack_from('>ii', packets[0], 12), (7, auction.SAVE_FAILED))
            self.assertEqual(self.owner_store.path.read_bytes(), before)
            self.assertEqual(len(owner_villa.poll(owner_travel)), 3)
            self.assert_edit_success(self.edit(version=8), 9)


if __name__ == '__main__':
    unittest.main()

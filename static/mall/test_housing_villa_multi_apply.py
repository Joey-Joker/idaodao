"""临时共建存档验证多地块原位恢复、日志恢复及原客户端回包。"""
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import housing_villa_auction as auction
import housing_villa_placement as placement
import housing_villa_scheme_apply as apply
import native_purchase_store as saves
from housing_placement_protocol import pack_create_entity
from static.mall.test_housing_placement_protocol import native_decode, request
from static.mall import test_housing_villa_multi_schemes as fixtures


class VillaMultiApplyTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaMultiSchemeTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.store, self.owner, self.housing = self.base.store, self.base.owner, self.base.housing
        self.lands = self.base.lands

    def save(self):
        self.base.submit(self.base.command())
        return deepcopy(self.store.state.villa_schemes['slots']['0'])

    def command(self, *, lands=None, rotation=0):
        lands = self.lands if lands is None else lands
        payload = struct.pack('>iQi', 0, 1, len(lands))+struct.pack(f'>{len(lands)}Q', *lands)
        payload += struct.pack('>I', 1)+bytes(1)+struct.pack('>i', rotation)
        return request(apply.APPLY, payload, actor=self.store.actor)

    def submit(self, command=None, error=0):
        packets = apply.handle(self.housing, self.command() if command is None else command)
        self.assertEqual(struct.unpack_from('>iiQ', packets[0], 12), (error, 0, 1))
        for packet in packets:
            mid = int.from_bytes(packet[4:8], 'big')
            if mid in (0x7211, 0x7212):
                self.assertEqual(native_decode(mid, packet[12:]), (0, len(packet)-12))
            elif mid in (apply.APPLY_REPLY, 0x7303, 0x72C0):
                self.base.decode(mid, packet[12:])
        return packets

    def move(self, store):
        draft = deepcopy(store.state)
        rows = [replace(row, position=(row.position[0]+100, *row.position[1:]))
                for row in placement.entities(draft.villa_furniture).values()]
        draft.villa_furniture.update(version=draft.villa_furniture['version']+1,
            entities=[pack_create_entity(row).hex() for row in rows], receipts={})
        store._commit(draft)

    def test_restore_each_owner_relogin_replay_and_partner_edit_invalidates_whole_receipt(self):
        record = self.save()
        self.move(self.store)
        self.move(self.owner)
        twin = saves.PurchaseStore(self.store.path, self.store.actor, self.store.policies)
        inventories = [(deepcopy(s.state.items), deepcopy(s.state.furniture), deepcopy(s.state.wallets))
                       for s in (self.store, self.owner)]
        packets = self.submit()
        for source, saved in zip((self.owner, self.store), record['layouts']):
            current, = placement.entities(source.state.villa_furniture).values()
            original, = placement.entities(saved).values()
            self.assertEqual(replace(current, rid=original.rid), original)
            self.assertEqual(source.state.villa_furniture['version'], saved['version']+2)
            fresh = saves.PurchaseStore(source.path, source.actor, source.policies)
            self.assertEqual(fresh.state.villa_furniture, source.state.villa_furniture)
        self.assertEqual(twin.state.villa_schemes, self.store.state.villa_schemes)
        self.assertEqual(twin.state.villa_furniture, self.store.state.villa_furniture)
        self.assertEqual([(s.state.items, s.state.furniture, s.state.wallets) for s in (self.store, self.owner)], inventories)
        self.assertEqual(self.store.state.villa_schemes['slots']['0'], record)
        before = self.store.path.read_bytes(), self.owner.path.read_bytes()
        self.assertEqual(self.submit(), [packets[0]])
        self.assertEqual((self.store.path.read_bytes(), self.owner.path.read_bytes()), before)
        self.move(self.owner)
        self.submit()
        self.assertEqual(self.owner.state.villa_furniture['version'], 11)
        self.assertEqual(self.store.state.villa_furniture['version'], 5)
        self.assertEqual(self.submit(), [packets[0]])

    def test_nested_bag_furniture_keeps_each_owners_exact_binding_and_fengshui(self):
        child = replace(self.base.fixture.entity, rid=self.base.fixture.entity.rid+5, template=151,
                        parent=self.base.fixture.entity.rid, fengshui=70)
        draft = deepcopy(self.owner.state)
        draft.villa_furniture['entities'].append(pack_create_entity(child).hex())
        draft.villa_furniture['bag_sources'] = {str(child.rid): [183001, 1, 70]}
        self.owner._commit(draft)
        self.save()
        self.move(self.owner)
        self.submit()
        parent, restored = placement.entities(self.owner.state.villa_furniture).values()
        self.assertEqual(restored.parent, parent.rid)
        self.assertEqual(restored.position, child.position)
        self.assertEqual(self.owner.state.villa_furniture['bag_sources'], {str(restored.rid): [183001, 1, 70]})
        for source in ([183001, 0, 70], [183001, 1, 90], [183001, 1]):
            draft = deepcopy(self.owner.state)
            changed = replace(restored, fengshui=source[2] if len(source) == 3 else 0)
            draft.villa_furniture['entities'][1] = pack_create_entity(changed).hex()
            draft.villa_furniture['bag_sources'][str(restored.rid)] = source
            self.owner._commit(draft)
            before = self.store.path.read_bytes(), self.owner.path.read_bytes()
            self.submit(error=auction.SAVE_FAILED)
            self.assertEqual((self.store.path.read_bytes(), self.owner.path.read_bytes()), before)

    def test_scheme_settles_materials_per_owner_when_each_saved_layout_changes(self):
        self.save()
        draft = deepcopy(self.owner.state)
        draft.villa_furniture['entities'] = []
        draft.villa_furniture['version'] += 1
        draft.villa_furniture['receipts'] = {}
        draft.furniture[3021] += 1
        self.owner._commit(draft)
        draft = deepcopy(self.store.state)
        extra = replace(self.base.row, rid=self.base.row.rid+10)
        draft.villa_furniture['entities'].append(pack_create_entity(extra).hex())
        draft.villa_furniture['version'] += 1
        draft.villa_furniture['receipts'] = {}
        draft.furniture[3021] -= 1
        self.store._commit(draft)
        packets = self.submit()
        self.assertEqual(self.owner.state.furniture[3021], 2)
        self.assertEqual(self.store.state.furniture[3021], 2)
        self.assertEqual(len(placement.entities(self.owner.state.villa_furniture)), 1)
        self.assertEqual(len(placement.entities(self.store.state.villa_furniture)), 1)
        before = self.store.path.read_bytes(), self.owner.path.read_bytes()
        self.assertEqual(self.submit(), [packets[0]])
        self.assertEqual((self.store.path.read_bytes(), self.owner.path.read_bytes()), before)

    def test_changed_owner_formal_relation_or_current_scene_rejects_before_any_save(self):
        self.save()
        original = auction.world_state(self.store)
        before = self.store.path.read_bytes(), self.owner.path.read_bytes()
        for change in ('relation', 'owner'):
            world = deepcopy(original)
            world['formal_unions'] = []
            if change == 'owner':
                world['lots'][str(self.base.other)][0] += 10
            saves._replace_purchase_bytes(self.store.path.parent / auction.WORLD_FILE, auction.encode_world(world))
            self.submit(error=auction.SAVE_FAILED)
        saves._replace_purchase_bytes(self.store.path.parent / auction.WORLD_FILE, auction.encode_world(original))
        self.housing.store.state.travel['instance']['phase'] = 'loading'
        self.submit(error=auction.SAVE_FAILED)
        self.housing.store.state.travel['instance']['phase'] = 'active'
        self.assertEqual((self.store.path.read_bytes(), self.owner.path.read_bytes()), before)

    def test_missing_corrupt_and_wrong_land_owner_saves_reject_without_partial_commit(self):
        self.save()
        owner_bytes = self.owner.path.read_bytes()
        before = self.store.path.read_bytes()
        self.owner.path.unlink()
        self.submit(error=auction.SAVE_FAILED)
        self.assertFalse(self.owner.path.exists())
        self.owner.path.write_bytes(b'broken json')
        self.submit(error=auction.SAVE_FAILED)
        self.assertEqual(self.owner.path.read_bytes(), b'broken json')
        self.owner.path.write_bytes(owner_bytes)
        draft = deepcopy(self.owner.state)
        draft.villa_furniture = deepcopy(self.store.state.villa_furniture)
        self.owner._commit(draft)
        wrong = self.owner.path.read_bytes()
        self.submit(error=auction.SAVE_FAILED)
        self.assertEqual((self.store.path.read_bytes(), self.owner.path.read_bytes()), (before, wrong))

    def test_journal_write_failure_keeps_all_saves_and_observer_queues_then_retry_succeeds(self):
        self.save()
        observer = SimpleNamespace(housing=object(), edits=[b'older'], entities={}, surfaces={}, owners={})
        before = self.store.path.read_bytes(), self.owner.path.read_bytes()
        with (patch('housing_villa_scene.edit_observers', return_value=[observer]),
              patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('journal disk full'))):
            self.submit(error=auction.SAVE_FAILED)
        self.assertEqual((self.store.path.read_bytes(), self.owner.path.read_bytes()), before)
        self.assertEqual(observer.edits, [b'older'])
        self.assertFalse((self.store.path.parent / saves._FAMILY_JOURNAL).exists())
        self.submit()

    def test_committed_partial_disk_write_recovers_both_layouts_and_receipt_once(self):
        self.save()
        before_actor = self.store.path.read_bytes()
        write = saves._replace_purchase_bytes
        def fail_actor(path, data):
            if path == self.store.path:
                raise OSError('actor write after durable journal')
            return write(path, data)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail_actor):
            packets = self.submit()
        self.assertEqual(self.store.path.read_bytes(), before_actor)
        self.assertEqual((self.owner.state.villa_furniture['version'], self.store.state.villa_furniture['version']), (8, 3))
        self.assertTrue((self.store.path.parent / saves._FAMILY_JOURNAL).exists())
        self.assertIn('恢复已登记'.encode(), packets[-1])
        self.assertEqual(self.submit(), [packets[0]])
        self.assertFalse((self.store.path.parent / saves._FAMILY_JOURNAL).exists())
        for source in (self.store, self.owner):
            fresh = saves.PurchaseStore(source.path, source.actor, source.policies)
            self.assertEqual(fresh.state.villa_furniture, source.state.villa_furniture)
            self.assertEqual(fresh.state.villa_schemes, source.state.villa_schemes)

    def test_foreign_observer_queue_full_prevents_every_land_write_and_notifications_are_scoped(self):
        self.save()
        home = SimpleNamespace(housing=self.housing, edits=[b'pending-home'], entities={}, surfaces={}, owners={})
        foreign = SimpleNamespace(housing=object(), edits=[b'pending-foreign'], entities={}, surfaces={}, owners={})
        home_guest = SimpleNamespace(housing=object(), edits=[], entities={}, surfaces={}, owners={})
        def observers(housing, land, actors):
            return [home, home_guest] if land == self.base.home else [foreign] if land == self.base.other else []
        before = self.store.path.read_bytes(), self.owner.path.read_bytes()
        with patch('housing_villa_scene.edit_observers', side_effect=observers), patch('native_raid_team.MAX_OUTBOX', 3):
            self.submit(error=auction.SAVE_FAILED)
        self.assertEqual((self.store.path.read_bytes(), self.owner.path.read_bytes()), before)
        self.assertEqual(home.edits, [b'pending-home'])
        self.assertEqual(foreign.edits, [b'pending-foreign'])
        self.assertEqual(home_guest.edits, [])
        with patch('housing_villa_scene.edit_observers', side_effect=observers):
            packets = apply.handle(self.housing, self.command())
            self.assertEqual(apply.handle(self.housing, self.command()), [packets[0]])
        self.assertEqual(packets[1], b'pending-home')
        self.assertEqual(home.edits, [])
        self.assertEqual(home_guest.edits, packets[2:-1])
        self.assertEqual(struct.unpack_from('>iQi', foreign.edits[-1], 12), (1, self.base.other, 8))
        self.assertEqual(struct.unpack_from('>iQi', home_guest.edits[-1], 12), (1, self.base.home, 3))

    def test_actual_partner_scene_polls_its_land_updates_once(self):
        self.save()
        _, villa, travel = self.base.fixture.owner_view()
        self.submit()
        updates = villa.poll(travel)
        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in updates], [0x7212, 0x7211, 0x7303, 0x72C0])
        self.assertEqual(struct.unpack_from('>iQi', updates[2], 12), (1, self.base.other, 8))
        self.assertEqual(villa.poll(travel), [])
        self.submit()
        self.assertEqual(villa.poll(travel), [])

    def test_shared_observer_queue_limit_counts_every_land_before_commit(self):
        self.save()
        observer = SimpleNamespace(housing=object(), edits=[], entities={}, surfaces={}, owners={})
        before = self.store.path.read_bytes(), self.owner.path.read_bytes()
        with (patch('housing_villa_scene.edit_observers', return_value=[observer]),
              patch('native_raid_team.MAX_OUTBOX', 5)):
            self.submit(error=auction.SAVE_FAILED)
        self.assertEqual((self.store.path.read_bytes(), self.owner.path.read_bytes()), before)
        self.assertEqual(observer.edits, [])

    def test_applicant_and_neighbor_each_receive_all_visible_land_updates_once(self):
        self.save()
        home = SimpleNamespace(housing=self.housing, edits=[], entities={}, surfaces={}, owners={})
        neighbor = SimpleNamespace(housing=object(), edits=[], entities={}, surfaces={}, owners={})
        with patch('housing_villa_scene.edit_observers', return_value=[home, neighbor]):
            packets = self.submit()
            self.assertEqual(self.submit(), [packets[0]])
        updates = packets[1:-1]
        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in updates],
                         [0x7212, 0x7211, 0x7303]*2+[0x7303])
        self.assertEqual(neighbor.edits, updates)
        self.assertEqual(home.edits, [])
        self.assertEqual({struct.unpack_from('>iQi', packet, 12)[1] for packet in updates
                          if int.from_bytes(packet[4:8], 'big') == 0x7303},
                         {*self.lands, *map(int, self.store.state.villa_schemes['slots']['0']['public_terrain'])})

    def test_concurrent_identical_applications_commit_one_version_per_land(self):
        self.save()
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(apply.handle, self.housing, self.command())
            second = pool.submit(apply.handle, self.housing, self.command())
            replies = [future.result(timeout=10) for future in (first, second)]
        self.assertEqual(sorted(map(len, replies)), [1, 5])
        self.assertTrue(all(struct.unpack_from('>i', packets[0], 12)[0] == 0 for packets in replies))
        self.assertEqual((self.owner.state.villa_furniture['version'], self.store.state.villa_furniture['version']), (8, 3))

    def test_five_owner_empty_original_shape_restores_all_versions_and_replays(self):
        import json
        import housing_villa_catalog as catalog
        from role_appearance_store import store_path

        source = json.loads(catalog.SOURCE.with_name('villa_union_shapes_original_20261201.json').read_bytes())
        shape = next(row for row in source['patterns'] if len(row['slots']) == 5)
        lands = tuple(next(land for land, (grand, sub, tid) in catalog.local_lands().items()
                           if grand == 0 and int(catalog.lands()[tid]['iSlotID']) == slot) for slot in shape['slots'])
        actors = [self.store.actor, self.owner.actor, self.owner.actor+1, self.owner.actor+2, self.owner.actor+3]
        world = auction.world_state(self.store)
        lot = list(world['lots'][str(self.base.home)])
        world['lots'] = {key: row for key, row in world['lots'].items() if row[0] not in actors}
        for land, actor in zip(lands, actors):
            world['lots'][str(land)] = [actor, *lot[1:]]
        world['formal_unions'] = [dict(members=actors, created=self.base.fixture.now)]
        saves._replace_purchase_bytes(self.store.path.parent / auction.WORLD_FILE, auction.encode_world(world))
        stores = [self.store, self.owner]+[saves.PurchaseStore(store_path(self.store.path.parent, actor), actor, {})
                                           for actor in actors[2:]]
        for land, source_store in zip(lands, stores):
            draft = deepcopy(source_store.state)
            draft.villa_furniture = {}
            if source_store is self.store:
                draft.travel['instance']['id'] = land
            source_store._commit(draft)
        self.base.submit(self.base.command(lands=lands))
        command = self.command(lands=tuple(reversed(lands)))
        packets = self.submit(command)
        for land, source_store in zip(lands, stores):
            self.assertEqual(source_store.state.villa_furniture, dict(land=land, version=1, entities=[], receipts={}))
        self.assertEqual(self.submit(command), [packets[0]])

    def test_rotation_different_selection_and_version_overflow_are_explicit_and_atomic(self):
        self.save()
        before = self.store.path.read_bytes(), self.owner.path.read_bytes()
        for rotation in (1, 3):
            packets = self.submit(self.command(rotation=rotation), auction.SAVE_FAILED)
            self.assertIn('形状'.encode(), packets[1])
        packets = self.submit(self.command(rotation=2), auction.SAVE_FAILED)
        self.assertIn('来源地块的实测地表高度'.encode(), packets[1])
        self.submit(self.command(lands=(self.base.home,)), auction.SAVE_FAILED)
        self.assertEqual((self.store.path.read_bytes(), self.owner.path.read_bytes()), before)
        draft = deepcopy(self.owner.state)
        draft.villa_furniture['version'] = 2**31-1
        self.owner._commit(draft)
        before = self.store.path.read_bytes(), self.owner.path.read_bytes()
        self.submit(error=auction.SAVE_FAILED)
        self.assertEqual((self.store.path.read_bytes(), self.owner.path.read_bytes()), before)


if __name__ == '__main__':
    unittest.main()

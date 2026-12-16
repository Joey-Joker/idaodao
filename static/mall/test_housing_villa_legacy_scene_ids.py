"""旧共建布局在进场时自动修复跨地块重复RID，保留真实物件和来源。"""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import housing_villa_placement as place
import native_purchase_store as saves
from housing_placement_protocol import (VILLA_CREATE, VILLA_MOVE, MOVE_ROW, ENTITY_MOVE,
    edit_reply, entity_update, pack_create_entity)
from static.mall import test_housing_villa_multi_apply as fixtures
from static.mall.test_housing_placement_protocol import native_decode, request


class VillaLegacySceneIdentityTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaMultiApplyTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.store, self.owner, self.housing = self.base.store, self.base.owner, self.base.housing
        self.fixture = self.base.base.fixture
        self.home, self.other = self.base.base.home, self.base.base.other
        self.shared_parent = 0x7000000000100000
        self.shared_child = self.shared_parent+1
        self.original = {}
        for index, (source, land, row) in enumerate(((self.store, self.home, self.base.base.row),
                (self.owner, self.other, self.fixture.entity))):
            parent = replace(row, rid=self.shared_parent)
            child = replace(row, rid=self.shared_child, template=151, parent=parent.rid, fengshui=70,
                            position=(row.position[0]+20, *row.position[1:]))
            leaf = replace(row, rid=self.shared_child+20+index, parent=child.rid,
                           position=(row.position[0]+30, *row.position[1:]))
            draft = deepcopy(source.state)
            current = draft.villa_furniture
            current['entities'] = [pack_create_entity(item).hex() for item in (parent, child, leaf)]
            current['bag_sources'] = {str(child.rid): [183001, 1, 70]}
            current['merged'] = [[parent.rid, parent.template, 0., 0., 1., 0.],
                                 [child.rid, child.template, 0., 0., 0., 1.]]
            receipt = edit_reply(VILLA_CREATE, operation=7, mappings=((0x7500000000000001, parent.rid),),
                                 lands=((land, current['version']),))
            current['receipts'] = {'1'*64: receipt.hex()}
            source._commit(draft)
            self.original[land] = deepcopy(source.state.villa_furniture)
        self.saved_scheme = self.base.save()
        self.villa = self.housing.villa
        self.villa.loaded(None)
        self.fixture.terrain.take.return_value = {'points': [dict(key=str(land), ok=True,
            physical_z=50117.375) for land in (self.home, self.other)]}

    def snapshot(self):
        return tuple((s.path.read_bytes(), deepcopy(s.state.villa_furniture), s.state.next_guid,
                      deepcopy(s.state.items), deepcopy(s.state.furniture), deepcopy(s.state.wallets))
                     for s in (self.store, self.owner))

    def start(self):
        self.assertEqual(self.villa.poll(self.fixture.travel), [])

    def finish(self):
        packets = self.villa.poll(self.fixture.travel)
        self.assertTrue(any(int.from_bytes(packet[4:8], 'big') == 0x7211 for packet in packets))
        for packet in packets:
            mid = int.from_bytes(packet[4:8], 'big')
            if mid in (0x72F6, 0x71B6, 0x7211, 0x72C0):
                self.assertEqual(native_decode(mid, packet[12:]), (0, len(packet)-12))
        return packets

    def assert_repaired(self):
        all_ids = set()
        for source, land in ((self.store, self.home), (self.owner, self.other)):
            layout = source.state.villa_furniture
            rows = tuple(place.entities(layout).values())
            original = tuple(place.entities(self.original[land]).values())
            self.assertEqual(len(rows), 3)
            self.assertFalse(set(place.entities(layout)) & all_ids)
            all_ids.update(place.entities(layout))
            self.assertNotEqual(rows[0].rid, self.shared_parent)
            self.assertNotEqual(rows[1].rid, self.shared_child)
            self.assertEqual(rows[2].rid, original[2].rid)
            self.assertEqual((rows[0].parent, rows[1].parent, rows[2].parent),
                             (land, rows[0].rid, rows[1].rid))
            for actual, previous in zip(rows, original):
                self.assertEqual(replace(actual, rid=previous.rid, parent=previous.parent), previous)
            self.assertEqual(layout['bag_sources'], {str(rows[1].rid): [183001, 1, 70]})
            self.assertEqual(layout['merged'], [[rows[0].rid, rows[0].template, 0., 0., 1., 0.],
                                                [rows[1].rid, rows[1].template, 0., 0., 0., 1.]])
            self.assertEqual(layout['receipts'], {})
            self.assertEqual(layout['version'], self.original[land]['version']+1)
            fresh = saves.PurchaseStore(source.path, source.actor, source.policies)
            self.assertEqual(fresh.state.villa_furniture, layout)
        return all_ids

    def test_initial_scene_repairs_ids_parent_graph_sources_and_merge_without_changing_materials(self):
        inventories = [(deepcopy(s.state.items), deepcopy(s.state.furniture), deepcopy(s.state.wallets))
                       for s in (self.store, self.owner)]
        self.start()
        self.finish()
        ids = self.assert_repaired()
        self.assertEqual(set(self.villa.entities), ids | {place.floor_rid(self.home), place.floor_rid(self.other)})
        self.assertEqual([(s.state.items, s.state.furniture, s.state.wallets)
                          for s in (self.store, self.owner)], inventories)
        self.assertEqual(self.store.state.villa_schemes['slots']['0'], self.saved_scheme)
        before = self.snapshot()
        self.assertEqual(self.villa.poll(self.fixture.travel), [])
        self.villa.loaded(None)
        self.start()
        self.finish()
        self.assertEqual(self.snapshot(), before)

    def test_existing_observer_receives_old_queue_before_remove_recreate_and_new_version_once(self):
        _, observer, travel = self.fixture.owner_view()
        original = next(iter(place.entities(self.owner.state.villa_furniture).values()))
        pending = entity_update(ENTITY_MOVE, (original,))
        observer.edits.append(pending)
        self.start()
        self.finish()
        received = observer.poll(travel)
        self.assertEqual(received[0], pending)
        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in received],
                         [0x7213, 0x7212, 0x7211, 0x7303, 0x72C0])
        self.assertEqual(observer.poll(travel), [])
        self.assertEqual(set(observer.entities),
                         set(place.entities(self.owner.state.villa_furniture)) | {place.floor_rid(self.other)})

    def test_journal_failure_keeps_all_ids_and_layouts_then_reentry_retries(self):
        self.start()
        before = self.snapshot()
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('isolated repair journal failure')):
            packets = self.villa.poll(self.fixture.travel)
        self.assertTrue(any('isolated repair journal failure'.encode() in packet for packet in packets))
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
        self.villa.loaded(None)
        self.start()
        self.finish()
        self.assert_repaired()

    def test_committed_partial_write_recovers_without_allocating_again(self):
        self.start()
        replace_bytes = saves._replace_purchase_bytes
        def fail_partner(path, data):
            if path == self.owner.path:
                raise OSError('isolated repair partner write failure')
            return replace_bytes(path, data)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail_partner):
            packets = self.finish()
        self.assertTrue((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
        self.assertTrue(any('已登记'.encode() in packet for packet in packets))
        self.assert_repaired()
        self.assertFalse((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
        before = self.snapshot()
        self.villa.loaded(None)
        self.start()
        self.finish()
        self.assertEqual(self.snapshot(), before)

    def test_full_observer_queue_and_version_exhaustion_reject_before_any_save(self):
        from native_raid_team import MAX_OUTBOX
        _, observer, travel = self.fixture.owner_view()
        observer.edits = [b'pending']*(MAX_OUTBOX-2)
        self.start()
        before = self.snapshot()
        packets = self.villa.poll(self.fixture.travel)
        self.assertTrue(any('同步队列'.encode() in packet for packet in packets))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(len(observer.edits), MAX_OUTBOX-2)
        observer.edits.clear()
        draft = deepcopy(self.owner.state)
        draft.villa_furniture['version'] = 2**31-1
        self.owner._commit(draft)
        self.villa.loaded(None)
        self.start()
        before = self.snapshot()
        packets = self.villa.poll(self.fixture.travel)
        self.assertTrue(any('版本'.encode() in packet for packet in packets))
        self.assertEqual(self.snapshot(), before)

    def test_old_edit_receipt_is_invalidated_and_cannot_replay_a_pre_repair_rid(self):
        parent = next(iter(place.entities(self.store.state.villa_furniture).values()))
        body = (struct.pack('>ii', 7, 1)
            +MOVE_ROW.pack(parent.rid, *parent.position, *parent.rotation, parent.parent,
                parent.mask, parent.scale, parent.attach_index, parent.mirror, parent.color)
            +bytes(4)+struct.pack('>BQi', 1, self.home, 2))
        packet = request(VILLA_MOVE, body, actor=self.store.actor)
        token = sha256(self.housing.nonce.encode()+packet).hexdigest()
        draft = deepcopy(self.store.state)
        draft.villa_furniture['receipts'][token] = edit_reply(
            VILLA_MOVE, operation=7, lands=((self.home, 2),)).hex()
        self.store._commit(draft)
        self.start()
        self.finish()
        before = self.snapshot()
        replies = place.edit_land(self.housing, VILLA_MOVE, packet)
        self.assertEqual(struct.unpack_from('>ii', replies[0], 12), (7, place.VERSION_MISMATCH))
        self.assertEqual(self.snapshot(), before)

    def test_one_observer_queue_limit_counts_every_repaired_land(self):
        from native_raid_team import MAX_OUTBOX
        observer = SimpleNamespace(housing=object(), edits=[b'pending']*(MAX_OUTBOX-5))
        self.start()
        before = self.snapshot()
        with patch('housing_villa_scene.edit_observers', return_value=[observer]):
            packets = self.villa.poll(self.fixture.travel)
        self.assertTrue(any('同步队列'.encode() in packet for packet in packets))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(len(observer.edits), MAX_OUTBOX-5)
        observer.edits.clear()
        self.villa.loaded(None)
        self.start()
        with patch('housing_villa_scene.edit_observers', return_value=[observer]):
            self.finish()
        self.assertEqual(len(observer.edits), 6)
        self.assert_repaired()

    def test_guid_exhaustion_cannot_partially_renumber_another_owner(self):
        draft = deepcopy(self.owner.state)
        draft.next_guid = 2**64-1
        self.owner._commit(draft)
        self.start()
        before = self.snapshot()
        packets = self.villa.poll(self.fixture.travel)
        self.assertTrue(any(b'GUID' in packet for packet in packets))
        self.assertEqual(self.snapshot(), before)

    def test_original_five_owner_shape_repairs_all_conflicting_legacy_ids_once(self):
        import housing_villa_auction as auction
        from role_appearance_store import store_path

        catalog = place.catalog
        patterns = json.loads(catalog.SOURCE.with_name('villa_union_shapes_original_20261201.json')
                              .read_bytes())['patterns']
        shape = next(row for row in patterns if len(row['slots']) == 5)
        lands = tuple(next(land for land, (grand, sub, tid) in catalog.local_lands().items()
            if grand == 0 and int(catalog.lands()[tid]['iSlotID']) == slot) for slot in shape['slots'])
        actors = [self.store.actor, self.owner.actor, self.owner.actor+1, self.owner.actor+2, self.owner.actor+3]
        world = auction.world_state(self.store)
        lot = world['lots'][str(self.home)]
        world['lots'] = {key: row for key, row in world['lots'].items() if row[0] not in actors}
        for land, actor in zip(lands, actors):
            world['lots'][str(land)] = [actor, *lot[1:]]
        world['formal_unions'] = [dict(members=actors, created=self.fixture.now)]
        saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE, auction.encode_world(world))
        stores = [self.store, self.owner]+[saves.PurchaseStore(
            store_path(self.store.path.parent, actor), actor, {}) for actor in actors[2:]]
        base = next(iter(place.entities(self.store.state.villa_furniture).values()))
        for land, source in zip(lands, stores):
            attributes = catalog.lands()[catalog.local_lands()[land][2]]
            position = (int(attributes['iPosX'])+int(attributes['iLengthX'])/2,
                        int(attributes['iPosY'])+int(attributes['iLengthY'])/2, 50117.375)
            row = replace(base, rid=self.shared_parent, parent=land, position=position)
            draft = deepcopy(source.state)
            draft.furniture = {3021: 2}
            draft.villa_furniture = dict(land=land, version=1,
                entities=[pack_create_entity(row).hex()], receipts={})
            if source is self.store:
                draft.travel['instance']['id'] = land
            source._commit(draft)
        self.fixture.terrain.take.return_value = {'points': [dict(key=str(land), ok=True,
            physical_z=50117.375) for land in lands]}
        self.start()
        self.finish()
        ids = []
        for source in stores:
            self.assertEqual(source.state.villa_furniture['version'], 2)
            ids.extend(place.entities(source.state.villa_furniture))
            self.assertEqual(source.state.furniture, {3021: 2})
            fresh = saves.PurchaseStore(source.path, source.actor, source.policies)
            self.assertEqual(fresh.state.villa_furniture, source.state.villa_furniture)
        self.assertEqual(len(set(ids)), 5)
        before = [(source.path.read_bytes(), source.state.next_guid) for source in stores]
        self.villa.loaded(None)
        self.start()
        self.finish()
        self.assertEqual([(source.path.read_bytes(), source.state.next_guid) for source in stores], before)

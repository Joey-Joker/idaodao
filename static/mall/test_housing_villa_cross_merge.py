"""同一编辑跨共建地块更新合并外观，版本、存档和通知必须共同提交。"""
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import struct
import json
import unittest
from unittest.mock import patch

import housing_villa_auction as auction
import housing_villa_placement as place
import native_purchase_store as saves
from housing_placement_protocol import (MERGE_ROW, MOVE_ROW, VILLA_CREATE, VILLA_MOVE,
                                       VILLA_RECYCLE, edit_reply, pack_create_entity)
from static.mall import test_housing_villa_multi_apply as fixtures
from static.mall.test_housing_placement_protocol import native_decode, request
from static.mall.test_housing_villa_merged import merged_rows


class VillaCrossMergeTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaMultiApplyTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.store, self.owner, self.housing = self.base.store, self.base.owner, self.base.housing
        self.home, self.other = self.base.base.home, self.base.base.other
        self.local = self.base.base.row
        self.remote = self.base.base.fixture.entity
        self.fixture = self.base.base.fixture
        self.fixture.terrain.take.return_value = {'points': [dict(key=str(land), ok=True,
            physical_z=50117.375) for land in (self.home, self.other)]}
        self.housing.villa.loaded(None)
        self.assertEqual(self.housing.villa.poll(self.fixture.travel), [])
        self.assertTrue(self.housing.villa.poll(self.fixture.travel))

    def frame(self, mid=VILLA_MOVE, *, rows=(), merged=None, lands=None):
        if merged is None:
            merged = ((self.local.rid, self.local.template, 0., 0., 1., 0.),
                      (self.remote.rid, self.remote.template, 0., 0., 1., 0.))
        if lands is None:
            lands = ((self.home, self.store.state.villa_furniture['version']),
                     (self.other, self.owner.state.villa_furniture['version']))
        body = struct.pack('>ii', 7, len(rows))
        if mid == VILLA_CREATE:
            body += b''.join(pack_create_entity(row) for row in rows)
            body += b''.join(struct.pack('>BHBH', 2, row.template, 0, 1) for row in rows)
        elif mid == VILLA_MOVE:
            body += b''.join(MOVE_ROW.pack(row.rid, *row.position, *row.rotation, row.parent,
                row.mask, row.scale, row.attach_index, row.mirror, row.color) for row in rows)
        else:
            body += b''.join(struct.pack('>Q', rid) for rid in rows)
        body += struct.pack('>i', len(merged))+b''.join(MERGE_ROW.pack(*row) for row in merged)
        if mid == VILLA_CREATE:
            body += bytes(2)
        body += bytes([len(lands)])+b''.join(struct.pack('>Qi', *entry) for entry in lands)
        self.assertEqual(native_decode(mid, body), (0, len(body)))
        return request(mid, body, actor=self.store.actor)

    def submit(self, packet, error=0):
        mid = int.from_bytes(packet[4:8], 'big')
        replies = place.edit_land(self.housing, mid, packet)
        self.assertEqual(struct.unpack_from('>ii', replies[0], 12), (7, error))
        for reply in replies:
            opcode = int.from_bytes(reply[4:8], 'big')
            if opcode in (mid+1, 0x7211, 0x7212, 0x7213, 0x7303, 0x72C0):
                self.assertEqual(native_decode(opcode, reply[12:]), (0, len(reply)-12))
        return replies

    def snapshot(self):
        return tuple((s.path.read_bytes(), deepcopy(s.state.villa_furniture),
                      deepcopy(s.state.furniture), deepcopy(s.state.items), deepcopy(s.state.wallets))
                     for s in (self.store, self.owner))

    def test_three_merge_only_messages_commit_each_version_reload_and_replay(self):
        inventory = [(deepcopy(s.state.items), deepcopy(s.state.furniture), deepcopy(s.state.wallets))
                     for s in (self.store, self.owner)]
        for step, mid in enumerate((VILLA_CREATE, VILLA_MOVE, VILLA_RECYCLE), 1):
            packet = self.frame(mid)
            replies = self.submit(packet)
            self.assertEqual([s.state.villa_furniture['version'] for s in (self.store, self.owner)],
                             [2+step, 7+step])
            received = [row for reply in replies if int.from_bytes(reply[4:8], 'big')
                        in (0x7211, 0x7212, 0x7213) for row in merged_rows(reply)]
            self.assertEqual({row[0] for row in received}, {self.local.rid, self.remote.rid})
            for source, original in ((self.store, self.local), (self.owner, self.remote)):
                fresh = saves.PurchaseStore(source.path, source.actor, source.policies)
                self.assertEqual(fresh.state.villa_furniture, source.state.villa_furniture)
                self.assertEqual(fresh.state.villa_furniture['merged'],
                                 [[original.rid, original.template, 0., 0., 1., 0.]])
            self.assertEqual([(s.state.items, s.state.furniture, s.state.wallets)
                              for s in (self.store, self.owner)], inventory)
            before = self.snapshot()
            self.assertEqual(self.submit(packet), [replies[0]])
            self.assertEqual(self.snapshot(), before)

    def test_create_move_recycle_and_neighbor_merge_keep_materials_with_original_owner(self):
        row = replace(self.local, rid=0x7500000000000001)
        remote_before = list(self.owner.state.villa_furniture['entities'])
        inventory = deepcopy(self.owner.state.furniture)
        merged = ((row.rid, row.template, 0., 0., 0., 1.),
                  (self.remote.rid, self.remote.template, 0., 0., 1., 0.))
        created = self.submit(self.frame(VILLA_CREATE, rows=(row,), merged=merged))
        rid, = struct.unpack_from('>Q', created[0], 32)
        self.assertEqual(self.store.state.furniture[3021], 1)
        self.assertEqual(self.store.state.villa_furniture['merged'], [[rid, *merged[0][1:]]])
        row = replace(row, rid=rid, position=(row.position[0]+100, *row.position[1:]))
        neighbor = ((self.remote.rid, 0, 0., 0., 0., 1.),)
        self.submit(self.frame(VILLA_MOVE, rows=(row,), merged=neighbor))
        self.assertEqual(place.entities(self.store.state.villa_furniture)[rid].position, row.position)
        self.submit(self.frame(VILLA_RECYCLE, rows=(rid,), merged=neighbor))
        self.assertEqual(self.store.state.furniture[3021], 2)
        self.assertNotIn('merged', self.store.state.villa_furniture)
        self.assertEqual(self.owner.state.furniture, inventory)
        self.assertEqual(self.owner.state.villa_furniture['entities'], remote_before)

    def test_stale_duplicate_or_unaffected_land_versions_reject_without_partial_save(self):
        before = self.snapshot()
        for lands, merged, error in (
            (((self.home, 2), (self.other, 6)), None, place.VERSION_MISMATCH),
            (((self.home, 2), (self.home, 2)), None, place.VERSION_MISMATCH),
            (((self.home, 2), (self.other, 7)),
             ((self.local.rid, self.local.template, 0., 0., 0., 1.),), place.ENTITY_NOT_FOUND),
        ):
            self.submit(self.frame(lands=lands, merged=merged), error)
            self.assertEqual(self.snapshot(), before)

    def test_partner_primary_move_keeps_stock_and_revoked_relation_rejects(self):
        inventory = [(deepcopy(s.state.furniture), deepcopy(s.state.items), deepcopy(s.state.wallets))
                     for s in (self.store, self.owner)]
        self.submit(self.frame(rows=(self.remote,)))
        self.assertEqual([(s.state.furniture, s.state.items, s.state.wallets)
                          for s in (self.store, self.owner)], inventory)
        before = self.snapshot()
        world = auction.world_state(self.store)
        world['formal_unions'] = []
        saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE, auction.encode_world(world))
        self.submit(self.frame(), place.VERSION_MISMATCH)
        self.assertEqual(self.snapshot(), before)

    def test_journal_failure_rolls_back_every_land_and_retry_commits_once(self):
        packet = self.frame()
        before = self.snapshot()
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('isolated journal failure')):
            self.submit(packet, auction.SAVE_FAILED)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
        self.submit(packet)

    def test_committed_partial_write_recovers_each_owner_and_replay_is_ack_only(self):
        packet = self.frame()
        replace_bytes = saves._replace_purchase_bytes
        def fail_partner(path, data):
            if path == self.owner.path:
                raise OSError('isolated partner write failure after journal')
            return replace_bytes(path, data)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail_partner):
            replies = self.submit(packet)
        self.assertTrue((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
        for source in (self.store, self.owner):
            fresh = saves.PurchaseStore(source.path, source.actor, source.policies)
            self.assertEqual(fresh.state.villa_furniture, source.state.villa_furniture)
        self.assertFalse((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
        before = self.snapshot()
        self.assertEqual(self.submit(packet), [replies[0]])
        self.assertEqual(self.snapshot(), before)

    def test_shared_observer_queue_counts_every_land_before_commit(self):
        from native_raid_team import MAX_OUTBOX
        _, observer, travel = self.fixture.owner_view()
        travel.terrain.take.return_value = self.fixture.terrain.take.return_value
        observer.loaded(None)
        self.assertEqual(observer.poll(travel), [])
        self.assertTrue(observer.poll(travel))
        observer.edits = [b'pending']*(MAX_OUTBOX-3)
        before = self.snapshot()
        packet = self.frame()
        self.submit(packet, auction.SAVE_FAILED)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(len(observer.edits), MAX_OUTBOX-3)
        observer.edits.clear()
        self.submit(packet)
        self.assertEqual(len(observer.edits), 4)
        updates = observer.poll(travel)
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in updates],
                         [0x7213, 0x7303, 0x7213, 0x7303, 0x72C0])
        self.assertEqual(observer.poll(travel), [])

    def test_reversed_land_order_and_maximum_original_reply_vector_validate(self):
        replies = self.submit(self.frame(lands=((self.other, 7), (self.home, 2))))
        self.assertEqual(struct.unpack_from('>BQiQi', replies[0], 20),
                         (2, self.other, 8, self.home, 3))
        layout = deepcopy(self.store.state.villa_furniture)
        lands = [(self.home, layout['version'])]
        lands += [(land, 1) for land in place.catalog.local_lands() if land != self.home][:10]
        mappings = [(1000+index, 2000+index) for index in range(500)]
        packet = edit_reply(VILLA_CREATE, operation=7, mappings=mappings, lands=lands)
        self.assertEqual(len(packet)*2, 16314)
        layout['receipts'] = {'0'*64: packet.hex()}
        place.validate(layout, self.store.state.furniture)
        for invalid in (lands[1:], [lands[0], lands[0]], [(self.home, layout['version']+1)]):
            packet = edit_reply(VILLA_CREATE, operation=7, mappings=mappings, lands=invalid)
            layout['receipts'] = {'0'*64: packet.hex()}
            with self.assertRaises(ValueError):
                place.validate(layout, self.store.state.furniture)

    def test_legacy_duplicate_ids_reject_without_assigning_merge_to_the_wrong_land(self):
        draft = deepcopy(self.owner.state)
        draft.villa_furniture['entities'] = [pack_create_entity(
            replace(self.remote, rid=self.local.rid)).hex()]
        self.owner._commit(draft)
        before = self.snapshot()
        replies = self.submit(self.frame(), place.ENTITY_NOT_FOUND)
        self.assertTrue(any('重复家具编号'.encode() in packet for packet in replies))
        self.assertEqual(self.snapshot(), before)
        self.base.save()
        self.base.submit()
        self.local = next(iter(place.entities(self.store.state.villa_furniture).values()))
        self.remote = next(iter(place.entities(self.owner.state.villa_furniture).values()))
        self.assertNotEqual(self.local.rid, self.remote.rid)
        self.submit(self.frame())

    def test_corrupt_or_missing_neighbor_save_cannot_commit_the_current_land(self):
        original = self.owner.path.read_bytes()
        local_before = self.store.path.read_bytes()
        packet = self.frame()
        self.owner.path.write_bytes(b'{bad-save')
        self.submit(packet, auction.SAVE_FAILED)
        self.assertEqual(self.store.path.read_bytes(), local_before)
        self.owner.path.write_bytes(original)
        self.owner.path.unlink()
        self.submit(packet, auction.SAVE_FAILED)
        self.assertEqual(self.store.path.read_bytes(), local_before)

    def test_concurrent_requests_cannot_mix_each_owners_merge_or_version(self):
        first = self.frame()
        second = self.frame(merged=((self.local.rid, self.local.template, 0., 0., 0., 1.),
                                    (self.remote.rid, self.remote.template, 0., 0., 0., 1.)))
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda packet: place.edit_land(
                self.housing, VILLA_MOVE, packet), (first, second)))
        errors = sorted(struct.unpack_from('>i', result[0], 16)[0] for result in results)
        self.assertEqual(errors, [place.VERSION_MISMATCH, 0])
        self.assertEqual([s.state.villa_furniture['version'] for s in (self.store, self.owner)], [3, 8])
        self.assertEqual(self.store.state.villa_furniture['merged'][0][2:],
                         self.owner.state.villa_furniture['merged'][0][2:])

    def test_unloaded_neighbor_updates_are_not_broadcast_to_unsubscribed_views(self):
        _, observer, travel = self.fixture.owner_view()
        self.housing.villa.surfaces.pop(self.other)
        replies = self.submit(self.frame())
        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in replies],
                         [0x71B0, 0x7213, 0x7303, 0x72C0])
        received = observer.poll(travel)
        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in received],
                         [0x7213, 0x7303, 0x72C0])
        self.assertEqual(merged_rows(received[0])[0][0], self.remote.rid)
        self.assertEqual(observer.poll(travel), [])

    def test_version264_single_land_merge_upgrades_without_losing_layout_or_receipt(self):
        self.submit(self.frame(lands=((self.home, 2),),
            merged=((self.local.rid, self.local.template, 0., 0., 1., 0.),)))
        layout = deepcopy(self.store.state.villa_furniture)
        document = json.loads(self.store.path.read_bytes())
        document['version'] = 264
        self.store.path.write_text(json.dumps(document, ensure_ascii=False), encoding='utf-8')
        fresh = saves.PurchaseStore(self.store.path, self.store.actor, self.store.policies)
        self.assertEqual(fresh.state.villa_furniture, layout)
        fresh._commit(deepcopy(fresh.state))
        self.assertEqual(json.loads(fresh.path.read_bytes())['version'], saves.VERSION)
        self.assertEqual(fresh.state.villa_furniture, layout)

    def test_original_five_owner_shape_commits_every_merge_and_receipt_once(self):
        from role_appearance_store import store_path

        patterns = json.loads(place.catalog.SOURCE.with_name(
            'villa_union_shapes_original_20261201.json').read_bytes())['patterns']
        shape = next(row for row in patterns if len(row['slots']) == 5)
        lands = tuple(next(land for land, (grand, sub, tid) in place.catalog.local_lands().items()
            if grand == 0 and int(place.catalog.lands()[tid]['iSlotID']) == slot) for slot in shape['slots'])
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
        merged = []
        for land, source in zip(lands, stores):
            draft = deepcopy(source.state)
            draft.furniture = {3021: 2}
            rid = place.allocate_entity_guid(source, draft, land, set())
            attributes = place.catalog.lands()[place.catalog.local_lands()[land][2]]
            position = (int(attributes['iPosX'])+int(attributes['iLengthX'])/2,
                        int(attributes['iPosY'])+int(attributes['iLengthY'])/2, 50117.375)
            row = replace(self.local, rid=rid, parent=land, position=position)
            draft.villa_furniture = dict(land=land, version=1,
                entities=[pack_create_entity(row).hex()], receipts={})
            if source is self.store:
                draft.travel['instance']['id'] = land
            source._commit(draft)
            merged.append((rid, 3021, 0., 0., 1., 0.))
        self.fixture.terrain.take.return_value = {'points': [dict(key=str(land), ok=True,
            physical_z=50117.375) for land in lands]}
        self.housing.villa.loaded(None)
        self.assertEqual(self.housing.villa.poll(self.fixture.travel), [])
        self.assertTrue(self.housing.villa.poll(self.fixture.travel))
        packet = self.frame(merged=merged, lands=tuple((land, 1) for land in lands))
        replies = self.submit(packet)
        self.assertEqual(len(replies), 12)
        for source, override in zip(stores, merged):
            self.assertEqual(source.state.villa_furniture['version'], 2)
            self.assertEqual(source.state.villa_furniture['merged'], [list(override)])
            self.assertEqual(source.state.furniture, {3021: 2})
            fresh = saves.PurchaseStore(source.path, source.actor, source.policies)
            self.assertEqual(fresh.state.villa_furniture, source.state.villa_furniture)
        before = [source.path.read_bytes() for source in stores]
        self.assertEqual(self.submit(packet), [replies[0]])
        self.assertEqual([source.path.read_bytes() for source in stores], before)

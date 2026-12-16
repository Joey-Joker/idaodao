"""原71B3缩放的临时存档、土地版本、回执及共建同步验证。"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
import json
import struct
import unittest
from unittest.mock import patch

import housing_villa_auction as auction
import housing_villa_catalog as catalog
import housing_villa_placement as place
import native_purchase_store as saves
from housing_furniture import HousingFurniture
from housing_placement_protocol import pack_create_entity
from static.mall import test_housing_villa_scene as fixtures
from static.mall.test_housing_placement_protocol import native_decode, request


class VillaScaleTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaSceneTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.store, self.owner = self.base.store, self.base.owner_store
        self.housing, self.villa = self.base.housing, self.base.villa
        self.housing.villa = self.villa
        attributes = catalog.lands()[catalog.local_lands()[self.base.home][2]]
        self.local = replace(self.base.entity, rid=self.base.entity.rid+10, parent=self.base.home,
            position=(int(attributes['iPosX'])+int(attributes['iLengthX'])/2,
                      int(attributes['iPosY'])+int(attributes['iLengthY'])/2, 50118.25))
        draft = deepcopy(self.store.state)
        draft.villa_furniture = dict(land=self.base.home, version=2,
            entities=[pack_create_entity(self.local).hex()], receipts={})
        self.store._commit(draft)
        self.base.terrain.take.return_value['points'].append(
            dict(key=str(self.base.home), ok=True, physical_z=50118.25))
        self.assertEqual(self.villa.poll(self.base.travel), [])
        self.assertTrue(self.villa.poll(self.base.travel))

    def frame(self, *, rid=None, version=7, scale=20, negative=0, operation=7, actor=None):
        rid = self.base.entity.rid if rid is None else rid
        actor = self.store.actor if actor is None else actor
        payload = struct.pack('>iiQBB', operation, version, rid, scale, negative)
        self.assertEqual(native_decode(0x71B3, payload), (0, len(payload)))
        return request(0x71B3, payload, actor=actor)

    def submit(self, packet, *, error=0):
        packets = HousingFurniture.handle_request(self.housing, 0x71B3, packet)
        self.assertIsNotNone(packets)
        self.assertTrue(packets)
        operation, version, result, rid = struct.unpack_from('>iiiQ', packets[0], 12)
        self.assertEqual((operation, result, rid),
            (struct.unpack_from('>i', packet, 28)[0], error, struct.unpack_from('>Q', packet, 36)[0]))
        self.assertEqual(int.from_bytes(packets[0][4:8], 'big'), 0x71B4)
        for reply in packets:
            mid = int.from_bytes(reply[4:8], 'big')
            if mid in (0x71B4, 0x7213, 0x7303, 0x72C0):
                self.assertEqual(native_decode(mid, reply[12:]), (0, len(reply)-12))
        return packets, version

    def snapshot(self):
        return tuple((s.path.read_bytes(), deepcopy(s.state.villa_furniture), s.state.next_guid,
                      deepcopy(s.state.furniture), deepcopy(s.state.items), deepcopy(s.state.wallets))
                     for s in (self.store, self.owner))

    def test_partner_scale_persists_native_reply_and_replays_without_material_changes(self):
        inventories = [(deepcopy(s.state.items), deepcopy(s.state.furniture), deepcopy(s.state.wallets),
                        s.state.next_guid) for s in (self.store, self.owner)]
        original = self.base.entity
        packet = self.frame(negative=1)
        replies, version = self.submit(packet)
        self.assertEqual(version, 8)
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in replies],
                         [0x71B4, 0x7213, 0x7303, 0x72C0])
        self.assertEqual(place.entities(self.owner.state.villa_furniture)[original.rid],
                         replace(original, scale=20, mirror=1))
        self.assertEqual(self.store.state.villa_furniture['version'], 2)
        fresh = saves.PurchaseStore(self.owner.path, self.owner.actor, self.owner.policies)
        self.assertEqual(fresh.state.villa_furniture, self.owner.state.villa_furniture)
        self.assertEqual([(s.state.items, s.state.furniture, s.state.wallets, s.state.next_guid)
                          for s in (self.store, self.owner)], inventories)
        before = self.snapshot()
        self.assertEqual(self.submit(packet)[0], [replies[0]])
        self.assertEqual(self.snapshot(), before)

    def test_visible_neighbor_target_resolves_its_owner_and_version_from_entity_id(self):
        partner_before = self.owner.path.read_bytes()
        replies, version = self.submit(self.frame(rid=self.local.rid, version=2, scale=30))
        self.assertEqual(version, 3)
        self.assertEqual(self.store.state.travel['instance']['id'], self.base.land)
        self.assertEqual(place.entities(self.store.state.villa_furniture)[self.local.rid].scale, 30)
        self.assertEqual(self.owner.path.read_bytes(), partner_before)
        self.assertEqual(struct.unpack_from('>iQi', replies[2], 12), (1, self.base.home, 3))

    def test_original_scale_bounds_and_stale_versions_are_enforced_before_save(self):
        for value in (1, 50):
            version = self.owner.state.villa_furniture['version']
            self.submit(self.frame(version=version, scale=value))
            self.assertEqual(place.entities(self.owner.state.villa_furniture)[self.base.entity.rid].scale, value)
        before = self.snapshot()
        for value, version in ((0, 9), (51, 9), (255, 9), (20, 7)):
            self.submit(self.frame(scale=value, version=version), error=-1)
            self.assertEqual(self.snapshot(), before)

    def test_non_scalable_furniture_and_system_floor_cannot_be_scaled(self):
        tid = next(tid for tid, row in catalog.furniture().items()
                   if row.get('bScalable') != 'TRUE' and row.get('bVillaOnly') == 'TRUE')
        draft = deepcopy(self.owner.state)
        row = replace(self.base.entity, template=tid)
        draft.furniture[tid] = 1
        draft.villa_furniture['entities'] = [pack_create_entity(row).hex()]
        self.owner._commit(draft)
        before = self.snapshot()
        self.submit(self.frame(), error=-1)
        self.submit(self.frame(rid=place.floor_rid(self.base.land)), error=place.ENTITY_NOT_FOUND)
        self.assertEqual(self.snapshot(), before)

    def test_unknown_unmeasured_revoked_and_malformed_requests_do_not_change_saves(self):
        before = self.snapshot()
        self.submit(self.frame(rid=self.base.entity.rid+999), error=place.ENTITY_NOT_FOUND)
        self.villa.surfaces.pop(self.base.home)
        self.submit(self.frame(rid=self.local.rid, version=2), error=place.ENTITY_NOT_FOUND)
        for packet in (self.frame(actor=self.owner.actor),
                       request(0x71B3, bytes(17), actor=self.store.actor),
                       request(0x71B3, bytes(19), actor=self.store.actor)):
            self.assertEqual(HousingFurniture.handle_request(self.housing, 0x71B3, packet), [])
        self.assertEqual(self.snapshot(), before)
        world = auction.world_state(self.store)
        world['formal_unions'] = []
        saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE, auction.encode_world(world))
        self.submit(self.frame(), error=place.NOT_LOADED)
        self.assertEqual(self.snapshot(), before)

    def test_observer_receives_scale_and_version_once_then_replay_is_ack_only(self):
        _, observer, travel = self.base.owner_view()
        packet = self.frame()
        self.submit(packet)
        updates = observer.poll(travel)
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in updates], [0x7213, 0x7303, 0x72C0])
        self.assertEqual(observer.poll(travel), [])
        self.assertEqual(len(self.submit(packet)[0]), 1)
        self.assertEqual(observer.poll(travel), [])

    def test_full_observer_queue_and_commit_failure_preserve_every_owner(self):
        from native_raid_team import MAX_OUTBOX
        _, observer, _ = self.base.owner_view()
        observer.edits = [b'pending']*(MAX_OUTBOX-1)
        before = self.snapshot()
        self.submit(self.frame(), error=auction.SAVE_FAILED)
        self.assertEqual(self.snapshot(), before)
        observer.edits.clear()
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('isolated scale save failure')):
            self.submit(self.frame(), error=auction.SAVE_FAILED)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(observer.edits, [])

    def test_concurrent_same_version_has_one_commit_and_replay_survives_later_edit(self):
        packets = [self.frame(scale=value) for value in (20, 30)]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda packet: HousingFurniture.handle_request(self.housing, 0x71B3, packet), packets))
        self.assertTrue(all(result is not None for result in results))
        errors = [struct.unpack_from('>i', result[0], 20)[0] for result in results]
        self.assertEqual(sorted(errors), [-1, 0])
        self.assertEqual(self.owner.state.villa_furniture['version'], 8)
        winner = errors.index(0)
        self.submit(self.frame(version=8, scale=40))
        before = self.snapshot()
        self.assertEqual(self.submit(packets[winner])[0], [results[winner][0]])
        self.assertEqual(self.snapshot(), before)

    def test_version265_layout_upgrades_and_invalid_scale_receipts_are_rejected(self):
        document = json.loads(self.owner.path.read_bytes())
        document['version'] = 265
        self.owner.path.write_text(json.dumps(document, ensure_ascii=False), encoding='utf-8')
        self.owner = saves.PurchaseStore(self.owner.path, self.owner.actor, self.owner.policies)
        self.base.owner_store = self.owner
        replies, version = self.submit(self.frame())
        self.assertEqual(json.loads(self.owner.path.read_bytes())['version'], saves.VERSION)
        self.assertGreaterEqual(saves.VERSION, 266)
        layout = deepcopy(self.owner.state.villa_furniture)
        for bad_version, error in ((0, 0), (version+1, 0), (version, 1)):
            body = struct.pack('>iiiQ', 7, bad_version, error, self.base.entity.rid)
            reply = struct.pack('>III', 12+len(body), 0x71B4, 0x71B4)+body
            layout['receipts'] = {'1'*64: reply.hex()}
            with self.assertRaises(ValueError):
                place.validate(layout, self.owner.state.furniture)

    def test_durable_partial_save_recovers_and_replay_does_not_apply_scale_twice(self):
        replace_bytes = saves._replace_purchase_bytes
        def fail_owner(path, data):
            if path == self.owner.path:
                raise OSError('isolated durable scale write failure')
            return replace_bytes(path, data)
        packet = self.frame()
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail_owner):
            replies, version = self.submit(packet)
        self.assertEqual(version, 8)
        self.assertTrue((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
        fresh = saves.PurchaseStore(self.owner.path, self.owner.actor, self.owner.policies)
        self.assertEqual(fresh.state.villa_furniture['version'], 8)
        self.assertEqual(place.entities(fresh.state.villa_furniture)[self.base.entity.rid].scale, 20)
        self.assertFalse((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
        before = self.snapshot()
        self.assertEqual(self.submit(packet)[0], [replies[0]])
        self.assertEqual(self.snapshot(), before)

    def test_parent_scale_preserves_child_size_and_saved_merge_appearances(self):
        parent = self.base.entity
        child = replace(parent, rid=parent.rid+1, parent=parent.rid, scale=5, mirror=1,
                        position=(parent.position[0]+50, *parent.position[1:]))
        draft = deepcopy(self.owner.state)
        draft.villa_furniture['entities'].append(pack_create_entity(child).hex())
        merged = [[parent.rid, parent.template, 0., 0., 1., 0.],
                  [child.rid, child.template, 0., 0., 0., 1.]]
        draft.villa_furniture['merged'] = merged
        self.owner._commit(draft)
        self.submit(self.frame())
        rows = place.entities(self.owner.state.villa_furniture)
        self.assertEqual(rows[parent.rid], replace(parent, scale=20))
        self.assertEqual(rows[child.rid], child)
        self.assertEqual(self.owner.state.villa_furniture['merged'], merged)

    def test_unloaded_scene_version_exhaustion_and_per_furniture_upper_bound(self):
        before = self.snapshot()
        ready = self.villa.ready
        self.villa.ready = None
        self.submit(self.frame(), error=place.NOT_LOADED)
        self.assertEqual(self.snapshot(), before)
        self.villa.ready = ready
        draft = deepcopy(self.owner.state)
        draft.villa_furniture['version'] = 2**31-1
        self.owner._commit(draft)
        before = self.snapshot()
        self.submit(self.frame(version=2**31-1), error=auction.SAVE_FAILED)
        self.assertEqual(self.snapshot(), before)
        draft = deepcopy(self.owner.state)
        draft.villa_furniture['version'] = 7
        self.owner._commit(draft)
        metadata = deepcopy(catalog.furniture())
        metadata[3021]['fScaleMax'] = '30'
        with patch.object(catalog, 'furniture', return_value=metadata):
            self.submit(self.frame(scale=30))
            before = self.snapshot()
            self.submit(self.frame(version=8, scale=31), error=-1)
            self.assertEqual(self.snapshot(), before)

    def test_scale_receipt_remains_replayable_after_the_furniture_is_recycled(self):
        from housing_placement_protocol import VILLA_RECYCLE
        packet = self.frame()
        replies, _ = self.submit(packet)
        owner_housing, _, _ = self.base.owner_view()
        self.base.edit(owner_housing, mid=VILLA_RECYCLE, version=8)
        self.assertNotIn(self.base.entity.rid, place.entities(self.owner.state.villa_furniture))
        before = self.snapshot()
        self.assertEqual(self.submit(packet)[0], [replies[0]])
        self.assertEqual(self.snapshot(), before)


if __name__ == '__main__':
    unittest.main()

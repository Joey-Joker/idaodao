"""原71B5刷新只读已测高且仍有权进入的地块，使用最新所有者版本。"""
from copy import deepcopy
import struct
import unittest
from unittest.mock import patch

import housing_villa_auction as auction
import housing_villa_catalog as catalog
import housing_villa_protocol as wire
from housing_furniture import HousingFurniture
from housing_placement_protocol import ENTITY_MOVE, entity_update
from native_purchase_store import _replace_purchase_bytes
from static.mall.test_housing_placement_protocol import native_decode, request
from static.mall import test_housing_villa_scene as fixtures


class VillaBuildingRefreshTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaSceneTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.housing, self.villa = self.base.housing, self.base.villa
        self.housing.villa = self.villa

    def query(self, reserved=0, *, actor=None, payload=None):
        actor = self.base.actor if actor is None else actor
        payload = struct.pack('>i', reserved) if payload is None else payload
        return HousingFurniture.handle_request(self.housing, 0x71B5,
            request(0x71B5, payload, actor=actor))

    def load(self, *, both=False):
        if both:
            self.base.terrain.take.return_value['points'].append(
                dict(key=str(self.base.home), ok=True, physical_z=50118.25))
        self.assertEqual(self.villa.poll(self.base.travel), [])
        self.assertTrue(self.villa.poll(self.base.travel))

    def saved(self):
        return tuple((source.path.read_bytes(), deepcopy(source.state.villa_furniture),
                      source.state.next_guid, deepcopy(source.state.furniture),
                      deepcopy(source.state.items), deepcopy(source.state.wallets))
                     for source in (self.base.store, self.base.owner_store))

    def test_native_reserved_values_refresh_authorized_measured_lands_without_writes(self):
        self.load(both=True)
        before = self.saved()
        for reserved in (0, 7, -1, -2**31, 2**31-1):
            with self.subTest(reserved=reserved):
                self.assertEqual(native_decode(0x71B5, struct.pack('>i', reserved)), (0, 4))
                packets = self.query(reserved)
                self.assertIsNotNone(packets)
                self.assertEqual([int.from_bytes(p[4:8], 'big') for p in packets], [0x71B6, 0x71B6])
                self.assertEqual(packets, [
                    wire.building(self.base.land, self.base.owner, 7,
                        int(catalog.lands()[catalog.local_lands()[self.base.land][2]]['iSlotID']),
                        50117.375),
                    wire.building(self.base.home, self.base.actor, 0,
                        int(catalog.lands()[catalog.local_lands()[self.base.home][2]]['iSlotID']),
                        50118.25)])
                for packet in packets:
                    self.assertEqual(native_decode(0x71B6, packet[12:]), (0, len(packet)-12))
        self.assertEqual(self.saved(), before)
        self.assertEqual(self.base.terrain.request.call_count, 1)

    def test_refresh_uses_latest_partner_version_and_drains_pending_updates_once(self):
        self.load()
        draft = deepcopy(self.base.owner_store.state)
        draft.villa_furniture['version'] = 8
        self.base.owner_store._commit(draft)
        pending = [entity_update(ENTITY_MOVE, (self.base.entity,)), wire.version_sync(self.base.land, 8)]
        self.villa.edits.extend(pending)
        before = self.saved()
        packets = self.query()
        self.assertIsNotNone(packets)
        self.assertEqual(packets[:2], pending)
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in packets],
                         [0x7213, 0x7303, 0x71B6, 0x72C0])
        self.assertEqual(struct.unpack_from('>QQi', packets[2], 12), (self.base.land, self.base.owner, 8))
        self.assertEqual(self.villa.edits, [])
        self.assertEqual(self.villa.poll(self.base.travel), [])
        self.assertEqual(self.saved(), before)
        self.assertEqual(len(self.query()), 1)

    def test_unmeasured_land_is_not_returned(self):
        self.load()
        packets = self.query()
        self.assertIsNotNone(packets)
        self.assertEqual(len(packets), 1)
        self.assertEqual(struct.unpack_from('>Q', packets[0], 12)[0], self.base.land)

    def test_loading_travel_and_wrong_map_cannot_refresh(self):
        self.assertEqual(self.query(), [])
        self.assertEqual(self.villa.poll(self.base.travel), [])
        self.assertEqual(self.query(), [])
        self.assertTrue(self.villa.poll(self.base.travel))
        context = self.base.store.state.travel['instance']
        for key, value in (('phase', 'loading'), ('map_id', 10001), ('id', self.base.home)):
            with self.subTest(key=key):
                old = context[key]
                context[key] = value
                self.assertEqual(self.query(), [])
                context[key] = old
        self.base.store.state.travel['pending'] = {'test': True}
        self.assertEqual(self.query(), [])

    def test_actor_and_payload_must_match_original_request(self):
        self.load()
        before = self.saved()
        self.assertEqual(self.query(actor=self.base.owner), [])
        for size in (0, 3, 5):
            with self.subTest(size=size):
                self.assertEqual(self.query(payload=bytes(size)), [])
        self.assertEqual(self.saved(), before)

    def test_revoked_union_does_not_leak_snapshot_or_drain_queue(self):
        self.load(both=True)
        pending = entity_update(ENTITY_MOVE, (self.base.entity,))
        self.villa.edits.append(pending)
        state = auction.world_state(self.base.store)
        state['formal_unions'] = []
        _replace_purchase_bytes(self.base.root/auction.WORLD_FILE, auction.encode_world(state))
        self.assertEqual(self.query(), [])
        self.assertEqual(self.villa.edits, [pending])

    def test_changed_land_owner_invalidates_the_old_measured_snapshot(self):
        self.load(both=True)
        state = auction.world_state(self.base.store)
        state['lots'][str(self.base.land)][0] = self.base.actor
        state['lots'][str(self.base.home)][0] = self.base.owner
        _replace_purchase_bytes(self.base.root/auction.WORLD_FILE, auction.encode_world(state))
        self.assertEqual(self.query(), [])

    def test_owner_load_failure_preserves_pending_notifications_and_all_saves(self):
        self.load(both=True)
        pending = entity_update(ENTITY_MOVE, (self.base.entity,))
        self.villa.edits.append(pending)
        before = self.saved()
        with patch('native_purchase_store.PurchaseStore', side_effect=OSError('isolated query read failure')):
            packets = self.query()
        self.assertIsNotNone(packets)
        self.assertTrue(any(b'isolated query read failure' in p for p in packets))
        self.assertFalse(any(int.from_bytes(p[4:8], 'big') == 0x71B6 for p in packets))
        self.assertEqual(self.villa.edits, [pending])
        self.assertEqual(self.saved(), before)


if __name__ == '__main__':
    unittest.main()

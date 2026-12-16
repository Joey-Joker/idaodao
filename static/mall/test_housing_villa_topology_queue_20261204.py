"""共建方案更新与水边重建同时待发时，按提交顺序交付。"""
from copy import deepcopy
import struct
import unittest
from unittest.mock import patch

import housing_villa_protocol as wire
import housing_villa_scheme_apply as apply
import housing_villa_schemes as schemes
import housing_villa_water_state as water_state
from static.mall import test_housing_villa_public_water as fixtures
from static.mall.test_housing_placement_protocol import native_decode, request


class VillaTopologyQueueTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaPublicWaterTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.store, self.villa, self.travel = self.base.store, self.base.villa, self.base.travel
        draft = deepcopy(self.store.state)
        draft.travel['instance']['id'] = self.base.home
        self.store._commit(draft)
        self.villa.loaded(None)
        self.assertEqual(self.villa.poll(self.travel), [])
        self.assertTrue(self.villa.poll(self.travel))
        description = b'empty home\0'
        client = struct.pack('>II', 0, len(description))+description+struct.pack('>ii', self.base.base.base.now, 0)
        saved = schemes.handle(self.base.housing, schemes.SAVE, request(schemes.SAVE,
            struct.pack('>iiiQ', 0, 0, 1, self.base.home)+client, actor=self.store.actor))
        self.assertEqual(struct.unpack_from('>i', saved[0], 12)[0], 0)
        _, self.observer, self.observer_travel = self.base.partner()
        self.base.submit(self.base.frame(self.base.seam()))

    def restore_home(self):
        command = request(apply.APPLY, struct.pack('>iQiQI', 0, 1, 1, self.base.home, 1)+b'\0'+
                          struct.pack('>i', 0), actor=self.store.actor)
        packets = apply.handle(self.base.housing, command)
        self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], 0)
        self.assertNotIn('water', self.store.state.villa_furniture)
        self.assertTrue(self.observer.water_topology_pending)
        self.assertTrue(self.observer.edits)
        return list(self.observer.edits)

    def receive(self):
        packets = self.observer.poll(self.observer_travel)
        for packet in packets:
            mid = int.from_bytes(packet[4:8], 'big')
            if mid in (wire.BUILDING_SYNC, wire.BUILDING_DIG_SYNC, wire.VERSION_SYNC, 0x7211, 0x7212):
                self.assertEqual(native_decode(mid, packet[12:]), (0, len(packet)-12))
        return packets

    def test_committed_queue_precedes_derived_topology_packets(self):
        pending = self.restore_home()
        packets = self.receive()
        self.assertEqual(packets[:len(pending)], pending)
        self.assertEqual(self.observer.edits, [])
        self.assertTrue(self.observer.water_topology_pending)
        self.assertEqual(self.base.version(self.base.public), 1)
        self.assertTrue(self.receive())
        self.assertEqual(self.base.version(self.base.public), 2)
        self.assertEqual(self.receive(), [])

    def test_last_public_water_and_version_match_ledger_after_draining(self):
        self.restore_home()
        delivered = [packet for _ in range(4) for packet in self.receive()]
        public = self.base.public
        versions = []
        for packet in delivered:
            if int.from_bytes(packet[4:8], 'big') == wire.VERSION_SYNC:
                count, = struct.unpack_from('>i', packet, 12)
                versions.extend(version for land, version in
                    (struct.unpack_from('>Qi', packet, 16+index*12) for index in range(count)) if land == public)
        self.assertEqual(versions, sorted(versions), '旧水体版本不能在修边结果之后交付')
        self.assertEqual(self.observer.water[public][1], self.base.version(public))
        water_packets = [packet for packet in delivered
            if int.from_bytes(packet[4:8], 'big') == wire.BUILDING_DIG_SYNC
            and struct.unpack_from('>Q', packet, 12)[0] == public]
        self.assertEqual(water_packets[-1], wire.building_dig_sync(public, water=self.base.saved()['water']))
        self.assertEqual(self.base.borders(public)[3][2], 1057)
        self.assertFalse(self.observer.water_topology_pending)
        before = self.base.snapshot()
        self.assertEqual(self.receive(), [])
        self.assertEqual(self.base.snapshot(), before)

    def test_topology_write_failure_cannot_block_already_committed_queue(self):
        pending = self.restore_home()
        before = self.base.snapshot()
        with patch.object(water_state, 'update', side_effect=OSError('isolated topology write failure')):
            self.assertEqual(self.receive()[:len(pending)], pending)
            self.assertEqual(self.observer.edits, [])
            failed = self.receive()
        self.assertTrue(any(b'isolated topology write failure' in packet for packet in failed))
        self.assertEqual(self.base.snapshot(), before)
        self.assertTrue(self.observer.water_topology_pending)
        self.assertTrue(self.receive())
        self.assertEqual(self.observer.water[self.base.public][1], self.base.version(self.base.public))
        self.assertEqual(self.receive(), [])

    def test_current_topology_drains_queue_without_another_save(self):
        pending = list(self.observer.edits)
        before = self.base.snapshot()
        self.assertEqual(self.receive()[:len(pending)], pending)
        self.assertEqual(self.receive(), [])
        self.assertEqual(self.receive(), [])
        self.assertEqual(self.base.snapshot(), before)
        self.assertEqual(self.observer.water[self.base.public][1], 1)


if __name__ == '__main__':
    unittest.main()

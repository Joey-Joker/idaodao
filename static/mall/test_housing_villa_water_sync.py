"""原71BF水体通知应独立更新已加载地块，并保留失权清理元数据。"""
import struct
import unittest

import housing_villa_protocol as wire
from static.mall import test_housing_villa_water as fixtures
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
from static.mall.test_housing_placement_protocol import native_decode


class VillaWaterSyncTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaWaterTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)

    def test_edit_emits_original_water_notify_with_native_offsets_and_no_dirty_repair(self):
        b = self.base
        packets, _ = b.submit(b.frame(borders=()))
        packet = packets[1]
        self.assertEqual(int.from_bytes(packet[4:8], 'big'), 0x71BF)
        self.assertEqual(struct.unpack_from('>Qii', packet, 12), (b.land, 0, 0))
        cpu = CPU(packet[12:])
        cpu.reg.update(rdx=0x71BF, r8=STREAM)
        self.assertEqual(cpu.run(0x3BB73C0), (0, len(packet)-12))
        self.assertEqual(cpu.read(OUTPUT+8, 4), 0)
        self.assertEqual(cpu.read(OUTPUT+0x10F0, 4), 277)
        self.assertEqual(cpu.read(OUTPUT+0x10F4+145//8, 1), 1 << (145 % 8))
        self.assertEqual(struct.unpack('<4H', cpu.bytes(OUTPUT+0x1216, 8)), (192, 1, 3, 4))
        self.assertEqual(cpu.read(OUTPUT+0x13A6, 4), 1)
        border = b.owner.state.villa_furniture['water']['borders'][0][1:]
        self.assertEqual(list(struct.unpack('<Qi7f', cpu.bytes(OUTPUT+0x13AA, 40))), border)
        self.assertEqual(b.villa.water[b.land], (b.owner.actor, 8, 3, 50117.375))

    def test_batch_remember_uses_each_delivered_version_without_reading_owner_store(self):
        from unittest.mock import patch
        b = self.base
        packets, _ = b.submit(b.multi())
        b.villa.water.clear()
        with patch('housing_villa_scene.visitable', side_effect=AssertionError('unexpected world reread')):
            b.villa.remember(packets[1:])
        self.assertEqual(b.villa.water[b.land][1], 8)
        self.assertEqual(b.villa.water[b.home][1], 1)
        self.assertEqual(b.villa.water[b.home][0], b.store.actor)
        self.assertEqual(b.villa.water[b.home][3], 50118.25)

    def test_empty_notify_clears_water_cache_and_full_query_keeps_initialization_shape(self):
        from static.mall.test_housing_placement_protocol import request
        b = self.base
        b.submit(b.frame(borders=()))
        before = b.snapshot()
        snapshots = b.villa.building_query(request(0x71B5, bytes(4), actor=b.store.actor))
        self.assertTrue(snapshots)
        self.assertTrue(all(int.from_bytes(packet[4:8], 'big') == 0x71B6 for packet in snapshots))
        for packet in snapshots:
            self.assertEqual(native_decode(0x71B6, packet[12:]), (0, len(packet)-12))
        self.assertEqual(b.snapshot(), before)
        packets, _ = b.submit(b.frame(mode=0, cubes=((3, 4, 0, 0),), borders=()))
        self.assertEqual(int.from_bytes(packets[1][4:8], 'big'), 0x71BF)
        self.assertEqual(packets[1][32:309], bytes(277))
        self.assertNotIn(b.land, b.villa.water)

    def test_empty_and_nonempty_notification_encoders_consume_exact_original_body(self):
        b = self.base
        b.submit()
        for state in (None, b.owner.state.villa_furniture['water']):
            packet = wire.building_dig_sync(b.land, water=state)
            self.assertEqual(int.from_bytes(packet[4:8], 'big'), 0x71BF)
            self.assertEqual(native_decode(0x71BF, packet[12:]), (0, len(packet)-12))
            self.assertEqual(struct.unpack_from('>Qiii', packet, 12), (b.land, 0, 0, 277))


if __name__ == '__main__':
    unittest.main()

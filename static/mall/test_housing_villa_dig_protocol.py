"""71B9/71BA的原生字段、容量和未实现事务的预览回滚响应。"""
from copy import deepcopy
import struct
from types import SimpleNamespace
import unittest

from housing_furniture import HousingFurniture
from static.mall.test_housing_placement_protocol import native_decode, request
from static.mall import test_housing_villa_scene as fixtures


def land_payload(land, *, operation=13, version=7, dirty=0, mode=1,
                 cubes=((3, 4, 0, 2),), pools=(), borders=()):
    return (struct.pack('>QiiiBi', land, dirty, operation, version, mode, len(cubes))
        +b''.join(struct.pack('>4B', *row) for row in cubes)
        +struct.pack('>H', len(pools))+b''.join(struct.pack('>4H', *row) for row in pools)
        +struct.pack('>i', len(borders))+b''.join(struct.pack('>iQi7fB', *row) for row in borders))


class VillaDigRoutingTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaSceneTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.housing = self.base.housing
        self.housing.mall = SimpleNamespace(actor=self.base.actor)
        self.housing.villa = self.base.villa

    def submit(self, payload, *, actor=None):
        return HousingFurniture.handle_request(self.housing, 0x71B9,
            request(0x71B9, payload, actor=self.base.actor if actor is None else actor))

    def saved(self):
        return tuple((store.path.read_bytes(), deepcopy(store.state))
                     for store in (self.base.store, self.base.owner_store))

    def test_pending_dig_returns_native_failure_rows_without_mutation(self):
        payload = (struct.pack('>i', 2)+land_payload(self.base.land)
            +land_payload(self.base.home, operation=-11, version=0, mode=0))
        before = self.saved()
        packets = self.submit(payload)
        self.assertIsNotNone(packets)
        self.assertEqual(len(packets), 1)
        packet = packets[0]
        self.assertEqual(int.from_bytes(packet[4:8], 'big'), 0x71BA)
        self.assertEqual(packet[12:], struct.pack('>iiiiQHi', -1, 2, 13, 7, self.base.land, 0, 0)
            +struct.pack('>iiQHi', -11, 0, self.base.home, 0, 0))
        self.assertEqual(native_decode(0x71BA, packet[12:]), (0, len(packet)-12))
        self.assertEqual(self.submit(payload), packets)
        self.assertEqual(self.saved(), before)
        self.assertEqual(self.base.villa.edits, [])

    def test_boundary_repair_zero_fields_are_not_land_aliases_or_success(self):
        payload = struct.pack('>i', 1)+land_payload(0, dirty=1, operation=0, version=0,
            mode=0, cubes=())
        before = self.saved()
        packets = self.submit(payload)
        self.assertIsNotNone(packets)
        self.assertEqual(len(packets), 1)
        self.assertEqual(packets[0][12:], struct.pack('>iiiiQHi', -1, 1, 0, 0, 0, 0, 0))
        self.assertEqual(native_decode(0x71BA, packets[0][12:]), (0, len(packets[0])-12))
        self.assertEqual(self.saved(), before)

    def test_malformed_or_wrong_actor_has_no_response_or_mutation(self):
        good = struct.pack('>i', 1)+land_payload(self.base.land)
        before = self.saved()
        for payload in (b'', good[:-1], good+b'\0', struct.pack('>i', -1), struct.pack('>i', 12)):
            with self.subTest(payload=payload.hex()):
                self.assertEqual(self.submit(payload), [])
        self.assertEqual(self.submit(good, actor=self.base.owner), [])
        self.assertEqual(self.saved(), before)


class VillaDigCodecTests(unittest.TestCase):
    def decode(self, payload):
        import housing_villa_dig_protocol as wire
        return wire.decode(37, request(wire.REQUEST, payload, actor=37))

    def test_request_preserves_all_native_fields_and_two_lands(self):
        border = (-8, 0xF100000000000001, 1055, 86400., 316800., 50117.375, 0., 0., 0., 1., 1)
        payload = (struct.pack('>i', 2)+land_payload(0x7300000000000001,
            operation=-2**31, version=2**31-1, dirty=-1, mode=255,
            cubes=((0, 255, 1, 2), (46, 3, 254, 255)), pools=((65535, 255, 46, 1),), borders=(border,))
            +land_payload(0, operation=0, version=0, dirty=1, mode=0, cubes=()))
        rows = self.decode(payload)
        self.assertEqual(len(rows), 2)
        self.assertEqual((rows[0].land, rows[0].fix_dirty, rows[0].operation, rows[0].version, rows[0].cube_type),
            (0x7300000000000001, -1, -2**31, 2**31-1, 255))
        self.assertEqual(rows[0].cubes, ((0, 255, 1, 2), (46, 3, 254, 255)))
        self.assertEqual(rows[0].pools, ((65535, 255, 46, 1),))
        self.assertEqual(rows[0].borders, (border,))
        self.assertEqual((rows[1].land, rows[1].fix_dirty, rows[1].cubes), (0, 1, ()))
        self.assertEqual(native_decode(0x71B9, payload), (0, len(payload)))

    def test_request_capacities_match_original_decoder(self):
        border = (1, 0x7E00000000000001, 1055, 0., 0., 0., 0., 0., 0., 1., 2)
        for cubes, pools, borders, valid in ((64, 50, 256, True),
                (65, 0, 0, False), (0, 51, 0, False), (0, 0, 257, False)):
            with self.subTest(cubes=cubes, pools=pools, borders=borders):
                payload = struct.pack('>i', 1)+land_payload(1, cubes=((1, 2, 0, 1),)*cubes,
                    pools=((1, 2, 3, 4),)*pools, borders=(border,)*borders)
                native = native_decode(0x71B9, payload)
                if valid:
                    row, = self.decode(payload)
                    self.assertEqual((len(row.cubes), len(row.pools), len(row.borders)), (cubes, pools, borders))
                    self.assertEqual(native, (0, len(payload)))
                else:
                    with self.assertRaises(ValueError):
                        self.decode(payload)
                    self.assertNotEqual(native[0], 0)

    def test_zero_and_eleven_lands_match_original_decoder(self):
        for count in (0, 11):
            payload = struct.pack('>i', count)+b''.join(land_payload(i, cubes=()) for i in range(count))
            self.assertEqual(len(self.decode(payload)), count)
            self.assertEqual(native_decode(0x71B9, payload), (0, len(payload)))

    def test_every_truncation_and_trailing_byte_is_rejected(self):
        border = (1, 2, 1055, 3., 4., 5., 0., 0., 0., 1., 1)
        payload = struct.pack('>i', 1)+land_payload(1, pools=((7, 2, 3, 4),), borders=(border,))
        for size in range(len(payload)):
            with self.subTest(size=size), self.assertRaises(ValueError):
                self.decode(payload[:size])
        with self.assertRaises(ValueError):
            self.decode(payload+b'\0')

    def test_negative_signed_counts_are_rejected(self):
        for payload in (struct.pack('>i', -1),
            struct.pack('>iQiiiBi', 1, 1, 0, 1, 2, 1, -1),
            struct.pack('>iQiiiBiHi', 1, 1, 0, 1, 2, 1, 0, 0, -1)):
            with self.subTest(payload=payload.hex()), self.assertRaises(ValueError):
                self.decode(payload)
            self.assertNotEqual(native_decode(0x71B9, payload)[0], 0)

    def test_reply_fields_pool_rows_and_border_mappings_match_original(self):
        import housing_villa_dig_protocol as wire
        row = wire.LandResult(-2**31, 2**31-1, 0x7300000000000001,
            ((65535, 255, 46, 2),), ((-11, 0x7E00000000000001),))
        packet = wire.reply((row,))
        self.assertEqual(packet[12:], struct.pack('>iiiiQH4HiiQ', 0, 1, -2**31, 2**31-1,
            row.land, 1, 65535, 255, 46, 2, 1, -11, 0x7E00000000000001))
        self.assertEqual(native_decode(wire.REPLY, packet[12:]), (0, len(packet)-12))

    def test_reply_capacities_match_original_decoder(self):
        import housing_villa_dig_protocol as wire
        row = wire.LandResult(3, 4, 5, ((7, 1, 2, 3),)*50, ((8, 9),)*256)
        packet = wire.reply((row,))
        self.assertEqual(native_decode(wire.REPLY, packet[12:]), (0, len(packet)-12))
        for bad in (wire.LandResult(3, 4, 5, row.pools+row.pools[:1]),
                    wire.LandResult(3, 4, 5, (), row.mappings+row.mappings[:1])):
            with self.assertRaises(ValueError):
                wire.reply((bad,))
        packet = wire.reply((wire.LandResult(1, 2, 3),)*11, error=-1)
        self.assertEqual(native_decode(wire.REPLY, packet[12:]), (0, len(packet)-12))
        with self.assertRaises(ValueError):
            wire.reply((wire.LandResult(1, 2, 3),)*12)

    def test_reply_failure_selects_native_rollback_branch(self):
        import housing_villa_dig_protocol as wire
        from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
        from static.mall.inspect_villa_edit_flags_and_refresh_20261201 import run_window
        for error, boundary in ((0, 0x2E2815C), (-1, 0x2E28146)):
            packet = wire.reply((wire.LandResult(1, 2, 3),), error=error)
            cpu = CPU(packet[12:])
            cpu.reg.update(rdx=wire.REPLY, r8=STREAM)
            self.assertEqual(cpu.run(0x3BB73C0), (0, len(packet)-12))
            cpu.reg['rcx'] = OUTPUT
            self.assertEqual(run_window(cpu, 0x2E2813A, {0x2E28146, 0x2E2815C, 0x2E2816D}), boundary)
        cpu = CPU(b'')
        cpu.reg['rcx'] = OUTPUT
        cpu.write(OUTPUT, -1, 4)
        self.assertEqual(run_window(cpu, 0x2E2813A, {0x2E28146, 0x2E2815C, 0x2E2816D}), 0x2E2816D)


if __name__ == '__main__':
    unittest.main()

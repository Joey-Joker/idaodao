"""Pure synthetic memory tests for scope bounds/stability, not a live read."""
from pathlib import Path
import json
import struct
import unittest

from static.movement.read_buff_behavior11028 import read_buff_behavior11028, EVIDENCE


class Memory:
    def __init__(self):
        self.blocks = []
        for guard in json.loads(EVIDENCE.read_text(encoding='utf8'))['guards']:
            self.put(int(guard['va'], 16), bytes.fromhex(guard['expected_hex']))
        self.world = 0x10000000
        self.manager = 0x10001000
        self.definition = 0x10002000
        self.case = 0x10003000
        self.event = 0x10004000
        self.put(0x6EE5058, struct.pack('<Q', self.world))
        self.put(self.world + 0x398, struct.pack('<Q', self.manager))
        header = bytearray(0x2C)
        struct.pack_into('<QQQ', header, 0, self.definition, self.definition + 0x78, self.definition + 0x78)
        struct.pack_into('<QI', header, 0x20, 0x10006000, 65521)
        self.put(self.manager + 0x78, header)
        self.put(0x10006000 + 11028 % 65521 * 8, struct.pack('<Q', 0x10100000))
        self.put(0x10100000, struct.pack('<iIQ', 11028, 0, 0))
        row = bytearray(0x78)
        struct.pack_into('<Q', row, 0, 0x5385170)
        struct.pack_into('<i', row, 0x20, 11028)
        struct.pack_into('<QQQ', row, 0x58, self.case, self.case + 0xB0, self.case + 0xB0)
        self.put(self.definition, row)
        case = bytearray(0xB0)
        case[4:7] = b'\1\1\1'
        struct.pack_into('<QQQ', case, 8 + 8, 0x10101000, 0x10101008, 0x10101008)
        struct.pack_into('<QQQ', case, 8 + 0x20, 0x10101100, 0x10101104, 0x10101104)
        self.put(self.case, case)
        self.put(0x10101000, struct.pack('<Q', self.event))
        self.put(0x10101100, struct.pack('<BBH', 47, 0, 1))
        event = bytearray(0x30)
        struct.pack_into('<HB', event, 8, 4, 1)
        struct.pack_into('<ff', event, 0xC, 0., 86400.)
        struct.pack_into('<QQ', event, 0x18, 0x99999, 0x123456789)
        self.put(self.event, event)
        self.put(self.world + 0x3F8, struct.pack('<Q', 0x10200000))
        self.put(0x10200048, struct.pack('<QQQ', 0x10201000, 0x10201090, 0x10201090))
        config = bytearray(0x90)
        struct.pack_into('<iQ', config, 0, 3142, 0)  # key is independently at+8
        struct.pack_into('<Q', config, 8, 0x123456789)
        self.put(0x10201000, config)

    def put(self, address, data): self.blocks.append((address, bytes(data)))

    def read(self, address, size):
        for start, data in reversed(self.blocks):
            if start <= address and address + size <= start + len(data):
                return data[address - start:address - start + size]
        raise ValueError(('Unmapped fixture address', hex(address), size))


class ReaderTests(unittest.TestCase):
    def test_fixed_id_exact_hash_case_and_name_key_transport_binding(self):
        memory = Memory()
        result = read_buff_behavior11028(memory.read, 0x400000)
        self.assertEqual(result['requested'], [11028])
        self.assertTrue(result['stable'])
        self.assertLess(result['read_bytes'], 65536)
        self.assertEqual(len(result['avatar_components']), 1)
        self.assertEqual(result['avatar_components'][0]['original_transport_ids'], [3142])
        self.assertEqual(result['original_transport_matches'][0]['name_key'], '0x123456789')

    def test_exact_original_code_guard_rejects_before_resource_reads(self):
        memory = Memory()
        guard = json.loads(EVIDENCE.read_text(encoding='utf8'))['guards'][0]
        memory.put(int(guard['va'], 16), b'\0' * 16)
        with self.assertRaisesRegex(ValueError, 'native guard'):
            read_buff_behavior11028(memory.read, 0x400000)

    def test_changed_definition_fails_final_stability(self):
        memory = Memory()
        visits = 0
        def read(address, size):
            nonlocal visits
            value = memory.read(address, size)
            if address == memory.definition and size == 0x78:
                visits += 1
                if visits == 2: return value[:-1] + b'\1'
            return value
        with self.assertRaisesRegex(ValueError, 'unstable'):
            read_buff_behavior11028(read, 0x400000)

    def test_oversized_compact_pointer_vector_is_refused(self):
        memory = Memory()
        memory.put(memory.case + 8 + 8, struct.pack('<QQQ', 0x10101000, 0x10101000 + 513 * 8, 0x10101000 + 513 * 8))
        with self.assertRaisesRegex(ValueError, 'vector bound'):
            read_buff_behavior11028(memory.read, 0x400000)

    def test_observed_four_event_kinds_decode_separate_native_layouts(self):
        memory = Memory()
        # Actual11028 has no AvatarComponent:41 replace,11 sound,44 state x2.
        case = bytearray(0xB0)
        case[4:7] = b'\1\1\1'
        struct.pack_into('<QQQ', case, 0x40 + 8, 0x10101000, 0x10101020, 0x10101020)
        struct.pack_into('<QQQ', case, 0x40 + 0x20, 0x10101100, 0x1010110C, 0x1010110C)
        memory.put(memory.case, case)
        memory.put(0x10101000, struct.pack('<QQQQ', 0x10300000, 0x10300100, 0x10300200, 0x10300300))
        memory.put(0x10101100, struct.pack('<BBHBBHBBH', 41, 0, 1, 11, 0, 1, 44, 0, 2))
        replace = bytearray(0x1C)
        struct.pack_into('<iiiB', replace, 0xC, 0, 1101000, 1111001, 1)
        memory.put(0x10300000, replace)
        memory.put(0x10300100, bytes(0x50))
        for address, name in ((0x10300200, 'Ride'), (0x10300300, 'SomeOtherState')):
            state = bytearray(0x28)
            struct.pack_into('<Q', state, 0x18, address + 0x40)
            memory.put(address, state)
            memory.put(address + 0x40, name.encode() + b'\0')
        result = read_buff_behavior11028(memory.read, 0x400000)
        rows = result['compact_events']
        self.assertEqual([r['type'] for r in rows], [41, 11, 44, 44])
        self.assertEqual(rows[0]['source_skill'], 1101000)
        self.assertEqual(rows[0]['destination_skill'], 1111001)
        self.assertNotIn('time', rows[0])  # +10 is an integer ID, not a duration.
        self.assertEqual([r.get('state_name') for r in rows[2:]], ['Ride', 'SomeOtherState'])
        self.assertEqual(result['avatar_components'], [])
        self.assertEqual(result['original_transport_matches'], [])


if __name__ == '__main__': unittest.main()

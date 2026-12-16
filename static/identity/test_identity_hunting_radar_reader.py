"""Supplied-memory fixtures only: exact native layout, no game interaction."""
import struct
import sys
import unittest
import json
import hashlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import identity_hunting_radar_reader as reader


class Memory:
    base = 0x400000
    world = 0x10000000
    table = 0x11000000
    elements = 0x12000000
    buckets = 0x13000000
    node = 0x14000000
    cases = 0x15000000
    pointers = 0x16000000
    metadata = 0x17000000
    state = 0x18000000
    text = 0x19000000

    def __init__(self):
        self.mem = {}
        self.put(0x6ee5058, struct.pack('<Q', self.world))
        self.put(self.world + 0x398, struct.pack('<Q', self.table))
        header = bytearray(0xb0)
        self.vec(header, 0x78, self.elements, 2, 0x78)
        struct.pack_into('<QI', header, 0x98, self.buckets, 7)
        self.put(self.table, header)
        self.put(self.buckets, struct.pack('<8Q', self.node, *([0] * 7)))
        # The exact key points to vector index1; neither numeric ID nor bucket
        # index is an element index. A preceding genuine chain node is retained.
        self.put(self.node, struct.pack('<iIQ', 7, 0, self.node + 0x100))
        self.put(self.node + 0x100, struct.pack('<iIQ', 1113, 1, 0))
        first = bytearray(0x78)
        struct.pack_into('<I', first, 0x20, 7)
        self.put(self.elements, first)
        row = bytearray(0x78)
        struct.pack_into('<I', row, 0x20, 1113)
        self.vec(row, 0x58, self.cases, 2, 0xb0)
        self.put(self.elements + 0x78, row)
        for index, name in enumerate(('Radar', 'Radar_All')):
            case = bytearray(0xb0)
            struct.pack_into('<I4B', case, 0, index, 1, index, 1, 0)
            self.vec(case, 0x48, self.pointers + index * 0x100, 2, 8)
            self.vec(case, 0x60, self.metadata + index * 0x100, 2, 4)
            self.put(self.cases + index * 0xb0, case)
            # Unknown category's invalid pointer must never be dereferenced.
            self.put(self.pointers + index * 0x100,
                     struct.pack('<2Q', 0, self.state + index * 0x100))
            self.put(self.metadata + index * 0x100,
                     struct.pack('<BBHBBH', 145, 9, 1, 44, 0, 1))
            state = bytearray(0x28)
            struct.pack_into('<f', state, 0xc, 600000.0)
            struct.pack_into('<Q', state, 0x18, self.text + index * 0x100)
            self.put(self.state + index * 0x100, state)
            self.put(self.text + index * 0x100,
                     name.encode('ascii').ljust(16, b'\0'))

    @staticmethod
    def vec(raw, offset, begin, count, stride):
        struct.pack_into('<QQQ', raw, offset, begin,
                         begin + count * stride, begin + count * stride)

    def put(self, address, data):
        self.mem.update((address + index, value) for index, value in enumerate(data))

    def read(self, address, size):
        return bytes(self.mem[address + index] for index in range(size))


class Tests(unittest.TestCase):
    def test_native_hash_id_not_index_and_all_original_cases(self):
        m = Memory()
        result = reader.read_hunting_radar_behavior(m.read, m.base)
        self.assertFalse(result['missing'])
        self.assertEqual(result['element']['index'], 1)
        self.assertEqual(len(result['hash_chain']), 2)
        self.assertEqual([case['sex'] for case in result['cases']], [0, 1])
        self.assertEqual([case['size_flags'] for case in result['cases']],
                         [[1, 0, 1], [1, 1, 1]])
        self.assertFalse(any(case['selected'] for case in result['cases']))
        self.assertEqual([case['sections']['persist']['groups'][1]['states'][0]['state']
                          for case in result['cases']], ['Radar', 'Radar_All'])
        self.assertEqual(result['cases'][0]['sections']['persist']['groups'][0]['pointers'], ['0x0'])
        self.assertIn('unparsed', result['cases'][0]['sections']['persist']['groups'][0])
        self.assertEqual(result['cases'][0]['sections']['add']['groups'], [])
        self.assertEqual(result['cases'][0]['sections']['remove']['groups'], [])
        self.assertLess(result['bytes_read'], 5000)
        self.assertEqual(len(result['stable_observation_sha256']), 64)

    def test_unknown_state_is_recorded_without_native_execution(self):
        m = Memory()
        m.put(m.text, b'UnknownOriginal'.ljust(16, b'\0'))
        result = reader.read_hunting_radar_behavior(m.read, m.base)
        state = result['cases'][0]['sections']['persist']['groups'][1]['states'][0]
        self.assertEqual(state['state'], 'UnknownOriginal')
        self.assertFalse(state['recognized_radar_state'])

    def test_actual_150849_case_has_empty_add_but_nonempty_persist(self):
        # The REAL capture supplies only the observed original case bytes.
        # Referents below are explicitly synthetic: they do not prove that
        # this real1113 state is Radar or Radar_All.
        source = Path(__file__).with_name('activity_resources_20261101_150849.json')
        raw_source = source.read_bytes()
        self.assertEqual(hashlib.sha256(raw_source).hexdigest(),
                         'a10d62f65dd9edf759c7528fe37e702c4a071aa18323cd3f0e55cb4750c0de9c')
        case = bytes.fromhex(json.loads(raw_source)['snapshot']['hunting_radar']['cases'][0]['raw'])
        m = Memory()
        m.put(m.elements + 0x78 + 0x58,
              struct.pack('<QQQ', m.cases, m.cases + 0xb0, m.cases + 0xb0))
        m.put(m.cases, case)
        ptrs, end, _ = struct.unpack_from('<QQQ', case, 0x48)
        meta, meta_end, _ = struct.unpack_from('<QQQ', case, 0x60)
        self.assertEqual(end - ptrs, 8)
        self.assertEqual(meta_end - meta, 4)
        m.put(ptrs, struct.pack('<Q', m.state))
        m.put(meta, struct.pack('<BBH', 44, 0, 1))
        result = reader.read_hunting_radar_behavior(m.read, m.base)
        captured = result['cases'][0]
        self.assertEqual(captured['sex'], 0)
        self.assertEqual(captured['size_flags'], [1, 1, 1])
        self.assertEqual(captured['redo_add_when_add_layer_raw'], 0)
        self.assertEqual(captured['sections']['add']['groups'], [])
        self.assertEqual(len(captured['sections']['persist']['groups']), 1)
        self.assertEqual(captured['sections']['remove']['groups'], [])

    def test_all_three_native_sections_are_read(self):
        m = Memory()
        # Reuse identical stable immutable compact vectors in all phases.
        raw = bytearray(m.read(m.cases, 0xb0))
        common = bytes(raw[0x40:0x78])
        raw[8:0x40] = common
        raw[0x78:0xb0] = common
        m.put(m.cases, raw)
        result = reader.read_hunting_radar_behavior(m.read, m.base)
        sections = result['cases'][0]['sections']
        self.assertEqual(list(sections), ['add', 'persist', 'remove'])
        self.assertTrue(all(s['groups'][1]['states'][0]['state'] == 'Radar'
                            for s in sections.values()))

    def test_missing_key_is_explicit_and_stable(self):
        m = Memory()
        m.put(m.node + 8, bytes(8))
        result = reader.read_hunting_radar_behavior(m.read, m.base)
        self.assertTrue(result['missing'])
        self.assertEqual(result['cases'], [])
        self.assertNotIn('element', result)

    def test_wrong_index_or_element_id_rejected(self):
        for index in (0, 2, 1113):
            with self.subTest(index=index):
                m = Memory()
                m.put(m.node + 0x104, struct.pack('<I', index))
                with self.assertRaisesRegex(ValueError, 'ID mismatch|index bounds'):
                    reader.read_hunting_radar_behavior(m.read, m.base)

    def test_case_and_compact_vector_bounds(self):
        for address, data in (
            (Memory.elements + 0x78 + 0x58,
             struct.pack('<QQQ', Memory.cases, Memory.cases + 65 * 0xb0,
                         Memory.cases + 65 * 0xb0)),
            (Memory.cases + 0x60,
             struct.pack('<QQQ', Memory.metadata, Memory.metadata + 3,
                         Memory.metadata + 4)),
            (Memory.cases + 0x48,
             struct.pack('<QQQ', Memory.pointers, Memory.pointers + 16,
                         Memory.pointers + 8)),
        ):
            m = Memory()
            m.put(address, data)
            with self.assertRaisesRegex(ValueError, 'vector bounds'):
                reader.read_hunting_radar_behavior(m.read, m.base)

    def test_meta_count_must_match_pointer_count(self):
        m = Memory()
        m.put(m.metadata + 2, struct.pack('<H', 2))
        with self.assertRaisesRegex(ValueError, 'count/pointer count'):
            reader.read_hunting_radar_behavior(m.read, m.base)

    def test_hash_cycle_duplicate_and_hash_header_bounds(self):
        for location, data, expected in (
            (Memory.node + 0x108, struct.pack('<Q', Memory.node), 'cycle'),
            (Memory.node, struct.pack('<i', 1113), 'duplicate'),
            (Memory.table + 0xa0, bytes(4), 'hash bounds'),
        ):
            m = Memory()
            m.put(location, data)
            with self.assertRaisesRegex(ValueError, expected):
                reader.read_hunting_radar_behavior(m.read, m.base)

    def test_every_observed_owner_and_payload_is_rechecked(self):
        for changed in (0x6ee5058, Memory.world + 0x398,
                        Memory.table, Memory.buckets, Memory.node,
                        Memory.elements + 0x78, Memory.cases,
                        Memory.pointers, Memory.metadata, Memory.state, Memory.text):
            with self.subTest(address=changed):
                m = Memory()
                seen = set()

                def unstable(address, size):
                    raw = m.read(address, size)
                    if address == changed:
                        if address in seen:
                            return bytes([raw[0] ^ 1]) + raw[1:]
                        seen.add(address)
                    return raw

                with self.assertRaisesRegex(ValueError, 'snapshot changed'):
                    reader.read_hunting_radar_behavior(unstable, m.base)

    def test_budget_includes_stability_pass_and_type_validation(self):
        m = Memory()
        full = reader.read_hunting_radar_behavior(m.read, m.base)['bytes_read']
        with self.assertRaisesRegex(ValueError, 'budget'):
            reader.read_hunting_radar_behavior(m.read, m.base, byte_limit=full - 1)
        self.assertEqual(reader.read_hunting_radar_behavior(
            m.read, m.base, byte_limit=full)['bytes_read'], full)
        for limit in (True, 4.0, 0, -1, 17 * 1024 * 1024):
            with self.assertRaises(ValueError):
                reader.read_hunting_radar_behavior(m.read, m.base, byte_limit=limit)
        for base in (True, 4.0, 0, 0x800000000000):
            with self.assertRaises(ValueError):
                reader.read_hunting_radar_behavior(m.read, base)
        with self.assertRaisesRegex(ValueError, 'short read/type'):
            reader.read_hunting_radar_behavior(lambda p, n: bytearray(n), m.base)
        with self.assertRaisesRegex(ValueError, 'short read/type'):
            reader.read_hunting_radar_behavior(lambda p, n: bytes(n - 1), m.base)

    def test_atom_limits_and_known_category_null_pointer(self):
        for content in (b'X' * 128, b'\xff\0'.ljust(128, b'\0')):
            m = Memory()
            m.put(m.text, content)
            with self.assertRaisesRegex(ValueError, 'atom'):
                reader.read_hunting_radar_behavior(m.read, m.base)
        m = Memory()
        m.put(m.pointers + 8, bytes(8))
        with self.assertRaisesRegex(ValueError, 'read bounds'):
            reader.read_hunting_radar_behavior(m.read, m.base)


if __name__ == '__main__':
    unittest.main()

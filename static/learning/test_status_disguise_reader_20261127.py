"""Run the pure Node reader tests and verify their saved-byte evidence."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import unittest


LEARNING = Path(__file__).resolve().parent
ROOT = LEARNING.parents[3]
MALL = LEARNING.parent / 'mall'
READER = LEARNING / 'status_disguise_reader.js'
EVIDENCE = {
    'gender_disguise_guard_expansion_20261127.json':
        'fe0dd2860b7ce8bbdbe9279dd1ef6df6b8368fdb6bc815e6c6debff0e6e73039',
    'gender_disguise_guard_owner_20261127.json':
        '391b9315010c057a3724f84d3b795e805e7f43c771a76aa3a3af31bfbb6801a2',
}
DUMP_SHA = 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'
MAP_SHA = 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638'


class StatusDisguiseReaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        node = shutil.which('node')
        if node is None:
            raise RuntimeError('node is required to execute the reader tests')
        result = subprocess.run(
            [node, str(LEARNING / 'test_status_disguise_reader_20261127.js')],
            cwd=ROOT, capture_output=True, text=True, timeout=15, check=True,
        )
        cls.node = json.loads(result.stdout)
        cls.documents = {name: json.loads((MALL / name).read_text('utf-8'))
                         for name in EVIDENCE}
        owner = cls.documents['gender_disguise_guard_owner_20261127.json']
        expansion = cls.documents['gender_disguise_guard_expansion_20261127.json']
        cls.windows = [owner['windows']['rid_dictionary_lookup'],
                       owner['windows']['registry_getter'], expansion['window']]
        cls.guards = {va: bytes.fromhex(raw) for va, raw in cls.node['guards']}

    def test_node_behavior_suite(self):
        self.assertEqual(self.node['suite'], 'status_disguise_reader')
        self.assertEqual(self.node['cases'], 381)
        self.assertEqual(self.node['groups'], {
            'encoding': 256, 'registry': 13, 'scope': 16, 'dictionary': 5, 'rejection': 20,
            'code': 8, 'io': 3, 'stability': 49, 'budget': 9, 'isolation': 2,
        })
        self.assertEqual(self.node['budget'], {
            'max_ms': 20, 'max_bytes': 4096, 'max_nodes': 64,
            'observed_bytes': {'hit63': 4060, 'hit64': 4083},
        })

    def test_evidence_file_identity(self):
        source = READER.read_text('utf-8')
        for name, expected in EVIDENCE.items():
            with self.subTest(source=name):
                self.assertEqual(hashlib.sha256((MALL / name).read_bytes()).hexdigest(), expected)
                self.assertIn(expected, source)

    def test_full_source_windows(self):
        for window in self.windows:
            with self.subTest(start=window['start_va']):
                raw = bytes.fromhex(window['raw_hex'])
                self.assertEqual(len(raw), window['size'])
                self.assertEqual(int(window['end_va_exclusive'], 16) -
                                 int(window['start_va'], 16), len(raw))
                self.assertEqual(hashlib.sha256(raw).hexdigest(), window['sha256'])

    def test_guards_equal_evidence_slices(self):
        expected = [(0x19d58f0, 107, self.windows[0]),
                    (0x1cfdf70, 117, self.windows[1]),
                    (0x1b94ee1, 80, self.windows[2]),
                    (0x1b951b4, 128, self.windows[2])]
        self.assertEqual(set(self.guards), {va for va, _, _ in expected})
        self.assertEqual(sum(map(len, self.guards.values())), 432)
        for va, size, window in expected:
            with self.subTest(guard=hex(va)):
                start = va - int(window['start_va'], 16)
                self.assertEqual(self.guards[va], bytes.fromhex(window['raw_hex'])[start:start + size])
                self.assertEqual(len(self.guards[va]), size)

    def test_saved_dump_identity_and_mapped_windows(self):
        dump = ROOT / 'analysis/protect/out/client_text_nr2.bin'
        map_path = dump.with_suffix('.map.json')
        with dump.open('rb') as handle:
            self.assertEqual(hashlib.file_digest(handle, 'sha256').hexdigest(), DUMP_SHA)
        self.assertEqual(hashlib.sha256(map_path.read_bytes()).hexdigest(), MAP_SHA)
        self.assertIn(DUMP_SHA, READER.read_text('utf-8'))
        mapping = json.loads(map_path.read_text('utf-8'))
        self.assertEqual(mapping['base'], 0x400000)
        for document in self.documents.values():
            self.assertEqual(document['source']['sha256'], DUMP_SHA)
            self.assertEqual(document['source']['map_sha256'], MAP_SHA)
        with dump.open('rb') as handle:
            for window in self.windows:
                with self.subTest(start=window['start_va']):
                    va = int(window['start_va'], 16)
                    regions = [r for r in mapping['regions']
                               if r['va'] <= va and va + window['size'] <= r['va'] + r['size']]
                    self.assertEqual(len(regions), 1)
                    region = regions[0]
                    offset = region['off'] + va - region['va']
                    self.assertEqual(offset, window['dump_offset'])
                    handle.seek(offset)
                    self.assertEqual(handle.read(window['size']), bytes.fromhex(window['raw_hex']))

    def test_original_byte_branch_semantics(self):
        raw = self.guards[0x1b951b4]
        # movzx eax,[rbx+1c4]; add al,25h; jz 1b95234.
        self.assertEqual(raw[:11].hex(), '0fb683c401000004257475')
        self.assertEqual(0x1b951b4 + 11 + raw[10], 0x1b95234)
        self.assertEqual([value for value in range(256) if (value + 0x25) & 0xff == 0], [0xdb])

    def test_original_empty_cache_branch(self):
        start = 0x1b94ee1
        raw = self.guards[start]
        self.assertEqual(raw[:3].hex(), '488b1d')
        self.assertEqual(start + 7 + int.from_bytes(raw[3:7], 'little', signed=True), 0x67efa30)
        self.assertEqual(raw[7:12].hex(), '4885db7544')
        self.assertEqual(start + 12 + raw[11], 0x1b94f31)
        self.assertEqual(raw[0x34:0x3d].hex(), '498bd6b901000000e8')
        self.assertEqual(start + 0x41 + int.from_bytes(raw[0x3d:0x41], 'little', signed=True), 0x19d58f0)
        self.assertEqual(raw[0x41:0x47].hex(), '488bd8488905')
        self.assertEqual(start + 0x4b + int.from_bytes(raw[0x47:0x4b], 'little', signed=True), 0x67efa30)


if __name__ == '__main__':
    unittest.main(verbosity=2)

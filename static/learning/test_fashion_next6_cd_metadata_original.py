"""争竹、让竹原 SkillLogical 指定记录的离线元数据证据。"""
import hashlib
import json
import struct
import unittest

from static.mall.fashion_resources.parse_skill_logical_source import (
    Reader, SCHEMA, SCHEMA_SHA, SOURCE, SOURCE_SHA, entry_row, schema,
)


RECORDS = {
    20182624: (262775, 2146, '0d62471ffbc39f17dd088a0e0b178c4c46c7f890a6511390476e983035ce817e'),
    20182646: (292025, 2154, 'ae058a6b4bdb8f972edf1f5deb4042be8801e2bb9990a6754bec8eafde0084ff'),
}
VECTORS = {
    20182624: {
        'm_nGCDGroupIDArray': (264190, '<2i', (0, 53), '020000000000000035000000'),
        'm_fGCDLengthArray': (264206, '<2f', (1000., 300000.), '0200000000007a44007c9248'),
        'm_fGCDFactorArray': (264004, '<2f', (1., 1.), '020000000000803f0000803f'),
    },
    20182646: {
        'm_nGCDGroupIDArray': (293450, '<2i', (0, 53), '020000000000000035000000'),
        'm_fGCDLengthArray': (293466, '<2f', (1000., 300000.), '0200000000007a44007c9248'),
        'm_fGCDFactorArray': (293264, '<2f', (1., 1.), '020000000000803f0000803f'),
    },
}


class OriginalCooldownMetadataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = SOURCE.read_bytes()
        cls.rooms_path = SOURCE.with_name('teeterboard_placement_original.json')
        cls.rooms_raw = cls.rooms_path.read_bytes()
        cls.rooms = json.loads(cls.rooms_raw)['rooms']
        cls.fields = schema()

    def test_carrier_schema_and_exact_target_records(self):
        self.assertEqual(hashlib.sha256(self.raw).hexdigest(), SOURCE_SHA)
        self.assertEqual(hashlib.sha256(SCHEMA.read_bytes()).hexdigest(), SCHEMA_SHA)
        self.assertEqual(hashlib.sha256(self.rooms_raw).hexdigest(),
                         '67047101243f9d1b2e8fd20ce83c097c0463ec83c16d507c3fc63624b22d2ec8')
        for spell, (offset, length, digest) in RECORDS.items():
            with self.subTest(spell=spell):
                record = Reader(self.raw, offset).record(self.fields)
                retained = self.rooms[str(spell)]
                self.assertEqual(retained['record'], dict(offset=offset, length=length, sha256=digest))
                self.assertEqual(record['length'], length)
                self.assertEqual(record['sha256'], digest)
                self.assertEqual(record['fields']['m_nSkillID'], spell)
                self.assertEqual(record['fields']['m_fCDLength'], 300000.)
                self.assertEqual(record['fields']['m_eCdCheckType'], 2)
                self.assertEqual(entry_row(record['fields']), retained['root'])

    def test_material_only_adds_the_two_original_cooldown_groups(self):
        baseline_path = SOURCE.parents[4] / (
            'fashion_continue_20261126/next6_metadata_binding_teeterboard_placement_original_before.json')
        baseline_raw = baseline_path.read_bytes()
        self.assertEqual(hashlib.sha256(baseline_raw).hexdigest(),
                         '98949155a85dbc87cd98a21c958229db65546fafadd40899932c8e42410b2fbe')
        current = json.loads(self.rooms_raw)
        for spell, vectors in VECTORS.items():
            groups = [dict(id=gid, duration_ms=duration, factor=factor)
                      for gid, duration, factor in zip(
                          vectors['m_nGCDGroupIDArray'][2], vectors['m_fGCDLengthArray'][2],
                          vectors['m_fGCDFactorArray'][2], strict=True)]
            self.assertEqual(current['rooms'][str(spell)]['cooldown'].pop('groups'), groups)
        self.assertEqual((json.dumps(current, ensure_ascii=False, indent=2) + '\n').encode(), baseline_raw)

    def test_gcd_vectors_from_independent_fixed_byte_spans(self):
        for spell, vectors in VECTORS.items():
            with self.subTest(spell=spell):
                record = Reader(self.raw, RECORDS[spell][0]).record(self.fields)
                decoded = {}
                for name, (offset, fmt, expected, hex_bytes) in vectors.items():
                    end = offset + 4 + struct.calcsize(fmt)
                    raw = self.raw[offset:end]
                    self.assertEqual(record['spans'][name], (offset, end))
                    self.assertEqual(raw.hex(), hex_bytes)
                    self.assertEqual(struct.unpack_from('<I', raw)[0], 2)
                    values = struct.unpack_from(fmt, raw, 4)
                    self.assertEqual(values, expected)
                    self.assertEqual(tuple(record['fields'][name]), values)
                    decoded[name] = values
                groups = tuple(zip(decoded['m_nGCDGroupIDArray'], decoded['m_fGCDLengthArray'],
                                   decoded['m_fGCDFactorArray'], strict=True))
                self.assertEqual(groups, ((0, 1000., 1.), (53, 300000., 1.)))


if __name__ == '__main__':
    unittest.main()

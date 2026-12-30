"""Extract verified direct attacks from the installed TeamFight_XLC skill table."""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

from compression import zstd
from Crypto.Cipher import AES

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE.parent / 'mall/fashion_resources'))
from parse_skill_logical_source import Reader, entry_row, schema


SKILLS = (99510, 99516, 99540, 99210, 99215, 99344, 99574, 99570, 99584, 99582, 99590, 99591, 99604, 99600)
FIELDS = ('m_eLifeDamageType', 'm_nLifeDamageValue', 'm_fLifeDamageFactor', 'm_fLifeDamageParam', 'm_fGongLiDamageFactor')


def main():
    offset = 42007242
    archive = ROOT / 'SFC/TableBin.sfc'
    with archive.open('rb') as stream:
        stream.seek(offset)
        size, = struct.unpack('<I', stream.read(4))
        encoded = zstd.decompress(stream.read(size))
    prefix = encoded[:encoded[0] + 1]
    key = struct.pack('<4I', 0xf12512ff, 0x3692f177, 0x72af66f2, 0xbf55f3ab)
    iv = (b'0' + prefix[1:]).ljust(16, b'\0')[:16]
    raw = AES.new(key, AES.MODE_CBC, iv=iv).decrypt(encoded[len(prefix) + 384:])
    pad = raw[-1]
    assert 1 <= pad <= 16 and raw[-pad:] == bytes([pad]) * pad
    raw = raw[:-pad]
    assert sha256(raw).hexdigest() == '4edb97f37edcb030c0016036ea0a9ef96c2afff18f2cccca81d6c769ac318e66'
    reader = Reader(raw)
    reader.prefix('stSkillLogicalTable')
    reader.prefix('stSkillLogicalTable')
    reader.count(1)
    capture = HERE.parent / 'feature_resources/runtime_20261029_082307/skills.json'
    heads = {row['id']: row['words'] for row in json.loads(capture.read_bytes())['rows'] if row['id'] in SKILLS}
    count, fields = reader.scalar('I'), schema()
    attacks = {}
    for _ in range(count):
        record = reader.record(fields)
        row = record['fields']
        sid = row['m_nSkillID']
        if sid not in SKILLS:
            continue
        assert not row['m_kSubSkillsArray'] and all(row[name] is None for name in
            ('LogicFunc', 'PreCastFunc', 'NeedsStatusFunc', 'SelectPositionFunc'))
        values = {name: row[name] for name in FIELDS}
        assert list(values.values()) == list(struct.unpack('<iifff', struct.pack('<5I', *heads[sid][24:29])))
        assert row['m_fCastLength'] == struct.unpack('<f', struct.pack('<I', heads[sid][23]))[0]
        selection = entry_row(row)['selection']
        assert selection['identity'] == selection['refPoint'] == 0
        if selection['method'] in (2, 5):
            selection.update(angle=row['m_fSelectAngle'], width=row['m_fSelectWide'], height=row['m_nSelectHeight'],
                             distanceOffset=row['m_fSelectDistanceOffset'], directionOffset=row['m_fSelectDirectionOffset'])
        else:
            assert selection['method'] == 0
        attacks[sid] = dict(id=sid, fields=values, selection=selection, behavior_id=row['m_nBehaviorID'],
                            cooldown=dict(length_ms=row['m_fCDLength']), cast_ms=row['m_fCastLength'],
                            gcd_ms=max(row['m_fGCDLengthArray'], default=0),
                            offset=record['offset'], sha256=record['sha256'])
    assert len(attacks) == len(SKILLS)
    reader.prefix('QSSplitTableBase')
    reader.count(1)
    assert reader.scalar('I') == 0
    reader.prefix('GameObj')
    reader.count(2)
    assert reader.string() == 'Data.Table.SkillLogical.SkillLogical_TeamFight_XLC'
    assert reader.scalar('I') == 0x400 and reader.offset == len(raw)
    result = dict(source=dict(archive='SFC/TableBin.sfc', offset=offset, sha256=sha256(encoded).hexdigest()), nodes=attacks)
    (HERE / 'family_feitian_attacks.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()

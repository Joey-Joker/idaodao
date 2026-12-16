"""复核安装包中的道法天地·破军原技能行和三式动作。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

from compression import zstd
from Crypto.Cipher import AES

HERE = Path(__file__).resolve().parent
STATIC = HERE.parent
sys.path.insert(0, str(STATIC / 'mall/fashion_resources'))
sys.path.insert(0, str(STATIC))
from mall.decode_common_reward_ptt_20261112 import path_hash
from parse_skill_logical_source import Reader as LogicalReader, schema as logical_schema
from parse_youyu_fixed_original_behaviors import YouyuReader, base
from extract_cylinder_binary_schemas import schema as native_schema

ARCHIVE = HERE.parents[3] / 'SFC/TableBin.sfc'
INDEX_SHA = '73ca232accb38b7e6e9f6315e62572e3480043d60d13cbb48a3ac40c1b646c21'
KEY = struct.pack('<4I', 0xf12512ff, 0x3692f177, 0x72af66f2, 0xbf55f3ab)
LOGICAL_NAME = 'Data.Table.SkillLogical.MenPai.SkillLogicalZW'
BEHAVIOR_NAME = 'Data.Table.SkillBehavior.MenPai.SkillBehaviorZW'
ROOT = 18101601
STAGES = (18101701, 18101801, 18101901)
ROW_SHA = {
    ROOT: 'dfe941f44264dfc43063acc93a334b1e0a8f040bd2d0220d65c708ebdc9daa40',
    18101701: '5669ccbc29dee792666a41c3d2fb694cb8369031d7bf3d906b2a39ab644d5b47',
    18101801: 'a763863c5f4298bf6cdd58ff7a3e3afb756c9fcbac05fd1e16d1e71bdd1f7b98',
    18101901: 'd62262372d2c9824e7e26c4cd3b170e00268bd94b5788ab52e6a78f38672fba2',
}
ACTION_SPANS = {
    18101701: (442703, 446288, '4234f1187473bce68e0015255adb7e48511bac54776339532afe7678682f1659'),
    18101801: (446288, 448920, '71e261fad48ef5154810fc0b12527507ffca2d8eb8745f9f24f59ed7ffd7acd0'),
    18101901: (448920, 452532, '04a5269eca79832794b2246685aef3269c7fbf7db5ff6affbd8d184d35372fa0'),
    181098: (253515, 254456, '85c238ab7de8c98816957e8d83b61ece61721c9ccae4b40c2efbe31470646a3a'),
}
REFLECTION = (
    ('m_vecMoveBehaviorSet', 'move', 0x4a64f30, 0x4a65442),
    ('m_kDamageBehaviorSet', 'damage', 0x4a53bd0, 0x4a544c6),
)


def source(stream, index, name, expected_offset, expected_sha):
    offset = index[path_hash('Cache\\' + name.replace('.', '\\') + '.bin')]
    assert offset == expected_offset, name
    stream.seek(offset)
    size, = struct.unpack('<I', stream.read(4))
    assert 0 < size <= 8 * 1024 * 1024, name
    encoded = zstd.ZstdDecompressor().decompress(stream.read(size), max_length=8 * 1024 * 1024)
    prefix = encoded[:encoded[0]+1]
    iv = (b'0' + prefix[1:]).ljust(16, b'\0')[:16]
    plain = AES.new(KEY, AES.MODE_CBC, iv=iv).decrypt(encoded[len(prefix)+384:])
    padding = plain[-1]
    assert 1 <= padding <= 16 and plain[-padding:] == bytes([padding]) * padding, name
    raw = plain[:-padding]
    assert raw.startswith(prefix + prefix) and sha256(raw).hexdigest() == expected_sha, name
    return raw, dict(name=name, archive_offset=offset, sha256=expected_sha)


def logical_rows(raw):
    reader = LogicalReader(raw)
    reader.prefix('stSkillLogicalTable')
    reader.prefix('stSkillLogicalTable')
    reader.count(1)
    count = reader.scalar('I')
    assert count == 846
    schema = logical_schema()
    out = {}
    for _ in range(count):
        row = reader.record(schema)
        f = row['fields']
        skill = f['m_nSkillID']
        if skill in ROW_SHA:
            assert skill not in out and row['sha256'] == ROW_SHA[skill]
            assert f['m_nCastGroupID'] == ROOT and f['m_nCastGroupSN'] == (ROOT, *STAGES).index(skill)
            out[skill] = {key: row[key] for key in ('offset', 'length', 'sha256', 'fields')}
    reader.prefix('QSSplitTableBase')
    reader.count(1)
    assert reader.scalar('I') == 0
    reader.prefix('GameObj')
    reader.count(2)
    assert reader.string() == LOGICAL_NAME and reader.scalar('I') == 0x400 and reader.offset == len(raw)
    assert tuple(out[ROOT]['fields']['m_kSubSkillsArray']) == STAGES and out.keys() == ROW_SHA.keys()
    return out


class ActionReader(YouyuReader):
    def record(self, kind):
        if kind != 'damage':
            return super().record(kind)
        start = self.offset
        fields = base.SCHEMAS[kind]
        assert self.scalar('H') == len(fields)
        out = {}
        for field in fields:
            key = field['field']
            if key == 'm_TextColor':
                assert self.scalar('H') == 4
                out[key] = [self.scalar('B') for _ in range(4)]
            else:
                out[key] = self.scalar(base.SCALARS[field['constructor']])
        self.trace.append((kind, start, self.offset, out))
        return out


def action_rows(raw):
    for member, kind, start, end in REFLECTION:
        base.SCHEMAS[kind] = native_schema(start, end)
        base.ATOM_TYPES[member] = kind
    out = {}
    for behavior, (start, end, digest) in ACTION_SPANS.items():
        header = struct.pack('<Hi', len(base.SCHEMAS['skill']), behavior)
        assert raw.count(header) == 1 and raw[start:start+len(header)] == header
        reader = ActionReader(raw, start)
        record = reader.record('skill')
        assert record['mID'] == behavior and reader.offset == end
        assert raw[end:end+2] == header[:2] and record['_serialized_sha256'] == digest
        element, = record['mBehaviorElements']
        actions = {}
        for role in ('mAttackerInfos', 'mDefenderInfos', 'mPuppetInfos', 'mAffectedInfos'):
            rows = []
            for strike in element[role]:
                for case in strike['mBehaviorCases']:
                    atom = case['mBehaviorAtom']
                    rows.append({
                        'strike_offset': strike['_serialized_offset'],
                        'case_offset': case['_serialized_offset'],
                        'actions': {
                            field: [{k: item[k] for k in keys} for item in atom[field]]
                            for field, keys in {
                                'm_vecMoveBehaviorSet': ('m_nSignature', 'mEnable', 'm_fLeftTime', 'm_fTime', 'm_fDis'),
                                'm_vecAnimationBehaviorSet': ('mEnable', 'm_fLeftTime', 'm_fTime', 'm_nBaseAnimation', 'm_nExtraAnimation'),
                                'm_vecEffectBehaviorSet': ('mEnable', 'm_fLeftTime', 'fxName', 'nodeName', 'targetRole'),
                                'm_kDamageBehaviorSet': ('m_nSignature', 'mEnable', 'm_fLeftTime', 'm_fDamageRatio'),
                                'm_vecBuffBehaviorSet': ('mEnable', 'm_fLeftTime', 'm_fTime', 'm_nBuffID'),
                            }.items() if atom[field]
                        },
                    })
            actions[role] = rows
        out[behavior] = dict(offset=start, length=end-start, sha256=digest, actions=actions)
    return out


def main():
    with ARCHIVE.open('rb') as stream:
        assert struct.unpack('<III', stream.read(12)) == (0x1a434653, 4, 11011)
        table = stream.read(11011 * 12)
        assert sha256(table).hexdigest() == INDEX_SHA
        index = dict(struct.iter_unpack('<QI', table))
        raw, logical = source(stream, index, LOGICAL_NAME, 383002077,
                              '601c7a0951e695231176c064b27dcc3ea38fc0180448c7c6cee01fdcd3132097')
        rows = logical_rows(raw)
        raw, behaviors = source(stream, index, BEHAVIOR_NAME, 178680735,
                                 'bb8c0661a065a1e90fc489b4218a2808e354e30e4e0ed8f26f6c64675cbaa0b4')
        actions = action_rows(raw)
    print(json.dumps(dict(archive_index_sha256=INDEX_SHA, logical_source=logical, behavior_source=behaviors,
                          logical_rows=rows, behavior_rows=actions), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

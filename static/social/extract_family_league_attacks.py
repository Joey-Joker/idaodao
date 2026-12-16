"""从原 SkillLogical_BPLS 提取天火岛护卫及火炮的命中与施法数据。"""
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


OFFSET = 366002821
TABLE = 'Data.Table.SkillLogical.SkillLogical_BPLS'
SHA = '5d653b17d56423897ce706f9f345e6d40652f410956f9fd925afebb889cb5e66'
SKILLS = (903050, 903101, 903135, 903136)
DAMAGE_FIELDS = ('m_eLifeDamageType', 'm_nLifeDamageValue', 'm_fLifeDamageFactor',
                 'm_fLifeDamageParam', 'm_fGongLiDamageFactor')


def main():
    archive = ROOT / 'SFC/TableBin.sfc'
    with archive.open('rb') as stream:
        stream.seek(OFFSET)
        size, = struct.unpack('<I', stream.read(4))
        encoded = zstd.decompress(stream.read(size))
    prefix = encoded[:encoded[0]+1]
    key = struct.pack('<4I', 0xf12512ff, 0x3692f177, 0x72af66f2, 0xbf55f3ab)
    raw = AES.new(key, AES.MODE_CBC, iv=(b'0'+prefix[1:])[:16]).decrypt(encoded[len(prefix)+384:])
    pad = raw[-1]
    if not 1 <= pad <= 16 or raw[-pad:] != bytes([pad])*pad or sha256(raw[:-pad]).hexdigest() != SHA:
        raise ValueError('原天火岛逻辑表校验不符')
    reader = Reader(raw[:-pad])
    reader.prefix('stSkillLogicalTable')
    reader.prefix('stSkillLogicalTable')
    reader.count(1)
    count, fields = reader.scalar('I'), schema()
    nodes = {}
    for _ in range(count):
        record = reader.record(fields)
        row = record['fields']
        skill = row['m_nSkillID']
        if skill not in SKILLS:
            continue
        logic = row['LogicFunc']
        if skill == 903135:
            frame, = logic['frames']
            operation, = frame['operations']
            if (frame['conditions'] or operation['operation_name'] != 'CastSkill'
                    or [arg['value'] for arg in operation['arguments']] != ['EventSource', 'EventTarget', '903136', '0', '0']):
                raise ValueError('原护卫蓄力子招绑定不符')
        elif logic is not None:
            raise ValueError('原护卫直接招式包含额外逻辑')
        needs = row['NeedsStatusFunc']
        if skill == 903101:
            frame, = needs['frames']
            buffs = [c['arguments'][2]['value'] for c in frame['conditions']
                     if c['operation_name'] == 'IsHaveBuff']
            if buffs != ['26007', '20928', '20939', '20964', '20965']:
                raise ValueError('原开炮姿态条件已变化')
        if row['m_kSubSkillsArray'] or row['PreCastFunc'] is not None or row['SelectPositionFunc'] is not None or (
                skill != 903101 and needs is not None):
            raise ValueError('原护卫招式的准入条件已变化')
        selection = dict(entry_row(row)['selection'], height=row['m_nSelectHeight'])
        nodes[skill] = dict(fields={name: row[name] for name in DAMAGE_FIELDS}, selection=selection,
                            behavior_id=row['m_nBehaviorID'], cooldown=dict(length_ms=row['m_fCDLength']),
                            gcd_ms=max(row['m_fGCDLengthArray'], default=0), cast_ms=row['m_fCastLength'],
                            offset=record['offset'], sha256=record['sha256'])
    reader.prefix('QSSplitTableBase')
    reader.count(1)
    empty = reader.scalar('I')
    reader.prefix('GameObj')
    reader.count(2)
    if (nodes.keys() != set(SKILLS) or empty != 0 or reader.string() != TABLE
            or reader.scalar('I') != 0x400 or reader.offset != len(reader.raw)):
        raise ValueError('原天火岛逻辑表结构变化')
    result = dict(source=dict(file='SFC/TableBin.sfc', offset=OFFSET, table=TABLE, sha256=SHA),
                  nodes=nodes)
    (HERE / 'family_league_attacks.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    main()

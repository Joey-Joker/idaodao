"""燕回已引用Buff、161141规避文案和攻击取消条件的原包复核。"""
import json
import struct

from compression import zstd
from static import story_xueyi_tutorial_buff_resolution as buff
from static.skill_semantics import audit_zhenwu_181538_external_skill_tables as archive


def audit():
    fields = buff.schema()
    tables = []
    targets = (1002, 161140, 161141, 161300)
    with archive.ARCHIVE.open('rb') as stream:
        entries, index = archive.archive_index(stream)
        for name in ('Data.Table.BuffLogical.BuffLogicalGEN', 'Data.Table.BuffLogical.MenPai.BuffLogicalHS'):
            path = 'Cache\\' + name.replace('.', '\\') + '.bin'
            offset = entries[archive.path_hash(path)]
            stream.seek(offset)
            size, = struct.unpack('<I', stream.read(4))
            compressed = stream.read(size)
            carrier = zstd.ZstdDecompressor().decompress(compressed)
            plain, proof = buff.unwrap(carrier)
            parsed = buff.parse_table(plain, fields, targets)
            assert parsed['tail']['logical_name'] == name
            tables.append(dict(object=name, archive_offset=offset,
                               compressed_sha256=buff.sha(compressed), unwrap=proof, parsed=parsed))
    ids = [row['fields']['dwBuffID'] for t in tables for row in t['parsed']['target_rows']]
    assert sorted(ids) == list(targets), ids
    return dict(archive=str(archive.ARCHIVE), index_sha256=index, schemas=fields, tables=tables,
                conclusions=[
                    '1002 PersistFunc明确ModifyStatus(StatusBind,1)，不是规避授予。',
                    '161300 SkillOutFunc只屏蔽ID1101010，不能据此授予免伤。',
                    '161141原说明为燕回落地之前规避所有攻击；当前武曲长说明为大部分攻击，分类尚未闭合。',
                    '161141 SkillOutFunc在技能Category1为1或2时DestructBuff；其余八个QS槽均空。',
                    '未在本项证据中确认161141授予者、实际落地移除或受击规避判定。'],
                runtime_observed=False, grants_added=False)


if __name__ == '__main__':
    print(json.dumps(audit(), ensure_ascii=False, indent=2))

"""读取已有安装包燕回行为；历史反射字段不等同于客户端运行证据。"""
import hashlib
import json
from pathlib import Path
import struct

from static.skill_semantics.audit_zhenwu_181538_external_skill_tables import ARCHIVE, archive_index, member
from static.skill_semantics.audit_zhenwu_shouzhong_sword_source import ActionReader, base, native_schema, REFLECTION
from static import current_listen_static as captured

EXTRA = (
    ('m_kResidueEffectBehaviorSet', 'residue', 0x4a50b70, 0x4a51bf3),
    (None, 'residue_config', 0x4a51c00, 0x4a529bf),
    ('m_kCommonStateSwitchBehaviorSet', 'common_state', 0x4a1b180, 0x4a1b73a),
)


class Reader(ActionReader):
    def record(self, kind):
        if kind not in ('residue', 'residue_config'):
            return super().record(kind)
        start = self.offset
        fields = base.SCHEMAS[kind]
        count = self.scalar('H')
        assert count == len(fields), (kind, count, len(fields))
        out = {}
        for field in fields:
            key, ctor = field['field'], field['constructor']
            if key == 'mResidueConfig':
                out[key] = self.record('residue_config')
            elif key == 'mColor':
                # 0x4a52637: Vector4Template，成员大小0x10。
                assert self.scalar('H') == 4
                out[key] = [self.scalar('f') for _ in range(4)]
            elif key == 'mAttachedAvatars':
                count = self.scalar('I')
                assert count <= 4096, count
                out[key] = [self.scalar('i') for _ in range(count)]
            elif ctor in ('0x70c4e0', '0x70c440'):
                out[key] = self.string(key)
            else:
                out[key] = self.scalar(base.SCALARS[ctor])
        out.update(_serialized_offset=start, _serialized_bytes=self.offset-start,
                   _serialized_sha256=hashlib.sha256(self.raw[start:self.offset]).hexdigest())
        self.trace.append((kind, start, self.offset, out))
        return out


def audit():
    schemas = {}
    for field, kind, start, end in (*REFLECTION, *EXTRA):
        base.SCHEMAS[kind] = base.normalize(kind, native_schema(start, end))
        if field:
            base.ATOM_TYPES[field] = kind
        schemas[kind] = dict(start=hex(start), end=hex(end), fields=base.SCHEMAS[kind],
                             sha256=hashlib.sha256(captured.rd(start, end-start)).hexdigest())
    # 0x49fd891 明确注册 DurationBehaviorTemplate，四个继承字段。
    base.SCHEMAS['fall_down'] = base.SCHEMAS['common_state'][:4]
    base.ATOM_TYPES['m_kFallDownBehaviorSet'] = 'fall_down'
    with ARCHIVE.open('rb') as stream:
        entries, index = archive_index(stream)
        raw, source = member(stream, entries, 'Data.Table.SkillBehavior.MenPai.SkillBehaviorHS', True)
    marker = struct.pack('<Hi', len(base.SCHEMAS['skill']), 161120)
    assert raw.count(marker) == 1
    reader = Reader(raw, raw.index(marker))
    row = reader.record('skill')
    assert row['mID'] == 161120
    assert raw[reader.offset:reader.offset+2] == marker[:2]
    return dict(source=source, historical_capture=str(captured.DUMP_PATH),
                capture_sha256=hashlib.sha256(captured.DUMP).hexdigest(),
                schemas=schemas, row=row, end=reader.offset,
                next_id=struct.unpack_from('<i', raw, reader.offset+2)[0],
                runtime_observed=False)


if __name__ == '__main__':
    print(json.dumps(audit(), ensure_ascii=False, indent=2))

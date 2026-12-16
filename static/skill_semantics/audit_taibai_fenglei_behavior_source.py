"""风雷安装包原行为及历史反射；不作为当前客户端执行证据。"""
import hashlib
import json
import struct

from static.skill_semantics import audit_taibai_yanhui_behavior_source as source


class Reader(source.Reader):
    def record(self, kind):
        if kind not in ('motion_blur', 'motion_blur_config', 'camera', 'fade') and not kind.startswith('camera_'):
            return super().record(kind)
        start = self.offset
        fields = source.base.SCHEMAS[kind]
        assert self.scalar('H') == len(fields)
        out = {}
        for field in fields:
            key = field['field']
            if key == 'mConfig':
                out[key] = self.record('motion_blur_config')
            elif key.startswith('s_cbt_'):
                out[key] = self.record('camera_' + key[6:])
            elif key == 'mColor':
                assert self.scalar('H') == 4
                # FadeIn注册成员大小4，ColorARGB四字节；残影另用Vector4。
                out[key] = [self.scalar('B') for _ in range(4)]
            elif key == 'mAttachedAvatars':
                count = self.scalar('I')
                assert count <= 4096
                out[key] = [self.scalar('i') for _ in range(count)]
            elif field['constructor'] == '0x70c4e0':
                out[key] = self.string(key)
            else:
                out[key] = self.scalar(source.base.SCALARS[field['constructor']])
        out.update(_serialized_offset=start, _serialized_bytes=self.offset-start,
                   _serialized_sha256=hashlib.sha256(self.raw[start:self.offset]).hexdigest())
        self.trace.append((kind, start, self.offset, out))
        return out


def audit():
    schemas = source.audit()['schemas']
    # 0x49fcebf以MoveBehaviorTemplate注册该校正向量。
    source.base.ATOM_TYPES['m_kAdjustMoveBehaviorSet'] = 'move'
    for field, kind, start, end in (
        ('m_kMotionBlurEffectBehaviorSet', 'motion_blur', 0x4a4f780, 0x4a50042),
        (None, 'motion_blur_config', 0x4a508a0, 0x4a50b5b),
        ('m_vecDashBehaviorSet', 'dash', 0x4a3b780, 0x4a3c979),
        ('m_vecFadeInEffectBehaviorSet', 'fade', 0x4a3d590, 0x4a3eaca),
    ):
        source.base.SCHEMAS[kind] = source.base.normalize(kind, source.native_schema(start, end))
        if field:
            source.base.ATOM_TYPES[field] = kind
        schemas[kind] = dict(start=hex(start), end=hex(end), fields=source.base.SCHEMAS[kind],
                             sha256=hashlib.sha256(source.captured.rd(start, end-start)).hexdigest())
    fields = source.native_schema(0x4a47b60, 0x4a4aebc)
    camera = fields[:19]
    cursor = 19
    for name, count in (('mtad', 3), ('mtrd', 4), ('shock', 3), ('wave', 2), ('stop', 1), ('follow_cannonball', 5)):
        assert fields[cursor]['field'] == 's_cbt_' + name
        camera.append(fields[cursor])
        source.base.SCHEMAS['camera_' + name] = fields[cursor+1:cursor+1+count]
        cursor += count + 1
    camera.extend(fields[cursor:])
    assert len(camera) == 29
    source.base.SCHEMAS['camera'] = camera
    source.base.ATOM_TYPES['m_vecCameraSet'] = 'camera'
    shock = source.native_schema(0x4a4aed0, 0x4a4b1e2)
    for axis in ('vertical', 'horizontal'):
        source.base.SCHEMAS['camera_shock_' + axis] = shock
    schemas['camera'] = dict(start='0x4a47b60', end='0x4a4aebc', fields=fields,
                            nested_shock_fields=shock,
                            sha256=hashlib.sha256(source.captured.rd(0x4a47b60, 0x4a4b1e2-0x4a47b60)).hexdigest())
    with source.ARCHIVE.open('rb') as stream:
        entries, index = source.archive_index(stream)
        raw, origin = source.member(stream, entries, 'Data.Table.SkillBehavior.MenPai.SkillBehaviorHS', True)
    marker = struct.pack('<Hi', len(source.base.SCHEMAS['skill']), 161070)
    assert raw.count(marker) == 1
    reader = Reader(raw, raw.index(marker))
    row = reader.record('skill')
    assert row['mID'] == 161070 and raw[reader.offset:reader.offset+2] == marker[:2]
    return dict(source=origin, archive_index_sha256=index, schemas=schemas, row=row,
                historical_capture=str(source.captured.DUMP_PATH),
                capture_sha256=hashlib.sha256(source.captured.DUMP).hexdigest(),
                end=reader.offset, next_id=struct.unpack_from('<i', raw, reader.offset+2)[0],
                runtime_observed=False)


if __name__ == '__main__':
    print(json.dumps(audit(), ensure_ascii=False, indent=2))

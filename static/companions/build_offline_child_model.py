"""用原始少女脸型和中性变形生成离线领养外观；不依赖玩家存档。"""
import hashlib
import json
from pathlib import Path
import re
import struct
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
RESOURCES = HERE / 'adoption_resources_20261123'


def main():
    sources = {}
    roots = {}
    for name in ('FaceCustomizationTable', 'PlayerLooksComposeConfigTable'):
        path = RESOURCES / (name + '.xml')
        raw = path.read_bytes()
        sources[name] = dict(file=str(path.relative_to(HERE)), sha256=hashlib.sha256(raw).hexdigest())
        roots[name] = ET.fromstring(re.sub(rb'\[([A-Za-z0-9_]+)\]', rb'\1', raw))
    looks = roots['PlayerLooksComposeConfigTable']
    for tag in ('mPlayerFaceConfig', 'mPlayerHairConfig'):
        assert any(e.get('mID') == '201' and e.get('mSexualType') == '2' for e in looks.iter(tag))
    for tid in (61, 171, 1, 222, 400, 800, 810, 550):
        assert any(e.get('mMakeupID') == str(tid) and e.get('mForLoli', '').lower() == 'true'
                   for e in looks.iter('mFacialMakeupParts'))
    face = next(e for e in roots['FaceCustomizationTable'].iter('mCharFacialParams') if e.get('mFaceID') == '201')
    transforms = []
    for part in face.iter('mFacialCustomLimit'):
        if 'mItemID' not in part.attrib:
            continue
        values = [float(v.attrib['v']) for field in ('mTransLimit', 'mRotateLimit', 'mScaleLimit')
                  for v in part.findall(field + '/m_vDefault/m_vDefault')]
        assert len(values) == 9
        transforms.append(struct.pack('>i9f', int(part.attrib['mItemID']), *values))
    base = struct.pack('>iiiQiiifiii', 2, 201, 201, 0, -1, 61, 171, 1., 1, 222, 400)
    # 未选妆饰用原协议的 -1；颜色版本0，强度0，尺寸/比例1。
    shape = bytearray(88)
    for offset, value in ((0, 810), (4, -1), (8, -1), (12, -1), (16, 800), (28, 550)):
        struct.pack_into('>i', shape, offset, value)
    for offset in (20, 24, 44, 48, 60):
        struct.pack_into('>f', shape, offset, 1.)
    tail = bytearray(124)
    for offset in (4, 8, 24, 28, 36, 68, 92, 104):
        struct.pack_into('>f', tail, offset, 1.)
    struct.pack_into('>i', tail, 108, 1)
    model = base + shape + struct.pack('>i', len(transforms)) + b''.join(transforms) + tail
    data = dict(policy='offline-neutral-young-female-v1', sources=sources,
                gender=2, face=201, hair=201, transform_count=len(transforms), model=model.hex())
    (HERE / 'offline_child_model.json').write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('offline child model:', len(model), 'bytes;', len(transforms), 'original facial parts')


if __name__ == '__main__':
    main()

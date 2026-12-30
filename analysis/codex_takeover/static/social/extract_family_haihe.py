"""从原活动配置、布点与属性表提取血战海河洲的数据。"""
from compression import zstd
from hashlib import sha256
import json
import mmap
from pathlib import Path
import re
import struct
import sys
import xml.etree.ElementTree as ET


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE.parent / 'world_mobs'))
from probe_original_sources import path_hash


def main():
    lua = HERE.parent / 'dungeons/event_chain/common_logic/Common_86591891.lua'
    script = lua.read_bytes()
    panels = {}
    for match in re.finditer(rb'__self:RegEventPanel\((\d+),([^\r\n]+)', script):
        panel, body = match.groups()
        panels[int(panel)] = [[int(slot), int(point)] for slot, point in re.findall(rb', (\d+), 1, "(\d+)", 1', body)]
    assert set(panels) == set(range(1, 13))
    point_ids = {point for entries in panels.values() for _, point in entries}
    source = {'event': {'path': str(lua.relative_to(HERE.parents[1])).replace('\\', '/'),
                        'sha256': sha256(script).hexdigest()}}
    frames = {}
    archive = ROOT / 'Cache/otherbin.sfc'
    with archive.open('rb') as stream:
        magic, version, count = struct.unpack('<III', stream.read(12))
        assert (magic, version) == (0x1a434653, 4)
        entries = dict(struct.iter_unpack('<QI', stream.read(count * 12)))
        for name in ('MonsterPointConfig.xml', 'DesignerStats.xml'):
            path = f'Data\\Server\\level_21hhz\\planes_74305\\{name}'
            offset = entries[path_hash(path)]
            stream.seek(offset)
            size, = struct.unpack('<I', stream.read(4))
            raw = zstd.decompress(stream.read(size))
            frames[name] = raw
            source[name] = dict(path=path, offset=offset, sha256=sha256(raw).hexdigest())
    points = {}
    stats = {}
    for match in re.finditer(rb'<DesignerItem\b[^<>]+/>', frames['DesignerStats.xml']):
        row = ET.fromstring(match[0]).attrib
        if row['ObjectType'] == 'MonsterPoint' and int(row['InstanceID']) in point_ids:
            stats[int(row['InstanceID'])] = tuple(int(row[field]) for field in ('NPCID', 'PosX', 'PosY'))
    for match in re.finditer(rb'<PointCfg\s[^<>]+/>', frames['MonsterPointConfig.xml']):
        row = ET.fromstring(match[0]).attrib
        point = int(row['InstanceID'])
        if point in point_ids:
            template, x, y, z, layer, heading = (int(row[field]) for field in
                ('TypeId', 'PosX', 'PosY', 'PosZ', 'AlignedLayer', 'Direction'))
            assert stats[point] == (template, x, y) and row['AutoRespawn'] == '0'
            points[point] = [template, x, y, z, layer, heading]
    templates = {entry[0] for entry in points.values()}
    assert set(points) == point_ids and templates == set(range(2500001, 2500010))

    table_path = ROOT / 'analysis/server_build/out/tablebin_decomp.bin'
    bosses, levels, listing = {}, {}, {}
    with table_path.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        for label, offset, end in (
            ('definition', 1532560632, b'</FamilyActivityDefTable>'),
            ('schedule', 1589475950, b'</FamilyActivityOpenTimeTable>'),
        ):
            stop = data.find(end, offset, offset + 4096)
            assert stop != -1
            raw = data[offset:stop + len(end)]
            source[label] = dict(offset=offset, sha256=sha256(raw).hexdigest())
            listing[label] = ET.fromstring(re.search(rb'<m_Items iId="2"[^<>]+/>', raw)[0]).attrib
        ui_offset = 1140647960
        ui_stop = data.find(b'</FamilyActivityCfgTable>', ui_offset, ui_offset + 256 * 1024)
        assert ui_stop != -1
        ui_raw = data[ui_offset:ui_stop]
        source['rewards'] = dict(offset=ui_offset, sha256=sha256(ui_raw).hexdigest())
        rows = re.findall(rb'<m_Items\s+nID="2[2-6]"[^<>]+>', ui_raw)
        assert len(rows) == 5
        rewards = []
        for raw in rows:
            values = {key.decode(): value.decode() for key, value in re.findall(rb'(\w+)="([^"]*)"', raw)}
            assert values['szName'] == '血战海河洲' and values['mConditionParams'] == '7;0;0;0'
            rewards.append(dict(level=[int(values['mMinLevel']), int(values['mMaxLevel'])],
                                grants=[[values[f'mItemType{i}'], int(values[f'mItemID{i}']), int(values[f'mItemNum{i}'])]
                                        for i in range(1, 5)]))
        fields = ('szName', 'dwNpcIDName', 'nLevel', 'nTmplID', 'bUseServerLevel', 'dwFightingAI', 'iAvatarID',
                  'dwGang', 'dwAttitude', 'nMAX_HP', 'nMAX_DINGLI', 'nNEIGONG_ATK_MAX', 'nNEIGONG_ATK_MIN',
                  'nWAIGONG_ATK_MAX', 'nWAIGONG_ATK_MIN', 'nExperience', 'BornEvent')
        for match in re.finditer(rb'<mNpcProperty\b[^<>]*\bdwNpcID="(250000[1-9])"[^<>]*>', data):
            raw = match[0]
            values = ET.fromstring(raw[:-1] + b'/>' if raw[-2:] != b'/>' else raw).attrib
            assert values['nTmplID'] == '19' and values['bUseServerLevel'] == 'TRUE'
            bosses[int(match[1])] = dict(offset=match.start(), sha256=sha256(raw).hexdigest(),
                                          fields={field: values.get(field, '0') for field in fields})
        assert set(bosses) == templates
        attr_offset = 1326734875
        attr_raw = data[attr_offset:attr_offset + 1346370]
        source['attributes'] = dict(offset=attr_offset, sha256=sha256(attr_raw).hexdigest(), template=19)
        count, = struct.unpack_from('<I', attr_raw, 36)
        offsets = {'nMAX_HP': 0, 'nMAX_DINGLI': 4, 'nNEIGONG_ATK_MAX': 8, 'nNEIGONG_ATK_MIN': 9,
                   'nWAIGONG_ATK_MAX': 11, 'nWAIGONG_ATK_MIN': 12}
        for index in range(count):
            start = 40 + index * 310
            field_count, template, level = struct.unpack_from('<Hii', attr_raw, start)
            assert field_count == 77
            if template == 19:
                levels[level] = list(struct.unpack_from('<i', attr_raw, start + 10 + i * 4)[0] for i in offsets.values())
        assert set(levels) == set(range(1, 202))
    bundle = dict(activity=2, plane=74305, map=250015, event=25001, source=source, **listing,
                  joined_days=7, panels=panels, points=points, definitions=bosses,
                  attribute_fields=list(offsets), level_rows=levels, schedule_rewards=rewards)
    target = HERE / 'family_haihe_rules.json'
    target.write_text(json.dumps(bundle, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{target.name}: {len(points)} points, {len(bosses)} templates, {len(levels)} attribute rows')


if __name__ == '__main__':
    main()

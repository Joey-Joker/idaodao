"""定点复核13950的地图目录与原区域；不推导缺失的服务端触发条件。"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from static import cloud_mechanism1753_resource_resolution as resource

HERE = Path(__file__).resolve().parent
OUT = HERE / 'story_xueyi_region_source_audit.json'


def build():
    fields, _ = resource.map_config_fields()
    resource.SCHEMAS['MapConfigTable'] = math.prod(field['type_hash'] for field in fields) & 0x3fffffff
    index, _ = resource.read_index('SFC/TableBin.sfc')
    carrier, encoded = resource.resource('SFC/TableBin.sfc', index, resource.resolve('Data.Table.MapConfig', True))
    plain, envelope = resource.unwrap(encoded, 'MapConfigTable')
    table = resource.parse_map_config(plain, fields)
    reader = resource.Reader(plain)
    reader.pos = 326873
    start = reader.pos
    assert reader.number('<H') == len(fields) == 70
    row = {field['name']: reader.field(field['kind']) for field in fields}
    raw = plain[start:reader.pos]
    assert row['m_dwMapId'] == 13950
    assert (row['m_strRootDir'], row['m_strConfigSubDir']) == ('level_51DXY', 'planes_521651')
    assert len(raw) == 286
    assert hashlib.sha256(raw).hexdigest() == 'b9a154bed6e8b89a6dbb5dcd50ce0c7c3b630226608393cafa0843b4afdb8d93'
    binding = dict(fields=row, ordinal=1223, plain_offset=start, plain_size=len(raw),
                   raw_hex=raw.hex(), sha256=hashlib.sha256(raw).hexdigest())

    index, _ = resource.read_index('Cache/otherbin.sfc')
    path = f"Data/Server/{row['m_strRootDir']}/{row['m_strConfigSubDir']}/AreaCfg.xml"
    area_carrier, xml = resource.resource('Cache/otherbin.sfc', index, path)
    assert area_carrier['frame_offset'] == 70998592
    areas = [dict(item.attrib) for item in ET.fromstring(xml.replace(b'[XlsProp]', b'XlsProp')).find('m_vecArea')]
    assert len(areas) == 15
    assert len({item['AreaID'] for item in areas}) == len(areas)
    assert {item['AlignedLayer'] for item in areas} == {'0'}
    by_id = {int(item['AreaID']): item for item in areas}
    quest_path = resource.ROOT / 'analysis/server_build/out/tablebin_decomp.bin'
    with quest_path.open('rb') as stream:
        stream.seek(609507296)
        quest_raw = stream.read(14279)
    quest_sha = hashlib.sha256(quest_raw).hexdigest()
    assert quest_sha == '87eada456e9521b980bf87ad29adf93ac7e6a36384cdad4a6a06a3a4d2387a61'
    quest_root = ET.fromstring(quest_raw.replace(b'[XlsProp]', b'XlsProp'))
    subquest = next(item for item in quest_root.iter('vecQiaoduan') if item.get('nID') == '16818')
    request_index = int(subquest.find('vecRequestIndex/vecRequestIndex').get('v'))
    request = next(item for item in quest_root.iter('request') if item.get('requestIndex') == str(request_index))
    assert (request.get('enumGoal'), request.get('dwGoalParam1'), request.get('nGoalParam2')) == ('QRT_ENTER_AREA', '13950', '80010')
    verified = []
    for owner, step, area_id, x, y, radius in (
            ('master_entry', 0, 80010, 174770, 283874, 150),
            ('dream', 0, 80012, 137237, 273083, 200),
            ('dream', 1, 80009, 138010, 273243, 200),
            ('master', 3, 80006, 126241, 278986, 200),
            ('master', 6, 80007, 126652, 278971, 200),
            ('master', 7, 80011, 128693, 281499, 900)):
        area = by_id[area_id]
        assert area['AreaType'] == 'AREA_SHAPE_CIRCLE'
        assert (int(area['PosX']), int(area['PosY']), int(area['LRange'])) == (x, y, radius)
        assert area['EnableRH'] == 'false'
        verified.append(dict(owner=owner, step=step, area_id=area_id))
    absent = []
    for quest, step, position in ((16819, 1, [176014, 284162, 85514]),):
        assert not any((int(area['PosX']), int(area['PosY'])) == tuple(position[:2]) for area in areas)
        absent.append(dict(quest=quest, step=step, current_position=position, matching_area_row=None))
    return dict(schema='story-xueyi-region-source-audit-v1', date='2026-11-26',
        scope='只读原归档指定目录项及既有原生字段注册；未执行游戏或访问角色存档。',
        map_config=dict(resource=carrier, envelope=envelope, row_count=table['row_count'],
            field_count=table['field_count'], fully_consumed=table['fully_consumed'], selected_row=binding),
        area_config=dict(resource=area_carrier, parsed_xml_rows=areas),
        quest16818=dict(source=quest_path.as_posix(), offset=609507296, length=14279,
            sha256=quest_sha, parent_quest=2664, request_index=request_index, request=dict(request.attrib),
            area=by_id[80010], navigation_marker_is_not_success_area=True),
        verified_area_gates=verified, unbound_distance_gates=absent,
        conclusion=dict(map13950_direct_binding_verified=True, prior_frame70998592_is_correct_resource=True,
            production_modified_by_probe=False, quest16818_area_and_layer_gate_supported=True,
            master_step1_additional_layer_gate_supported=False,
            reason='16818原请求明确引用80010，必须按该区域XY、半径150及0层判定；不能使用导航标记175173/283803/85499的300半径球。16819步骤1仍缺原服务端条件，不从其他区域推定。'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    result = build()
    if args.write:
        OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    else:
        assert result == json.loads(OUT.read_text('utf-8')), '原资源与保存审计不符'
    print('13950 binding and 15 AreaCfg rows verified; quest16818 binds area80010; master step1 remains unbound.')

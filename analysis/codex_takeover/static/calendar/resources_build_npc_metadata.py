"""原XML+原反射缺省，与保存的22条native快照核对；不访问进程。"""
from pathlib import Path
import collections
import hashlib
import json
import mmap
import re
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
STATIC = HERE.parent
ROOT = HERE.parents[3]
SOURCE = ROOT / 'analysis/server_build/out/tablebin_decomp.bin'
OPEN = re.compile(rb'<mNpcProperty\s+(?:[^>"\']|"[^"]*"|\'[^\']*\')*>')
# Defaults are original reflected metadata / primitive defaults. Explicit XML wins.
SPEC = {
    'id': ('dwNpcID', int, None, 0),
    'symbol': ('dwNpcIDName', str, '', 8),
    'name': ('szName', str, '', 0x10),
    'title': ('szTitle', str, '', 0x18),
    'gender': ('mGender', 'gender', 0, 0x20),
    'level': ('nLevel', int, 0, 0x24),
    'attribute_template_id': ('nTmplID', int, 0, 0x28),
    'type': ('enumNpcType', 'type', 0, 0x30),
    'show_type': ('enumNpcShowType', 'show_type', 0, 0x34),
    'avatar_id': ('iAvatarID', int, 0, 0xc4),
    'offset_z': ('fOffsetZ', float, 0.0, 0xc8),
    'detail_level': ('nDetailLevel', int, 0, 0xcc),
    'scale_xy': ('fScaleXY', float, 1.0, 0xe0),
    'scale_z': ('fScaleZ', float, 1.0, 0xe4),
    'default_dialog': ('npcDefaultDialog', str, '', 0x178),
    'default_subtitle': ('npcDefaultSubtitle', str, '', 0x180),
    'hide_condition': ('hideCondition', str, '', 0x190),
    'interactive_type': ('eInteractiveType', 'interactive', 0, 0x1f4),
    'use_position_directly': ('m_bUsePositionDirectly', 'bool', 0, 0x228),
    'custom_face': ('bUseNpcCustomFace', 'bool', 0, 0x240),
    'custom_career': ('iNpcCustomCareer', int, 1, 0x244),
    'custom_gender': ('iNpcCustomGender', int, 0, 0x248),
    'custom_fashion_set': ('iNpcCustomFashionSetId', int, 0, 0x24c),
    'selectable': ('bNpcSelectable', 'bool', 1, 0x27c),
}
ENUMS = {'gender': {'E_GENDER_MALE': 0, 'E_GENDER_FMALE': 1, 'E_GENDER_LOLI': 2},
         'type': {'ET_NPC': 1, 'ET_ANIMAL': 7},
         'show_type': {}, 'interactive': {}}


def resolve(attributes):
    result = {}
    origins = {}
    for key, (field, converter, default, offset) in SPEC.items():
        if field not in attributes:
            if default is None:
                raise ValueError('Required original identity absent: ' + field)
            result[key] = default
            origins[key] = 'original reflected/primitive default'
        else:
            raw = attributes[field]
            if converter == 'bool':
                if raw.lower() not in ('true', 'false', '1', '0'):
                    raise ValueError(('Unknown bool', field, raw))
                result[key] = int(raw.lower() in ('true', '1'))
            elif isinstance(converter, str):
                if re.fullmatch(r'-?\d+', raw):
                    result[key] = int(raw)
                elif raw in ENUMS[converter]:
                    result[key] = ENUMS[converter][raw]
                else:
                    result[key] = None
                    origins[key] = 'unresolved exact original enum label: ' + raw
                    continue
            else:
                result[key] = converter(raw)
            origins[key] = 'explicit XML'
    return result, origins


def main():
    index = collections.defaultdict(list)
    source_index = json.loads((STATIC / 'npc/npc_xml_definitions.json').read_text('utf-8'))
    for row in source_index['rows']:
        index[int(row['attributes']['dwNpcID'])].append(row['source_offset'])
    targets = {int(v) for v in json.loads((HERE / 'resources_force_minimal_npcs.json').read_text('utf-8'))['requested_ids']}
    targets.add(31120199)  # Task241原主点5718：叶晚歌。
    targets.add(31120178)  # Task236原主点5566：霍少华。
    targets.add(31120129)  # Task224原主点5538：楚洛书。
    targets.update((31120130, 31120138, 31120168))  # Task225/250/257原主NPC。
    targets.update((31120187, 31120064))  # Task239/218：李瑞芝、叶晚歌。
    targets.update((31120159, 31120160))  # Task229/230：阿美。
    targets.add(31120020)  # Task209：揽胜楼管家。
    targets.add(2430023)  # Task121：齐落梅。
    targets.update((2430018, 2430020, 2430022))  # 东越116/119/122：方圆原三份定义。
    targets.update((2430019, 2430021))  # 江南115/118：齐落梅原两份定义。
    targets.update((31120220, 31120164, 31120158))  # Task231/232：朱小七、姜婆婆、柳老翁。
    targets.update((31120133, 31120134, 31120166))  # Task227/258原任务NPC。
    targets.add(31120123)  # Task222：方圆。
    targets.update((31120193, 31120194))  # Task265：林月娘、杨大爷。
    targets.update((31120221, 10105911))  # Task256朱小九与公共陆清。
    targets.update(range(31120200, 31120206))  # Task263叶晚歌与五位等候商人。
    mpdz = json.loads((HERE / 'resources_mpdz_world_candidates.json').read_text('utf-8'))
    targets.update(int(row['attributes']['dwNpcID']) for row in mpdz['xml_definitions'])
    snapshot = STATIC / 'npc/runtime_20261030_134432/events.jsonl'
    native = []
    for line in snapshot.read_text('utf-8').splitlines():
        event = json.loads(line)
        event = event.get('payload', event)
        if event.get('kind') == 'npc_definition_batch':
            native.extend(event['rows'])
    targets.update(row['id'] for row in native)
    rows = {}
    with SOURCE.open('rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
        for identity in sorted(targets):
            candidates = []
            for offset in index[identity]:
                opening = OPEN.match(mm, offset)
                if opening is None:
                    raise ValueError(('Saved XML offset does not match opening', identity, offset))
                opening_raw = opening.group()
                node = ET.fromstring(opening_raw[:-1].rstrip(b'/') + b'/>')
                metadata, origins = resolve(node.attrib)
                end = mm.find(b'</mNpcProperty>', opening.end())
                if opening_raw.endswith(b'/>'):
                    raw = opening_raw
                else:
                    if end < opening.end() or end - offset > 200000:
                        raise ValueError(('NpcProperty closing bound', identity))
                    raw = mm[offset:end + len(b'</mNpcProperty>')]
                file = HERE / ('tables_npc_metadata_' + str(identity) + '_' + str(offset) + '.xml')
                file.write_bytes(raw)
                candidates.append(dict(source_offset=offset, raw_file=file.name,
                                       raw_sha256=hashlib.sha256(raw).hexdigest(),
                                       raw_attributes=node.attrib, definition=metadata,
                                       field_origins=origins,
                                       unresolved_fields=[k for k, v in metadata.items() if v is None]))
            rows[str(identity)] = candidates
    checks = []
    for observed in native:
        candidates = rows[str(observed['id'])]
        compared = []
        for candidate in candidates:
            differences = {key: dict(xml_default=candidate['definition'][key], native=observed[key])
                           for key in SPEC if candidate['definition'][key] != observed[key]}
            compared.append(dict(source_offset=candidate['source_offset'], differences=differences))
        checks.append(dict(id=observed['id'], native=observed, candidates=compared,
                           exact_matches=sum(not c['differences'] for c in compared)))
    result = dict(schema='original-npc-xml-reflected-defaults-v1', source=str(SOURCE.relative_to(ROOT)),
                  source_bytes=SOURCE.stat().st_size,
                  fields={key: dict(xml_field=f, native_offset=o, default=d)
                          for key, (f, c, d, o) in SPEC.items()},
                  targets=sorted(targets), candidates=rows,
                  snapshot=dict(file=str(snapshot.relative_to(ROOT)),
                                sha256=hashlib.sha256(snapshot.read_bytes()).hexdigest(),
                                rows=len(native), comparison=checks),
                  policy='Original definition metadata only. Does not assign map/instance/position/heading, camp, combat stats or task lifecycle. Keep ID/version conflicts explicit.',
                  no_runtime_access=True)
    result['definitions'] = {identity: candidates[0]['definition']
                             for identity, candidates in rows.items()
                             if len(candidates) == 1 and not candidates[0]['unresolved_fields']}
    result['unresolved'] = [{'id': int(identity), 'source_offset': candidate['source_offset'],
                            'fields': candidate['unresolved_fields']}
                           for identity, candidates in rows.items() for candidate in candidates
                           if candidate['unresolved_fields']]
    result['conditional_definitions'] = [int(identity) for identity, definition in result['definitions'].items()
                                         if definition['hide_condition']]
    result['default_engine'] = dict(
        reflected_row_size=0x288,
        class_default_initializer='0x7111C0:7111F9 enumerates properties, virtual+1C8',
        class_xml_loader='0x710EAA..0x710EB3 applies defaults before parsing',
        bool_property='70C1C0 -> vtable535ECC8; +1C8=70E520',
        bool_default_conversion='70E526 loads default float;70E54B/553 writes1 for nonzero,70E538/540 writes0 for zero',
        field_address='72A060: row+u16(property+28)',
        selectable_default_registration='493E420+27C,493E4EA loadsdouble1.0,493E4F7 setsdefault',
        string_default='70C4E0->70D350 initializes empty string data;70EA00 default copy; historical22 confirms normalized empty strings',
        independent_cpp_row_ctor='not required for this metadata path; generic reflected default application is established')
    result['evidence_hashes'] = {name: hashlib.sha256((HERE / name).read_bytes()).hexdigest()
                                 for name in ('resources_npc_property_full_reflection.txt',
                                              'resources_npc_default_engine.txt')}
    (HERE / 'resources_npc_metadata_catalog.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(targets=len(targets), native_rows=len(checks),
                          exact_native_rows=sum(c['exact_matches'] > 0 for c in checks),
                          differences=[c for c in checks if not c['exact_matches']]), ensure_ascii=False))


if __name__ == '__main__':
    main()

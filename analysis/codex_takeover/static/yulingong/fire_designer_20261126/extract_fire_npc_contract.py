"""Extract fire-map NPC definitions and explicit client callback evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
NPC_DEFINITIONS = ROOT / 'static/npc/npc_xml_definitions.json'
LUA_DIR = ROOT / 'static/dungeons/event_chain/common_logic'
MAPS = {
    43001: (44301, 'otherbin_designer_321013298.bin', 'Common_25709254.lua'),
    43002: (44302, 'otherbin_designer_81740354.bin', 'Common_133452692.lua'),
    43003: (44303, 'otherbin_designer_169109459.bin', 'Common_133457806.lua'),
}
CALLBACK_MARKERS = (
    '830度', '无法消耗精铁提升铸造品质', '淬火：快速降低温度',
    '开始锻造', '限时击杀会掉落精铁和强力武学', '需要队长开启锻造',
    '在时间截止前完成神兵铸造', '已经完成神兵铸造',
)
FUNCTION = re.compile(
    r'ClientFuncTable\.(?P<name>[A-Za-z0-9_]+)\s*=\s*function\b(?P<body>[\s\S]*?)^end\s*$',
    re.MULTILINE)
REGISTRATION = re.compile(r'^\s*\[(?P<id>\d+)\]\s*=\s*ClientFuncTable\.(?P<name>[A-Za-z0-9_]+)', re.MULTILINE)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def callback_records(path):
    raw = path.read_bytes()
    text = raw.decode('utf8')
    lines = text.splitlines()
    registrations = {m.group('name'): int(m.group('id')) for m in REGISTRATION.finditer(text)}
    callbacks = []
    for match in FUNCTION.finditer(text):
        name, body = match.group('name'), match.group('body')
        markers = [marker for marker in CALLBACK_MARKERS if marker in body]
        if not markers:
            continue
        event_id = int(name.rsplit('_', 1)[1])
        registered_id = registrations.get(name)
        if registered_id != event_id:
            raise ValueError(f'{path.name}: handler {name} registration mismatch: {registered_id}')
        start = text.count('\n', 0, match.start()) + 1
        end = text.count('\n', 0, match.end()) + 1
        full = '\n'.join(lines[start - 1:end])
        callbacks.append(dict(event_id=event_id, function=name, registered=True,
                              line_start=start, line_end=end, markers=markers,
                              self_methods=sorted(set(re.findall(r'__self:([A-Za-z0-9_]+)\s*\(', full))),
                              qs_methods=sorted(set(re.findall(r'qs\.([A-Za-z0-9_]+)\s*\(', full))),
                              source=full))
    methods = sorted(set(re.findall(r'__self:([A-Za-z0-9_]+)\s*\(', text)))
    qs_methods = sorted(set(re.findall(r'qs\.([A-Za-z0-9_]+)\s*\(', text)))
    slot_reads = sorted({int(n) for n in re.findall(r'GetSlotIntValue\((\d+)\)', text)})
    slot_writes = sorted(set(re.findall(r'__self:(SetSlot[A-Za-z0-9_]+)\s*\(', text)))
    talk_npc_ids = sorted({int(n) for n in re.findall(r'AddNpcTalkTime\((\d+)', text)})
    source_term_counts = {term: text.count(term) for term in
                          ('木柴', '投入', '精铁', '神兵', '温度', '品质', '成功')}
    sync = re.search(r'^function SyncFullData\(\)\s*\n(?P<body>[\s\S]*?)^end\s*$', text, re.MULTILINE)
    return dict(path=path.relative_to(ROOT).as_posix(), sha256=sha(raw), bytes=len(raw),
                lines=len(lines), callbacks=callbacks, self_methods=methods,
                qs_methods=qs_methods, get_slot_int_value_slots=slot_reads,
                slot_write_methods=slot_writes,
                add_npc_talk_time_ids=talk_npc_ids, source_term_counts=source_term_counts,
                sync_full_data_body=(sync.group('body').strip() if sync else None))


def build():
    definitions_raw = NPC_DEFINITIONS.read_bytes()
    definitions = json.loads(definitions_raw)
    designer_roots = {}
    all_ids = set()
    for map_id, (_, asset_name, _) in MAPS.items():
        asset_raw = (OUT / asset_name).read_bytes()
        root = ET.fromstring(asset_raw.replace(b'[XlsProp]', b'XlsProp'))
        if root.tag != 'DesignerStats':
            raise ValueError(f'{asset_name}: unexpected XML root {root.tag}')
        designer_roots[map_id] = (asset_raw, root)
        all_ids.update(item.get('NPCID') for item in root.iter('DesignerItem')
                       if item.get('NPCID') is not None)
    npc_rows = {}
    for row in definitions['rows']:
        attrs = row.get('attributes', {})
        npc_id = attrs.get('dwNpcID')
        if npc_id not in all_ids:
            continue
        if npc_id in npc_rows:
            raise ValueError(f'duplicate NPC definition in export: {npc_id}')
        npc_rows[npc_id] = row

    maps = []
    for map_id, (logic_id, asset_name, lua_name) in MAPS.items():
        asset_raw, root = designer_roots[map_id]
        points = []
        for item in root.iter('DesignerItem'):
            npc_id = item.get('NPCID')
            if npc_id is None:
                continue
            definition = npc_rows[npc_id]
            points.append(dict(point=item.attrib, definition=definition))
        lua = callback_records(LUA_DIR / lua_name)
        lua['file'] = lua_name
        maps.append(dict(map_id=map_id, logic_id=logic_id, designer_file=asset_name,
                         designer_bytes=len(asset_raw), designer_sha256=sha(asset_raw),
                         npc_points=points, lua=lua))

    selected_definitions = {npc_id: npc_rows[npc_id] for npc_id in sorted(all_ids, key=int)}
    attribute_names = sorted({key for row in selected_definitions.values()
                              for key in row['attributes']})
    born_dead_skill_fields = [name for name in attribute_names
                              if any(term in name.lower() for term in ('born', 'dead', 'skill'))]
    click_event_templates = [
        dict(npc_id=npc_id, npc_name=row['attributes'].get('dwNpcIDName'),
             click_event=row['attributes'].get('dwClickEvent'),
             click_event_name=row['attributes'].get('dwClickEventName'))
        for npc_id, row in selected_definitions.items()
        if 'dwClickEvent' in row['attributes'] or 'dwClickEventName' in row['attributes']
    ]
    return dict(schema='fire_npc_contract_evidence/v1', date='2026-11-26',
                npc_definitions=dict(path=NPC_DEFINITIONS.relative_to(ROOT).as_posix(),
                                     bytes=len(definitions_raw), sha256=sha(definitions_raw),
                                     source=definitions['source'], source_bytes=definitions['source_bytes'],
                                     exported_rows=definitions['count'],
                                     matching_unique_npc_ids=len(selected_definitions),
                                     born_dead_skill_attribute_names=born_dead_skill_fields,
                                     click_event_templates=click_event_templates),
                maps=maps,
                npc_definitions_by_id=selected_definitions,
                conclusion=dict(
                    point_evidence='DesignerStats 仅将这些 NPCID 作为 MonsterPoint 放置；这里不定义交互或服务端状态转换。',
                    npc_definition_scope='npc_xml_definitions.json 所选原始定义行只含 attributes 中列出的模板字段；当前命中行没有 BornEvent/DeadEvent/Skill/Event 属性。',
                    callback_scope='相关 Common Lua handler 有显式事件注册，但提取的方法体调用客户端提示、NPC台词、目标面板等展示接口。',
                    slot_evidence='三份 Common Lua 的 GetSlotIntValue 读取集合由脚本记录；无直接读取槽21/22或 SetSlot* 写槽调用。',
                    transition_unknown='材料扣除、投入木柴/精铁后槽21/22更新、锻造成功/品质结算，仍需将炉/材料交互的 Designer 对象或事件ID映射到服务器状态写入点。'))


def contract(data):
    lines = [
        '离火点位 NPC 与锻造事件引用核查（2026-11-26）', '',
        f"NPC定义源：{data['npc_definitions']['path']}；SHA256={data['npc_definitions']['sha256']}；"
        f"源表={data['npc_definitions']['source']}（{data['npc_definitions']['source_bytes']} bytes）；"
        f"导出行数={data['npc_definitions']['exported_rows']}。",
        f"三图出现 {data['npc_definitions']['matching_unique_npc_ids']} 个唯一 NPCID，"
        '均按 dwNpcID 精确命中定义行；命中行没有 BornEvent/DeadEvent/Skill 函数属性。',
        f"相关定义中可见的通用点击字段={data['npc_definitions']['click_event_templates']}。",
        '点击字段只出现在相应 NPC 模板行；不等同于锻造交互或服务器槽更新回调。该 JSON 覆盖范围之外的事件/技能资源仍未据此排除。', '',
    ]
    for m in data['maps']:
        ids = sorted({p['point']['NPCID'] for p in m['npc_points']}, key=int)
        lines.extend([
            f"地图 {m['map_id']} / 逻辑 {m['logic_id']}：{m['designer_file']}",
            f"  Designer SHA256={m['designer_sha256']}；NPC MonsterPoint={len(m['npc_points'])}；NPCID={', '.join(ids)}。",
            f"  关联 Lua={m['lua']['path']}；SHA256={m['lua']['sha256']}。",
            f"  Lua GetSlotIntValue读取槽={m['lua']['get_slot_int_value_slots']}；SetSlot*调用={m['lua']['slot_write_methods']}；"
            f"AddNpcTalkTime NPCID={m['lua']['add_npc_talk_time_ids']}；"
            f"限定词计数={m['lua']['source_term_counts']}；SyncFullData函数体={m['lua']['sync_full_data_body']!r}。",
        ])
        for cb in m['lua']['callbacks']:
            lines.extend([
                f"  事件 {cb['event_id']} {cb['function']} ({cb['line_start']}-{cb['line_end']}行)，已命中事件注册表；"
                f"触发文本={'; '.join(cb['markers'])}；接口 __self={cb['self_methods']} qs={cb['qs_methods']}。",
                '    ' + cb['source'].replace('\n', '\n    '),
            ])
        lines.append('')
    lines.extend([
        '核查结论：',
        '1. DesignerStats 证明地图中的 NPC 模板、点位和实例ID；NPC定义 JSON 证明这些模板的显示名/类型等基础属性。',
        '2. Common 回调证明客户端收到相应事件后显示温度过高、精铁品质门槛、淬火、开炉、限时掉落提示及铸造目标；这些方法体没有扣材料、写槽21/22或完成铸造的实现。',
        '3. 当前核查文件未闭合“投入木柴/精铁→槽21/22变化→品质/成功结算”的服务器动作。最小缺口是把炉/材料交互的 Designer 对象或事件ID映射到服务器侧回调，并取得其写槽、消耗物品和成功标记实现。',
        '4. 不依据点位、NPC名称或客户端提示推定服务端锻造动作。', '',
    ])
    talk_refs = {tuple(m['lua']['add_npc_talk_time_ids']) for m in data['maps']}
    if talk_refs == {(2694052,)}:
        present_maps = [m['map_id'] for m in data['maps']
                        if any(p['point']['NPCID'] == '2694052' for p in m['npc_points'])]
        lines.extend([
            '附带的显式NPC引用：三个 Common 文件的相关 NPC 台词回调均将 AddNpcTalkTime 的第一个实参设为 2694052；',
            f"在三张 DesignerStats 中，NPCID 2694052 只出现在地图 {present_maps}。",
            '若该参数要求当前地图的 NPC 模板，这会是 43002/43003 的引用不一致；其 API 参数语义未由本轮资料闭合，因此仅记为待核，不作为已证实故障。', '',
        ])
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--write', action='store_true')
    group.add_argument('--check', action='store_true')
    args = parser.parse_args()
    data = build()
    json_path = OUT / 'fire_npc_definitions_20261126.json'
    text_path = OUT / 'fire_npc_event_contract_20261126.txt'
    json_text = json.dumps(data, ensure_ascii=False, indent=2) + '\n'
    text = contract(data)
    if args.write:
        json_path.write_text(json_text, encoding='utf8', newline='\n')
        text_path.write_text(text, encoding='utf8', newline='\n')
    else:
        if json_path.read_text(encoding='utf8') != json_text:
            raise AssertionError(f'evidence JSON differs: {json_path}')
        if text_path.read_text(encoding='utf8') != text:
            raise AssertionError(f'contract differs: {text_path}')
    callbacks = sum(len(m['lua']['callbacks']) for m in data['maps'])
    print(f"{'write' if args.write else 'check'} PASS: {data['npc_definitions']['matching_unique_npc_ids']} NPC IDs, {callbacks} registered client callbacks")


if __name__ == '__main__':
    main()


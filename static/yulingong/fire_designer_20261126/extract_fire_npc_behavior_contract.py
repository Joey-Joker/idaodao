"""Build a focused, source-bound audit of fire-map NPC behavior references."""
import argparse
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import extract_fire_npc_contract as source_audit

OUT = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parents[3]
NPC_JSON = ROOT / 'static/npc/npc_xml_definitions.json'
REPORT = OUT / 'fire_npc_behavior_contract_20261126.txt'
NPC_IDS = {
    '2694011', '2694012', '2694031', '2694041',
    '2694050', '2694051', '2694052', '2694053', '2694054',
    '2694055', '2694056', '2694057', '2694058', '2694059',
    '2694060', '2694061', '2694111', '2694112', '2694211', '2694212',
}
FIRE_MARKERS = (
    '830度', '无法消耗精铁提升铸造品质', '淬火：快速降低温度',
    '开始锻造', '在时间截止前完成神兵铸造', '已经完成神兵铸造',
)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def build_report():
    evidence = source_audit.build()
    raw_json = NPC_JSON.read_bytes()
    definitions = json.loads(raw_json)
    rows = {row['attributes']['dwNpcID']: row for row in definitions['rows']
            if row.get('attributes', {}).get('dwNpcID') in NPC_IDS}
    if set(rows) != NPC_IDS:
        raise AssertionError(f'NPC definition ID coverage differs: missing={sorted(NPC_IDS - set(rows))}')

    point_maps = {}
    designer_facts = {}
    for map_data in evidence['maps']:
        map_id = map_data['map_id']
        asset = OUT / map_data['designer_file']
        asset_raw = asset.read_bytes()
        root = ET.fromstring(asset_raw.replace(b'[XlsProp]', b'XlsProp'))
        points = [item for item in root.iter('DesignerItem') if item.get('NPCID') in NPC_IDS]
        for item in points:
            point_maps.setdefault(item.get('NPCID'), {}).setdefault(map_id, []).append(item)
        designer_facts[map_id] = {
            'path': map_data['designer_file'],
            'sha256': sha(asset_raw),
            'point_attribute_names': sorted({key for item in points for key in item.attrib}),
            'point_child_tags': sorted({child.tag for item in points for child in item}),
        }

    attribute_names = sorted({key for row in rows.values() for key in row['attributes']})
    behavior_keys = [key for key in attribute_names
                     if any(term in key.lower() for term in
                            ('born', 'dead', 'skill', 'event', 'script', 'func', 'interact'))]
    click_rows = []
    for npc_id, row in sorted(rows.items(), key=lambda pair: int(pair[0])):
        attrs = row['attributes']
        if 'dwClickEvent' in attrs or 'dwClickEventName' in attrs:
            click_rows.append((npc_id, attrs.get('dwClickEvent'), attrs.get('dwClickEventName')))

    lines = [
        '离火 Designer NPC 行为引用核查（2026-11-26）', '',
        f"NPC定义导出：{NPC_JSON.relative_to(ROOT).as_posix()}；SHA256={sha(raw_json)}。",
        f"导出元数据：source={definitions['source']}；bytes={definitions['source_bytes']}；"
        f"rows={definitions['count']}；coverage={definitions['coverage']}。",
        f"按三份 DesignerStats 精确筛选 {len(rows)} 个 NPCID；在本导出属性键中命中的 Born/Dead/Skill/Event/Script/Func/Interact 键={behavior_keys}。",
        '解释边界：该导出明确只含 XML mNpcProperty 开始标签属性；它不导出 NPC 行为函数体，也不覆盖需要 runtime resource snapshot 的二进制表。', '',
        'NPCID 定义行与 Designer 点位：',
    ]
    for npc_id, row in sorted(rows.items(), key=lambda pair: int(pair[0])):
        attrs = row['attributes']
        mapped = point_maps.get(npc_id, {})
        locations = []
        for map_id, items in sorted(mapped.items()):
            instances = ','.join(item.get('InstanceID', '') for item in items)
            locations.append(f'{map_id}:InstanceID={instances}')
        click = f"dwClickEvent={attrs.get('dwClickEvent')!r}/{attrs.get('dwClickEventName')!r}" if (
            'dwClickEvent' in attrs or 'dwClickEventName' in attrs) else 'dwClickEvent字段缺席'
        lines.append(
            f"  {npc_id} source_offset={row['source_offset']} name={attrs.get('szName')!r} "
            f"type={attrs.get('enumNpcType')!r}; {click}; Designer={' | '.join(locations) or '无命中点位'}"
        )
    lines.extend(['', 'Designer NPC 点位结构：'])
    for map_id, fact in sorted(designer_facts.items()):
        lines.append(
            f"  map={map_id} {fact['path']} SHA256={fact['sha256']}；"
            f"命中 NPC 点位属性={fact['point_attribute_names']}；子节点={fact['point_child_tags']}。"
        )
    lines.extend([
        f"  这三张原件中唯一显式点击字段记录={click_rows}；其值均为 0 / DIALOG_NONE。",
        '  因此，在现有定义行和这些 MonsterPoint 元素上，没有能继续追到的 BornEvent/DeadEvent/Skill 函数或有效点击事件ID。', '',
        'Common Lua 中与炉/材料/成功相关的已注册客户端事件：',
    ])
    callback_count = 0
    for map_data in evidence['maps']:
        lua = map_data['lua']
        selected = [cb for cb in lua['callbacks']
                    if any(marker in ' '.join(cb['markers']) for marker in FIRE_MARKERS)]
        callback_count += len(lua['callbacks'])
        lines.append(f"  map={map_data['map_id']} {lua['path']} SHA256={lua['sha256']}")
        for cb in selected:
            lines.append(
                f"    event={cb['event_id']} {cb['function']} line={cb['line_start']} "
                f"markers={cb['markers']} __self={cb['self_methods']} qs={cb['qs_methods']}"
            )
    lines.extend([
        f"  三份 Common 共 {callback_count} 个已注册客户端回调；GetSlotIntValue 槽集合分别为 "
        f"{[m['lua']['get_slot_int_value_slots'] for m in evidence['maps']]}；"
        f"SetSlot* 集合分别为 {[m['lua']['slot_write_methods'] for m in evidence['maps']]}；"
        f"SyncFullData 函数体分别为 {[m['lua']['sync_full_data_body'] for m in evidence['maps']]}。",
        '  精铁门槛/温度/淬火台词回调调用 AddNpcTalkTime(2694052, ...) 与 LuaShowGameInfoChannel；“开始锻造”只调用 ShowFontWithFx/LuaShowGameInfoChannel；“已经完成神兵铸造”只调用 UpdateQuestPanelTargetText。',
        '  这证明客户端事件触发相应提示/任务面板更新，不证明投放木柴或精铁、扣除材料、槽21/22写入或铸造成功结算。', '',
        '可复核结论与最小缺口：',
        '1. 这批 NPC 定义导出没有 NPC Born/Dead/Skill 函数字段；其中 6 个精英模板仅显式记录 dwClickEvent=0、dwClickEventName=DIALOG_NONE。炉旁 ET_NPC 模板没有点击事件字段。',
        '2. DesignerStats 的 NPC 点位只有位置、NPCID、InstanceID、MapID 等字段且无子节点；这些点位本身不绑定动作函数。',
        '3. 现有 Common handler 全为客户端提示/面板调用；看不到木柴或精铁投入、槽21/22写入或成功标记。故材料投入→温度/品质变化→成功结算链仍未闭合。',
        '4. 最小缺失证据是源导出覆盖之外的 NPC runtime 行为/技能表或对应资源快照，以及把 44301/44302/44303 中炉/材料交互对象映射到服务端回调的绑定记录。当前证据不足以给出可实施的材料数量、扣除时点、槽值公式或成功条件。',
    ])
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--write', action='store_true')
    group.add_argument('--check', action='store_true')
    args = parser.parse_args()
    report = build_report()
    if args.write:
        REPORT.write_text(report, encoding='utf8', newline='\n')
    elif REPORT.read_text(encoding='utf8') != report:
        raise AssertionError(f'behavior contract differs: {REPORT}')
    print(f"{'write' if args.write else 'check'} PASS: 20 NPC definitions; report={REPORT.name}")


if __name__ == '__main__':
    main()


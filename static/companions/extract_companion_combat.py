"""从保留原表提取合击施法映射、伙伴AI入口和特殊词缀；不启动客户端。"""
import hashlib
import json
import mmap
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from child_skill_books import combined_groups
from child_skill_progression import rules
from native_partner_catalog import partners, advanced_partners, equipment
from native_partner_growth import equipment_accessories
from native_lingshi_catalog import tables, original_pool
from static.feature_resources.extract_tables import extract_at

SOURCE = ROOT.parent / 'server_build/out/tablebin_decomp.bin'
OUTPUT = Path(__file__).with_name('companion_combat_sources_20261123.json')


def evidence(offset, raw):
    return dict(offset=offset, bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())


def parse(raw):
    return ET.fromstring(re.sub(rb'\[([A-Za-z0-9_]+)\]', rb'\1', raw))


def serialize_node(node):
    return dict(tag=node.tag, attributes=dict(node.attrib),
                children=[serialize_node(child) for child in node])


def extract_actions(ai_node):
    actions = []
    for state in ai_node.findall('./astStates/astStates'):
        for group in state.findall('./stActSet/vecMutualExclusiveGroups/vecMutualExclusiveGroups'):
            for action in group.findall('./vecItems/vecItems'):
                params = [int(row.attrib['v']) for row in action.findall('./vecParams/vecParams')]
                target = action.find('./stTarget')
                actions.append(dict(
                    state_id=int(state.attrib['iId']),
                    group_id=int(group.attrib['iId']),
                    group_priority=int(group.attrib['iPriority']),
                    action_type=int(action.attrib['iType']),
                    delay_ms=int(action.attrib['iDelayMS']),
                    params=params,
                    target=None if target is None else dict(target.attrib)))
    return actions


def main():
    result = dict(source=str(SOURCE), child={}, partner_npcs={}, partner_ai={},
                  accessory_pools={}, accessories={})
    with SOURCE.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        start, raw = extract_at(data, data.find(b'ObjName="Data.Table.Child.ChildSkillTable"'))
        rows = {int(n.attrib['mShiMeiSkillID']): n.attrib for n in parse(raw).iter()
                if 'mShiMeiSkillID' in n.attrib}
        if set(rows) != set(rules()[0]):
            raise ValueError('原技能等级与当前成长目录不一致')
        combined = {str(k): dict(group=int(r['mShiMeiSkillLvGroupID']), level=int(r['mShiMeiSkillLv']),
                                actor_skill=int(r['mActorSkillID']), actor_symbol=r['mActorSkillIDName'])
                    for k, r in rows.items() if int(r['mShiMeiSkillLvGroupID']) in combined_groups()}
        result['child'] = dict(source=evidence(start, raw), groups=len(combined_groups()), ranks=combined)
        if len(combined) != 560:
            raise ValueError('原合击等级数量改变')
        for base in (*partners().values(), *advanced_partners().values()):
            npc_id = int(base['npc_id'])
            start = data.find(f'<mNpcProperty dwNpcID="{npc_id}"'.encode())
            if start < 0:
                raise ValueError(f'原伙伴NPC缺失：{npc_id}')
            end = data.find(b'</mNpcProperty>', start) + len(b'</mNpcProperty>')
            raw = data[start:end]
            attrs = parse(raw).attrib
            ai = int(attrs['dwFightingAI'])
            ai_start = data.find(f'<m_vecFightAI iId="{ai}"'.encode())
            if ai_start < 0:
                raise ValueError(f'原伙伴AI缺失：{ai}')
            ai_end = data.find(b'</m_vecFightAI>', ai_start) + len(b'</m_vecFightAI>')
            ai_raw = data[ai_start:ai_end]
            ai_node = parse(ai_raw)
            ai_key = str(ai)
            if ai_key not in result['partner_ai']:
                result['partner_ai'][ai_key] = dict(
                    source=evidence(ai_start, ai_raw),
                    states=[serialize_node(n) for n in ai_node.findall('./astStates/astStates')],
                    actions=extract_actions(ai_node))
            result['partner_npcs'][str(npc_id)] = dict(
                name=attrs['szName'], source=evidence(start, raw), partner_flag=attrs['bIsPartner'],
                ai=ai, ai_symbol=attrs['dwFightingAIName'], ai_source=evidence(ai_start, ai_raw),
                states=[n.attrib for n in ai_node.findall('./astStates/astStates')])

    accessories = equipment_accessories()
    pools = {int(row['iPoolId']): row for row in tables()['RandomPoolTable']}
    for field in ('nAdvanAccessRandomPoolId', 'nExpedAccessRandomPoolId'):
        ids = sorted({int(row.get(field, '0')) for row in equipment().values()} - {0})
        for pool_id in ids:
            pool = pools[pool_id]
            entries = original_pool(pool_id)
            result['accessory_pools'][str(pool_id)] = dict(
                field=field, description=pool['szDesc'], count=int(pool['iOutputNum']), entries=entries)
            for accessory_id, _ in entries:
                row = accessories[accessory_id]
                result['accessories'][str(accessory_id)] = dict(
                    row, retired='已失效' in row['szName'])
    result['retained_files'] = {
        str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (Path(__file__).with_name('accessory_resources.json'),
                     Path(__file__).with_name('PartnerEquipTable_0_rows.json'),
                     ROOT / 'static/ling_jingwei/catalog.json')}
    result['runtime_gaps'] = [
        '师妹合击的离线单次伤害、冷却及CastGroupSN阶段视觉回包已接通；原始伤害系数语义和客户端实机动作显示仍待核验。',
        '伙伴普通公开地图协攻、伙伴自身战斗属性及击杀阅历事务已接通；原AI条件与动作实际触发语义未完整还原。',
        '伙伴装备bType1基础词缀字段和资源化远征战力已接通；Buff/技能修饰器触发效果及bPlay_type完整分类语义仍未接通。',
    ]
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(child_groups=result['child']['groups'], child_ranks=len(combined),
                         partner_npcs=len(result['partner_npcs']), partner_ai=len(result['partner_ai']),
                         pools=len(result['accessory_pools']),
                         accessories=len(result['accessories']),
                         active_accessories=sum(not r['retired'] for r in result['accessories'].values())),
                     ensure_ascii=False))


if __name__ == '__main__':
    main()

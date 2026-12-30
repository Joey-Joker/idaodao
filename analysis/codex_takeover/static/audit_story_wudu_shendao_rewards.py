"""沿既有六章精确偏移核对五毒/神刀父奖励；不导入游戏、角色或Store。"""
import argparse
import copy
import difflib
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from static.audit_story_career_modern_bridge import CHILD, HEADER, ROW, TAG_END, attrs

ROOT = Path(__file__).resolve().parents[1]
PRIOR = ROOT / 'static/story_wudu_shendao_route_source_audit.json'
REWARDS = ROOT / 'static/story_quest_rewards.json'
OUTPUT = ROOT / 'static/story_wudu_shendao_reward_source_audit.json'
DRAFT = ROOT / 'tmp/story_wudu_shendao_reward_source_fix.patch'
CHAPTERS = {5: (1241, 1242, 1243), 8: (1361, 1362, 1363)}
KINDS = {'QUEST_REWARD_ITEM_ITEM': 'item', 'QUEST_REWARD_ITEM_EQUIP': 'equip',
         'QUEST_REWARD_ITEM_SKILL': 'skill'}
CAREERS = {'ANY_MARTIALART': None, 'WUDU': 5, 'SHENDAO': 8}
SCALARS = {'silver': 'nMoneyReward', 'experience': 'nExpReward',
           'exp_max_level': 'nExpMaxLevel'}
ITEM = re.compile(rb'<regularItemReward\s+dwItemReward=' + TAG_END)
BLOCK = re.compile(rb'<regularItemReward\s+IsStaticArray=' + TAG_END
                   + rb'.*?</regularItemReward>', re.S)


def reference(raw, offset):
    return dict(offset=offset, end_offset=offset + len(raw),
                sha256=hashlib.sha256(raw).hexdigest())


def reward_from_node(node):
    result = {key: int(node.attrib[field]) for key, field in SCALARS.items()}
    result['goods'] = [dict(career=CAREERS[item.attrib['nCareer']],
        kind=KINDS[item.attrib['enumItemType']], id=int(item.attrib['dwItemReward']),
        count=int(item.attrib['nItemRewardCount']), bound=item.attrib['bBinding'] == 'true')
        for item in node.findall('./regularItemReward/regularItemReward')
        if item.attrib['enumItemType'] != 'QUEST_REWARD_ITEM_NONE']
    return result


def differences(expected, current):
    result = [dict(field=key, expected=value, actual=current[key])
              for key, value in expected.items() if key != 'goods' and current[key] != value]
    for slot in range(max(len(expected['goods']), len(current['goods']))):
        if slot >= len(expected['goods']):
            result.append(dict(field=f'goods[{slot}]', kind='extra',
                               expected=None, actual=current['goods'][slot]))
        elif slot >= len(current['goods']):
            result.append(dict(field=f'goods[{slot}]', kind='missing',
                               expected=expected['goods'][slot], actual=None))
        else:
            wanted, actual = expected['goods'][slot], current['goods'][slot]
            result.extend(dict(field=f'goods[{slot}].{key}', kind='field',
                expected=value, actual=actual[key])
                for key, value in wanted.items() if actual[key] != value)
    return result


def build_audit():
    prior_raw = PRIOR.read_bytes()
    prior = json.loads(prior_raw)
    reward_raw = REWARDS.read_bytes()
    current = json.loads(reward_raw)
    table = Path(prior['source']['table'])
    groups, parents, children, findings, careers = {}, {}, {}, [], {}
    with table.open('rb') as stream:
        for career, chapters in CHAPTERS.items():
            parent_ids = []
            for chapter in chapters:
                location = prior['source']['groups'][str(chapter)]
                stream.seek(location['offset'])
                raw_group = stream.read(location['end_offset'] - location['offset'])
                group_ref = reference(raw_group, location['offset'])
                if group_ref != {key: location[key] for key in group_ref}:
                    raise AssertionError(f'章节{chapter}原字节边界或SHA-256改变')
                matches = list(ROW.finditer(raw_group))
                identities = [int(attrs(HEADER.match(match[0])[0])['dwQuestID']) for match in matches]
                if identities != location['parents']:
                    raise AssertionError(f'章节{chapter}父集合与既有精确偏移不符')
                groups[str(chapter)] = dict(**group_ref, career=career, parents=identities)
                for match, qid in zip(matches, identities):
                    raw = match[0]
                    offset = location['offset'] + match.start()
                    row_ref = reference(raw, offset)
                    prior_row = prior['source']['quests'][str(qid)]
                    if row_ref != {key: prior_row[key] for key in row_ref}:
                        raise AssertionError(f'父任务{qid}原字节与既有审计不符')
                    node = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
                    expected = reward_from_node(node)
                    block = BLOCK.search(raw)
                    slots = list(ITEM.finditer(block[0]))
                    declared = int(node.find('./regularItemReward').attrib['ArrayCount'])
                    if len(slots) != declared:
                        raise AssertionError(f'父任务{qid}奖励槽数量与原声明不符')
                    active = [dict(slot=i, **reference(item[0], offset + block.start() + item.start()),
                                   attributes=attrs(item[0]))
                              for i, item in enumerate(slots)
                              if attrs(item[0])['enumItemType'] != 'QUEST_REWARD_ITEM_NONE']
                    row_children = []
                    for child in CHILD.finditer(raw):
                        child_node = ET.fromstring(child[0].replace(b'[XlsProp]', b'XlsProp'))
                        child_id = int(child_node.attrib['nID'])
                        reward_fields = [key for key in child_node.attrib
                                         if any(word in key.lower() for word in ('reward', 'money', 'exp'))]
                        reward_tags = [element.tag for element in child_node.iter()
                                       if element.tag in ('regularItemReward', 'selectItemReward')]
                        children[str(child_id)] = dict(parent=qid, career=career,
                            **reference(child[0], offset + child.start()),
                            reward_fields=reward_fields, reward_tags=reward_tags,
                            catalog_reward=current.get(str(child_id)))
                        row_children.append(child_id)
                    actual = current[str(qid)]
                    delta = differences(expected, actual)
                    events = {key: value for key, value in node.attrib.items() if 'event' in key.lower()}
                    parents[str(qid)] = dict(quest=qid, career=career, chapter=chapter,
                        name=node.attrib['szStepName'], **row_ref,
                        source_header=reference(HEADER.match(raw)[0], offset),
                        source_scalars={field: node.attrib[field] for field in SCALARS.values()},
                        source_career=node.attrib['enCareer'], source_events=events,
                        regularItemReward=dict(**reference(block[0], offset + block.start()),
                            declared_slots=declared, empty_slots=declared-len(active), active=active),
                        source_reward=expected, catalog_reward=actual,
                        children=row_children, differences=delta)
                    if delta:
                        effect = ('原装备槽仅限神刀，当前career=None放宽条件；'
                                  '父任务本身enCareer=SHENDAO，未据此声称正常路线已跨职业错发。'
                                  if qid in (39604, 39605) else
                                  '原父行与空事件字段不含19140001；当前技能goods只做已学校验和0x187重同步，'
                                  '不新学技能、不作背包投递。铸刀场READY已在提交前发送learn_packet。')
                        findings.append(dict(quest=qid, career=career, owner='parent',
                            file='static/story_quest_rewards.json', differences=delta,
                            effect=effect, before=actual, after=expected))
                    parent_ids.append(qid)
            selected = [parents[str(qid)] for qid in parent_ids]
            careers[str(career)] = dict(name='五毒' if career == 5 else '神刀', chapters=list(chapters),
                parents=parent_ids, parent_count=len(parent_ids),
                child_count=sum(len(row['children']) for row in selected),
                source_goods=sum(len(row['source_reward']['goods']) for row in selected),
                catalog_goods=sum(len(row['catalog_reward']['goods']) for row in selected),
                silver=sum(row['source_reward']['silver'] for row in selected),
                experience=sum(row['source_reward']['experience'] for row in selected),
                exp_max_levels=sorted({row['source_reward']['exp_max_level'] for row in selected}),
                differing_parents=[row['quest'] for row in selected if row['differences']])
    refs = []
    for path, literal in (
        ('story_opening.py', "if good['career'] not in (None, quick.role['career']):"),
        ('story_opening.py', "if good['kind'] == 'skill':"),
        ('story_opening.py', "if good['id'] not in quick.c.profile['skills']"),
        ('story_opening.py', 'if refresh_skills:'),
        ('story_opening.py', "if not reward['exp_max_level'] or quick.role['level'] <= reward['exp_max_level']:"),
        ('story_shendao_blade_yard.py', 'def practice_packets(self):'),
        ('story_shendao_blade_yard.py', 'def finish_line(self,step):'),
    ):
        text = (ROOT / path).read_text('utf8')
        line = next(i for i, value in enumerate(text.splitlines(), 1) if literal in value)
        refs.append(dict(file=path, line=line, literal=literal))
    all_delta = [entry for row in parents.values() for entry in row['differences']]
    return dict(schema='wudu-shendao-reward-source-audit-v1', workspace=str(ROOT),
        scope='本门初始三章：五毒1241/1242/1243、神刀1361/1362/1363的全部原父奖励；不扩展九华/杭州公共章节。',
        method='只按既有source审计的六个精确字节区间seek/read；不mmap或搜索全包；区间左闭右开。',
        source=dict(table=str(table), size_bytes=table.stat().st_size,
            prior_audit=str(PRIOR.relative_to(ROOT)), prior_sha256=hashlib.sha256(prior_raw).hexdigest(),
            read_regions=len(groups), read_bytes=sum(row['end_offset']-row['offset'] for row in groups.values()),
            groups=groups),
        catalog=dict(file=str(REWARDS.relative_to(ROOT)), sha256=hashlib.sha256(reward_raw).hexdigest()),
        summary=dict(parents=len(parents), children=len(children), scalar_comparisons=len(parents)*3,
            scalar_mismatches=sum(not delta['field'].startswith('goods') for delta in all_delta),
            regular_slots=sum(row['regularItemReward']['declared_slots'] for row in parents.values()),
            source_goods=sum(len(row['source_reward']['goods']) for row in parents.values()),
            catalog_goods=sum(len(row['catalog_reward']['goods']) for row in parents.values()),
            missing_goods=sum(delta.get('kind') == 'missing' for delta in all_delta),
            extra_goods=sum(delta.get('kind') == 'extra' for delta in all_delta),
            goods_field_mismatches=sum(delta.get('kind') == 'field' for delta in all_delta),
            differing_parents=[finding['quest'] for finding in findings],
            source_skill_count_zero=sum(good['kind']=='skill' and good['count']==0
                for row in parents.values() for good in row['source_reward']['goods'])),
        careers=careers, parents=parents, children=children, findings=findings,
        production_references=refs,
        minimal_patch=dict(file=str(DRAFT.relative_to(ROOT)), shared_file='static/story_quest_rewards.json',
            quests=[finding['quest'] for finding in findings], applied=False,
            changes='仅恢复原父goods的职业条件及移除无原父奖励依据的额外技能校验/重同步项；不改技能教学、时钟、事件或buff链。'),
        boundaries=dict(shared_files_written=[], game_started=False, real_saves_accessed=False,
            stores_created=False, battle_replays_run=False, child_rewards_created=False,
            child_reward_rule='54个vecQiaoduan未声明奖励字段/奖励槽，正式奖励表也无这些子ID；奖励留在原父。'),
        verification=None)


def draft_text(audit, text):
    for finding in audit['findings']:
        qid = finding['quest']
        match = re.search(rf'^  "{qid}": \{{.*?^  \}}', text, re.M | re.S)
        before = json.loads('{' + match[0] + '}')[str(qid)]
        if before != finding['before']:
            raise AssertionError(f'奖励{qid}在审计后已改变；重新核对父级当前表')
        after = copy.deepcopy(before)
        after.update(finding['after'])
        replacement = '\n'.join(json.dumps({str(qid): after}, ensure_ascii=False, indent=2).splitlines()[1:-1])
        text = text[:match.start()] + replacement + text[match.end():]
    return text


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true', help='写本职业专属审计及新patch，不应用共享改动')
    parser.add_argument('--check', action='store_true', help='正式奖励与原父奖励不符时返回1')
    args = parser.parse_args()
    audit = build_audit()
    if args.write:
        text = REWARDS.read_text('utf8')
        proposed = draft_text(audit, text)
        patch_text = ''.join(difflib.unified_diff(text.splitlines(True), proposed.splitlines(True),
            fromfile='a/static/story_quest_rewards.json', tofile='b/static/story_quest_rewards.json'))
        audit['minimal_patch']['sha256'] = hashlib.sha256(patch_text.encode('utf8')).hexdigest()
        OUTPUT.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
        if patch_text:
            DRAFT.write_text(patch_text, encoding='utf8', newline='\n')
    print(json.dumps(dict(summary=audit['summary'], read_bytes=audit['source']['read_bytes'],
                         careers=audit['careers'], shared_file_written=False), ensure_ascii=False, indent=2))
    if args.check and audit['findings']:
        raise SystemExit(1)


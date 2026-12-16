"""本机原始成就、条件和四条成就等级线。"""
from functools import cache
import json
from pathlib import Path
import re

SOURCE = Path(__file__).with_name('static') / 'achievements/catalog.json'
SHENGYUAN_ID = 273062


@cache
def catalog():
    data = json.loads(SOURCE.read_bytes())
    if data['schema'] != 'original-achievement-catalog-v1':
        raise ValueError('原始成就目录版本错误')
    definitions = data['definitions']
    if str(SHENGYUAN_ID) in definitions:
        raise ValueError('新增成就【生缘】与原始成就编号冲突')
    # 只沿用原表字段类型，条件、奖励和分数均为空，由首次进场发放。
    shengyuan = {key: type(value)() for key, value in next(iter(definitions.values())).items()}
    shengyuan.update(dwAchvId=SHENGYUAN_ID, strAchvName='生缘', strAchvDes='创建角色并首次进入江湖。',
                     eAchvLineType=2, eAchvType=1, strTypeName='人物成长', eAchvSubType=1,
                     strSubTypeName='等级', eCareerType=-1, bClientHideBeforeCompleted=True, bClientCanOpen=True)
    definitions[str(SHENGYUAN_ID)] = shengyuan
    for key, row in definitions.items():
        if str(row['dwAchvId']) != key:
            raise ValueError('原始成就编号不一致')
        row['terms'] = tuple((row[f'dwAchvReqId{i}'], row[f'iAchvReqParam{i}'])
                             for i in range(1, 17) if row[f'dwAchvReqId{i}'])
        row['rewards'] = tuple((row[f'eAchvRewardType{i}'], row[f'iAchvRewardParamA{i}'], row[f'iAchvRewardParamB{i}'])
                               for i in range(1, 6) if row[f'eAchvRewardType{i}'])
        condition = row['strLuaVisableCond']
        match = re.fullmatch(r'if GetActorCareer[(][)] == ([0-9]+) then return true else return false end', condition)
        if condition and not match:
            raise ValueError('原始成就职业可见条件发生变化')
        row['visible_career'] = int(match[1]) if match else None
    return data


@cache
def event_requirements():
    grouped = {}
    for row in catalog()['requirements'].values():
        if row['eTimeType'] or row['achvReqCondition']:
            continue
        grouped.setdefault(row['eAchvReqType'], []).append(row)
    return grouped


@cache
def referenced_requirement_ids():
    return {row[f'dwAchvReqId{i}'] for row in catalog()['definitions'].values()
            for i in range(1, 17) if row[f'dwAchvReqId{i}']}


@cache
def historical_count_requirements(kind):
    by_template = {}
    referenced = referenced_requirement_ids()
    for index, row in enumerate(event_requirements().get(kind, ())):
        requirement = row['dwAchvReqId']
        if requirement in referenced:
            by_template.setdefault(row['iAchvReqParam1'], []).append((index, str(requirement)))
    return by_template


@cache
def conditional_event_requirements():
    grouped = {}
    for row in catalog()['requirements'].values():
        if row['eTimeType'] or not row['achvReqCondition']:
            continue
        grouped.setdefault(row['eAchvReqType'], []).append(row)
    return grouped


@cache
def exploration_areas(map_id):
    requirements = (*event_requirements()[20], *event_requirements().get(388, ()))
    return sorted({row['iAchvReqParam2'] for row in requirements
                   if row['iAchvReqParam1'] == map_id})


@cache
def place_requirements():
    data = catalog()
    grouped = {}
    for achievement in data['definitions'].values():
        for requirement_id, region_id in achievement['terms']:
            row = data['requirements'][str(requirement_id)]
            if row['eAchvReqType'] == 52 and row['iAchvReqParam2'] == 0:
                grouped.setdefault((row['iAchvReqParam1'], region_id), set()).add(requirement_id)
    return {key: tuple(sorted(requirement_ids)) for key, requirement_ids in grouped.items()}


@cache
def child_skill_groups():
    data = json.loads(SOURCE.with_name('child_skill_groups.json').read_bytes())
    if data['schema'] != 'original-child-skill-conditions-v1':
        raise ValueError('原师妹技能分组版本错误')
    return {int(key): row for key, row in data['groups'].items()}


@cache
def sea_collect_types():
    data = json.loads(SOURCE.with_name('sea_collect_types.json').read_bytes())
    if data['schema'] != 'original-sea-collect-conditions-v1':
        raise ValueError('原航海图鉴类别版本错误')
    return {int(key): row['type'] for key, row in data['rows'].items()}


@cache
def story_jianwen_quests():
    data = json.loads(SOURCE.with_name('story_jianwen.json').read_bytes())
    if data['schema'] != 'original-story-jianwen-v1':
        raise ValueError('原单次见闻目录版本错误')
    return {int(key): row for key, row in data['rows'].items()}


@cache
def single_jianwen_event_maps():
    from xml.etree.ElementTree import fromstring

    source = SOURCE.parents[1] / 'charm'
    # 原表用 [XlsProp] 标记数组，其余字段保留原有 XML 结构。
    events, plots = (fromstring((source / filename).read_text(encoding='utf-8-sig')
                                .replace('[XlsProp]', 'XlsProp'))
                     for filename in ('EventConfigTable.xml', 'PlotTable_jianwen.xml'))
    single = {int(row.attrib['EventID']) for row in events.iter('m_Items')
              if (row.get('EEventLoopType'), row.get('EEventResourceType')) == ('eELT_SINGLE', 'eERT_JIANWEN')}
    maps, finish_maps = {}, {}
    for row in plots.iter('stPlotRes'):
        if row.get('eType') != 'EPST_JIANWEN' or 'iEventId' not in row.attrib:
            continue
        event = int(row.attrib['iEventId'])
        if event in single:
            world = int(row.attrib['iMapID'])
            maps.setdefault(event, set()).add(world)
            if row.get('mFinishDesc'):
                finish_maps.setdefault(event, set()).add(world)

    result = {}
    for event, worlds in maps.items():
        if len(worlds) > 1:
            worlds = finish_maps.get(event, ())
        if len(worlds) == 1:
            result[event] = next(iter(worlds))
    return result

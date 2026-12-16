"""镇派部位淬炼、淬醒和旧装备分离，共用原子养成事务。"""
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
import copy,json
import zhenpai_protocol as p


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).resolve().parent/'static/zhenpai/catalog.json').read_bytes())


def base(career,position,level):
    catalogs=resources()['bases']
    slots=catalogs[str(career)]if position in (0,1)else catalogs['-1']
    return slots[str(position)][str(level)]


def validate_saved(progress):
    if type(progress)is not dict or set(progress)-{'slots'}:raise ValueError('镇派存档字段错误')
    slots=progress.get('slots',{})
    if type(slots)is not dict or len(slots)>13:raise ValueError('镇派存档部位数错误')
    for key,row in slots.items():
        if key not in tuple(map(str,range(13)))or type(row)is not dict or set(row)!={'group','level','cuixing'}:raise ValueError('镇派存档部位错误')
        if type(row['group'])is not int or type(row['level'])is not int or not 1<=row['level']<=20 or type(row['cuixing'])is not bool:raise ValueError('镇派存档阶数错误')
        matches=[levels[str(row['level'])]for c in resources()['bases'].values()for pos,levels in c.items()if pos==key and levels[str(row['level'])]['group']==row['group']]
        if not matches or row['cuixing']and not all(r['can_awaken']for r in matches):raise ValueError('镇派存档与原表不匹配')


def records(progress,career):
    validate_saved(progress);result=[]
    for position,row in sorted(progress.get('slots',{}).items(),key=lambda v:int(v[0])):
        definition=base(career,int(position),row['level'])
        if row['group']!=definition['group']:raise ValueError('镇派存档门派不匹配')
        result.append(dict(position=int(position),**row))
    return result


def initial(actor,progress,*,career):
    rows=records(progress,career)
    return [p.query(rows),p.sync(rows)]


def quote(role,progress,command,now):
    career=role['career'];records(progress,career);action=command['action']
    if action=='query':return dict(progress=copy.deepcopy(progress),response=initial(role['actor_id'],progress,career=career))
    if action=='clear':raise ValueError('当前未开启镇派部位分离活动')
    current=copy.deepcopy(progress);slots=current.setdefault('slots',{})
    if action=='separate':
        consumed=[];grants=[];fashions=set();results=[]
        for location in command['positions']:
            if location['container']not in (1,2,8):raise ValueError('镇派装备须位于装备栏或背包')
            item=next((r for r in [*role['inventory'],*role['equipped']]if r['container']==location['container']and r['position']==location['position']),None)
            old=resources()['legacy'].get(str(item['template_id']))if item else None
            if old is None or 'count'in item or item['lingshi']is not None:raise ValueError('所选物品不是可分离的旧镇派装备')
            from native_equipment_catalog import catalog
            equipment=catalog().row(item['template_id']);position=equipment['positions'][0]
            definition=base(career,position,old['level'])
            if definition['group']!=old['group']or equipment['martial_art_demand']and career not in equipment['martial_art_demand']and -1 not in equipment['martial_art_demand']:
                raise ValueError('镇派装备不属于当前门派')
            if str(position)in slots:raise ValueError('该部位已有镇派淬炼进度，不能重复分离')
            slots[str(position)]={k:old[k]for k in ('group','level','cuixing')}
            consumed.append(copy.deepcopy(item))
            rewards=[dict(template_id=tid,count=1,flags=item['flags'])for tid in old['grants']if tid]
            grants.extend(rewards);results.append(dict(error=0,items=rewards))
            fashions.update([definition['fashion'],definition['awaken_fashion']if old['cuixing']else 0])
        return dict(progress=current,zhenpai_consumes=consumed,grants=grants,fashion_grants=sorted(fashions-{0}),response=p.separate(results))
    position=command['position'];previous=slots.get(str(position))
    level=previous['level']if previous else 0
    if action=='upgrade':
        if level==20:raise ValueError('镇派淬炼已达最高阶')
        definition=base(career,position,level+1)
        slots[str(position)]=dict(group=definition['group'],level=level+1,cuixing=previous['cuixing']if previous else False)
        costs={'silver_total':definition['money']};materials=definition['materials'];fashion=definition['fashion']
    elif action=='awaken':
        if not previous:raise ValueError('请先激活该部位的镇派淬炼')
        definition=base(career,position,level)
        if not definition['can_awaken']or previous['cuixing']:raise ValueError('此部位不可淬醒或已淬醒')
        slots[str(position)]['cuixing']=True
        costs={'silver_total':definition['awaken_money']}
        materials=[dict(template_id=definition['awaken_item'],count=definition['awaken_count'])]
        fashion=definition['awaken_fashion']
    else:raise ValueError('未知镇派操作')
    return dict(progress=current,costs=costs,materials=materials,fashion_grants=[fashion]if fashion else[],response=p.operation(action,position))


def failure(command,error):
    if command['action']=='separate':return p.separate([dict(error=-120008,items=[])for _ in command['positions']])
    if command['action']=='query':return p.query([],error=-120008)
    return p.operation(command['action'],command['position'],-120008)


def adapter(role):
    return SimpleNamespace(REQUESTS=p.REQUESTS,decode_request=p.decode_request,quote=quote,failure=failure,
        initial=lambda actor,progress:initial(actor,progress,career=role['career']))


def effects(progress,career):
    rows=records(progress,career);owned={r['group']:r['level']for r in rows};skills=set();decorators=set()
    for rule in resources()['groups']:
        if rule['career']not in (-1,career):continue
        levels=sorted((owned[g]for g in rule['groups']if g in owned),reverse=True)
        for count,group in zip(rule['counts'],rule['skills'],strict=True):
            if len(levels)<count:continue
            level=levels[count-1]
            if rule['thresholds']:level=sum(level>=n for n in rule['thresholds'])
            if level:skills.add(resources()['ranks'][str(group)][str(level)])
    for r in rows:
        definition=base(career,r['position'],r['level'])
        if r['cuixing']and definition['decorator']:decorators.add(definition['decorator'])
    return dict(rows=rows,skills=sorted(skills),decorators=sorted(decorators))


def attribute_sources(progress,career,*,claimed_attributes=()):
    from additional_attributes import normalize
    result=[]
    for r in records(progress,career):
        result.append(normalize(base(career,r['position'],r['level'])['attr_id'],source_kind='zhenpai'))
        if r['cuixing']and 3<=r['position']<=8:
            # 原始 ZhenPaiConfig.GetArmorCuiXingAttrId 明确列出的六个防具属性。
            aid={3:17120320,4:17120420,5:17120520,6:17120620,7:17120720,8:17120820}[r['position']]
            # 6891..6896领取后由同一属性奖励持久化，不重复叠加淬醒预览来源。
            if aid not in claimed_attributes:result.append(normalize(aid,source_kind='zhenpai_cuixing'))
    return result


def passive_sources(progress,career):
    from additional_attributes import normalize_node_attributes
    result=[]
    for sid in effects(progress,career)['skills']:
        row=resources()['rows'][str(sid)]
        if row['group_at8']==2500400:continue
        attributes={}
        for frame in row['functions']['OnLearnFunc']['frames']:
            if frame['conditions']:raise ValueError('镇派被动包含未处理条件')
            for op in frame['operations']:
                name,operator,value=[a['value']for a in op['arguments']]
                if op['operation_name']!='ModifyPropertyNotAffectZhanli'or operator!='Add':raise ValueError('镇派被动属性表达式未解析')
                field='m_n'+name
                attributes[field]=attributes.get(field,0)+int(value)
        result.append(normalize_node_attributes(attributes,source_key='zhenpai_skill:'+str(sid)))
    return result

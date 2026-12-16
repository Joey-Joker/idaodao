"""镇派原始增益的战斗投影；状态和到期仍由 Entry 的同一账本负责。"""
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json
from native_equipment_effects import resources

PANEL_INDEX={'WaigongAvoidDmgLvl':96,'DmgEnhanceLvl':101,'ExtraAtkMin':103,'ExtraAtkMax':104}


@lru_cache(maxsize=1)
def descriptions():
    root=Path(__file__).resolve().parent
    data=json.loads((root/'static/zhenpai/current_descriptions.json').read_bytes())
    source=root/data['source']['path']
    if hashlib.sha256(source.read_bytes()).hexdigest()!=data['source']['sha256']:raise ValueError('镇派当前原始描述来源改变')
    return {r['id']:r for r in data['rows']}


def row_overlay(row):
    if row['id'] not in descriptions() and row['group_at8']not in (2500402,2500522):return row
    # 当前原文为5秒；旧编译回调为6秒。保留淬醒每件+1.5秒和其它修饰增量。
    out=copy.deepcopy(row)
    for frame in out['functions']['LogicFunc']['frames']:
        for op in frame['operations']:
            if op['operation_name']=='AddBuff'and op['arguments'][2]['value']=='20756':
                op['arguments'][3]['value']=str(int(op['arguments'][3]['value'])-1000)
    return out


def attributes(controller,state,now):
    active=[r for r in (state or {}).get('buffs',{}).get(str(controller.actor),{}).values()
            if 199900<=r['id']<=199919 and r['source']==controller.actor and now<r['until']]
    if not active:return {}
    # 原20阶共用199900组；历史账本中的旧阶不得叠加到新阶。
    buff=max(active,key=lambda r:r['id']);result={}
    for frame in resources()['buffs'][str(buff['id'])]['functions']['PersistFunc']['frames']:
        if frame['conditions']:raise ValueError('镇派增益包含未解析的属性条件')
        for op in frame['operations']:
            name,mode,value=[a['value']for a in op['arguments']]
            if op['operation_name']!='ModifyProperty' or mode!='Add':raise ValueError('镇派增益属性操作未解析')
            result[name]=result.get(name,0)+int(value)
    return result


def panel_update(controller,state,now):
    from build_full_attr_cache_probe import build_fight_cache_update
    from static.ratings.ratings_protocol import GONGLI_WIRE_TYPE,build_show_result
    before=controller._town_panel_bonus
    after=attributes(controller,state,now)
    changed=before.keys()|after.keys()
    rows={}
    for name in changed:
        if before.get(name,0)!=after.get(name,0):
            index=PANEL_INDEX[name];base=controller.profile['fight'][index]
            rows[index]=(base,base+after.get(name,0),0)
    if not rows:return []
    # 0x515 写属性缓存；原客户端的自身 0x1BD 回包强制刷新人物面板。
    refresh=build_show_result(controller.actor,controller.profile['fight'][GONGLI_WIRE_TYPE],GONGLI_WIRE_TYPE)
    controller._town_panel_bonus=after
    return [build_fight_cache_update(rows),refresh]


def project(controller,combatant,*,context=None):
    if combatant.actor_id!=controller.actor:return combatant
    from native_career_event_read import values
    state,now,_=values(controller,context or {})
    attrs=attributes(controller,state,now)
    if not attrs:return combatant
    stats=combatant.stats
    return replace(combatant,stats=replace(stats,
        extra_attack=tuple(v+attrs.get(k,0)for v,k in zip(stats.extra_attack,('ExtraAtkMin','ExtraAtkMax'))),
        damage_enhance_level=stats.damage_enhance_level+attrs.get('DmgEnhanceLvl',0),
        external_avoid_level=stats.external_avoid_level+attrs.get('WaigongAvoidDmgLvl',0)))


def immune_control(controller,state,now):
    row=(state or {}).get('buffs',{}).get(str(controller.actor),{}).get('20756')
    return bool(row and row['source']==controller.actor and now<row['until'])


def blocks_buff(controller,state,target,definition,source,now):
    # 原20756.BuffInFunc：仅阻止他人施加的Category1=1/4/5。
    return (target==controller.actor and source!=controller.actor and immune_control(controller,state,now)
            and definition.get('categories',[0])[0] in (1,4,5))


def replace_rank(controller,state,buff,packets):
    if not 199900<=buff<=199919:return
    from native_buff_protocol import build_buff_remove
    own=state.get('buffs',{}).get(str(controller.actor),{})
    for key,row in list(own.items()):
        if row['id']!=buff and 199900<=row['id']<=199919 and row['source']==controller.actor:
            if row['native']:packets.append(build_buff_remove(controller.actor,row['id'],row['serial']))
            del own[key]


def profile_changed(controller,profile):
    if controller.profile.get('_equipment_town')==profile.get('_equipment_town'):return []
    from native_buff_protocol import build_buff_remove
    packets=[];own=(controller.state or {}).get('buffs',{}).get(str(controller.actor),{})
    for key,row in list(own.items()):
        if row['source']==controller.actor and (199900<=row['id']<=199919 or row['id']in (199031,199032,20756)):
            if row['native']:packets.append(build_buff_remove(controller.actor,row['id'],row['serial']))
            del own[key]
    return packets

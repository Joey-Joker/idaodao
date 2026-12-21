"""镇派45秒二次施放；原199031门槛、第二次回调与原首次冷却共用Entry事务。"""
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json
from native_buff_protocol import build_buff_remove
from native_skill_cooldowns import binding,build_skill_cooldown

ROOT=Path(__file__).resolve().parent
SOURCE='static/shenbing/ecf7116d434d4b1eb65593a35afe7236_town_recast.json'
KEY='town_recast_window'


@lru_cache(maxsize=1)
def material():
    manifest=json.loads((ROOT/'static/zhenpai/current_descriptions.json').read_bytes())
    for ref in manifest['recast_sources']:
        if hashlib.sha256((ROOT/ref['path']).read_bytes()).hexdigest()!=ref['sha256']:raise ValueError('镇派二次施放原始资料改变')
    data=json.loads((ROOT/SOURCE).read_bytes())
    rows=data['active']['definitions']
    if not data['read_only']or not rows['stable']or rows['truncated']:raise ValueError('镇派二次施放原始资源不完整')
    later=json.loads((ROOT/'static/shenbing/ecf7116d434d4b1eb65593a35afe7236_town_recast_late.json').read_bytes())['active']['definitions']
    if not later['stable'] or later['truncated']:raise ValueError('镇派高阶二次施放原资源不完整')
    return {r['id']:r for r in [*rows['rows'],*later['rows']]}


def main(controller,spell):
    town=controller.profile.get('_equipment_town')
    return town is not None and spell in (town['id'],2500400)


def input_owned(controller,spell):
    return bool(controller is not None and controller.profile.get('_equipment_town') and
        (main(controller,spell) or controller.data['entries'].get(spell,{}).get('town_recast')))


def entry_resources(profile):
    if not profile.get('_equipment_town'):return dict(rows={},entries={})
    rows=material();selected={sid:r for sid,r in rows.items()if r['group_at8']in (2500402,2500522)}
    if any(r['words'][15]!=256 for r in selected.values()):raise ValueError('镇派二次原NeedNotLearn标志改变')
    return dict(rows=copy.deepcopy(selected),entries={sid:dict(career=profile['id'],name='天焰之灼二次',
        mode='support',xp=False,intrinsic=True,town_recast=True)for sid in selected})


def marker(controller,scope=None,*,at=None):
    if scope is not None and controller.scope!=scope:return None
    now=controller.clock()if at is None else at
    return next((row for row in (controller.state or{}).get('buffs',{}).get(str(controller.actor),{}).values()
        if row['id']in (199031,199032) and row['source']==controller.actor and now<row['until']),None)


def alias(controller,spell,source=None):
    if source is None:source=2500522 if marker(controller)['id']==199032 else 2500402
    original=controller.row(controller.profile['_equipment_town']['id']);out=copy.deepcopy(material()[source])
    # 当前快捷栏仍提交已学的首施ID；第二次效果使用原2500402，同一流号同一权限。
    out.update(id=spell,group_at8=original['group_at8'],byte_at28=original['byte_at28'])
    for i in (0,2,10):out['words'][i]=original['words'][i]
    out['_town_recast_source']=source
    from native_zhenpai_combat import row_overlay
    return row_overlay(out)


def plan(controller,spell,flow,direction,context):
    if not main(controller,spell):return None
    clone=copy.copy(controller)
    if marker(controller,context['scope'])is None:
        current=controller.profile['_equipment_town']['id']
        source=controller.row(current)
        clone.row=lambda sid:copy.deepcopy(source)if sid==spell else controller.row(sid)
    else:
        source=alias(controller,spell)
        clone.row=lambda sid:copy.deepcopy(source)if sid==spell else controller.row(sid)
    result=clone._description_legacy_plan(spell,flow,direction,context)
    controller.serial=max(controller.serial,clone.serial)
    result['_town_recast_source']=source.get('_town_recast_source')
    return result


def finalize(controller,plan):
    if not input_owned(controller,plan['spell']):return plan
    before=marker(controller,plan['scope']);state=plan['state'];own=state['buffs'].get(str(controller.actor),{})
    if before is None:
        if not main(controller,plan['spell']):raise ValueError('镇派二次施放窗口已失效')
        row=next(row for row in own.values()if row['id']in (199031,199032))
        root=controller.profile['_equipment_town']['id']
        state['status'][KEY]=dict(root=root,cooldown_spell=plan['spell'],serial=row['serial'],until=row['until'])
        plan['_town_window']=dict(kind='open',serial=row['serial'],root=root,cooldown_spell=plan['spell'])
    else:
        window=state['status'][KEY]
        if window['serial']!=before['serial']:raise ValueError('镇派二次施放冷却入口与原窗口不符')
        if main(controller,plan['spell']):
            plan['_town_recast_source']=plan['stages'][0]['row']['_town_recast_source']
        else:plan['_town_recast_source']=plan['spell']
        if str(before['id'])in own:
            row=own.pop(str(before['id']))
            if row['serial']!=before['serial']:raise ValueError('镇派二次施放不能重新创建首次窗口')
            if row['native']:plan['packets'].append(build_buff_remove(controller.actor,row['id'],row['serial']))
        elif build_buff_remove(controller.actor,before['id'],before['serial'])not in plan['packets']:
            raise ValueError('原二次施放回调未结算对应窗口')
        plan['_town_window']=dict(kind='recast',serial=before['serial'],root=controller.profile['_equipment_town']['id'],
            cooldown_spell=window['cooldown_spell'])
        state['status'].pop(KEY,None)
    return plan


def _cd_override_ms(controller=None,owner=None):
    for obj in (owner,getattr(controller,'_career_cast_owner',None),getattr(controller,'_town_cooldown_owner',None)):
        store=getattr(obj,'store',None)
        if store is None:
            coord=getattr(obj,'c',None)
            if coord is not None and getattr(coord,'active',None) and len(coord.active)>=3:
                store=getattr(coord.active[2],'store',None)
        if store is not None and getattr(store,'state',None) is not None:
            ov=store.state.travel.get('skill_cd_overrides',{}).get('zhenpai')
            if type(ov) is int and ov>=0:return ov*1000
            return None
    return None


def charge_metadata(controller,plan,mp,cd):
    value=plan.get('_town_window')
    if value is None:return mp,cd,False
    if not input_owned(controller,plan['spell']) or controller.profile['_equipment_town']['id']!=value['root']:
        raise ValueError('镇派施放来源已改变')
    before=marker(controller,plan['scope'])
    if value['kind']=='recast':
        if(controller.scope!=plan['scope']or before is None or before['serial']!=value['serial']
           or material()[plan['_town_recast_source']]['group_at8']!=(2500522 if before['id']==199032 else 2500402)):
            raise ValueError('镇派二次施放窗口已失效')
        return 0,0,True
    if before is not None:raise ValueError('镇派首次施放窗口发生变化')
    ov=_cd_override_ms(controller)
    if ov is not None:return mp,ov,False
    return mp,cd,False


def cooldown_bindings(window):
    # The shortcut can submit the base ID while displaying the learned rank.
    return [binding(sid)for sid in dict.fromkeys((window['cooldown_spell'],window['root'],2500400))]


def cooldown_packets(owner,bindings,*,clear=False,at=None):
    ready=owner.cooldowns.get(bindings[0]['cd_id'],0)
    remaining=0 if clear else max(0,round((ready-(owner.clock()if at is None else at))*1000))
    ov=_cd_override_ms(owner=owner)
    return [build_skill_cooldown(row,total_ms=(max(ov,remaining) if ov is not None and ov>0 else max(row['native_cd_ms'],remaining)),remaining_ms=remaining)
        for row in bindings]


def apply_cd_override(coordinator):
    if coordinator is None or not getattr(coordinator,'profile',None):return []
    town=coordinator.profile.get('_equipment_town')
    ids=[2500400]
    if town and town.get('id'):ids.insert(0,town['id'])
    rows=[]
    for sid in dict.fromkeys(ids):
        try:
            row=binding(sid)
            if row is not None:rows.append(row)
        except Exception:pass
    if not rows:return []
    try:
        ov=coordinator.active[2].store.state.travel.get('skill_cd_overrides',{}).get('zhenpai')
    except Exception:
        ov=None
    cd_ms=ov*1000 if type(ov) is int and ov>=0 else None
    packets=[]
    seen_cd=set()
    for owner in (getattr(coordinator,'dungeon',None),getattr(coordinator,'world_mobs',None)):
        if owner is None or not hasattr(owner,'cooldowns'):continue
        now=owner.clock()
        for row in rows:
            cd_id=row['cd_id']
            if cd_ms==0:
                owner.cooldowns.pop(cd_id,None)
                if cd_id not in seen_cd:
                    seen_cd.add(cd_id)
                    packets.append(build_skill_cooldown(row,total_ms=row['native_cd_ms'],remaining_ms=0))
            elif cd_ms is not None:
                rem_ms=max(0,round((owner.cooldowns.get(cd_id,0)-now)*1000))
                if rem_ms>cd_ms:
                    owner.cooldowns[cd_id]=now+cd_ms/1000
                    rem_ms=cd_ms
                if cd_id not in seen_cd:
                    seen_cd.add(cd_id)
                    packets.append(build_skill_cooldown(row,total_ms=max(cd_ms,rem_ms),remaining_ms=rem_ms))
            else:
                rem_ms=max(0,round((owner.cooldowns.get(cd_id,0)-now)*1000))
                if cd_id not in seen_cd:
                    seen_cd.add(cd_id)
                    packets.append(build_skill_cooldown(row,total_ms=max(row['native_cd_ms'],rem_ms),remaining_ms=rem_ms))
    return packets


def committed(owner,controller,plan,packets,*,active_bindings=None):
    value=plan.get('_town_window')
    if value is None:return packets
    controller._town_cooldown_owner=owner
    bindings=cooldown_bindings(value);opening=value['kind']=='open'
    if opening:
        ready=owner.cooldowns[bindings[0]['cd_id']]
        for row in bindings:
            owner.cooldowns[row['cd_id']]=ready
            if active_bindings is not None:active_bindings[row['cd_id']]=row
    defaults={build_skill_cooldown(row)for row in bindings}
    out=[packet for packet in packets if packet not in defaults]
    out.extend(cooldown_packets(owner,bindings,clear=opening))
    if opening:
        from native_zhenpai_combat import panel_update
        out.extend(panel_update(controller,plan['state'],controller.clock()))
    return out


def poll(controller,*,at=None):
    state=controller.state
    if not state:return []
    window=state['status'].get(KEY)
    if window is None or marker(controller,at=at)is not None:return []
    state['status'].pop(KEY)
    owner=getattr(controller,'_town_cooldown_owner',None)
    return cooldown_packets(owner,cooldown_bindings(window),at=at)if owner is not None else []


def phase_row(controller,phase,row):
    if not phase.get('town_recast_source'):return row
    if(not any(p is phase for p in controller.issued.values())or phase['generation']!=controller.generation
       or not main(controller,phase['root'])or phase['root']!=phase['skill']
       or phase['town_recast_source']not in (2500402,2500522)):raise ValueError('镇派二次施放阶段来源不符')
    return alias(controller,phase['root'],phase['town_recast_source'])


def allows_recast(controller,scope,spell):
    return bool(controller is not None and controller.scope==scope and input_owned(controller,spell) and marker(controller)is not None)

"""少林当前门派文字在真实阶段行、时序与选敌中的最小投影。"""
import copy,math

DASH=11007001;ASH=11008005;LUOHAN=11009001;BASIC=11001001
MARK='_current_shaolin_source'
POLICY='LOCAL current Shaolin description;original numeric rows retained separately'


def facts(e,context):
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=6:return context
 if context.get('phase')!='tick':return context
 out=copy.deepcopy(context);pending=e.pending
 active=bool(pending and pending['valid']and pending['plan']['spell']==11013500
  and pending['plan']['generation']==e.generation and pending['plan']['scope']==out['scope']
  and(pending['index']<len(pending['plan']['stages'])or e.clock()<pending['next_at']))
 out['xp_sequence_active']=active
 out['fact_origins']['xp_sequence_active']='已付费原Entry待发阶段/末段保持期限，取消或结束立即失效'
 return out


def project_row(e,root,row,context,mechanic=None):
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=6:return row
 if row['id']==11003101 and 11003011 in e.profile.get('_knack_deco_groups',()):
  enhancement=e.profile.get('_career_enhancement',{})
  original=enhancement.get('original_rows',{}).get('11003101')
  if original:
   operations=next(p['scalar_operations']for p in enhancement['plans']if p['skill_id']==11003101)
   if [(op['row_id'],op['field'],op['operation'],op['value'])for op in operations]!=[
       (11003011,field,'replace',0.)for field in(4,5,6)]:
    raise ValueError('菩提破军原清零字段来源已变更')
   out=copy.deepcopy(row);out['words'][25:28]=original['words'][25:28]
   out['_current_shaolin_bodhi_numeric']=dict(original_words=original['words'][24:29],
    suppressed_operations=copy.deepcopy(operations),
    policy='破军一段增加范围，保留菩提原生命与定力系数')
   return out
 if root not in(DASH,ASH)or row['id']not in(DASH,ASH,11008000,11008001):return row
 if MARK in row:return row
 out=copy.deepcopy(row);selection=out['selection'];before=copy.deepcopy(selection)
 if root==DASH:
  if row['id']!=DASH or selection['distanceMax']!=1600:raise ValueError('原金刚1600cm选距来源不符')
  selection['distanceMax']=1900
 else:
  # 起手叶在既有增强层已继承根的距离；只投影起手，不改变近身砸击。
  expected=e.row(ASH)['selection']['distanceMax']
  selection['distanceMax']=expected+200
 out[MARK]=dict(root=root,original_selection=before,policy=POLICY,
  clause='current learned menu Longzhu +300cm'if root==DASH else'current learned menu Longzhu +200cm;retained Wuqu overlay once')
 return out


def adapt(e,plan,context):
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=6:return plan
 root=plan['spell'];out=copy.deepcopy(plan)
 if root==DASH:
  if context.get('target') and(context['distance_cm']>1900 or context['target_position'][3]!=context['position'][3]):
   raise ValueError('金刚选定目标超出当前珑铸1900cm或物理层')
  stage=out['stages'][0];row=stage['row'];source=project_row(e,11003101,e.row(11003101),context)
  if len(out['stages'])!=1 or stage['skill']!=DASH or any(row['words'][24:29]):raise ValueError('原金刚缺失数值行不符')
  row['words'][24:29]=source['words'][24:29]
  row['_local_career_damage_source']=dict(root=11003101,skill=11003101,
   policy='LOCAL 金刚缺原伤害系数，复用已学一念菩提一段原系数；目标圆半径沿天王原400cm')
  row[MARK]['anchor_reach']=1900;row['selection']['distanceMax']=2300
 elif root==11010000:
  for stage in out['stages']:
   stage['row']['_career_current_support_root']=root
   stage['row']['_career_support_policy']='当前如是我闻仅解控/震开/禅意/姿态；旧未述HP系数保留为证据'
 elif root==11003101 and 11003011 in e.profile.get('_knack_deco_groups',()):
  second=out['state']['career_semantics']['6']['statuses'].get('bodhi_window_second')
  if not second or second['cast_receipt']!=f'{root}:{context["flow"]}:{context["generation"]}':
   row=out['stages'][0]['row'];row[MARK]=dict(root=root,anchor_reach=1500,radius=400,
    policy='LOCAL 菩提破军一段以目标为圆心，半径400cm，选定目标施距1500cm')
   row['selection']['distanceMax']=1900
   if context.get('target')and(context['distance_cm']>1500 or context['position'][3]!=context['target_position'][3]):
    raise ValueError('菩提破军选定目标超出原1500cm或物理层')
 elif root==LUOHAN and 11009021 in e.profile.get('_knack_deco_groups',()):
  stage=out['stages'][0];row=stage['row']
  if stage['skill']!=11009101:raise ValueError('罗汉伏魔七杀仅使用原一段')
  reach=row['selection']['distanceMax'];radius=e.row(11009201)['selection']['distanceMax']
  if context.get('target')and(context['distance_cm']>reach or context['position'][3]!=context['target_position'][3]):
   raise ValueError('罗汉伏魔七杀主目标超出原施距或物理层')
  row[MARK]=dict(root=root,anchor_reach=reach,radius=radius,policy='LOCAL 罗汉七杀以主目标为圆心，半径沿原二段距离，范围伤害沿原一段系数')
  row['selection']['distanceMax']=reach+radius
 elif root==LUOHAN and out['stages'][0]['skill']==11009201:
  second=out['state']['career_semantics']['6']['statuses'].get('luohan_window_second')
  receipt=f'{root}:{context["flow"]}:{context["generation"]}'
  if second and second['cast_receipt']==receipt:
   stage=out['stages'][0]
   stage.update(delay=600,hold=.6,career_minimum_gap=0,open_routine=3,
    shaolin_charge_policy='LOCAL authenticated Luohan followup:600ms charge;no additional fallback hold')
   stage['row']['words'][27]=e.row(11006201)['words'][27]
   stage['row'][MARK]=dict(root=root,front_radius=500,followup_receipt=receipt,
    policy='LOCAL 二段蓄力600ms，原11009201生命系数/动作；定力沿原天王11006201破定倍率，前方500cm半圆')
 elif root==11006001:
  out['stages'][0]['hold']=.6
  out['stages'][0]['shaolin_charge_policy']='LOCAL 原跃起后600ms蓄力再落击，与已消费king_armor截止一致'
 elif root==11005000:
  out['stages'][0]['hold']=1.6
  out['stages'][0]['shaolin_motion_policy']='沿原11段后撤曲线总1.6秒/724.516881942749cm；保持和免伤覆盖真实后撤阶段'
 elif root==BASIC:
  status=plan['state']['career_semantics']['6']['statuses'].get('bodhi_enhance')
  if status and context['now']<status['until']:
   for stage in out['stages']:
    stage.update(delay=stage['delay']/1.2,hold=stage['hold']/1.2)
    stage['shaolin_attack_speed_policy']='LOCAL 一念强化五秒内三昧时序除以1.2；不增加伤害次数'
 return out


def select_targets(owner,e,packet,context,data):
 phase,row,registry,cast,origin=data
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=6:return None
 root=phase['root'];meta=row.get(MARK)
 if meta and 'anchor_reach'in meta and ((root in(DASH,11003101)and row['id']==root)or(root==LUOHAN and row['id']==11009101)):
  from native_career_target_registry import selected,within
  from native_career_description_selection import _result
  target=context.get('locked_selected_target',context.get('target'));center=origin;kept=[];excluded=[]
  radius=meta.get('radius',400)
  if target:
   anchor=selected(registry,target);center=anchor.physical
   if(center[3]==origin[3]and math.dist(origin[:3],center[:3])<=meta['anchor_reach']
      and(registry.private or cast['generation_map'].get(anchor.actor)==anchor.generation)):
    for t in within(registry,center,radius):
     if not registry.private and cast['generation_map'].get(t.actor)!=t.generation:
      excluded.append((t.actor,'not_in_accepted_generation_lock'));continue
     kept.append(t)
  return _result(owner,e,packet,context,data,kept,center,
   dict(shape='LOCAL_Shaolin_target_circle',radius=radius,anchor_reach=meta['anchor_reach'],selected_target=target),excluded,
   policy=meta['policy'])
 if root==LUOHAN and row['id']==11009201 and meta:
  from native_career_target_registry import within
  from native_career_description_selection import _result
  direction=cast['request']['caster_direction'];kept=[];excluded=[]
  for t in within(registry,origin,500):
   if not registry.private and cast['generation_map'].get(t.actor)!=t.generation:
    excluded.append((t.actor,'not_in_accepted_generation_lock'));continue
   dx=t.physical[0]-origin[0];dy=t.physical[1]-origin[1]
   if dx*math.cos(direction)+dy*math.sin(direction)<-1e-9:
    excluded.append((t.actor,'outside_forward_halfplane'));continue
   kept.append(t)
  return _result(owner,e,packet,context,data,kept,origin,
   dict(shape='LOCAL_Shaolin_Luohan_front_circle',radius=500),excluded,policy=meta['policy'])
 return None

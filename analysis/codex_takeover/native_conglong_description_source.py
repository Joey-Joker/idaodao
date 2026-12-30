"""从龙当前原文在实际阶段中的投影；未捕获数值/回调明确标注LOCAL。"""
import copy,hashlib,json,math
from functools import lru_cache
from pathlib import Path
from native_conglong_mechanics import KIRIN,HAN,BASIC,XP,XUAN,XUAN_QISHA,BAXIA,PULAO,TIGER,TAOTIE,WOLF,GUIHE

MARK='_current_conglong_source'
POLICY='LOCAL current Conglong description;retained original motion and numeric evidence'
LONG_BLADES=(KIRIN,BASIC,XP,XUAN,BAXIA,PULAO,TIGER,TAOTIE,WOLF)
FRONT_RECTANGLE='LOCAL_Conglong_front_rectangle'

def front_contains(g,origin,pos):
 from native_career_target_registry import inside_radius,in_horizontal_rectangle
 return (inside_radius(origin,pos,g['length']) and abs(pos[2]-origin[2])<=g['height']
         and in_horizontal_rectangle(origin,pos,g['direction_radians'],g['length'],g['width']))


@lru_cache(maxsize=1)
def xuan_stab_row():
 raw=(Path(__file__).resolve().parent/'static/skill_semantics/conglong_xuan_qisha_original.json').read_bytes()
 if hashlib.sha256(raw).hexdigest()!='08a3a67d3390cbb2c9c5db8556499f1817a819dcea230ac87a4ca7c04ebd6d91':
  raise ValueError('玄武天绝·七杀原始技能材料已变化')
 return json.loads(raw)['row']


@lru_cache(maxsize=1)
def xuan_stab_drinking_frames():
 frames=[]
 for i,frame in enumerate(xuan_stab_row()['functions']['PreCastFunc']['frames']):
  if not any(op['operation_name']=='ModifyEventSkill' for op in frame['operations']):continue
  out={'ordinal':i}
  for key in ('conditions','operations'):
   out[key]=[dict(function=op['operation_name'],arguments=[a['value'] for a in op['arguments']]) for op in frame[key]]
  frames.append(out)
 return {'PreCastFunc':frames}


def attach_xuan_stab(entry):
 from native_career_mechanic_state import selected_knack
 profile=entry.profile
 if (profile['id']!=10 or profile.get('_description_semantics_enabled') is not True
     or XUAN not in profile['skills'] or not selected_knack(profile,11111023)):
  return
 entry.rows[XUAN_QISHA]=copy.deepcopy(xuan_stab_row())
 entry.rows[XUAN]=dict(entry.rows[XUAN],subSkills={'values':[XUAN_QISHA]})
 entry.data['entries'][XUAN]=dict(entry.data['entries'][XUAN],mode='variant',stages=[XUAN_QISHA])


def dispatch_xuan_stab(coordinator,mid,raw,normal):
 from skill_protocol import decode_cast_request
 from skill_support import build_cast_failure
 flow=decode_cast_request(raw)['request_flow']
 entry=coordinator.active[0].entry_skills if coordinator.active else None
 if (entry is None or coordinator.profile is not entry.profile or not coordinator.scene_ready
     or int.from_bytes(raw[16:24],'big')!=entry.actor or not entry.handles(XUAN) or XUAN_QISHA not in entry.rows):
  return [build_cast_failure(XUAN_QISHA,flow)]
 if (XUAN,flow) in entry.seen:return []
 packets=normal(mid,raw[:32]+XUAN.to_bytes(4,'big')+raw[36:])
 if packets is None:return None
 return [packet[:12]+XUAN_QISHA.to_bytes(4,'big')+packet[16:]
         if len(packet)==22 and packet[4:8]==(0x17d).to_bytes(4,'big')
         and packet[12:18]==XUAN.to_bytes(4,'big')+flow.to_bytes(2,'big') else packet for packet in packets]


@lru_cache(maxsize=1)
def xuan_source():
 from native_conglong_missing_source import SOURCE,SOURCE_SHA
 raw=SOURCE.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA:raise ValueError('原从龙数值提取文件改变')
 rows={r['id']:r for r in json.loads(raw)['rows']if r['id']in(11118401,11118411)}
 if(rows[11118401]['words'][24:29]!=[13,4,1055286886,1065353216,0]
    or rows[11118411]['words'][24:29]!=[13,0,0,0,0]):raise ValueError('原玄武两条末段数值不符')
 return tuple(rows[11118401]['words'][24:29])


def facts(owner,e,context,row=None):
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=10:return context
 out=copy.deepcopy(context);root=out['root'];key=f'{root}:{out["flow"]}:{out["generation"]}'
 from native_career_event_read import values
 state,_,_=values(e,context)
 statuses=(state or{}).get('career_semantics',{}).get('10',{}).get('statuses',{})
 cast=owner.casts.get((root,out['flow']))
 if cast is not None:out['conglong_selected_target']=cast['request']['selected_target_id']
 short=(row or{}).get(MARK,{}).get('short_cast')or statuses.get('short_cast:'+key)
 if short and (row or{}).get(MARK,{}).get('short_stab'):
  out['conglong_short_cast']=copy.deepcopy(short)
 if root==XUAN and out.get('phase')==XUAN_QISHA:out['weapon_role']='short_blade'
 elif root in LONG_BLADES:out['weapon_role']='long_blade'
 if 'weapon_role'in out:out['fact_origins']['weapon_role']='按玄武七杀短刀、虎翼二段长刀原文及已学长刀根分类'
 if(row or{}).get('_current_conglong_instant'):out['instant_damage_applied']=True
 qisha=(row or{}).get('_current_conglong_pulao_qisha')
 if qisha and qisha['receipt']==key and qisha['resource_cost']==100:
  out['conglong_pulao_qisha_cast']=copy.deepcopy(qisha)
 if(row or{}).get('_current_conglong_second_cast'):out['conglong_second_cast']=True
 if root==TIGER and out.get('target'):
  if out['private']:caster=owner._player(out['position'])
  else:
   sample=owner._sample()
   if sample is None:raise ValueError('虎翼实际攻击属性来源缺失')
   caster=owner._caster(sample)
  stats=caster.stats;out['total_attack']=(sum(stats.external_attack)+sum(stats.internal_attack))/2
  out['fact_origins']['total_attack']='LOCAL总攻击=实际外攻上下限均值+实际内攻上下限均值；10%在共同减伤前加入'
 return out


def project_row(e,root,row,context,mechanic=None):
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=10 or MARK in row:return row
 if root==XUAN and row['id']==11118411:
  if row['words'][24:29]!=[13,0,0,0,0]:raise ValueError('玄武现用末段空数值已变更')
  out=copy.deepcopy(row);out['words'][24:29]=list(xuan_source())
  out[MARK]=dict(policy='LOCAL现用11118411保留动作，数值沿同捕获11118401；未宣称恢复未捕获回调',source_leaf=11118401)
  return out
 if root not in(BAXIA,TAOTIE)or row['id']!=root:return row
 out=copy.deepcopy(row);before=copy.deepcopy(row['selection'])
 out['selection']['range']+=100
 # 原矩形的距离上限有时已由legacy选区补成range；两者须一致。
 if out['selection']['distanceMax']:out['selection']['distanceMax']+=100
 out[MARK]=dict(policy=POLICY,original_selection=before,longzhu_range_add_cm=100)
 return out


def player_baxia_row(relation):
 from native_player_combat_weiming import reader
 entry=reader(relation.source_snapshot.profile,relation.source.actor,relation.service.registry.clock)
 return entry,project_row(entry,BAXIA,entry.stage_row(BAXIA,BAXIA),{})


def adapt(e,plan,context):
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=10:return plan
 out=copy.deepcopy(plan);root=plan['spell'];statuses=out['state']['career_semantics']['10']['statuses']
 key=f'{root}:{context["flow"]}:{context["generation"]}'
 second=statuses.get('taotie_second_cast');short=statuses.get('short_cast:'+key)
 if root==XUAN and XUAN_QISHA in e.rows:
  stage,=out['stages']
  if stage['skill']!=XUAN_QISHA:raise ValueError('裂蒲牢七杀须签发玄武短刀刺击')
  selection=stage['row']['selection']
  if context['distance_cm']>selection['distanceMax'] or context['position'][3]!=context['target_position'][3]:
   raise ValueError('target_out_of_range')
  if abs(context['position'][2]-context['target_position'][2])>selection['heightMax']:
   raise ValueError('target_out_of_height')
  out['ack_spell']=XUAN_QISHA
 if root==WOLF and not short and context.get('target'):
  if context['distance_cm']>700 or context['position'][3]!=context['target_position'][3]:raise ValueError('封狼选定目标超出原700cm或物理层')
 if second and second['receipt']==key:
  for stage in out['stages']:
   row=stage['row'];meta=row.get(MARK)
   if meta and meta.get('longzhu_range_add_cm'):
    row['selection']=copy.deepcopy(meta['original_selection']);row.pop(MARK)
   stage.update(delay=0,hold=.8,open_routine=0x101)
   row['_current_conglong_second_cast']=dict(receipt=key,policy='已付费第二斩绑定实际阶段，慢轮询不重新开放第三次施放')
   stage['conglong_followup_policy']='LOCAL命中后三秒重按的快速第二斩；本根原系数，无珑铸第一段增距'
 elif root==PULAO and statuses.get('pulao_qisha:'+key):
  paid=statuses['pulao_qisha:'+key]
  if paid['receipt']!=key or paid['resource_cost']!=100:raise ValueError('裂蒲牢七杀付费凭据不符')
  for stage in out['stages']:
   stage['row']['_current_conglong_pulao_qisha']=dict(receipt=key,resource_cost=100)
   stage['conglong_pulao_qisha_policy']='11111023长提示100龙芒重击；保留原DEFAULT/前后摇，仅实际非玩家伤害4倍；凭据随实际阶段保留'
 elif statuses.get('instant:'+key):
  for stage in out['stages']:
   old=stage['delay'];stage.update(delay=0,hold=max(0,stage['hold']-old/1000),open_routine=0x101)
   stage['conglong_instant_policy']='当前瞬击消耗30龙芒，移除原前摇，保留后摇/原GCD/一次费用'
   stage['career_damage_multiplier']=stage.get('career_damage_multiplier',1)*1.5
   stage['row']['_current_conglong_instant']=dict(receipt=key,policy='已付费瞬击增伤绑定实际阶段；慢轮询不丢增伤')
 if short:
  for stage in out['stages']:
   stage.update(delay=0,hold=.8,open_routine=0x101)
   stage['row'][MARK]=dict(policy='虎翼二段长刀刺击；LOCAL沿虎翼根系数，500cm选定单体',short_stab=True,short_cast=copy.deepcopy(short))
   stage['row']['selection']['distanceMax']=500
 elif root==GUIHE:
  for stage in out['stages']:
   stage['row']['_career_current_support_root']=root
   stage['row']['_career_support_policy']='当前幽冥解控只有后撤/解控/击飞，无HP伤害；原数值保留为证据'
   stage['hold']=.8011490106582642
 return out


def effect(e,action,state,context):
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=10:return None
 if action['kind']!='revoke_effect_lease':return None
 if(action['source_root']not in(HAN,11128001)or action.get('tags')!=['conglong_wuchen','conglong_wuchen_speed']
    or action.get('trigger_root')!=context['root']):raise ValueError('从龙无尘退出来源不符')
 leases=state['status']['career_effect_leases'];tag=f'{e.actor}:{action["source_root"]}:conglong_wuchen_speed'
 removed=leases.pop(tag,None)
 return dict(kind=action['kind'],source_root=action['source_root'],removed_speed=removed is not None,
  policy='当前任意技能退出无尘时，同一次施放Store撤销速度租约')


def outgoing(e,state,context):
 """原SkillOut的独立草稿；通用轻功也只在原Store成功后撤销。"""
 if e.profile.get('_description_semantics_enabled')is not True:return
 owner=getattr(e,'_career_cast_owner',None)
 if owner is None:return
 if e.profile['id']==10:
  from native_conglong_fusion import outgoing as fusion_outgoing
  fusion_outgoing(e,state)
  own=state.get('career_semantics',{}).get('10',{});old=own.get('statuses',{}).pop('wuchen',None)
  if old:state.get('status',{}).get('career_effect_leases',{}).pop(f'{e.actor}:{old["origin"]}:conglong_wuchen_speed',None)
 from native_conglong_team_source import cast_state
 out=cast_state(owner,e,state,dict(context,now=e.clock()))
 if out is not state:state.clear();state.update(out)


def select_targets(owner,e,packet,context,data):
 phase,row,registry,cast,origin=data
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=10:return None
 if not row.get(MARK,{}).get('short_stab'):
  if phase['root']not in(BAXIA,TIGER,TAOTIE):return None
  from native_career_target_registry import within
  from native_career_description_selection import _result
  # 本版本三根缺矩形宽度；采用朱雀已捕获400cm宽/300cm高。
  length=row['selection']['range'];direction=cast['request']['caster_direction'];kept=[];excluded=[]
  geometry=dict(shape=FRONT_RECTANGLE,length=length,width=400,height=300,direction_radians=direction)
  for target in within(registry,origin,length):
   if not registry.private and cast['generation_map'].get(target.actor)!=target.generation:
    excluded.append((target.actor,'not_in_accepted_generation_lock'));continue
   if not front_contains(geometry,origin,target.physical):
    excluded.append((target.actor,'outside_LOCAL_current_front_rectangle'));continue
   kept.append(target)
  return _result(owner,e,packet,context,data,kept,origin,geometry,excluded,
   policy='LOCAL缺失宽高/回调采用同门朱雀原400cm宽/300cm高；长沿本根range，珑铸仅首段+100cm')
 from native_career_target_registry import selected
 from native_career_description_selection import _result
 actor=context.get('locked_selected_target',context.get('target'));kept=[]
 if actor:
  target=selected(registry,actor)
  if(target.physical[3]==origin[3]and math.dist(origin[:3],target.physical[:3])<=500
     and(registry.private or cast['generation_map'].get(actor)==target.generation)):kept.append(target)
 return _result(owner,e,packet,context,data,kept,origin,dict(shape='LOCAL_short_stab_selected',reach=500),policy=row[MARK]['policy'])

"""神刀当前原文的实际阶段修复；未恢复系数和几何明确标为LOCAL。"""
import copy,math

CAREER=8;CANGHAI=19030001;ZHAN=19101001;XP=19140001;YINGJI=19170201

def facts(e,context):
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=CAREER:return context
 out=dict(context);out['longzhu_roots']=[r for r in(19106001,19130001,19108001)if r in e.profile['skills']]
 out['effect_owners']=dict(out['effect_owners'])
 if context['root']==19108001:out['effect_owners']['kuang_canghai_crit']='shendao'
 if context['root']in(XP,ZHAN,19290001):out['effect_owners']['missing_damage']='existing'
 out['fact_origins']=dict(out['fact_origins'],longzhu_roots='current learned school description clauses',
  shendao_missing_damage='actual sealed original eagle projection/LOCAL XP and fourth Zhan phase numeric source',
  kuang_canghai_crit='current25percent clause;original base19108201/19108301 PreCast is not a selected EventModifiers owner')
 return out

def project_row(e,root,row,context,mechanic):
 if(e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=CAREER or mechanic is None):return row
 if row['id']not in(root,19101101,19101201,19101301,19101401):return row
 adds=[a['centimeters']for a in mechanic.actions if a['kind']=='range_add_request'and a.get('skill')==root]
 if not adds:return row
 if root not in(ZHAN,19104001):raise ValueError('神刀原文增距必须有对应已学根')
 if '_shendao_description_range'in row:return row
 out=copy.deepcopy(row);old=out['selection']['distanceMax'];out['selection']['distanceMax']=old+sum(adds)
 out['_shendao_description_range']=dict(original=old,add_cm=sum(adds),root=root)
 return out

def adapt(e,plan,context):
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=CAREER:return plan
 root=plan['spell'];out=copy.deepcopy(plan)
 for stage in out['stages']:
  row=stage['row'];sid=stage['skill']
  if root==19108001 and sid in(19108201,19108301):
   # 原子阶段distanceMax为0；根的800cm兜入后截掉原末击及破军增距。
   # 以本阶段实际已组合范围给报价上限，仍由原矩形/高度选敌。
   maximum=row['selection']['distanceMax'];reach=row['selection']['range']
   row['selection']['distanceMax']=max(maximum,reach)
   row['_shendao_kuang_phase_reach']=dict(inherited_root_maximum=maximum,phase_range=reach)
  if root==CANGHAI:
   row['_career_current_support_root']=CANGHAI
   row['_career_support_policy']='current Canghai activates stance/launch and grants20 DaoYi;no described HP damage'
  if not(root==XP and sid in(19140002,19140003,19140004)or root==ZHAN and sid==19101401):continue
  source=19101301 if root==ZHAN else YINGJI
  if any(e.row(sid)['words'][24:29]):raise ValueError('神刀缺失阶段已出现新原始伤害，应重新审计')
  donor=e.row(source)
  if source==YINGJI and source not in e.profile['skills']:raise ValueError('神鬼夜哭LOCAL系数须来自真实已学鹰击')
  row['words'][24:29]=copy.deepcopy(donor['words'][24:29])
  row['_local_career_damage_source']=dict(root=ZHAN if root==ZHAN else YINGJI,skill=source,
   policy='LOCAL missing fourth Zhan uses original third coefficients;XP three original stages each2x original Yingji;native callbacks unresolved')
  stage['career_damage_multiplier']=1 if root==ZHAN else 2
 return out

def yingji_contains(g,origin,position):
 from native_career_target_registry import in_horizontal_rectangle
 return (position[3]==origin[3] and math.dist(origin[:3],position[:3])<=g['length']
  and abs(position[2]-origin[2])<=g['height']
  and in_horizontal_rectangle(origin,position,g['direction_radians'],g['length'],g['width']))

def select_targets(owner,e,packet,context,data):
 from native_player_combat_shendao_zhuo import select_targets as zhuo_targets
 zhuo=zhuo_targets(owner,e,packet,context,data)
 if zhuo is not None:return zhuo
 phase,row,registry,cast,origin=data
 if(e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=CAREER
  or phase['root']!=YINGJI or row['id']!=YINGJI):return None
 from native_career_target_registry import within
 from native_career_description_selection import _result
 from native_career_area_owner import geometry
 own=row['selection'];adjacent=geometry(e.row(19107101));length=own['range'];width=adjacent['width']
 if(own['method'],own['modelType'],length,width)!=(2,4,900,400):raise ValueError('鹰击自身900cm长度/浪子原400cm宽度改变')
 direction=cast['request']['caster_direction'];targets=[];excluded=[]
 for target in within(registry,origin,length):
  if not registry.private and cast['generation_map'].get(target.actor)!=target.generation:
   excluded.append((target.actor,'outside_accepted_generation'));continue
  if not yingji_contains(dict(length=length,width=width,height=300,direction_radians=direction),origin,target.physical):
   excluded.append((target.actor,'outside_LOCAL_forward_rectangle'));continue
  targets.append(target)
 return _result(owner,e,packet,context,data,targets,origin,
  dict(shape='LOCAL_ShenDao_Yingji_rectangle',length=length,width=width,height=300,direction_radians=direction),excluded,
  policy='LOCAL current Yingji frontal area;own original900cm length,adjacent original Langzi400cm width/300cm height;native own geometry unresolved')


def eagle_visibility(e,action,context,packets):
 if action['kind']!='pet_visibility':return None
 from native_shendao_mechanics import EAGLE
 if(e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=CAREER
    or action.get('source_root')!=EAGLE or EAGLE not in e.profile['skills']
    or action.get('original_eagle_only')is not True or type(action.get('visible'))is not bool):
  raise ValueError('寂寞如雪显隐必须来自已学神刀原技能')
 from native_zhenwu_shadow import CareerPuppet
 from native_puppet_protocol import PuppetState,build_puppet_sync
 from native_career_puppet_owner import resource_catalog
 owner=e._career_cast_owner;shadow=owner.c.shadow
 if(type(shadow)is not CareerPuppet or shadow.career!=CAREER or shadow.owner!=e.actor
    or not shadow.created or owner.c.active[0].entry_skills is not e):
  raise ValueError('寂寞如雪原神鹰尚未在当前场景初始化')
 index,actor,config=next(row for row in shadow.bindings if row[0]==0)
 if context.get('presentation_puppets',{}).get(index)!=actor:
  raise ValueError('寂寞如雪原神鹰槽位与当前施放快照不符')
 row=resource_catalog()['rows'][config]
 if(row['m_eMasterCareer']!='AC_SHENDAO' or int(row['m_nConfigIdx'])!=0):
  raise ValueError('寂寞如雪显隐仅使用原神刀神鹰配置')
 visible=action['visible'];position=tuple(round(v)for v in context['wire_position'][:3])+(context['wire_position'][3],)
 packets.append(build_puppet_sync(e.actor,[PuppetState(actor,e.actor,config,2 if visible else 0,0,index,*position)]))
 if visible:
  from native_buff_protocol import build_buff_add
  packets.append(build_buff_add(actor,int(row['m_nBuffID']),e.actor,0x53560000+index,0,run_forever=True))
 return dict(kind='pet_visibility',source_root=EAGLE,visible=visible,actor=actor,config=config,index=index,
             policy='原神刀CareerPuppet槽位0；沿原初始化state2与清理state0，包随当前Store成功后发送')

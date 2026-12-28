"""神刀当前原文的实际阶段修复；未恢复系数和几何明确标为LOCAL。"""
import copy,math,os,struct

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
 if os.environ.get('TD_FAST_MOVEMENT')=='1':
  from native_career_action_read import now as action_now
  now_t=action_now(e)
  st_ch=(out.get('state') or{}).get('career_semantics',{}).get('8',{}).get('statuses',{}).get('canghai')
  canghai=bool(st_ch and now_t<st_ch.get('until',0))
  if root==19107001 and out['stages']:
   # 浪子三唱：对齐子段真实组 0 调息（500/700/600ms，沧海状态 0.7x），
   # 避免客户端调息结束后服务端仍被 800/1150ms offline_action_hold 误拒。
   scale=.7 if canghai else 1.
   stage_g0={19107101:.5,19107201:.7,19107301:.6}
   for st in out['stages']:
    base_hold=stage_g0.get(st['skill'])
    if base_hold is not None:
     target_hold=max(st.get('delay',0)/1000.+.05,base_hold*scale)
     st['hold']=target_hold;st['career_minimum_gap']=0
  elif root==YINGJI and canghai and out['stages']:
   for st in out['stages']:
    st['hold']=max(st.get('delay',0)/1000.+.05,st['hold']*.7)
    st['career_minimum_gap']=0
  elif root==19108001 and len(out['stages'])>=3:
   # 狂风刀：19108101 立即拔刀（无假 1s CHANT 僵直），19108201 引导条 + 连续挥砍不重复重启，19108301 末斩收招。
   qisha=19113200 in e.profile.get('_knack_deco_groups',())
   out['stages'][0].update(delay=0,hold=.15 if qisha else .25,open_routine=0x101,career_minimum_gap=0)
   body_count=sum(1 for st in out['stages'] if st['skill']==19108201)
   out['stages'][-1].update(delay=0,hold=.35,open_routine=0x101,career_minimum_gap=0)
   out['_shendao_channel_bar']=dict(skill=19108201,duration_ms=max(600,body_count*200),
                                    first_ordinal=2,end_ordinal=len(out['stages']))
  elif root==19130001 and len(out['stages'])>=3:
   # 天地风火：19130101 立即起转，19130201 携带原 0x15f event2 3000ms 释放进度条且连续旋转不重播，19130301 结束关条。
   out['stages'][0].update(delay=0,hold=.1,open_routine=0x101,career_minimum_gap=0)
   out['_shendao_channel_bar']=dict(skill=19130201,duration_ms=3000,
                                    first_ordinal=2,end_ordinal=len(out['stages']))
  elif root==XP and len(out['stages'])>=3:
   # 杀意·神鬼夜哭：对齐三段原 group.parameter（1100ms / 1200ms），避免前两段前冲动作在 0.8s 被提前截断。
   xp_holds={19140002:1.1,19140003:1.2}
   for st in out['stages']:
    h=xp_holds.get(st['skill'])
    if h is not None:st['hold']=h
 return out


def build_channel_bar_open(skill_id,actor_id,flow,duration_ms,direction):
 """原 0x15f CHANT (0x0003) + event2(duration_ms) + event36(direction)，驱动客户端原生施法进度条。"""
 from skill_protocol import response
 ev36=struct.pack('>BBfB',36,0,float(direction),1)
 ev2=struct.pack('>Bi',2,int(duration_ms))
 body=struct.pack('>IQQBHHB',skill_id,actor_id,0,0,flow&0xFFFF,0x0003,2)+ev36+ev2+struct.pack('>II',0,0)
 return response(0x15f,body)


def channel_phase_packets(entry,phase,feedback,*,has_damage=False):
 """门派引导技能（神刀天地风火/狂风刀、神威疾风枪）进度条与连续动画包装（仅实时模式）。"""
 if os.environ.get('TD_FAST_MOVEMENT')!='1' or entry.profile.get('id') not in (CAREER,2):
  return feedback
 source=phase.get('career_sequence')
 if source is None:return feedback
 plan=source.sequence.plan
 bar=plan.get('_shendao_channel_bar')
 if not bar or phase.get('kind')!='default':return feedback
 ordinal=phase.get('ordinal',0)
 direction=plan['direction']
 flow=phase['flow']
 if ordinal==bar['first_ordinal']:
  opener=build_channel_bar_open(bar['skill'],entry.actor,flow,bar['duration_ms'],direction)
  return [opener,*feedback]
 if bar['first_ordinal']<ordinal<bar['end_ordinal']:
  if bar.get('keep_middle_feedback'):
   return feedback
  if not has_damage:
   # 无命中跳字时跳过重复 0x15f，避免每 0.2s/0.375s 重启连续旋转/挥砍动画。
   return [p for p in feedback if int.from_bytes(p[4:8],'big')!=0x15f]
  # 有命中跳字时去掉 START 位（0x101 -> 0x100），保留伤害跳字而不重置施法动画。
  out=[]
  for p in feedback:
   if int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[12:16],'big')==bar['skill']:
    off=35+8*p[32]
    if struct.unpack_from('>H',p,off)[0]==0x101:
     buf=bytearray(p);struct.pack_into('>H',buf,off,0x100);p=bytes(buf)
   out.append(p)
  return out
 if ordinal==bar['end_ordinal']:
  from skill_protocol import build_cast_visual_probe
  from skill_cast_routines import FINISH
  closer=build_cast_visual_probe(bar['skill'],entry.actor,flow,routine=FINISH,caster_direction=direction)
  return [closer,*feedback]
 return feedback


def interrupt_channel_bar(entry,reason,*,next_spell=None):
 """引导技能被其他技能打断时关闭原生进度条；天地风火期间追加断中流除外。"""
 if os.environ.get('TD_FAST_MOVEMENT')!='1' or entry.profile.get('id') not in (CAREER,2):
  return None
 pending=entry.pending
 if not pending or not pending.get('valid'):return None
 plan=pending['plan']
 bar=plan.get('_shendao_channel_bar')
 if not bar:return None
 if reason in ('scene_reset','dead','scope_changed','scope_unavailable','world_scope_unavailable','world_target_scope_changed'):
  return None
 if plan['spell']==19130001 and next_spell==19120001:
  # 追加断中流保留原天地风火剩余阶段，不提前关闭进度条。
  return None
 if pending['index']<bar['first_ordinal']:
  return None
 from skill_protocol import build_cast_visual_probe
 from skill_cast_routines import INTERRUPT
 packet=build_cast_visual_probe(bar['skill'],entry.actor,plan['flow'],routine=INTERRUPT,caster_direction=plan['direction'])
 entry._channel_bar_interrupt=packet
 return packet


CHANNEL_BAR_SKILLS=(19130201,19108001,15304001)


def is_channel_bar_interrupt(packet):
 from skill_cast_routines import INTERRUPT
 return (len(packet)>=46 and int.from_bytes(packet[4:8],'big')==0x15f
         and int.from_bytes(packet[12:16],'big') in CHANNEL_BAR_SKILLS
         and packet[32]==0 and int.from_bytes(packet[35:37],'big')==INTERRUPT)


def deliver_channel_bar_interrupt(owner,entry,packet):
 if getattr(entry,'_channel_bar_interrupt',None)==packet:
  entry._channel_bar_interrupt=None
  return [packet]
 return []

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

"""长生当前说明的实际来源；凤灵伤害LOCAL倍率与原阶段范围唯一结算。"""
import copy,struct
import native_changsheng_mechanics as cs

POLICY='LOCAL 长生凤灵沿当前已付款施放状态；伤害/定力按明示LOCAL_RULES，范围沿原回调已知增量或LOCAL规则，原动作与单次Store保留'
MARKER='_current_changsheng_range'

def enabled(e):return e.profile.get('_description_semantics_enabled')is True and e.profile['id']==12

def facts(e,context,row=None):
 if not enabled(e):return context
 out=copy.deepcopy(context);out['changsheng_interrupted']=list(getattr(e,'_changsheng_interrupted',()))
 if context['root']not in cs.ROOTS:return out
 if (context['root']==cs.HIGH and context.get('phase')==cs.HIGH
     and type(context.get('ordinal'))is int):
  flow=context['flow'];generation=context['generation'];now=context['now']
  key=f'{cs.HIGH}:{flow}:{generation}'
  channel=(e.state or{}).get('career_semantics',{}).get('12',{}).get('statuses',{}).get('high_channel')
  if channel is not None and channel.get('cast_key')==key:
   for raw,phase in e.issued.items():
    if (phase.get('root')==cs.HIGH and phase.get('flow')==flow
        and phase.get('generation')==generation and phase.get('ordinal')==context['ordinal']
        and phase.get('skill')==cs.HIGH and phase.get('kind')=='default'
        and e.authorize(raw)is phase and now<phase['expires']):
     out['changsheng_high_phase_until']=phase['expires']
     break
 owners=out.setdefault('effect_owners',{})
 owners['fengling_boost']='changsheng';owners['fengling_range']='existing'
 out['fact_origins']['effect_owners.fengling_boost']=POLICY+'；原PreCast无凤灵生命/定力增幅消费者'
 out['fact_origins']['effect_owners.fengling_range']='sealed sequence native_changsheng_current_source.adapt projects reach once;original range callbacks otherwise lack numeric consumer'
 if context['root']==cs.GUARD:
  counter=(e.state or{}).get('career_semantics',{}).get('12',{}).get('statuses',{}).get('guard_counter')
  marker=row.get('_current_changsheng_guard_counter')if row else None
  active=(marker==dict(radius=cs.LOCAL_RULES['guard_radius_cm'],policy=POLICY)
          or counter is not None and e.clock()<counter['until'])
  out['changsheng_guard_counter']=active
  out['fact_origins']['changsheng_guard_counter']='LOCAL凤灵格挡成功后先后撤，再开放3秒反击窗口' if active else 'no active retreat counter window'
 if context['root']==cs.RUSH:
  owners['missing_damage']='existing'
  out['fact_origins']['effect_owners.missing_damage']='原11150301伤害行；LOCAL栖梧续招沿用同一技能行，系数不变'
 elif row and row.get('_local_career_damage_source'):
  owners['missing_damage']='existing'
  out['fact_origins']['effect_owners.missing_damage']='actual sealed phase carries existing LOCAL learned-root positive coefficient projection'
 elif context['root']==cs.GUARD:
  own=(e.state or{}).get('career_semantics',{}).get('12',{})
  counter=own.get('statuses',{}).get('guard_counter')
  if counter and context['now']<counter['until']:
   owners['missing_damage']='existing'
   out['fact_origins']['effect_owners.missing_damage']='LOCAL 凤灵格挡反击沿已学11150301栖梧伤害行投影；仅现存guard_counter窗口'
 return out

def other_cast(e):
 if not enabled(e):return
 statuses=(e.state or{}).get('career_semantics',{}).get('12',{}).get('statuses',{})
 e._changsheng_interrupted=tuple((tag,statuses[tag]['cast_key'])for tag in('core_pending','high_channel','burst_armor')if tag in statuses)

def counter_row(e):
 if not enabled(e)or cs.RUSH not in e.profile['skills']or not e.handles(cs.RUSH):
  raise ValueError('长生格挡反击须沿当前已学栖梧行')
 row=copy.deepcopy(e.stage_row(cs.GUARD,cs.GUARD))
 source=e.stage_row(cs.RUSH,cs.RUSH)
 row['words'][24:29]=source['words'][24:29]
 row['selection']['distanceMax']=cs.LOCAL_RULES['guard_radius_cm']
 row['_local_career_damage_source']=dict(root=cs.RUSH,skill=cs.RUSH,policy=POLICY)
 row['_current_changsheng_guard_counter']=dict(radius=cs.LOCAL_RULES['guard_radius_cm'],policy=POLICY)
 return row

def active_counter_row(e,context):
 if not enabled(e)or tuple(context['scope'])!=tuple(e.scope):return None
 state=(e.state or{}).get('career_semantics',{}).get('12',{})
 counter=state.get('statuses',{}).get('guard_counter')
 if counter is None or e.clock()>=counter['until']:return None
 return counter_row(e)

def interruption_due(e):
 if not enabled(e):return False
 statuses=(e.state or{}).get('career_semantics',{}).get('12',{}).get('statuses',{})
 return any(statuses.get(tag,{}).get('cast_key')==key for tag,key in getattr(e,'_changsheng_interrupted',()))

def block_denied(e,actor,context=None):
 if not enabled(e):return False
 from native_career_event_read import values
 state,_,_=values(e,context or{})
 row=(state or{}).get('status',{}).get('career_controls',{}).get(str(actor))
 if not row or row.get('source')!=cs.CORE or row.get('control')!='space_seal':return False
 from native_career_effects import controlled
 return controlled(e,actor,context=context)

def adapt(e,plan,context):
 if not enabled(e):return plan
 root=plan['spell'];out=copy.deepcopy(plan)
 if root==cs.BURST:
  # 本地多段调度沿原 CGT_MULTI 行的有限组参数（毫秒），只用于进入下一段。
  for stage in out['stages'][:-1]:
   raw=bytes.fromhex(stage['row']['raw_hex'])
   group,_,milliseconds=struct.unpack_from('<IIf',raw,0x98)
   if group!=root or not 0<milliseconds<=30000:raise ValueError('惊尘寰子段的原组参数无效')
   stage['hold']=milliseconds/1000
 if root==cs.ESCAPE:
  for stage in out['stages']:
   stage['row']['_career_current_support_root']=root
   stage['row']['_career_support_policy']='当前饮琼露仅后撤解控；武曲只有额外击飞；保留原动作与控制，不结算旧版未描述伤害'
 if root==cs.BASIC:
  for stage in out['stages']:
   if stage.get('career_damage_multiplier')!=cs.LOCAL_RULES['wujin_damage_multiplier']:continue
   if stage['skill']!=11150004:raise ValueError('无·烬劫LOCAL系数必须沿原御凰斩第三式')
   from native_basic_attack_precast import prepare as basic_precast
   stage.update(basic_precast(e,root,stage['row'],out['state'],context,out['packets']))
   stage['career_actual_phase_precast_required']=False
 if root==cs.GUARD:
  for stage in out['stages']:
   row=stage['row'];source=row.get('_local_career_damage_source')
   if source is None:continue
   if (source['root'],source['skill'])!=(cs.RUSH,cs.RUSH):raise ValueError('长生反击必须沿原已学栖梧伤害来源')
   row['_current_changsheng_guard_counter']=dict(radius=500,policy=POLICY)
   row['selection']['distanceMax']=500
 from native_career_missing_selection import _fengling
 if not _fengling(e,tuple(context['scope'])):return out
 additions={cs.RUSH:(300,0),cs.RIGHT:(300,0),cs.BLOOD:(700,0),cs.HIGH:(500,0),cs.SUPPORT:(200,200)}
 for stage in out['stages']:
  row=stage['row'];sid=row['id']
  add=({11150403:(500,200),11150404:(600,400)}.get(sid)if root==cs.BURST else additions.get(root))
  if not add or root==cs.SUPPORT and sid!=11151803:continue
  distance,width=add;s=row['selection'];before=copy.deepcopy(s)
  if s['range']>0:s['range']+=distance
  if s['distanceMax']>0:s['distanceMax']+=distance
  row[MARKER]=dict(root=root,skill=sid,before=before,distance=distance,width=width,policy=POLICY)
 return out

def select_targets(owner,e,packet,context,data):
 phase,row,registry,cast,origin=data
 if not enabled(e)or phase['root']!=cs.GUARD or '_current_changsheng_guard_counter'not in row:return None
 marker=row['_current_changsheng_guard_counter']
 if marker!=dict(radius=500,policy=POLICY)or row['id']!=cs.GUARD:raise ValueError('长生反击范围来源改变')
 from native_career_target_registry import within
 from native_career_description_selection import _result
 targets=[t for t in within(registry,origin,500)if registry.private or cast['generation_map'].get(t.actor)==t.generation]
 return _result(owner,e,packet,context,data,targets,origin,dict(shape='LOCAL_Changsheng_guard_counter_round',radius=500),policy=POLICY)

def geometry(row,g):
 marker=row.get(MARKER)
 if marker is None:return g
 if marker['policy']!=POLICY or marker['skill']!=row['id']:raise ValueError('长生凤灵范围必须来自本次已封存阶段')
 out=copy.deepcopy(g)
 if marker['width']:out['width']+=marker['width']
 return out

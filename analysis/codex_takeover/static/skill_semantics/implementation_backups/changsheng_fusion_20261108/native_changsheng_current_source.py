"""长生当前说明的实际来源；凤灵伤害LOCAL倍率与原阶段范围唯一结算。"""
import copy
import native_changsheng_mechanics as cs

POLICY='LOCAL 长生凤灵沿当前已付款施放状态；伤害/定力按明示LOCAL_RULES，范围沿原回调已知增量或LOCAL规则，原动作与单次Store保留'
MARKER='_current_changsheng_range'

def enabled(e):return e.profile.get('_description_semantics_enabled')is True and e.profile['id']==12

def facts(e,context,row=None):
 if not enabled(e):return context
 out=copy.deepcopy(context);out['changsheng_interrupted']=list(getattr(e,'_changsheng_interrupted',()))
 if context['root']not in cs.ROOTS:return out
 owners=out.setdefault('effect_owners',{})
 owners['fengling_boost']='changsheng';owners['fengling_range']='existing'
 out['fact_origins']['effect_owners.fengling_boost']=POLICY+'；原PreCast无凤灵生命/定力增幅消费者'
 out['fact_origins']['effect_owners.fengling_range']='sealed sequence native_changsheng_current_source.adapt projects reach once;original range callbacks otherwise lack numeric consumer'
 if row and row.get('_local_career_damage_source'):
  owners['missing_damage']='existing'
  out['fact_origins']['effect_owners.missing_damage']='actual sealed phase carries existing LOCAL learned-root positive coefficient projection'
 return out

def other_cast(e):
 if not enabled(e):return
 statuses=(e.state or{}).get('career_semantics',{}).get('12',{}).get('statuses',{})
 e._changsheng_interrupted=tuple((tag,statuses[tag]['cast_key'])for tag in('core_pending','high_channel','burst_armor')if tag in statuses)

def interruption_due(e):
 if not enabled(e):return False
 statuses=(e.state or{}).get('career_semantics',{}).get('12',{}).get('statuses',{})
 return any(statuses.get(tag,{}).get('cast_key')==key for tag,key in getattr(e,'_changsheng_interrupted',()))

def block_denied(e,actor):
 if not enabled(e):return False
 row=(e.state or{}).get('status',{}).get('career_controls',{}).get(str(actor))
 if not row or row.get('source')!=cs.CORE or row.get('control')!='space_seal':return False
 from native_career_effects import controlled
 return controlled(e,actor)

def adapt(e,plan,context):
 if not enabled(e):return plan
 root=plan['spell'];out=copy.deepcopy(plan)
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

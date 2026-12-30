"""Finite actual hostile debuffs, using the original effect Store owner.

Only described scalar/status fields are consumed. Native status icons,
original unknown categories and another player's resource clock are not
invented. NPC speed and attack/defender damage use their actual owners.
"""
import copy,math
from native_career_mechanic_state import profile_fingerprint
from native_career_target_registry import selected

KEY='career_target_conditions';POLICY='LOCAL bounded described hostile conditions v1'
KINDS=frozenset(('target_status_request','target_status_change','target_debuff','debuff'))
FIELDS=frozenset(('movement_speed_percent','incoming_damage_multiplier','outgoing_damage_multiplier',
 'dingli_damage_multiplier','local_resource_recovery_multiplier','disable_qinggong','deny_qinggong','disable_control_output',
 'external_defense_multiplier','internal_defense_multiplier'))

def materialize(e,action,state,context,registry):
 if e.profile.get('_description_semantics_enabled')is not True or action['kind']not in KINDS:return None
 fields={k:copy.deepcopy(action[k])for k in FIELDS if k in action}
 status=action.get('status',action.get('tag'))
 if status in('true_qi_disorder','qi_disorder'):
  fields['disable_qinggong']=True
 if not fields:return None
 from native_career_effects import _seconds
 seconds=_seconds(action);root=action.get('source_root',context.get('root'))
 if root not in e.profile['skills']:raise ValueError('Hostile condition actual learned source required')
 actor=action.get('target',context.get('target'))
 if actor in('hit','selected','EventTarget'):actor=context.get('target')
 target=selected(registry,actor)
 for key,value in fields.items():
  if key in('disable_qinggong','deny_qinggong','disable_control_output'):
   if type(value)is not bool:raise ValueError('Typed described hostile restriction required')
  elif(type(value)not in(int,float)or not math.isfinite(value)
       or not(-99<=value<=100 if key=='movement_speed_percent'else 0<=value<=1 if key=='outgoing_damage_multiplier'else 0<=value<=10)):
   raise ValueError('Bounded described hostile scalar required')
 slot=f'{actor}:{root}:{status or action.get("feature",action["kind"])}'
 rows=state.setdefault('status',{}).setdefault(KEY,{})
 for old,lease in list(rows.items()):
  if(context['now']>=lease.get('until',0)or tuple(lease.get('scope',()))!=registry.scope
     or lease.get('profile')!=profile_fingerprint(e.profile)):del rows[old]
 if slot not in rows and len(rows)>=1024:raise ValueError('Bounded active hostile condition ledger full')
 rows[slot]=dict(target=actor,generation=target.generation,scope=registry.scope,profile=profile_fingerprint(e.profile),
  source=root,until=context['now']+seconds,fields=fields,status=status,policy=POLICY,
  native_visual_verified=False,stacking_policy='LOCAL refresh same source/tag;damage products and strongest movement slow')
 return target

def values(e,actor,*,registry=None,incoming_source=None,context=None):
 if not e or e.profile.get('_description_semantics_enabled')is not True:return{}
 if registry is None:registry=getattr(e,'_career_effect_target_registries',{}).get(actor)
 if registry is None:return{}
 if registry.event_read is not None:registry.event_read.validate(e)
 if actor==e.actor:return{}
 if incoming_source is not None:
  from native_dungeon_incoming_source import validate as validate_source
  target=validate_source(incoming_source,registry=registry)
  if target.actor!=actor:raise ValueError('只读来袭减益来源不符')
 elif registry.event_read is not None:target=selected(registry,actor,snapshot=False)
 else:
  try:target=selected(registry,actor,snapshot=False)
  except ValueError:return{}
 from native_career_event_read import values as event_values,KEY as READ_KEY
 state,now,scope=event_values(e,{READ_KEY:registry.event_read} if context is None else context)
 from native_wudu_soul_shared import values as shared_soul_values
 from native_longshou_party import SharedNpcTarget
 out=shared_soul_values(registry,target,now)
 if type(target)is SharedNpcTarget:
  if now<target.before.get('taibai_poxue_until',0):
   out.update(movement_speed_percent=-30,disable_qinggong=True,disable_control_output=True)
  seal=target.before.get('poxue_seal_received_statuses',{}).get(161090)
  if seal and now<seal[2]:out['poxue_seal']=True
 from native_tangmen_bind_shared import values as shared_tangmen_bind_values
 for key,value in shared_tangmen_bind_values(registry,target,now).items():out[key]=out.get(key,1)*value
 for row in(state or{}).get('status',{}).get(KEY,{}).values():
  if(row['target']!=actor or row['generation']!=target.generation or tuple(row['scope'])!=scope
     or row['profile']!=profile_fingerprint(e.profile)or row['source']not in e.profile['skills']or now>=row['until']):continue
  # 共享破穴读取受方已提交的截止；施法者账本仅保留原报价。
  if type(target)is SharedNpcTarget and row['source']==16109001:continue
  if row['source']==18106001 and row.get('status')=='liyuan_seal':
   from native_zhenwu_mechanics import liyuan_npc_inside
   if not liyuan_npc_inside(state,now,target.physical):continue
  if row.get('status')=='wudu_soul_vulnerability':
   if type(target)is SharedNpcTarget:continue
   from native_wudu_description_source import soul_vulnerable
   if not soul_vulnerable(e,target,registry):continue
  for key,value in row['fields'].items():
   if type(value)is bool:out[key]=out.get(key,False)or value
   elif key=='movement_speed_percent':out[key]=min(out.get(key,0),value)
   else:out[key]=out.get(key,1)*value
 return out

def damage(e,actor,context):
 from native_career_target_registry import bind
 v=values(e,actor,registry=bind(e._career_cast_owner,e,context))
 return v.get('incoming_damage_multiplier',1),v.get('dingli_damage_multiplier',1)

def amplify(e,actor,modifiers,*,registry):
 out=dict(modifiers);v=values(e,actor,registry=registry)
 hp=v.get('incoming_damage_multiplier',1)
 # Existing calculator derives Dingli from the HP amount before HP absorb.
 # When the condition explicitly names BOTH totals,do not square the HP
 # amplification into Dingli. Unspecified Dingli keeps original arithmetic.
 dp=(v['dingli_damage_multiplier']/hp if hp else 0)if'dingli_damage_multiplier'in v else 1
 if hp!=1:out['damage_multiplier']=out.get('damage_multiplier',1)*hp
 aliases=[k for k in('dingli_multiplier','dingli_damage_multiplier','determination_multiplier')if k in out]
 if len(aliases)>1:raise ValueError('Ambiguous original Dingli modifier aliases')
 if dp!=1:
  key=aliases[0]if aliases else'dingli_multiplier';out[key]=out.get(key,1)*dp
 return out

def npc_speed(owner,e,actor,speed):
 if e is None or owner.c.active[0].entry_skills is not e:return speed
 from native_career_target_registry import bind
 try:
  if getattr(owner,'context',None):
   from native_entry_runtime import _snapshot
   context=_snapshot(owner,dict(spell=0,flow=0,target=0,observe_only=True))
  else:
   from native_entry_world import snapshot
   context=snapshot(owner,dict(spell=0,flow=0,target=0,observe_only=True))
  v=values(e,actor,registry=bind(owner,e,context))
 except(ValueError,OSError):return speed
 return max(1,int(speed*(1+v.get('movement_speed_percent',0)/100)))

def restrictions(e,actor,*,registry=None):
 v=values(e,actor,registry=registry)
 return dict(deny_qinggong=bool(v.get('disable_qinggong')or v.get('deny_qinggong')),
  deny_control_output=bool(v.get('disable_control_output')),resource_recovery_multiplier=v.get('local_resource_recovery_multiplier',1))

def clear_supported_negative(e,action,state,context):
 """Exact Zhuo Wuqu only;never delete unknown/native Buff categories."""
 if not(e.profile.get('_description_semantics_enabled')is True and e.profile['id']==8
  and action.get('source_root')==19290001 and action.get('all_removable_negative')is True
  and 19290001 in e.profile['skills']and 19112100 in e.profile.get('_knack_deco_groups',())):return None
 from native_knack_effects import expand_groups
 if not set(expand_groups([19112100]))<=set(e.profile.get('deco_ids',())):raise ValueError('Actual committed Zhuo Wuqu physical form required')
 status=state.setdefault('status',{});scope=tuple(context['scope']);cleared=[]
 for tag,row in list(status.get(KEY,{}).items()):
  if(row.get('target')==e.actor and tuple(row.get('scope',()))==scope and row.get('policy')==POLICY
     and row.get('profile')==profile_fingerprint(e.profile)):
   del status[KEY][tag];cleared.append(('condition',tag))
 for tag,row in list(status.get('career_effect_leases',{}).items()):
  if row.get('target')!=e.actor or tuple(row.get('scope',()))!=scope:continue
  modifiers=row.get('modifiers',{});negative=[]
  for key,value in modifiers.items():
   if type(value)not in(int,float)or not math.isfinite(value):continue
   if(key.endswith('_add')and value<0 or key.endswith('_multiplier')and value<1):negative.append(key)
  if negative:
   for key in negative:del modifiers[key]
   cleared.append(('effect_fields',tag,tuple(negative)))
   if not modifiers:del status['career_effect_leases'][tag]
 return dict(cleared=cleared,policy=POLICY,native_unknown_categories_removed=False)

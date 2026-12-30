"""五毒当前门派原文直接声明的资格及无伤害植入阶段。"""
import copy,math

def feique_pojun(profile):
    from native_career_mechanic_state import selected_knack
    return profile.get('_description_semantics_enabled') is True and profile['id']==5 and selected_knack(profile,19002300)


def active_pojun_stealth(e,now):
 if e is None:return False
 stealth=(e.state or {}).get('career_semantics',{}).get('5',{}).get('statuses',{}).get('stealth')
 return bool(stealth and stealth.get('marker')==171113 and now<stealth['until'] and feique_pojun(e.profile))


def replacement_request(request,skills):
 if request['spell_id'] in (17104001,17104404):
  from native_wudu_feique_ground import request as ground_request
  return ground_request(request,skills)
 e=skills.entry_skills
 if request['spell_id']==17101009:
  if e is None or not feique_pojun(e.profile) or not e.handles(17101001):
   raise ValueError('爆魂诀·破军需要已学爆魂诀并选中飞雀破军')
  return dict(request,spell_id=17101001,wudu_replacement=17101009)
 if (e is None or not active_pojun_stealth(e,e.clock()) or not skills.wudu_advanced._active(171113,e.clock())
     or request['target_type']!=3 or not request['selected_target_id']):
  raise ValueError('影刺·破军需要潜行·破军及已选目标')
 return dict(request,spell_id=17100001,wudu_replacement=17109010)


def facts(e,context):
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=5:return context
 out=dict(context);learned=e.profile['skills'];origins=dict(out['fact_origins'])
 for key,root in(('longzhu_feique',17104001),('longzhu_suoming',17107001)):
  out[key]=root in learned
  origins[key]='current school description clause on actual learned root;no extra undocumented unlock'
 effects=list(out.get('existing_effects',()))
 if 19004200 in e.profile.get('_knack_deco_groups',()):effects.append('wudu_soul_vulnerability')
 from native_career_event_read import values
 state,now,_=values(e,context)
 for lease in(state or{}).get('status',{}).get('career_effect_leases',{}).values():
  if(lease.get('source')==17131101 and lease.get('target')==e.actor and now<lease['until']
   and tuple(lease.get('scope',()))==tuple(context['scope'])and lease['modifiers'].get('external_attack_multiplier')==1.1):
   effects.append('wudu_shaQi')
 out['existing_effects']=list(dict.fromkeys(effects))
 out['fact_origins']=origins
 return out

def soul_vulnerable(e,target,registry):
 if(e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=5
  or 19004200 not in e.profile.get('_knack_deco_groups',())):return False
 from native_career_wudu_tracking import _tracker,_token,SOUL_BUFF
 tracker=_tracker(registry.owner)
 if tracker is None or tracker.scene!=_token(dict(scope=registry.scope)):return False
 mark=tracker.marks.get(target.actor)
 from native_career_event_read import values,KEY
 _,now,_=values(e,{KEY:registry.event_read})
 if not mark or now>=mark[1]:return False
 row=tracker.statuses._rows.get((SOUL_BUFF,e.actor,target.actor))
 return row is not None and row.scene_token==tracker.scene and row.expires_at==mark[1]

def shaqi_lease_active(e,lease,context=None):
 if not(e.profile.get('_description_semantics_enabled')is True and e.profile['id']==5
  and lease.get('source')==17131101 and lease.get('target')==e.actor):return True
 if context is not None:
  pair=context['powers'][9];return context.get('battle')is True and pair[0]==pair[1]>0
 owner=e._career_cast_owner;pair=owner.c.active[1].bag.effect_handler.powers[9]
 if pair[0]!=pair[1]or pair[1]<=0:return False
 if getattr(owner,'context',None):return owner.boss is not None and owner.boss.get('aggro')is True
 from native_career_public_combat import value
 return value(e,e.scope,e.clock())is True or any(n.get('aggro')is True for n in owner.state['mobs'].values())

def baohun_pojun_row(row):
 import struct
 wire={17101101:17101109,17101201:17101209}[row['id']]
 projected=dict(row,behaviorID=wire,words=list(row['words']))
 projected['words'][24:29]=[6,38,*struct.unpack('<3I',struct.pack('<3f',.225,.525,0))]
 return projected

def adapt(e,plan,context):
 if(e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=5):return plan
 if plan['spell']==17104001 and feique_pojun(e.profile):
  from native_wudu_feique_ground import adapt as ground_adapt
  return ground_adapt(plan,context)
 if plan['spell']==17101001 and feique_pojun(e.profile):
  out=copy.deepcopy(plan)
  if context.get('wudu_replacement')==17101009:out['ack_spell']=17101009
  for stage in out['stages']:
   stage['row']=baohun_pojun_row(stage['row'])
   stage['wire_skill']=stage['behavior']=stage['row']['behaviorID']
  return out
 if plan['spell']!=17110001:return plan
 out=copy.deepcopy(plan)
 for stage in out['stages']:
  if stage['skill']!=17110101:raise ValueError('Exact current parasite implant stage required')
  stage['row']['_career_current_support_root']=17110001
  stage['row']['_career_support_policy']='current target parasite implants only;damage belongs to later Shenyi detonation'
 return out

def _black_rectangle(profile,selection):
 length=selection['range']
 if (selection['method'],selection['modelType'])!=(2,4) or length not in (550,1050):
  raise ValueError('黑雾刀法原矩形或当前选区长度改变')
 # 原行全宽500，七杀19001201标记替换宽度，原修饰未带数值，七杀沿用本地400。
 width=400 if 19001200 in profile.get('_knack_deco_groups',()) else 500
 offset=-50
 radius=max(length,math.ceil(math.hypot(length+offset,width/2)))
 return length,width,offset,radius

def black_contains(origin,position,direction,length,width,offset):
 dx=position[0]-origin[0];dy=position[1]-origin[1]
 forward=dx*math.cos(direction)+dy*math.sin(direction);side=-dx*math.sin(direction)+dy*math.cos(direction)
 # 朝向来自单精度弧度，允许千分之一厘米的投影误差。
 return offset-.001<=forward<=offset+length+.001 and abs(side)<=width/2+.001

def in_black_area(profile,selection,origin,position,direction):
 length,width,offset,_=_black_rectangle(profile,selection)
 return black_contains(origin,position,direction,length,width,offset)

def project_row(e,root,row,context,mechanic):
 if root==17100001 and row['id']==root and active_pojun_stealth(e,context['now']):
  return dict(row,selection=dict(row['selection'],distanceMax=700))
 if root==17105001 and row['id']==root and e.profile['id']==5 and e.profile.get('_description_semantics_enabled') is True:
  selection=row['selection'];radius=_black_rectangle(e.profile,selection)[3]
  if radius>(selection['distanceMax'] or selection['range']):
   return dict(row,selection=dict(selection,distanceMax=radius))
  return row
 if(e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=5
  or root!=17110001 or mechanic is None or mechanic.modifiers.get('cast_range_multiplier')!=2):return row
 from native_career_mechanic_state import profile_fingerprint
 if mechanic.profile_sha256!=profile_fingerprint(e.profile)or 17110301 not in e.profile.get('_knack_deco_groups',()):
  raise ValueError('Actual selected parasite Pojun required')
 if row['id']not in(17110001,17110101):return row
 if '_wudu_parasite_pojun_range'in row:return row
 if row['selection']['distanceMax']not in(1000,2000):raise ValueError('Original parasite cast reach1000cm/current doubled2000cm required')
 out=copy.deepcopy(row);out['selection']['distanceMax']=2000
 out['_wudu_parasite_pojun_range']=dict(original_cm=1000,multiplier=2,flow=context['flow'],generation=context['generation'])
 return out

def select_targets(owner,e,packet,context,data):
 phase,row,registry,cast,origin=data
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=5:return None
 if phase['root']==17104001 and row['id']==17104404 and '_feique_center' in row:
  from native_wudu_feique_ground import selection
  return selection(owner,e,packet,context,data)
 if phase['root']==17100001 and row.get('_wudu_pojun_shadow')==17109010:
  from native_career_target_registry import selected,inside_radius
  from native_career_description_selection import _result
  locked=cast['entry_scope']['boss']
  targets=[]
  if locked and locked==context.get('target'):
   target=selected(registry,locked)
   if (registry.private or cast['generation_map'].get(locked)==target.generation) and inside_radius(origin,target.physical,700):
    targets.append(target)
  return _result(owner,e,packet,context,data,targets,origin,dict(shape='selected_point',scalar_max=700),
                 policy='影刺·破军原行17109010仅对七米内选定敌人生效')
 if phase['root']!=17105001 or row['id']!=17105001:return None
 from native_career_target_registry import within
 from native_career_description_selection import _result
 shape=row['selection'];length,width,offset,radius=_black_rectangle(e.profile,shape)
 direction=cast['request']['caster_direction'];targets=[];excluded=[]
 for target in within(registry,origin,radius):
  if not registry.private and cast['generation_map'].get(target.actor)!=target.generation:
   excluded.append((target.actor,'not_in_accepted_generation_lock'));continue
  if not black_contains(origin,target.physical,direction,length,width,offset):
   excluded.append((target.actor,'outside_black_rectangle'));continue
  targets.append(target)
 return _result(owner,e,packet,context,data,targets,origin,
  dict(shape='LOCAL_Wudu_forward_rectangle',length=length,width=width,offset=offset,original_selection=copy.deepcopy(shape)),excluded,
  policy='Black Mist original width500cm and offset -50cm;Qisha uses local width400cm;existing same-layer 3D reach')

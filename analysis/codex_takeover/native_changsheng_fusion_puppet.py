"""融合本次真实已送达影子的来源、选敌与原计算器能力；无独立写存档。"""
from dataclasses import dataclass,replace
import copy,math,hashlib
from native_changsheng_fusion import ROOTS,selected as fusion_selected
from native_career_state_patch import _freeze

POLICY='LOCAL已付款幻灵固定施放点原slot0影子/5s；真实terrain及sendall后可攻击，统计沿当前主人，真正puppet类型与RID'
_SEAL=object()

def enabled(e,phase):return bool(e.profile.get('_description_semantics_enabled')and e.profile['id']==12 and phase['root']in ROOTS)
def _hash(v):return hashlib.sha256(repr(_freeze(v)).encode()).hexdigest()

def live(owner,e,phase,*,pending=False):
 from native_changsheng_shadow_owner import get
 s=get(owner,e)
 if s is None:raise ValueError('融合必须有实际原影子拥有者')
 s.live();row=s.base().get('row');cast=owner.casts.get((phase['root'],phase['flow']))
 if(owner.store.state.powers[0][0]<=0 or not row or fusion_selected(e.profile)!=phase['root']or(row['root'],row['flow'],row['generation'])!=(phase['root'],phase['flow'],phase['generation'])
  or e.generation!=row['generation']or owner.clock()>=row['until']or row['phase']=='missing'
  or not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)or cast.get('entry_generation')!=row['generation']):
  raise ValueError('融合影子实际施放、代次或寿命已改变')
 if not pending and(row['phase']!='active'or not row['transport_confirmed']):raise ValueError('融合影子尚未实际发送确认')
 return s,row

def wait_phase(owner,e,raw,phase,context):
 if not enabled(e,phase)or phase['skill']==11150402:return False
 s,row=live(owner,e,phase,pending=True)
 if row['phase']=='active'and row['transport_confirmed']:return False
 e._changsheng_fusion_wait=dict(owner=owner,raw=raw,phase=phase,scope=tuple(context['scope']))
 return True

def poll(e):
 waiting=getattr(e,'_changsheng_fusion_wait',None)
 if not waiting:return None
 if e.authorize(waiting['raw'])is not waiting['phase']or waiting['phase'].get('done'):
  e._changsheng_fusion_wait=None;return None
 try:s,row=live(waiting['owner'],e,waiting['phase'],pending=True)
 except ValueError:
  e._changsheng_fusion_wait=None;e.cancel('fusion_shadow_unavailable');return []
 if row['phase']=='active'and row['transport_confirmed']:
  e._changsheng_fusion_wait=None;return[waiting['raw']]
 return []

def select_targets(owner,e,packet,context,data):
 phase,row,registry,cast,origin=data
 if not enabled(e,phase)or phase['skill']==11150402:return None
 s,puppet=live(owner,e,phase)
 from native_career_area_owner import geometry
 from native_career_target_registry import within
 from native_career_description_selection import _result
 g=geometry(row);origin=tuple(puppet['physical']);angle=cast['request']['caster_direction']
 center=(origin[0]+math.cos(angle)*g['distanceOffset'],origin[1]+math.sin(angle)*g['distanceOffset'],origin[2],origin[3]);targets=[]
 for t in within(registry,origin,g['scalar_max']):
  if not registry.private and cast['generation_map'].get(t.actor)!=t.generation:continue
  dx=t.physical[0]-center[0];dy=t.physical[1]-center[1]
  if(0<=dx*math.cos(angle)+dy*math.sin(angle)<=g['range']and abs(-dx*math.sin(angle)+dy*math.cos(angle))<=g['width']/2
   and abs(t.physical[2]-center[2])<=g['height']):targets.append(t)
 return _result(owner,e,packet,context,data,targets,center,dict(g,shadow_actor=puppet['actor'],shadow_source_receipt=puppet['source_receipt']),policy=POLICY)

@dataclass(frozen=True)
class Strike:
 seal:object;service:object;entry:object;phase:object;raw:bytes;row:dict;caster:object;target:object;hostile:object;signature:str
 def __deepcopy__(self,memo):return self

def _sig(p):
 from native_career_friendly_damage import _view
 return _hash((id(p.service),id(p.entry),id(p.phase),p.raw.hex(),p.row,_view(p.caster),_view(p.target),p.hostile.actor,p.hostile.generation,p.hostile.before))

def validate_cap(p,skill,caster,target,incoming=False):
 if type(p)is not Strike or p.seal is not _SEAL or p.signature!=_sig(p):raise ValueError('封印幻灵影子攻击来源必需')
 s,row=live(p.service.owner,p.entry,p.phase)
 if(incoming or s is not p.service or row!=p.row or skill!=p.phase['skill']or caster!=p.caster or target!=p.target
  or p.entry.authorize(p.raw)is not p.phase or p.phase.get('done')):raise ValueError('原影子攻击身份、位置或阶段已改变')
 from native_career_target_registry import validate
 validate(p.hostile);return 'outgoing'

def quote_source(p,skill,caster,target,**kwargs):
 if p is None or not enabled(p.controller,p.issued)or p.issued['skill']==11150402:return None
 e=p.controller;owner=p.owner;s,row=live(owner,e,p.issued)
 from native_career_target_registry import bind,selected
 hostile=selected(bind(owner,e,p.facts),target.actor_id)
 puppet=replace(caster,actor_id=row['actor'],kind='puppet',enemy=False,hp=1000,max_hp=1000,dingli=0,max_dingli=0,
  position=tuple(row['physical']),learned_skills=(),branches={},adapter_notes=(*caster.adapter_notes,POLICY))
 raw=next(raw for raw,v in e.issued.items()if v is p.issued)
 cap=Strike(_SEAL,s,e,p.issued,raw,row,puppet,target,hostile,'');cap=replace(cap,signature=_sig(cap))
 opts=dict(kwargs)
 mods=opts.get('career_modifiers')
 if mods is not None:opts['career_modifiers']=replace(mods,actor=puppet.actor_id,scope=(puppet.actor_id,*p.scope[1:]))
 event=opts.get('event_modifiers')
 if event is not None:opts['event_modifiers']=replace(event,identity=replace(event.identity,actor=puppet.actor_id,scope=(puppet.actor_id,*p.scope[1:])))
 from native_career_phase_sources import catalog
 from native_career_sequence import resolve_phase_row
 data,leaves,_=catalog(e,resolve_phase_row(e,p.issued,p.facts))
 from native_dungeon_damage import quote_attack
 opts.update(catalog_data=data,resolved_spell=leaves[0],friendly_actor=cap)
 plan=quote_attack(skill,puppet,target,**opts)
 plan.update(actual_fusion_puppet=True,source_career_root=p.issued['root'],puppet_owner=e.actor,source_policy=POLICY)
 ledger=e.__dict__.setdefault('_fusion_puppet_quotes',{})
 ledger[(id(p),target.actor_id)]=(cap,copy.deepcopy(plan))
 if len(ledger)>256:
  for key,(old,_)in list(ledger.items()):
   if old.phase.get('done')or old.phase['generation']!=e.generation:ledger.pop(key,None)
 return plan

def apply_source_world(p,world,q):
 cap,plan=p.controller._fusion_puppet_quotes[(id(p),q['target'])];validate_cap(cap,p.issued['skill'],cap.caster,cap.target)
 if q['damage_plan']!=plan or q['generation']!=cap.hostile.generation or tuple(q['expected_position'])!=cap.hostile.physical:raise ValueError('影子公共原报价已改变')
 node=world['mobs'][q['target']]
 if tuple(node['hp'])!=tuple(plan['expected_hp'])or tuple(node['dingli'])!=tuple(plan['expected_dingli']):raise ValueError('影子公共HP/定力CAS改变')
 if world['owner']!=p.controller.actor or world['scene']!=p.scope[2]or world['map_id']!=p.scope[1]or q['receipt']in world['receipts']:raise ValueError('影子公共来源或重复命中')
 out=copy.deepcopy(world);out['mobs'][q['target']].update(hp=tuple(plan['new_hp']),dingli=tuple(plan['new_dingli']),alive=not plan['killed'])
 out['receipts']=[*out['receipts'],q['receipt']][-512:]
 if plan['killed']:out['deaths']=[*out['deaths'],q['death_token']][-512:]
 return out,([q['death_token']]if plan['killed']else[])

def feedback(e,phase,visual,damages,row_id,quotes):
 if not enabled(e,phase)or phase['skill']==11150402:return None
 owner=e._career_cast_owner;s,row=live(owner,e,phase)
 from native_dungeon_packets import build_damage_feedback_packets,_cast_layout
 if int.from_bytes(visual[16:24],'big')!=e.actor or 31 in _cast_layout(visual)[3]:raise ValueError('融合影子反馈不可带玩家位移')
 if any(q['damage_plan'].get('caster')!=row['actor']or not q['damage_plan'].get('actual_fusion_puppet')for q in quotes):raise ValueError('真实影子统一伤害来源必需')
 originals=build_damage_feedback_packets(visual,damages,caster=e.actor,skill_id=row_id,request_flow=phase['flow'])
 source=row['actor'].to_bytes(8,'big')
 result=tuple(packet[:16]+source+packet[24:]for packet in originals)
 frames=e.__dict__.setdefault('_fusion_puppet_frames',{})
 frames[id(phase)]=(phase,s,copy.deepcopy(row),result)
 return result

def validate_phase(p):
 if enabled(p.controller,p.issued)and p.issued['skill']!=11150402:live(p.owner,p.controller,p.issued)

def phase_facts(owner,e,phase,facts):
 if not enabled(e,phase)or phase['skill']==11150402:return facts
 s,row=live(owner,e,phase)
 return dict(facts,damage_source='actual_fusion_puppet',damage_source_actor=row['actor'],fusion_shadow_position=tuple(row['physical']))

def open_visual(owner,e,phase,raw):
 if not enabled(e,phase)or phase['skill']==11150402:return None
 try:s,row=live(owner,e,phase,pending=True)
 except ValueError as error:
  owner.emit('changsheng_fusion_shadow_unavailable',reason=str(error));e.cancel('fusion_shadow_unavailable');return []
 if not row['transport_confirmed']:return []
 from native_dungeon_packets import _cast_layout
 if 31 in _cast_layout(raw)[3]:raise ValueError('融合影子前摇不可带玩家位移')
 result=raw[:16]+row['actor'].to_bytes(8,'big')+raw[24:]
 _remember(s,row,result,None);return[result]

def _remember(s,row,packet,action):
 token='cs-fusion-attack:'+_hash((row['root'],row['flow'],row['generation'],packet.hex()))
 s.history[packet]=token
 records=s.__dict__.setdefault('fusion_attacks',{})
 records[token]=dict(root=row['root'],flow=row['flow'],generation=row['generation'],until=row['until'],action=action)
 for key,item in list(records.items()):
  if item['until']<=s.owner.clock():del records[key]

def installed(commit):
 p=commit.phase;e=p.controller
 if not enabled(e,p.issued)or p.issued['skill']==11150402:return
 item=e.__dict__.get('_fusion_puppet_frames',{}).pop(id(p.issued),None)
 if item is None:raise ValueError('已提交影子阶段缺少原反馈帧')
 phase,s,row,packets=item
 if phase is not p.issued or s.owner is not p.owner or commit.action.token not in e._career_action_installed:raise ValueError('影子反馈必须等本次原Store完成')
 for packet in packets:_remember(s,row,packet,commit.action.token)

def revoke_profile(e):
 from native_changsheng_shadow_owner import ATTR,KEY
 owner=getattr(e,'_career_cast_owner',None)
 if owner is None:return []
 s=getattr(owner.c,ATTR,None);row=(e.state or{}).get(KEY,{}).get('row')
 if s is None or not row or row['root']not in ROOTS:return []
 from native_career_mechanic_state import profile_fingerprint
 if s.e is not e or s.profile!=profile_fingerprint(e.profile)or s.nonce!=owner.c.session_nonce or s.scope!=e.scope:raise ValueError('融合影子配置清理来源不符')
 packets=[]
 if row.get('transport_confirmed')or row['phase']=='transport':
  packet=s.packet(row,0);s.history[packet]='cs-fusion-profile:'+_hash((row,s.scope,s.nonce));packets.append(packet)
 e.state=copy.deepcopy(e.state);e.state.pop(KEY,None);e._changsheng_fusion_wait=None
 retired=getattr(owner.c,ATTR+'_retired',[]);setattr(owner.c,ATTR+'_retired',[*retired,s][-32:]);setattr(owner.c,ATTR,None)
 return packets

def prepare_owner_death(owner,e,draft,action):
 if e is None or e.profile['id']!=12 or draft.powers[0][0]>0:return None
 from native_changsheng_shadow_owner import get
 s=get(owner,e)
 if s is None:return None
 b=s.base(action.state if action is not None else e.state);row=b.get('row')
 if not row or row['root']not in ROOTS or row['phase']=='missing':return None
 packets=(s.packet(row,0),)if row.get('transport_confirmed')or row['phase']=='transport'else()
 row.update(phase='missing',transport_confirmed=False);b['returning']=None
 b['outbox']=dict(token='cs-fusion-death:'+_hash((row,s.scope)),packet=packets[0].hex(),operation='remove',until=owner.clock()+5)if packets else None
 return s.plan('fusion_owner_death',b,draft,source=action,packets=packets)

def common_plan(e,plan):
 if e.profile['id']!=12 or not fusion_selected(e.profile):return plan
 from native_changsheng_shadow_owner import get,KEY
 owner=e._career_cast_owner;s=get(owner,e)
 if s is None:return plan
 b=s.base(plan['state']);row=b.get('row')
 if not row or row['root']not in ROOTS or row['phase']=='missing':return plan
 out=copy.deepcopy(plan);packets=(s.packet(row,0),)if row.get('transport_confirmed')or row['phase']=='transport'else()
 row.update(phase='missing',transport_confirmed=False);b['returning']=None
 token='cs-fusion-common:'+_hash((row,plan['spell'],plan['flow'],plan['generation']))
 b['outbox']=dict(token=token,packet=packets[0].hex(),operation='remove',until=owner.clock()+5)if packets else None
 out['state'][KEY]=b;out['packets'].extend(packets)
 out['_fusion_common_cleanup']=dict(owner=id(s),before_store=id(owner.store.state),token=token,packet=packets[0].hex()if packets else None)
 return out

def common_installed(e,plan):
 meta=plan.get('_fusion_common_cleanup')
 if meta is None:return
 from native_changsheng_shadow_owner import get,KEY
 owner=e._career_cast_owner;s=get(owner,e)
 if(s is None or id(s)!=meta['owner']or id(owner.store.state)==meta['before_store']or e.generation!=plan['generation']
  or e.state[KEY]!=plan['state'][KEY]or plan['spell']not in e.common_entries):raise ValueError('通用技能取消影子必须已完成本次原Store')
 if meta['packet']:
  packet=bytes.fromhex(meta['packet']);s.history[packet]=meta['token']
 e._changsheng_fusion_wait=None

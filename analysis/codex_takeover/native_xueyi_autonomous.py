"""已付款融合召唤、已送达妹妹的自主未满；加入原Tick唯一Store。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math
from native_dungeon_damage import damage_row
from native_career_state_patch import _freeze
from native_career_mechanic_state import profile_fingerprint,Draft
from native_career_target_registry import within,selected,bind,validate as validate_target
from native_xueyi_fusion import selected as fusion_selected,summon_root,summon_knack,QISHA_GROUP,apply_heals,hit as fusion_heal

KEY='xueyi_autonomous_weiman';ROOT=11144072;_SEAL=object()
WING_KEY='xueyi_autonomous_wing';WING=11141084
LOCAL_RULES=dict(first_delay_seconds=1,trigger_range_cm=299,phases=3,gap_seconds=.5,cooldown_seconds=8,
 deadline_seconds=2,length_cm=650,width_cm=440,height_cm=300,qisha_weiman_multiplier=5,
 qisha_nonplayer_multiplier=2.8,shadow_per_positive_phase=10,numeric_leaves=[11144073,11144073,11144074])
WING_RULES=dict(radius_cm=600,base_cooldown_seconds=20,cooldown_multiplier=.5,cooldown_seconds=10,
 qisha_large_damage_multiplier=4,numeric_leaf=WING,original_wing_identity_verified=False)
POLICY=('LOCAL已送达融合妹妹完成落地后，从299cm内最近真实敌人起手，固定朝向650x440cm/高差300，'
 '3次抽击每0.5秒，8秒调息沿被替换未满；超过起手2秒取消未发段、不补历史攻击；'
 '原AI11144072/231034分支存在，精确原调度未恢复；前两段11144073、末段11144074原数值，'
 '七杀未满5倍再乘非玩家2.8；同段多目标只给一次影10和七杀回血1%；无姐姐技能授予；'
 '翼杀长鞭独立600cm圆/无控制，LOCAL基准20秒减半至10秒，七杀数值4倍再乘2.8；'
 '仅借原妹妹AI11141084数值，不宣称该编号的原翼杀身份或动作已恢复')
HERE=Path(__file__).resolve().parent


def _hash(v):return hashlib.sha256(repr(_freeze(v)).encode()).hexdigest()


@lru_cache(maxsize=1)
def numeric():
 from native_xueyi_guard_channel import SOURCE,SOURCE_SHA
 raw=SOURCE.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA:raise ValueError('原雪衣数值捕获已改变')
 rows={r['id']:r for r in json.loads(raw)['rows']if r['id']in(11144073,11144074,WING)}
 if {k:v['words'][24:29]for k,v in rows.items()}!={11144073:[14,2,1046562734,1066192077,0],11144074:[14,2,1059648963,1082969293,0],WING:[14,21,1065772646,1065353216,0]}:
  raise ValueError('原融合妹妹未满数值不符')
 ai=(HERE/'static/skill_semantics/xueyi_sister_ai_1167602657.xml').read_bytes()
 if hashlib.sha256(ai).hexdigest()!='a05a5ea6e749738ded99215e208abf56a0eaa72f99bd61740ebcb71d94358595':raise ValueError('原妹妹AI来源改变')
 return rows


def _life(entity):return(entity['actor'],entity['generation'],entity['summoned_at'],entity['parent_cast'])


def _ready(owner,e,state):
 if e.profile['id']!=11 or not summon_knack(e.profile):return None
 from native_career_sister_owner import SisterOwner
 service=getattr(owner.c,'sister_owner',None)
 if type(service)is not SisterOwner:return None
 service._live();row=service.ledger();entity=row['entity']
 if(not entity or row['pending']or row.get('follow_outbox')or entity.get('follow_motion')
  or state.get('career_semantics',{}).get('11',{}).get('counters',{}).get('summon_pending')):return None
 root,generation,flow=map(int,entity['parent_cast'].split(':'));cast=owner.casts.get((root,flow))
 if(root!=summon_root(e.profile)or entity['source_root']!=root or not cast or cast.get('charged')is not True
  or cast.get('entry_controller')!=id(e)or cast.get('entry_generation')!=generation
  or tuple(cast['entry_scope'][k]for k in('actor','map_id','scene','instance'))!=service.scope):
  raise ValueError('自主妹妹必须持有本代真实已付款融合召唤')
 return service,row,cast


def _tables(e):
 if '_xueyi_autonomous_sources'not in e.__dict__:e._xueyi_autonomous_sources={}
 return e._xueyi_autonomous_sources


@dataclass(frozen=True)
class Source:
 seal:object;key:str;service:object;cast:object;entity:dict;profile:str;scope:tuple;ability:str
 before:object;cycle:dict;skill:int;targets:tuple;at:float;expires:float;signature:str
 def __deepcopy__(self,memo):return self


def _signature(p):return _hash((p.key,id(p.service),id(p.cast),p.entity,p.profile,p.scope,p.ability,p.before,p.cycle,p.skill,
 [(t.actor,t.generation,id(t.node),t.before)for t in p.targets],p.at,p.expires,POLICY))


def validate_source(p):
 if type(p)is not Source or p.seal is not _SEAL or p.signature!=_signature(p)or _tables(p.service.e).get(p.key)is not p:
  raise ValueError('自主妹妹精确封印来源必需')
 s=p.service;e=s.e;ready=_ready(s.owner,e,e.state)
 if(not ready or ready[0]is not s or ready[2]is not p.cast or ready[1]['entity']!=p.entity
  or profile_fingerprint(e.profile)!=p.profile or e.scope!=p.scope or e.clock()>=p.expires
  or (e.state or{}).get('status',{}).get(p.ability)!=p.before):raise ValueError('自主妹妹来源/位置/调息在提交前改变')
 for target in p.targets:validate_target(target)
 return p


def validate_cap(p,skill,caster,target):
 validate_source(p)
 if skill!=p.skill or caster!=p.service.defender()or target.actor_id not in{t.actor for t in p.targets}:
  raise ValueError('自主妹妹数值技能或实际攻击实体不符')


def _prepare_source(owner,e,state,context,registry,ability=KEY):
 from native_xueyi_autonomous_image import candidates,target_lock
 def targets_at(origin,radius):
  rows=(*within(registry,origin,radius),*candidates(registry,origin,radius))
  if len(rows)>255:raise ValueError('自主妹妹实际目标超过原范围上限')
  return rows
 ready=_ready(owner,e,state)
 if ready is None:return None,None
 service,row,cast=ready;entity=row['entity'];now=context['now'];before=(e.state or{}).get('status',{}).get(ability)
 wing=ability==WING_KEY;cooldown_key=WING if wing else ROOT
 cycle=copy.deepcopy(state['status'].get(ability))
 if not cycle or tuple(cycle['life'])!=_life(entity):cycle=dict(life=_life(entity),serial=0,phase=0,next=entity['summoned_at']+1,ready=entity['summoned_at']+1)
 elif cycle['ready']!=entity['cooldowns'].get(cooldown_key,entity['summoned_at']+1):
  cycle.update(phase=0,ready=entity['cooldowns'].get(cooldown_key,entity['summoned_at']+1),next=now)
 if now<cycle['next']:return None,None
 if cycle['phase']and(now>=cycle['until']or tuple(entity['position'])!=tuple(cycle['origin'])):
  cycle.update(phase=0,next=max(now+.25,cycle['ready']));return None,cycle
 if not cycle['phase']:
  if now<cycle['ready']:return None,None
  targets=targets_at(entity['position'],600 if wing else 299)
  if not targets:return None,None
  target=min(targets,key=lambda t:(math.dist(t.physical[:3],entity['position'][:3]),t.actor))
  direction=math.atan2(target.physical[1]-entity['position'][1],target.physical[0]-entity['position'][0])
  cycle.update(serial=cycle['serial']+1,phase=1,origin=tuple(entity['position']),direction=direction,until=now+2,ready=now+(10 if wing else 8),
   accepted_targets={str(t.actor):target_lock(t)for t in targets_at(entity['position'],600 if wing else math.hypot(650,220))})
 center=cycle['origin'];angle=cycle['direction'];targets=[]
 for t in targets_at(center,600 if wing else math.hypot(650,220)):
  if cycle['accepted_targets'].get(str(t.actor))!=target_lock(t):continue
  dx=t.physical[0]-center[0];dy=t.physical[1]-center[1]
  if wing or(0<=dx*math.cos(angle)+dy*math.sin(angle)<=650 and abs(-dx*math.sin(angle)+dy*math.cos(angle))<=220 and abs(t.physical[2]-center[2])<=300):targets.append(t)
 skill=WING if wing else 11144074 if cycle['phase']==3 else 11144073
 key='autonomous:'+_hash((service.scope,_life(entity),ability,cycle,now));p=Source(_SEAL,key,service,cast,copy.deepcopy(entity),profile_fingerprint(e.profile),service.scope,ability,copy.deepcopy(before),cycle,skill,tuple(targets),now,min(now+1,cycle['until']),'')
 p=replace(p,cycle=copy.deepcopy(cycle));p=replace(p,signature=_signature(p));_tables(e)[key]=p
 for old,v in list(_tables(e).items()):
  if v.expires<=now:del _tables(e)[old]
 validate_source(p);return p,cycle


def finish_tick(e,action,context,sister):
 from native_xueyi_autonomous_image import finish_receipts,stage as stage_image,claim_gain
 from native_career_image_remote import RemoteTarget
 action,sister,settled=finish_receipts(e,action,context,sister)
 if settled:return action,sister
 if e.profile['id']!=11 or not summon_knack(e.profile)or sister is not None:return action,sister
 if (e.state or{}).get('career_semantics',{}).get('11',{}).get('counters',{}).get('summon_pending'):return action,sister
 if action.quotes:return action,sister
 ability=KEY if fusion_selected(e.profile) else WING_KEY
 source,cycle=_prepare_source(action.owner,e,action.state,context,action.registry,ability)
 if ability==KEY and cycle is None and not action.state.get('status',{}).get(KEY,{}).get('phase'):
  source,cycle=_prepare_source(action.owner,e,action.state,context,action.registry,WING_KEY);ability=WING_KEY
 if cycle is None:return action,sister
 import native_career_action_owner as actions,native_career_effects as effects
 state=copy.deepcopy(action.state);state['status'][ability]=cycle;wing=ability==WING_KEY
 if source is None:
  result=replace(action,state=state,payload_sha256='');return replace(result,payload_sha256=actions._fingerprint(result)),sister
 from native_dungeon_damage import _raw_node,quote_attack,POLICY as DAMAGE_POLICY
 from native_career_damage_modifiers import bind as modifiers
 from native_career_friendly_damage import bind_autonomous
 from native_dungeon_packets import append_damage_feedback,build_unit_powers
 from skill_protocol import build_cast_visual_probe
 service=source.service;caster=service.defender();row=service.ledger(state);root=source.entity['source_root']
 node=_raw_node(numeric()[source.skill]);node.update(selection=dict(distanceMax=600 if wing else math.hypot(650,220),distanceMin=0),has_logic=False)
 catalog=dict(nodes={str(source.skill):node});rng=copy.deepcopy(action.owner.rng)
 rng.setstate(action.rng_after if action.rng_after is not None else action.owner.rng.getstate())
 draft=copy.deepcopy(action.after_store_state);world=copy.deepcopy(action.after_world_state);nodes=dict(action.private_nodes);targets={t.actor:t for t in action.targets}
 from native_dungeon_combat import begin as begin_jiuchi
 jiuchi=begin_jiuchi(action.owner,draft)if action.registry.private else None
 quotes=[];deaths=[];packets=[];image_requests=[];positive=False;flow=cycle['serial']%65536
 for target in source.targets:
  if type(target)is RemoteTarget:
   image_requests.append(stage_image(source,target,catalog,rng,state));continue
  if action.registry.private:
   victim=action.owner._npc(target.node)
   hp=tuple(draft.travel['instance']['hp'][str(target.actor)])
   victim=replace(victim,hp=hp[0],max_hp=hp[1])
   if jiuchi is not None:victim=jiuchi.project(victim)
  else:
   from world_mob_combat import _mob,_context
   victim=e.modify_combatant(_mob(target.before,_context(action.owner.state),generation=target.generation,service_actor_ids=action.registry.service_ids))
  cap=bind_autonomous(source,source.skill,caster,victim,jiuchi=jiuchi)
  math_=modifiers(dict(damage_multiplier=attack_multiplier(e.profile,wing)),actor=caster.actor_id,target=target.actor,
   root=source.skill,skill=source.skill,scope=(caster.actor_id,*source.scope[1:]),flow=flow,generation=source.entity['generation'],phase=source.key)
  q=quote_attack(source.skill,caster,victim,policy=DAMAGE_POLICY,rng=rng,catalog_data=catalog,aggregate_combo=False,career_modifiers=math_,friendly_actor=cap,now=source.at)
  q.update(source_career_root=root,coefficient_from_root=WING if wing else ROOT,derived_event=True,trigger_recursive=False,actual_sister_source=True,
   sister_actor=caster.actor_id,xueyi_autonomous_source=source.key,xueyi_autonomous_ability=ability,source_policy=POLICY)
  receipt=source.key+':'+str(target.actor);wrapped=dict(context=dict(owner=e.actor,map_id=source.scope[1],scene=source.scope[2]),receipt=receipt,
   target=target.actor,generation=target.generation,template_id=target.before.get('template_id'),expected_position=target.physical,damage_plan=q,
   death_token=f'{source.scope[2]}:{target.actor}:{target.generation}'if q['killed']else None,resources_consumed=False,rewards=None,derived_event=True,actual_sister_source=True)
  quotes.append(wrapped);targets[target.actor]=target;positive=positive or q['damage']>0
  if action.registry.private:
   if tuple(draft.travel['instance']['hp'][str(target.actor)])!=tuple(q['expected_hp']):raise ValueError('Autonomous sister actual target HP changed before staging')
   draft.travel['instance']['hp'][str(target.actor)]=list(q['new_hp']);draft.travel['instance']['casts']=[*draft.travel['instance']['casts'],receipt][-256:]
   nodes[target.actor]=dict(copy.deepcopy(target.before),hp=tuple(q['new_hp']),dingli=tuple(q['new_dingli']),aggro=True)
  else:
   world['mobs'][target.actor].update(hp=tuple(q['new_hp']),dingli=tuple(q['new_dingli']),alive=not q['killed'])
   world['receipts']=[*world['receipts'],receipt][-512:]
   if q['killed']:world['deaths']=[*world['deaths'],wrapped['death_token']][-512:]
  if q['killed']:deaths.append(dict(receipt=receipt,target=target.actor,generation=target.generation,private=action.registry.private,quote=wrapped,requires_existing_death_owner=True))
  visual=build_cast_visual_probe(source.skill,caster.actor_id,flow,routine=0x101,caster_direction=cycle['direction'])
  if q['damage']:visual=append_damage_feedback(visual,[damage_row(target.actor,q)])
  packets.extend((visual,build_unit_powers(target.actor,hp=q['new_hp'],dingli=q['new_dingli'])))
 if jiuchi is not None and quotes:
  from native_dungeon_combat import advance
  advance(jiuchi,draft,source.key,[q['damage_plan']for q in quotes],rng)
  for actor in jiuchi.healed:
   target=targets.setdefault(actor,selected(action.registry,actor))
   target_node=nodes.setdefault(actor,copy.deepcopy(target.before));target_node['hp']=jiuchi.staged_hp(actor)
 jiuchi_transition=jiuchi.seal(draft)if jiuchi is not None else action.jiuchi
 powers=dict(context['powers']);powers.update(dict(action.power_changes));gain={};extra=[];healed=[]
 if positive and claim_gain(state,source.key):
  from native_xueyi_mechanics import _gain
  facts=service.augment(dict(context,root=root,generation=source.entity['generation'],flow=flow,ordinal=cycle['phase'],event_id=source.key,
   sister_attack_proven=True,sister_autonomous_event=source.key,target_is_player=False,damage=sum(q['damage_plan']['damage']for q in quotes),powers=powers))
  d=Draft('autonomous:'+ability,e.profile,state,facts);_gain(d,'shadow',10,'impact.shadow10',sister=facts['sister'])
  fusion_heal(d,facts['sister'])
  batch=d.finish();state=batch.install(state);gain=batch.power_changes();extra=list(batch.actions)
  healed,heal_packets=apply_heals(service,row,extra);packets.extend(heal_packets)
  from native_xueyi_fusion import unclaimed
  extra=unclaimed(extra,healed)
 if wing or cycle['phase']==3:cycle.update(phase=0,next=cycle['ready'])
 else:cycle.update(phase=cycle['phase']+1,next=source.at+.5)
 state['status'][ability]=cycle
 added=effects.prepare(e,extra,state,context,registry=action.registry,cooldowns=action.owner.cooldowns,allocator_start=action.primitive.after_serial)
 if added.targets or added.cooldown_after or added.after_serial!=action.primitive.after_serial:raise ValueError('自主妹妹只追加影资源与既有自身属性租约')
 state=added.state;row['entity']['cooldowns'][WING if wing else ROOT]=cycle['ready']
 proposal=service._prepare('autonomous',source.key,state,row,store_draft=draft,applied=[dict(kind='sister_autonomous_attack',ability=ability,source_root=root,source=source.key),*healed])
 state=proposal.state;draft=proposal.after_store_state
 primitive=replace(action.primitive,state=state,packets=action.primitive.packets+added.packets,applied=action.primitive.applied+added.applied,payload_sha256='')
 primitive=replace(primitive,payload_sha256=effects._fingerprint(primitive))
 gains=dict(action.power_changes);gains.update(gain)
 result=replace(action,state=state,primitive=primitive,after_store_state=draft,after_world_state=world,private_nodes=tuple(nodes.items()),targets=tuple(targets.values()),
  quotes=action.quotes+tuple(quotes),death_requests=action.death_requests+tuple(deaths),packets=action.packets+tuple(packets),
  applied=action.applied+proposal.applied+tuple(image_requests),power_changes=tuple(sorted(gains.items())),rng_before=action.owner.rng.getstate(),rng_after=rng.getstate(),payload_sha256='')
 result=replace(result,jiuchi=jiuchi_transition)
 result=replace(result,payload_sha256=actions._fingerprint(result));actions.validate(result,cooldowns=action.owner.cooldowns)
 return result,proposal


def validate_proposal(p):
 from native_xueyi_autonomous_image import validate_proposal as validate_images
 validate_images(p)
 for a in p.applied:
  if a.get('kind')=='sister_autonomous_attack':validate_source(_tables(p.controller)[a['source']])


def attack_multiplier(profile,wing):
 if summon_knack(profile)!=QISHA_GROUP:return 1.
 return LOCAL_RULES['qisha_nonplayer_multiplier']*(WING_RULES['qisha_large_damage_multiplier'] if wing else LOCAL_RULES['qisha_weiman_multiplier'])


def next_due(e,now):
 if e.profile['id']!=11 or not summon_knack(e.profile):return None
 rows=(e.state or{}).get('status',{})
 return min([now+.5,*[max(now+.25,rows[k]['next'])for k in(KEY,WING_KEY)if k in rows]])

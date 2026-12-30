"""Human-authorized original Wanxiang634/635/636 contracts.

Exact main physical rows define these nine forms. Missing quantities use
reviewed existing offline baselines,with their provenance retained below.
No hidden skill grant,other player,independent damage writer or timer.
"""
from dataclasses import replace,dataclass
from collections import OrderedDict
import copy,json,math
from functools import lru_cache
from pathlib import Path
import hashlib
from native_career_mechanic_state import Draft,profile_fingerprint
from native_career_knack_text import contract

GUARD=11160101;POJUN=11160201;QIAN=11160401;GUAN=11160901;CORE=11161101
FORM_IDS={11414100:63403,11414200:63402,11414300:63404,
 11415100:63503,11415200:63502,11415300:63504,11416100:63603,11416200:63602,11416300:63604}
POLICY='human-authorized-original-Wanxiang634635636-v1'
LOCAL=dict(guizhen_coefficient_root=POJUN,guizhen_multiplier=2,guizhen_radius_cm=800,
 point_scaling='existing Fuxin half-bonus interpolation:1+.5*points/4',qian_short_charge_ms=300,
 core_wuqu_control_seconds=3,core_wuqu_disorder_seconds=3,base_circle_cm=500,
 qian_pojun_player_damage='LOCAL existing multi-player baseline:+10% per extra actual player,cap50%')
MARKER='_original_wanxiang_core_form'
PREFIX='static/feature_resources/runtime_20261029_082307/skills.json'
PREFIX_SHA='a846fa8b1abc1e578dc83afb69212fad519e3ab218ccd640ba586a3fedeb4c2e'
QIAN_SOURCES={11160403:11160410,11160406:11160411,11160404:11160412}
def _blob(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
def _forms(profile):
 groups=set(profile.get('_knack_deco_groups',()))&set(FORM_IDS)
 from native_wanxiang_fusion import selected as fusion_selected
 if fusion_selected(profile):groups-={11416100,11416200,11416300}
 for family in((11414100,11414200,11414300),(11415100,11415200,11415300),(11416100,11416200,11416300)):
  if len(groups&set(family))>1:raise ValueError('Exclusive original Wanxiang form family required')
 for group in groups:
  row=contract(FORM_IDS[group],13)
  if row is None or row['group']!=group:raise ValueError('Exact original Wanxiang form contract required')
 return groups
@lru_cache(maxsize=1)
def _qian_json():
 raw=(Path(__file__).resolve().parent/PREFIX).read_bytes()
 if hashlib.sha256(raw).hexdigest()!=PREFIX_SHA:raise ValueError('Original Qian Qisha prefix source changed')
 source={r['id']:r for r in json.loads(raw)['rows']if r['id']in QIAN_SOURCES.values()}
 if set(source)!=set(QIAN_SOURCES.values()):raise ValueError('Three original positive Qian Qisha sources required')
 from native_knack_semantics import resources
 if resources()['catalog']['definitions']['11415100']['level_group_ids']!=['11160410','11160411','11160412']:raise ValueError('Original Qian Qisha physical source binding changed')
 return json.dumps(source,sort_keys=True,separators=(',',':'))
def project(e,root,row):
 if(e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=13 or root!=QIAN
    or 11415100 not in _forms(e.profile)or row['id']not in QIAN_SOURCES):return row
 source=json.loads(_qian_json())[str(QIAN_SOURCES[row['id']])]
 marker=dict(root=root,form=11415100,source_leaf=source['id'],source_file=PREFIX,source_file_sha256=PREFIX_SHA,
  source_definition=source['definition'],source_words24_29=source['words'][24:29],original_words24_29=e.row(row['id'])['words'][24:29],
  policy='LOCAL physical-bound three original Qisha numeric rows projected in order onto three already-authorized positive Qian visuals;native callbacks/changed geometry unrecovered',
  hidden_skill_learned=False,original_callback_restored=False)
 if MARKER in row:
  if row[MARKER]!=marker or row['words'][24:29]!=source['words'][24:29]:raise ValueError('Original Qian form source changed')
  return row
 out=copy.deepcopy(row);out['words'][24:29]=source['words'][24:29];out[MARKER]=marker;return out
def _own(state):return state.get('career_semantics',{}).get('13',{})
def _active(state,context,profile):
 own=_own(state);q=own.get('statuses',{}).get('qiankun');proof=own.get('counters',{}).get('original_core_source')
 return q if(q and proof and context['now']<q['end_at']and proof['profile']==profile_fingerprint(profile)
  and proof['scope']==list(context['scope'])and proof['root']==CORE)else None
def _targets(d,radius,*,players=None):
 if d.context.get('hostile_roster_verified')is not True:raise ValueError('Actual original hostile roster required')
 p=d.context['position'];out=[]
 for t in d.context.get('hostiles',()):
  q=t.get('position')
  if(t.get('scope')==d.scope and t.get('alive')is True and t.get('enemy')is True and q and q[3]==p[3]
   and math.dist(p[:3],q[:3])<=radius and(players is None or t.get('target_is_player')is players)):out.append(t)
 return out
def apply(event,profile,state,context,base):
 if(base is None or profile.get('_description_semantics_enabled')is not True or profile.get('id')!=13
    or base.duplicate or context.get('derived_event')is True or context.get('career_derived_event')is True):return base
 groups=_forms(profile)
 if not groups:return base
 base.validate(profile,state,context);after=base.install(state);ctx=dict(context,powers=dict(context['powers']));ctx['powers'].update(base.power_changes())
 d=Draft('original_wanxiang_core:'+event,profile,after,ctx);root=d.root;actions=list(base.actions);q=_active(after,context,profile)
 for g in groups:
  if not d.selected(g):raise ValueError('Committed original Wanxiang physical form required')
 if event=='cast'and root==CORE:
  d.own['counters']['original_core_source']=dict(root=CORE,flow=context['flow'],generation=context['generation'],
   scope=list(d.scope),profile=profile_fingerprint(profile),policy=POLICY)
  q=d.status('qiankun')
  if 11416100 in groups:d.change(10,3);d.cooldown(GUARD,reset=True)
  if 11416300 in groups:
   count=len(_targets(d,500,players=True))
   d.set_status('original_core_pojun',max(.001,q['end_at']-d.now),next_tick=d.now+5,kills=0,source_root=CORE)
   if count:
    d.set_status('core_armor',min(6,2+count),policy='LOCAL existing2s plus1s per actual player,cap6')
 elif event=='cast'and root==GUARD and 11414100 in groups:
  points=d.pair(10)[0];d.spend(10,points);d.remove_status('guard');d.remove_status('guizhen_manual')
  actions=[a for a in actions if not(a.get('source_root')==GUARD and(a['kind']=='followup_damage'or a['kind']=='entry_branch'and a.get('stage')=='guizhen'))]
  for t in _targets(d,800,players=False):
   d.action('followup_damage',source_root=GUARD,target=t['actor'],target_generation=t['generation'],
    coefficient_from_root=POJUN,multiplier=2*(1+.5*points/4),maximum_range_cm=800,
    trigger_recursive=False,feature='original_guard_qisha_direct',policy='LOCAL existing GuiZhen2x/Fuxin point interpolation;enlarged existing500 to800')
  d.handled.add('original_guard_qisha_actual_npc_area_all_points')
 elif event=='cast'and root==QIAN:
  if 11415100 in groups or 11415300 in groups:
   d.action('control_immunity_request',until_sequence_end=True,cast_key=f'{root}:{context["flow"]}:{context["generation"]}')
  if 11415300 in groups:d.modify('reading_time_ms',300,operation='replace')
 elif event=='cast'and root==GUAN and 11416100 in groups:
  d.action('set_cooldown',source_root=GUAN,skill=GUAN,total_ms=15000)
  d.remove_status('guan_second')
  actions=[a for a in actions if not(a['kind']=='movement'and a.get('source_root')==GUAN)]
 if event=='before_damage':
  if q and 11416100 in groups:
   if context.get('target_is_player')is False:d.modify('damage_multiplier',1.15,operation='multiply')
   elif context.get('target_is_player')is True:d.modify('damage_multiplier',0,operation='multiply')
  if root==QIAN:
   if 11415100 in groups:
    if context.get('target_is_player')is False:d.modify('damage_multiplier',2.5,operation='multiply')
    elif context.get('target_is_player')is True:d.modify('damage_multiplier',0,operation='multiply')
   if 11415200 in groups and context.get('target_is_player')is True and context.get('player_target_count')==1:d.modify('damage_multiplier',1.5,operation='multiply')
   if 11415300 in groups and context.get('target_is_player')is True:
    count=context.get('player_target_count')
    if type(count)is int and count>1:d.modify('damage_multiplier',1+min(.5,(count-1)*.1),operation='multiply')
 if event=='hit'and context.get('hit')is True and context.get('damage',0)>0:
  key=f'{root}:{context.get("flow")}:{context.get("generation")}:{context.get("ordinal")}:{context.get("target")}:{context.get("target_generation")}'
  if root==GUAN:
   if 11416100 in groups:
    d.remove_status('guan_second')
    if context.get('target_is_player')is False and d.once('original_core_qisha_guan:'+key):d.change(10,1)
   if q and 11416200 in groups and d.once('original_core_wuqu_disorder:'+key):
    d.action('target_status_request',source_root=GUAN,target=context['target'],status='true_qi_disorder',deny_qinggong=True,seconds=3,policy='LOCAL existing3s disorder baseline')
    d.action('control_request',source_root=GUAN,target=context['target'],control='suppression',seconds=3,policy='LOCAL existing2s plus1s extension')
    d.action('control_request',source_root=GUAN,target=context['target'],control='immobilize',seconds=3,policy='LOCAL existing2s control plus1s extension;native category animation unrecovered')
  po=d.status('original_core_pojun')
  if po and q and context.get('killed')is True and context.get('target_is_player')is True and po['kills']<4 and d.once('original_core_pojun_kill:'+key):
   d.own['statuses']['qiankun']['until']+=3;d.own['statuses']['qiankun']['end_at']+=3
   d.own['statuses']['original_core_pojun']['until']+=3;d.own['statuses']['original_core_pojun']['kills']+=1
 if event=='hit'and root==QIAN and context.get('last_phase')is True and groups&{11415100,11415300}:
  d.action('end_sequence_control_immunity',cause_skill=QIAN,cast_key=f'{root}:{context["flow"]}:{context["generation"]}',reason='actual_original_qian_final')
 if event=='tick':
  if 'core.resource'in base.handled and 11416200 in groups:
   d.change(9,2);d.handled.add('original_core_wuqu_extra_two_ink_real_tick')
  po=d.status('original_core_pojun')
  if po and q and d.now>=po['next_tick']:
   d.own['statuses']['original_core_pojun']['next_tick']=d.now+5
   players=_targets(d,500,players=True)
   for target in players:
    d.action('owned_periodic_damage',source_root=CORE,target=target['actor'],target_generation=target['generation'],
     coefficient_from_root=POJUN,multiplier=1+min(.5,max(0,len(players)-1)*.1),
     trigger_recursive=False,feature='original_core_pojun_players_only',
     policy='LOCAL existing learned Pojun normal coefficient;actual registered players only;no NPC substitution')
 plan=d.finish();mods=dict(base.modifiers)
 for k,v in plan.modifiers.items():mods[k]=v if k=='reading_time_ms'else mods.get(k,1)*v
 # Both proposals share exactly the original resource snapshot/one namespace.
 changes={i:tuple(v)for i,v in base.power_changes().items()};changes.update(plan.power_changes())
 return replace(base,after_namespace=plan.after_namespace,changes=tuple((i,*p)for i,p in sorted(changes.items())),
  actions_blob=_blob([*actions,*plan.actions]),modifiers_blob=_blob(mods),handled=tuple(sorted(set(base.handled)|set(plan.handled))))

def adapt(e,plan,context):
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=13:return plan
 groups=_forms(e.profile);root=plan['spell'];out=copy.deepcopy(plan);q=_active(out['state'],context,e.profile)
 if root==QIAN:
  if 11415100 in groups:
   if [s['skill']for s in out['stages']]!=[11160402,11160405,11160403,11160406,11160404]:raise ValueError('Original five-stage Qian source required before exact three-body form')
   out['stages']=[s for s in out['stages']if s['skill']!=11160405]
  # The actual paid enhancement applies to this entire original channel,
  # including later phases beyond the old generic two-second status TTL.
  tag=f'qian_boost:{root}:{out["flow"]}:{out["generation"]}'
  boost=_own(out['state']).get('statuses',{}).get(tag)
  if boost:
   if boost.get('source')!=QIAN or boost.get('multiplier')not in(1.2,1.4):raise ValueError('Exact original paid Qian resource boost required')
   from native_career_sequence import minimum_gap
   seconds=sum(max(s['hold'],s['delay']/1000+minimum_gap(s))if s['delay']else s['hold']for s in out['stages'])
   boost['until']=context['now']+max(.001,seconds)
 if root==GUAN and(11416100 in groups or q and 11416200 in groups):
  if 11416100 in groups:
   out['stages']=[s for s in out['stages']if s['skill']==11160902]
   if len(out['stages'])!=1:raise ValueError('Original Guan first-form-only source required')
  for s in out['stages']:
   old=copy.deepcopy(s['row']['selection']);maximum=(1300 if context.get('target_is_player')is False else(old['distanceMax']or old['range']))if 11416100 in groups else(old['distanceMax']or old['range'])+600
   s['row']['selection']['distanceMax']=maximum;s['row'][MARKER]=dict(root=root,source=CORE,form=11416100 if 11416100 in groups else 11416200,original_selection=old,reach_cm=maximum,policy=POLICY)
 return out

_GATHER_SEAL=object()
@dataclass(frozen=True)
class Gather:
 seal:object;phase:object;raw:bytes;target:object;center:tuple;profile:str;key:str

def record_hit(p,primary):
 e=p.controller
 if(not primary or primary.get('damage',0)<=0 or e.profile['id']!=13 or p.issued['root']!=QIAN
    or 11415300 not in _forms(e.profile)):return
 from native_career_phase_bridge import Phase,_SEAL
 if type(p)is not Phase or p.seal is not _SEAL:raise ValueError('Actual positive original Qian spin phase required')
 raw=[q for q,row in e.issued.items()if row is p.issued and e.authorize(q)is row]
 if len(raw)!=1 or p.issued.get('done'):raise ValueError('One current original Qian DEFAULT required')
 from native_career_target_registry import bind,selected
 t=selected(bind(p.owner,e,p.facts),p.facts['target']);key=hashlib.sha256(repr((p.scope,p.issued['flow'],p.generation,p.issued['ordinal'],t.actor)).encode()).hexdigest()
 cap=Gather(_GATHER_SEAL,p,raw[0],t,tuple(p.facts['position']),profile_fingerprint(e.profile),key)
 rows=getattr(e,'_original_wx_qian_gather',None)
 if rows is None:rows=OrderedDict();e._original_wx_qian_gather=rows
 rows[key]=cap
 while len(rows)>128:rows.popitem(last=False)
 p.builder.actions.append(dict(kind='target_displacement_request',mode='pull_to_wanxiang_center',source_root=QIAN,
  target=t.actor,_original_wx_qian_gather=key,maximum_range_cm=3000,policy=POLICY))

def gather_center(authority,action):
 from native_career_target_motion import EffectAuthority,_SEAL
 if type(authority)is not EffectAuthority or authority.seal is not _SEAL:raise ValueError('Actual sealed Qian gather source required')
 e=authority.controller;cap=getattr(e,'_original_wx_qian_gather',{}).get(action.get('_original_wx_qian_gather'));p=getattr(cap,'phase',None)
 if(type(cap)is not Gather or cap.seal is not _GATHER_SEAL or p.controller is not e or p.owner is not authority.owner
    or p.scope!=authority.scope or p.generation!=e.generation or cap.profile!=profile_fingerprint(e.profile)
    or authority.root!=QIAN or 11415300 not in _forms(e.profile)or e.authorize(cap.raw)is not p.issued
    or p.issued.get('done')or authority.flow!=p.issued['flow']or authority.ordinal!=p.issued['ordinal']
    or action not in authority.actions or action.get('target')!=cap.target.actor):raise ValueError('Actual Qian spin/target/gather lifetime changed')
 from native_career_target_registry import selected
 target=selected(authority.source.registry,cap.target.actor)
 if target.node is not cap.target.node or target.generation!=cap.target.generation or target.before!=cap.target.before:raise ValueError('Actual positive Qian target changed')
 return cap.center

def derived_modifiers(e,context,modifiers):
 """Global own Core damage also applies to real nonrecursive extra quotes."""
 if(e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=13
    or 11416100 not in _forms(e.profile)or not _active(e.state or{},context,e.profile)):return modifiers
 out=dict(modifiers)
 if context.get('target_is_player')is False:out['damage_multiplier']=out.get('damage_multiplier',1)*1.15
 elif context.get('target_is_player')is True:out['damage_multiplier']=0
 return out

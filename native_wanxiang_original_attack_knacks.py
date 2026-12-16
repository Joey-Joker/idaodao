"""Authorized canonical original Wanxiang631/632/633 form adapters.

No new writer,hidden learned skill or fabricated player/pose facts. Original
attack/phase/AdditionalOwner/terrain owners remain the sole executors.
"""
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math
from native_career_mechanic_state import Draft,profile_fingerprint
from native_career_knack_text import contract

LIUYUN=11160601;POJUN=11160201;ZONG=11160301;DASH=11163501;GUAN=11160901;QIAN=11160401
FORM_IDS={11411100:63103,11411200:63102,11411300:63104,11412100:63203,11412200:63202,11412300:63204,
 11413100:63303,11413200:63302,11413300:63304}
POLICY='human-authorized-canonical-Wanxiang631632633-v1'
LOCAL=dict(multiplayer_per_extra=.1,multiplayer_cap=.5,missing_cd_per_extra_player_seconds=5,
 liuyun_qisha_cd_per_actual_tick_ms=-1000,liuyun_pojun_speed_multiplier=1.5,
 area_radius_cm=500,luo_grab_seconds=2,spin_armor_refresh_seconds=1)
MARKER='_original_wanxiang_attack_form';LEASE='original_zong_wuqu_luo';EMPOWER='original_zong_qisha_guan'
PREFIX='static/feature_resources/runtime_20261029_082307/skills.json';PREFIX_SHA='a846fa8b1abc1e578dc83afb69212fad519e3ab218ccd640ba586a3fedeb4c2e'

def _blob(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
def _forms(p):
 groups=set(p.get('_knack_deco_groups',()))&set(FORM_IDS)
 for family in((11411100,11411200,11411300),(11412100,11412200,11412300),(11413100,11413200,11413300)):
  if len(groups&set(family))>1:raise ValueError('Exclusive original Wanxiang attack form family required')
 for g in groups:
  r=contract(FORM_IDS[g],13)
  if not r or r['group']!=g:raise ValueError('Canonical original same-career attack form required')
 return groups
def _key(c):return f'{c["root"]}:{c["flow"]}:{c["generation"]}'
def _own(s):return s.get('career_semantics',{}).get('13',{})
def _lease(s,p,c,tag):
 r=_own(s).get('statuses',{}).get(tag)
 return r if(r and c['now']<r['until']and r.get('profile')==profile_fingerprint(p)and r.get('scope')==list(c['scope']))else None
def _set(d,tag,seconds,**kw):d.set_status(tag,seconds,profile=profile_fingerprint(d.profile),scope=list(d.scope),**kw)
def _players(c):
 n=c.get('player_target_count',c.get('target_player_count'))
 return n if type(n)is int and 0<=n<=64 else None
def _multi(c):
 n=_players(c)
 return 1+min(.5,max(0,n-1)*.1)if n is not None else 1
def _actual_hit(c):return(c.get('hit')is True and type(c.get('damage'))is int and c['damage']>0 and type(c.get('target'))is int and c['target']>0 and type(c.get('target_generation'))is int and c['target_generation']>0)

def apply(event,profile,state,context,base):
 if(base is None or profile.get('_description_semantics_enabled')is not True or profile.get('id')!=13
    or base.duplicate or context.get('derived_event')is True or context.get('career_derived_event')is True):return base
 groups=_forms(profile)
 if not groups:return base
 base.validate(profile,state,context);after=base.install(state);ctx=dict(context,powers=dict(context['powers']));ctx['powers'].update(base.power_changes())
 d=Draft('original_wanxiang_attack:'+event,profile,after,ctx);root=d.root;actions=list(base.actions);mods=dict(base.modifiers)
 for g in groups:
  if not d.selected(g):raise ValueError('Original attack form physical commitment required')
 spin=_lease(state,profile,context,'original_liuyun_pojun_spin')
 if event=='cast'and spin:raise ValueError('Original Liuyun Pojun spin locks other casts for six seconds')
 if event=='cast'and root==LIUYUN and 11411300 in groups:
  for tag in('liuyun_first','liuyun_second','liuyun_second:'+_key(context)):d.remove_status(tag)
  _set(d,'original_liuyun_pojun_spin',6,root=root,flow=context['flow'],generation=context['generation'],cd_reductions=0)
  d.action('superarmor_request',seconds=3,feature='original_liuyun_pojun_initial3')
  d.action('cooldown_policy',skill=root,length_ms=20000)
 if event=='cast'and root==ZONG:
  if 11413100 in groups:_set(d,EMPOWER,10,root=root,flow=context['flow'],generation=context['generation'])
  if 11413200 in groups:
   previous=_lease(state,profile,context,LEASE)
   if previous:
    from native_wanxiang_original_core_knacks import _active
    cost=1 if 11416200 in profile.get('_knack_deco_groups',())and _active(state,context,profile)else 2
    d.spend(10,cost);d.remove_status(LEASE);_set(d,'original_luo_cast:'+_key(context),3,source_flow=previous['flow'],cost=cost)
    actions=[a for a in actions if not(a['kind']=='movement'and a.get('source_root')==root)]
   else:
    _set(d,LEASE,14,root=root,flow=context['flow'],generation=context['generation'])
    d.action('cooldown_policy',skill=root,length_ms=14000)
    _set(d,'original_zong_wuqu_watch:'+_key(context),5,hit=False,started=d.now)
  if 11413300 in groups:
   actions=[dict(a,bypass_target_collision=True)if a['kind']=='movement'and a.get('source_root')==root else a for a in actions]
   d.action('control_immunity_request',until_sequence_end=True,cast_key=_key(context),feature='original_zong_pojun')
 if event=='cast'and root==DASH:
  if 11413200 in groups:
   actions=[dict(a,distance_cm=1700)if a['kind']=='movement'and a.get('source_root')==root else a for a in actions]
  if 11413300 in groups:
   _set(d,'original_dash_pojun:'+_key(context),30.001,started=d.now)
   d.action('control_immunity_request',until_sequence_end=True,cast_key=_key(context),feature='original_dash_pojun')
 if event=='before_damage':
  if root in(LIUYUN,POJUN):
   if(11411100 if root==LIUYUN else 11412100)in groups and context.get('target_is_player')is False:d.modify('damage_multiplier',2.5,operation='multiply')
   if(11411300 if root==LIUYUN else 11412300)in groups:d.modify('damage_multiplier',_multi(context),operation='multiply')
  if root==LIUYUN and context['phase']==11160602 and 11411200 in groups and context.get('target_is_player')is True and _players(context)==1 and context.get('target_airborne')is True:d.modify('damage_multiplier',1.1,operation='multiply')
  if root==POJUN and 11412200 in groups:d.modify('dingli_damage_multiplier',1.4,operation='multiply')
  if root==ZONG:
   if 11413100 in groups or 11413300 in groups:
    # Delete only base Zong's same-cast paid20% marker,so its subsequent
    # actual hit cannot charge50 or award a second point.
    had=d.remove_status('zong_boost:'+_key(context))
    if had and 'zong.consume'in base.handled:mods['damage_multiplier']=mods.get('damage_multiplier',1)/1.2
   if 11413100 in groups:d.modify('damage_multiplier',3.6 if context.get('target_is_player')is False else 0,operation='multiply')
   luo=_lease(after,profile,context,'original_luo_cast:'+_key(context))
   if luo and 'zong.consume'in base.handled:mods['damage_multiplier']=mods.get('damage_multiplier',1)/1.2;d.remove_status('zong_boost:'+_key(context))
  if root==DASH:
   if 11413100 in groups and context.get('target_is_player')is not False:d.modify('damage_multiplier',0,operation='multiply')
   if 11413300 in groups:d.modify('damage_multiplier',_multi(context),operation='multiply')
 if event=='hit'and _actual_hit(context):
  key=_key(context);tick=key+':'+str(context['ordinal']);once=key+':'+str(context['target_generation'])
  if root==LIUYUN:
   if 11411100 in groups and context.get('target_is_player')is False:
    if 11415100 in profile.get('_knack_deco_groups',())and d.once('liuyun_qisha_cd:'+tick):d.cooldown(QIAN,delta_ms=-1000)
    d.action('target_displacement_request',mode='pull_to_effect_center',target=context['target'],feature='original_liuyun_qisha_gather',maximum_range_cm=500,policy=POLICY)
   if context['phase']==11160602 and 11411200 in groups and context.get('target_is_player')is True and _players(context)==1 and context.get('target_airborne')is True:
    d.action('control_request',target=context['target'],control='suppression',seconds=.3,feature='original_liuyun_wuqu')
   n=_players(context);s=d.status('original_liuyun_pojun_spin')
   if 11411300 in groups and s and n is not None:
    if n>=2:
     remaining=s['until']-d.now;d.action('stat_lease',tag='original_liuyun_pojun_speed',duration=remaining,speed_multiplier=1.5)
     d.action('superarmor_request',seconds=min(1,remaining),feature='original_liuyun_pojun_refresh')
    if n>=3 and s['cd_reductions']<6 and d.once('liuyun_pojun_cd:'+tick):
     d.cooldown(root,delta_ms=-1000);d.own['statuses']['original_liuyun_pojun_spin']['cd_reductions']+=1
  if root==POJUN and 11412100 in groups and context.get('target_is_player')is False and d.once('pojun_qisha_point:'+key):d.change(10,1)
  if root==ZONG:
   if 11413100 in groups and context.get('target_is_player')is False and d.once('zong_qisha_free:'+key):
    d.change(10,1);d.action('area_damage_request',feature='original_zong_qisha_extra',radius_cm=500,exclude_primary_target=False,source='original_zong_qisha_numeric_only',only_once=True)
   watch=d.status('original_zong_wuqu_watch:'+key)
   if watch:d.own['statuses']['original_zong_wuqu_watch:'+key]['hit']=True
   if _lease(after,profile,context,'original_luo_cast:'+key):d.action('control_request',target=context['target'],control='grab',seconds=2,feature='original_luo_grab')
  if root==GUAN and 11413100 in groups and _lease(state,profile,context,EMPOWER)and context.get('phase')==11160902 and context.get('target_is_player')is False and d.once('zong_qisha_guan_area:'+key):
   d.action('area_damage_request',feature='original_zong_qisha_guan_area',radius_cm=500,exclude_primary_target=True,source='original_zong_qisha_numeric_only',only_once=True)
  if root==DASH and 11413300 in groups and d.once('dash_pojun_cd:'+key):
   n=_players(context)
   watch=d.status('original_dash_pojun:'+key)
   if n is not None and n>0 and watch:
    total=max(5000,30000-max(0,n-1)*5000);d.action('set_cooldown',skill=root,total_ms=max(0,total-math.floor((d.now-watch['started'])*1000)))
 if event=='hit'and root==ZONG and 11413200 in groups and context.get('sequence_complete')is True:
  watch=d.status('original_zong_wuqu_watch:'+_key(context))
  if watch and not watch['hit']:d.action('set_cooldown',skill=ZONG,total_ms=max(0,20000-math.floor((d.now-watch['started'])*1000)))
 q=d.finish()
 for k,v in q.modifiers.items():
  if k=='dingli_damage_multiplier':
   aliases=[x for x in('dingli_multiplier','dingli_damage_multiplier','determination_multiplier')if x in mods]
   if len(aliases)>1:raise ValueError('Ambiguous original Dingli aliases')
   k=aliases[0]if aliases else k
  mods[k]=mods.get(k,1)*v
 changes=dict(base.power_changes());changes.update(q.power_changes())
 return replace(base,after_namespace=q.after_namespace,changes=tuple((i,*v)for i,v in sorted(changes.items())),actions_blob=_blob([*actions,*q.actions]),modifiers_blob=_blob(mods),handled=tuple(sorted(set(base.handled)|set(q.handled)|{'original_attack_contract'})))

@lru_cache(maxsize=1)
def _luo():
 raw=(Path(__file__).resolve().parent/PREFIX).read_bytes()
 if hashlib.sha256(raw).hexdigest()!=PREFIX_SHA:raise ValueError('Original Luo numeric prefix source changed')
 rows=[r for r in json.loads(raw)['rows']if r['id']==11160308]
 if len(rows)!=1 or rows[0]['words'][24:29]!=[14,30,1053609165,1056964608,0]:raise ValueError('Original physical-bound Luo08 source missing')
 return _blob(rows[0])

def allows_recast(e,scope,root):
 return bool(e and e.profile.get('_description_semantics_enabled')is True and e.profile['id']==13 and root==ZONG
  and 11413200 in _forms(e.profile)and tuple(scope)==e.scope and _lease(e.state,e.profile,dict(scope=scope,now=e.clock()),LEASE))

def adapt(e,plan,context):
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=13:return plan
 groups=_forms(e.profile);root=plan['spell'];out=copy.deepcopy(plan)
 if root==LIUYUN and 11411300 in groups:
  from native_wanxiang_liuyun import VISUAL,MARKER as NUMERIC_MARKER
  if len(out['stages'])!=4 or any(s['skill']!=VISUAL or NUMERIC_MARKER not in s['row']for s in out['stages']):raise ValueError('Actual four original Liuyun source stages required')
  base=out['stages'][0];out['stages']=[]
  for i in range(24):
   s=copy.deepcopy(base);s.update(semantic_ordinal=i+1,hold=.5 if i==0 else .25,delay=250 if i==0 else 0,open_routine=0x21 if i==0 else 0x101)
   s['row'][MARKER]=dict(root=root,group=11411300,policy=POLICY,ticks=24,seconds=6);out['stages'].append(s)
 if root==ZONG and _lease(out['state'],e.profile,context,'original_luo_cast:'+f'{root}:{out["flow"]}:{out["generation"]}'):
  if 11413200 not in groups or not allows_recast(e,context['scope'],root):raise ValueError('Actual finite original Luo follow-up source required')
  if len(out['stages'])!=1 or out['stages'][0]['skill']!=root:raise ValueError('Actual existing Zong root visual required for LOCAL Luo reconstruction')
  r=out['stages'][0]['row'];src=json.loads(_luo());r.pop('_local_wanxiang_missing_source',None);r['words'][24:29]=src['words'][24:29]
  r[MARKER]=dict(root=root,group=11413200,source_leaf=11160308,source_words24_29=src['words'][24:29],source_file=PREFIX,source_file_sha256=PREFIX_SHA,
   policy='LOCAL original physical-bound Luo08 numeric on same accepted Zong root visual;native replacement input/icon/animation not recovered')
  out['_original_attack_recast']=True
 return out

def selected_only(e,phase,row):
 meta=row.get(MARKER)
 if not meta or meta.get('group')!=11413200:return False
 if(e.profile['id']!=13 or e.profile.get('_description_semantics_enabled')is not True or phase.get('root')!=ZONG
    or phase.get('skill')!=ZONG or row['id']!=ZONG or 11413200 not in _forms(e.profile)
    or row['words'][24:29]!=json.loads(_luo())['words'][24:29]
    or not _lease(e.state,e.profile,dict(scope=e.scope,now=e.clock()),'original_luo_cast:'+f'{ZONG}:{phase["flow"]}:{phase["generation"]}')):
  raise ValueError('Actual original Luo numeric-only source changed')
 return True

def stationary_phase(e,phase,packet=None):
 """Own exact Luo's deliberate no-displacement over legacy Zong3m fallback."""
 from native_career_sequence import Sequence,PhaseSource,_SEAL,_payload,resolve_phase_row
 source=phase.get('career_sequence')
 if type(source)is not PhaseSource or source.seal is not _SEAL:return False
 p=source.sequence
 if(type(p)is not Sequence or p.seal is not _SEAL or p.controller is not e or p.payload_sha256!=_payload(p)
    or p.profile_sha256!=profile_fingerprint(e.profile)or p.scope!=e.scope
    or phase.get('root')!=ZONG or phase.get('skill')!=ZONG or phase.get('kind')!='default'
    or p.plan.get('_original_attack_recast')is not True or p.plan['generation']!=phase.get('generation')
    or e.generation!=phase.get('generation')or phase.get('valid')is not True or phase.get('done')
    or e.clock()>phase.get('expires',0)or packet is not None and e.authorize(packet)is not phase):return False
 stages=p.plan['stages']
 if len(stages)!=1 or stages[0]['skill']!=ZONG:return False
 row=resolve_phase_row(e,phase,dict(scope=e.scope))
 return selected_only(e,phase,row)

def described_ground_path(authority,action):
 """Only exact source-bound Wuqu17m may use existing flat four-point path."""
 from native_career_motion_owner import Authority,_SEAL
 from native_career_cast_bridge import Cast,_SEAL as CAST_SEAL,_payload
 a=authority;e=a.controller
 if(type(a)is not Authority or a.seal is not _SEAL or a.kind!='phase'or a.root!=DASH or a.skill!=DASH or a.ordinal!=1
    or e.authorize(a.packet)is not a.phase or e.profile['id']!=13 or e.profile.get('_description_semantics_enabled')is not True
    or 11413200 not in _forms(e.profile)or(action.get('kind'),action.get('mode'),action.get('distance_cm'),action.get('source_root'))!=('movement','rush_forward',1700,DASH)):return False
 c=(a.cast_plan or{}).get('_career_cast')
 if(type(c)is not Cast or c.seal is not CAST_SEAL or c.owner is not a.owner or c.controller is not e
    or c.payload_sha256!=_payload(c)or c.scope!=a.scope or c.generation+1!=a.generation or c.profile_sha256!=profile_fingerprint(e.profile)
    or action not in c.batch.actions):return False
 return '突进距离延长至17米'in contract(63302,13)['text']

def additional_spec(e,root,request):
 if(e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=13 or 11413100 not in _forms(e.profile)
    or request.get('source_root')!=root or request.get('kind')!='area_damage_request'or request.get('source')!='original_zong_qisha_numeric_only'
    or request.get('only_once')is not True or request.get('radius_cm')!=500):return None
 if root==ZONG and request.get('feature')=='original_zong_qisha_extra'and request.get('exclude_primary_target')is False:return POJUN,3.6
 if(root==GUAN and request.get('feature')=='original_zong_qisha_guan_area'and request.get('exclude_primary_target')is True
    and _lease(e.state,e.profile,dict(scope=e.scope,now=e.clock()),EMPOWER)):return 'actual',1.
 return None

def additional_row(e,root,leaf):
 if e.profile['id']!=13 or root!=ZONG or leaf!=POJUN or 11413100 not in _forms(e.profile):return None
 from native_wanxiang_missing_source import _current
 return copy.deepcopy(_current(e,POJUN))

def validate_additional(source):
 """AdditionalOwner._live keeps the10s source lease live through Store."""
 e=source.controller
 if e.profile['id']!=13 or source.root not in(ZONG,GUAN):return
 spec=additional_spec(e,source.root,json.loads(source.request))
 if spec is None or spec[1]!=source.multiplier or spec[0]not in('actual',source.coefficient_leaf):
  raise ValueError('Original Zong form/finite actual Guan empowerment source expired')

def gather_center(authority,action):
 from native_career_target_motion import EffectAuthority,_SEAL
 if type(authority)is not EffectAuthority or authority.seal is not _SEAL:return None
 e=authority.controller
 if(e.profile['id']!=13 or e.profile.get('_description_semantics_enabled')is not True or authority.root!=LIUYUN
    or 11411100 not in _forms(e.profile)or action.get('kind')!='target_displacement_request'
    or action.get('mode')!='pull_to_effect_center'or action.get('source_root')!=LIUYUN
    or action.get('feature')!='original_liuyun_qisha_gather'or action.get('policy')!=POLICY
    or action not in authority.actions):return None
 return authority.source.position

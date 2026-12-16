"""移花当前门派描述的实际伤害阶段、前向范围及珑铸事实。"""
from pathlib import Path
from functools import lru_cache
import copy,json,hashlib,math

CAREER=9;SHUYU=20007001;XP=20014001;TAXUE=20004001;TIANDI=20009001;RUMENG=20011001
PREFIX='static/feature_resources/runtime_20261029_082307/skills.json'
SHA='a846fa8b1abc1e578dc83afb69212fad519e3ab218ccd640ba586a3fedeb4c2e'
HERE=Path(__file__).resolve().parent

@lru_cache(maxsize=1)
def numeric_sources():
 raw=(HERE/PREFIX).read_bytes()
 if hashlib.sha256(raw).hexdigest()!=SHA:raise ValueError('移花原始数值来源已改变')
 rows={r['id']:r for r in json.loads(raw)['rows']if r['id']in(20004101,20009201)}
 if rows[20004101]['words'][24:30]!=[2,10,1042771083,1051159691,0,120]or rows[20009201]['words'][24:30]!=[2,40,1048576000,1053609165,0,120]:
  raise ValueError('移花踏雪/天地二段原始数值改变')
 return rows

def facts(owner,e,context):
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=CAREER:return context
 from native_yihua_team_source import facts as team_facts
 out=team_facts(owner,e,context);out['longzhu_roots']=[SHUYU]if SHUYU in e.profile['skills']else[]
 if context['root']==RUMENG and 20009330 in e.profile.get('_knack_deco_groups',())and context.get('target_position'):
  a=out['position'];b=out['target_position'];dx=b[0]-a[0];dy=b[1]-a[1];den=dx*dx+dy*dy;targets=[]
  for enemy in out['hostiles']:
   p=enemy['position'];u=((p[0]-a[0])*dx+(p[1]-a[1])*dy)/den if den else 0
   if p[3]!=a[3]or not 0<=u<=1 or abs(p[2]-a[2])>300:continue
   if math.hypot(p[0]-a[0]-u*dx,p[1]-a[1]-u*dy)>200:continue
   targets.append(dict(enemy,on_actual_path=True,is_boss=enemy['target_is_boss']))
  out.update(path_targets_owner_verified=True,path_targets=targets)
  out['fact_origins']=dict(out['fact_origins'],rumeng_path='LOCAL actual caster-to-selected-target segment400cm width/300cm height;current registered hostiles')
 return out

def adapt(e,plan,context):
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=CAREER:return plan
 from native_career_sequence import _stage
 out=copy.deepcopy(plan);root=out['spell']
 if root==SHUYU:
  from world_mob_targeting import decode_geometry
  adjacent=decode_geometry(e.row(TAXUE)['raw_hex'])
  length=out['stages'][0]['row']['selection']['range'];half_width=adjacent['width']*1.09/2
  reach=math.ceil(math.hypot(length,half_width))
  for stage in out['stages']:
   if stage['row']['selection']['distanceMax']<reach:
    stage['row']['selection']['distanceMax']=reach
    stage['row']['_yihua_rectangle_broad_phase']=dict(reach_cm=reach,policy='LOCAL Shuyu exact rectangle needs diagonal quote reach;final target selection remains exact rectangle')
 if root==XP:
  ids=e.row(XP)['subSkills']['values']
  if ids!=[20014101,20014201,20014301,20014401]:raise ValueError('移花原杀意四阶段已改变')
  out['stages']=[_stage(e,root,sid)for sid in ids]
  out['mode']='xp_sequence'
 for stage in out['stages']:
  row=stage['row'];sid=stage['skill'];source=None
  if root==TAXUE:
   returning=not out['state']['career_semantics']['9']['statuses'].get('taxue')
   if not returning:source=20004101
  elif root==RUMENG and 20009320 in e.profile.get('_knack_deco_groups',())and sid==20011101:
   source=20002001
  elif root==TIANDI:
   active=out['state']['career_semantics']['9']['statuses'].get('tiandi')
   if active and active.get('second_used'):source=20009201
  if source is None:continue
  donor=numeric_sources()[source]if source in(20004101,20009201)else e.row(source)
  row['words'][24:30]=copy.deepcopy(donor['words'][24:30])
  row['_yihua_description_numeric_source']=dict(root=root,skill=source,
   policy='LOCAL current Yihua missing callback numeric projection;Taxue20004101/Tiandi20009201 own captured group;RumengQisha learnedHuasha coefficients with existing2x')
  if root==TIANDI:row['selection'].update(identity=0,cooperatorType=0,method=5,modelType=2,range=500,distanceMax=3000)
 return out

def select_targets(owner,e,packet,context,data):
 phase,row,registry,cast,origin=data;root=phase['root']
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=CAREER:return None
 from native_career_description_selection import _result
 from native_career_target_registry import within,selected
 if root==XP and context.get('story_training_cast') is True:
  radius={20014201:400,20014301:800,20014401:1200}.get(row['id'])
  if radius is None:return None
  selection=row['selection']
  if tuple(selection[k] for k in ('cooperatorType','refPoint','method','modelType','identity','range'))!=(0,0,5,2,0,radius):
   raise ValueError('沧溟九歌原范围阶段已改变')
  return _result(owner,e,packet,context,data,within(registry,origin,radius),origin,
   dict(shape='yushan_xp_round',radius=radius,original_selection=selection.copy()),
   policy='玉山授招按三段原始圆形半径匹配同层实际目标，离线以玩家位置为圆心')
 if root not in (SHUYU,TAXUE,TIANDI):return None
 if root==TAXUE:
  if '_yihua_description_numeric_source'not in row:return _result(owner,e,packet,context,data,(),origin,dict(shape='return_without_attack'))
  anchor=context.get('target');targets=[]
  if anchor:
   target=selected(registry,anchor)
   if(registry.private or cast['generation_map'].get(target.actor)==target.generation)and target.physical[3]==origin[3]and math.dist(target.physical[:3],origin[:3])<=1300:targets=[target]
  return _result(owner,e,packet,context,data,targets,origin,dict(shape='LOCAL_Taxue_described_single',reach=1300),policy='LOCAL described Taxue selected hostile single impact;own original1300cm movement envelope')
 if root==TIANDI:
  if '_yihua_description_numeric_source'not in row:return None
  from native_yihua_team_source import centers as team_centers
  centers=team_centers(owner,e,context,origin)
  targets=[];excluded=[]
  for target in within(registry,origin,3000):
   if not registry.private and cast['generation_map'].get(target.actor)!=target.generation:excluded.append((target.actor,'outside_accepted_generation'));continue
   if any(p[3]==target.physical[3]and math.dist(p[:3],target.physical[:3])<=500 for p in centers):targets.append(target)
  return _result(owner,e,packet,context,data,targets,origin,dict(shape='LOCAL_Tiandi_party_circles',centers=centers,radius=500),excluded,
   policy='LOCAL original own second-stage numeric source;500cm around current source/eligible allied centers;overlap target once')
 from world_mob_targeting import decode_geometry
 adjacent=decode_geometry(e.row(TAXUE)['raw_hex']);length=row['selection']['range'];width=adjacent['width']*1.09
 if adjacent['width']!=400 or length!=1800:raise ValueError('移花原踏雪400cm宽度/漱玉1800cm长度改变')
 half_width=width/2;height=300
 direction=cast['request']['caster_direction'];targets=[];excluded=[]
 for target in within(registry,origin,math.hypot(length,half_width),height_cm=height):
  if not registry.private and cast['generation_map'].get(target.actor)!=target.generation:excluded.append((target.actor,'outside_accepted_generation'));continue
  dx=target.physical[0]-origin[0];dy=target.physical[1]-origin[1]
  front=dx*math.cos(direction)+dy*math.sin(direction);side=-dx*math.sin(direction)+dy*math.cos(direction)
  if not(0<=front<=length and abs(side)<=half_width):excluded.append((target.actor,'outside_LOCAL_ShuYu_front'));continue
  targets.append(target)
 return _result(owner,e,packet,context,data,targets,origin,dict(shape='LOCAL_ShuYu_front_rectangle',length=length,width=width,height=height),excluded,
  policy='LOCAL current ShuYu rectangle;own1800cm length/adjacent originalTaxue400cm width,currentLongzhu1.09;native own width unresolved')


def ground_spec(a,action):
 e=a.controller
 if not(e.profile.get('_description_semantics_enabled')is True and e.profile['id']==CAREER and a.root==TAXUE):return None
 if a.skill!=TAXUE or a.ordinal!=1 or a.behavior!=0 or e.row(TAXUE)['behaviorID']!=0:return None
 from native_career_described_motion import _cast
 p=_cast(a)
 if p is None:return None
 modes={'taxue.forward':'rush_forward','taxue.return7s':'return_anchor'}
 matches=[v for v in p.batch.actions if v.get('kind')=='delegate_mechanic'and v.get('feature')in modes and v.get('source_root')==TAXUE]
 if len(matches)!=1 or action!=dict(matches[0],kind='movement',mode=modes[matches[0]['feature']]):raise ValueError('踏雪必须来自已提交施放的唯一前进/回返请求')
 if e.row(TAXUE)['selection']['range']!=1300:raise ValueError('踏雪原始1300cm距离改变')
 return dict(signed_distance_cm=1300,allow_zero_behavior=True,source_root=TAXUE,
  policy='LOCAL Taxue original1300cm grounded forward/owned30m return path;original row behavior0 with existing ground-owner11061 fallback;native arrival unverified')


def record_phase(commit):
 if commit is None:return
 p=commit.phase;e=p.controller
 if e.profile['id']==9 and p.issued['root']==20006001 and commit.motion is not None:
  e._yihua_guiqu_motion=commit

def incoming(owner,e,context):
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=9:return context
 commit=getattr(e,'_yihua_guiqu_motion',None)
 if commit is None:return context
 p=commit.phase;m=commit.motion;job=m.proposal.job;a=job.authority
 from native_career_motion_owner import _payload,_job_hash,_catalog
 from native_career_mechanic_state import profile_fingerprint
 if(p.owner is not owner or p.controller is not e or e.scope!=p.scope or p.generation!=e.generation
  or profile_fingerprint(e.profile)!=p.profile_sha256 or m.proposal.payload_sha256!=_payload(m.proposal)
  or job.signature!=_job_hash(job)or m.bridge.service.installed.get(m.proposal.token)is not True
  or commit.action.token not in getattr(e,'_career_action_installed',{})):return context
 from native_career_event_read import values
 state,_,_=values(e,context)
 status=(state or{}).get('career_semantics',{}).get('9',{}).get('statuses',{}).get('guiqu_motion')
 if not status or status['motion_token']!=job.action['motion_token']:return context
 spans=[(v['leftTime'],v['leftTime']+v['duration'])for v in _catalog()['rows'][20006001]['events']if v['length']!=0]
 elapsed=context['now']-p.facts['now'];out=dict(context)
 out.update(motion_active=min(v[0]for v in spans)<=elapsed<max(v[1]for v in spans),backstep_motion_token=status['motion_token'])
 out['fact_origins']=dict(context['fact_origins'],motion_active='LOCAL actual committed Guiqu ground motion;original nonzero movement timeline.6667..2.4s;native arrival unverified')
 return out

def whole_cast_guard(e,proposal,context,actions):
 if not(e.profile.get('_description_semantics_enabled')is True and e.profile['id']==9 and proposal['spell']==TIANDI and 20009210 in e.profile.get('_knack_deco_groups',())):return None
 from native_career_cast_bridge import validate_plan
 p=proposal['_career_cast'];validate_plan(e,proposal,p.original_context)
 own=json.loads(p.batch.after_namespace)['9']['statuses'].get('tiandi')
 if not own or own['second_used']:return actions
 from native_career_sequence_immunity import schedule
 context['_career_immunity_schedule']=schedule(e,proposal,p.original_context)
 return [*actions,dict(kind='superarmor_request',source_root=TIANDI,until_sequence_end=True,
  feature='tiandi.wuqu_charge',policy='LOCAL actual accepted Tiandi.8s schedule;native charge bit unobserved')]

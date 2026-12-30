"""雪衣当前描述的真实阶段、范围与后撤免伤；缺失回调明确使用LOCAL。"""
import copy,hashlib,json,math
from functools import lru_cache

WEIMAN=11141022;DASH=11141034;CLEANSE=11141076
MARK='_current_xueyi_description'
POLICY='LOCAL未满三次抽击每0.5秒：现有22动作沿捕获22/24/25数值；不宣称捕获原连线'
WEIMAN_WIDTH=440
WEIMAN_HEIGHT=300


def _rectangle_reach(length,width,height):
 return math.ceil(math.hypot(length,width/2,height))


@lru_cache(maxsize=1)
def sources():
 from native_xueyi_dash_source import SOURCE,SOURCE_SHA
 raw=SOURCE.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA:raise ValueError('雪衣原始数值捕获已变更')
 ids=(11141022,11141024,11141025)
 rows={r['id']:r['words'][24:29]for r in json.loads(raw)['rows']if r['id']in ids}
 expected={11141022:[14,2,1046562734,1066192077,0],11141024:[14,2,1046562734,1066192077,0],11141025:[14,2,1059648963,1082969293,0]}
 if rows!=expected:raise ValueError('雪衣三条原始抽击数值不符')
 return rows


def adapt(e,plan,context):
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=11:return plan
 if plan['spell']==11141037 and 11241024 in e.profile.get('_knack_deco_groups',()):
  statuses=plan['state']['career_semantics']['11']['statuses']
  if 'assist_pojun_reach' in statuses:
   out=copy.deepcopy(plan)
   for stage in out['stages']:stage['row']['selection']['distanceMax']+=900
   return out
 if plan['spell']==11141045 and 11241030 in e.profile.get('_knack_deco_groups',()):
  out=copy.deepcopy(plan)
  for stage in out['stages']:stage['row']['selection']['distanceMax']=10000
  return out
 if plan['spell']==DASH:
  from world_mob_targeting import decode_geometry
  geo=decode_geometry(e.row(DASH)['raw_hex'])
  out=copy.deepcopy(plan)
  for stage in out['stages']:
   stage['row']['selection']['distanceMax']=_rectangle_reach(geo['range'],geo['width'],geo['height'])
  return out
 if plan['spell']!=WEIMAN:return plan
 if len(plan['stages'])!=1 or plan['stages'][0]['skill']!=WEIMAN:raise ValueError('未满当前根动作阶段已变更')
 out=copy.deepcopy(plan);base=out['stages'][0];key=f'{WEIMAN}:{plan["generation"]}:{plan["flow"]}'
 enhanced='weiman_enhanced:'+key in out['state']['career_semantics']['11']['statuses']
 out['stages']=[]
 for n,sid in enumerate((11141022,11141024,11141025),1):
  stage=copy.deepcopy(base);stage.update(delay=0,hold=.5,semantic_ordinal=n,career_minimum_gap=0,
   career_actual_phase_precast_required=n==1,open_routine=0x101,default_routine=0x101)
  row=stage['row'];row['words'][24:29]=list(sources()[sid])
  reach=650+(200 if enhanced and n==3 else 0)
  row['selection'].update(range=reach,distanceMax=_rectangle_reach(reach,WEIMAN_WIDTH,WEIMAN_HEIGHT))
  row[MARK]=dict(policy=POLICY,source_leaf=sid,enhanced=enhanced,last=n==3,
   length=reach,width=WEIMAN_WIDTH,height=WEIMAN_HEIGHT,original_length=650,
   width_policy='LOCAL缺失宽高借同门已捕获缚枯荣400宽/300高；当前珑铸宽度×1.1',
   enhancement_policy='LOCAL强化1.5倍，末击前方长度+200cm；绑定已付费施放，慢轮询不丢失')
  out['stages'].append(stage)
 return out


def facts(owner,e,context,row=None):
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=11:return context
 if context['root']==11141026 and (row or{}).get('_current_jingang_local_source'):
  return dict(context,current_jingang_paid=True)
 if context['root']==DASH and context.get('ordinal'):
  path=_dash_path(owner,e,(context['generation'],DASH,context['flow'],context['ordinal']))
  return dict(context,actual_travel_hit=bool(path and path['issued_motion']))
 if context['root']==11141045 and 11241030 in e.profile.get('_knack_deco_groups',()):
  cast=owner.casts.get((11141045,context['flow']))
  if cast is not None:return dict(context,current_inverse_area_applied=True,current_inverse_area_primary=context.get('target')==cast['request']['selected_target_id'])
 meta=(row or{}).get(MARK)
 if not meta:return context
 out=dict(context);out.update(current_weiman_enhanced=meta['enhanced'],current_weiman_range_applied=True,last_phase=meta['last'])
 return out


def _dash_path(owner,e,key):
 job=getattr(owner,'_entry_motion_jobs',{}).get(key)
 if job is None:return None
 if(job['owner']is not e or job['scope']!=e.scope or e.authorize(job['packet'])is not job['phase']
  or job['phase'].get('done')or job['phase']['generation']!=e.generation):return None
 return job.get('xueyi_ready_path')


def select_targets(owner,e,packet,context,data):
 from native_career_description_selection import _result
 phase,row,registry,cast,origin=data;root=phase['root']
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=11:return None
 if root==11141045 and 11241030 in e.profile.get('_knack_deco_groups',()):
  from native_career_target_registry import selected,within
  from native_career_description_selection import _result
  anchor=selected(registry,cast['request']['selected_target_id']);targets=[]
  if anchor.physical[3]==origin[3]and math.dist(anchor.physical[:3],origin[:3])<=1500:
   targets=[t for t in within(registry,anchor.physical,400)if registry.private or cast['generation_map'].get(t.actor)==t.generation]
  return _result(owner,e,packet,context,data,targets,anchor.physical,dict(shape='LOCAL_inverse_target_round',radius=400),
   policy='LOCAL逆骨七杀以非玩家为中心400cm，主目标基础1份加额外3份，附近目标额外3份；由妹妹命中')
 if root==WEIMAN:
  meta=row[MARK];length=meta['length'];width=meta['width'];height=meta['height'];policy=meta['policy']+';'+meta['width_policy']
 elif root==DASH:
  from world_mob_targeting import decode_geometry
  geo=decode_geometry(e.row(DASH)['raw_hex']);length=geo['range'];width=geo['width'];height=geo['height']
  policy='LOCAL缚枯荣按同次已付费前冲1700cm/400宽/300高地形路径选敌；破军每额外目标增伤10%、最多50%；缺原碰撞回调'
  path=_dash_path(owner,e,(phase['generation'],root,phase['flow'],phase['ordinal']))
  if not path or not path['issued_motion']:
   return _result(owner,e,packet,context,data,[],origin,dict(shape='current_xueyi_front_rectangle',length=length,width=width,height=height),policy=policy+';地形未通过无命中')
 else:return None
 from native_career_target_registry import within,in_horizontal_rectangle
 from native_career_description_selection import _result
 direction=cast['request']['caster_direction'];targets=[];excluded=[]
 if root==DASH:origin=(*path['origin'][:3],origin[3]);direction=path['direction']
 for t in within(registry,origin,math.hypot(length,width/2),height_cm=height):
  if not registry.private and cast['generation_map'].get(t.actor)!=t.generation:
   excluded.append((t.actor,'not_in_accepted_generation_lock'));continue
  if not in_horizontal_rectangle(origin,t.physical,direction,length,width):
   excluded.append((t.actor,'outside_current_xueyi_rectangle'));continue
  targets.append(t)
 return _result(owner,e,packet,context,data,targets,origin,dict(shape='current_xueyi_front_rectangle',length=length,width=width,height=height),excluded,policy=policy)


def whole_cast_guard(e,proposal,context,actions):
 if not(e.profile.get('_description_semantics_enabled')is True and e.profile['id']==11 and proposal['spell']==WEIMAN):return None
 from native_career_cast_bridge import validate_plan
 from native_career_sequence_immunity import schedule
 p=proposal['_career_cast'];validate_plan(e,proposal,p.original_context)
 context['_career_immunity_schedule']=schedule(e,proposal,p.original_context)
 return [*actions,dict(kind='superarmor_request',source_root=WEIMAN,until_sequence_end=True,
  feature='weiman.actual_channel',policy='LOCAL实际已付费三抽击1.5秒引导免控，结束/新施法失效；原生霸体显示未验')]


def record_phase(commit):
 if commit is None:return
 p=commit.phase;e=p.controller
 if e.profile['id']==11 and p.issued['root']==CLEANSE and commit.motion is not None:
  e._xueyi_cleanse_motion=commit


def incoming(owner,e,context):
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=11:return context
 commit=getattr(e,'_xueyi_cleanse_motion',None)
 if commit is None:return context
 p=commit.phase;m=commit.motion;job=m.proposal.job
 from native_career_motion_owner import _payload,_job_hash
 from native_career_mechanic_state import profile_fingerprint
 if(p.owner is not owner or p.controller is not e or e.scope!=p.scope or p.generation!=e.generation
  or profile_fingerprint(e.profile)!=p.profile_sha256 or m.proposal.payload_sha256!=_payload(m.proposal)
  or job.signature!=_job_hash(job)or m.bridge.service.installed.get(m.proposal.token)is not True
  or commit.action.token not in getattr(e,'_career_action_installed',{})):return context
 token=job.action['motion_token']
 out=dict(context);out.update(motion_active=p.facts['now']<=context['now']<p.facts['now']+1.7,
  backstep_motion_token=token,current_cleanse_motion_token=token)
 out['fact_origins']=dict(context['fact_origins'],motion_active='LOCAL已提交900cm合并后撤，免伤时长沿原两段移动时长1.2+.5=1.7秒；不含原组间等待，不称原生到达')
 return out

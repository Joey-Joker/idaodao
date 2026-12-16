"""天地醉心真实队伍来源；接收者自己的命中/周期事务消费。"""
import copy,math
from native_career_mechanic_state import profile_fingerprint

ROOT=20009001
POLICY='LOCAL actual paid Tiandi/connected party2500cm;linear0..70percent20s;named buff strongest once;second armor 2s, Pojun 3s with ally within 2500cm at recast'

def peers(owner,e,context,position):
 from native_tianxiang_team_source import peers as actual_peers
 return actual_peers(owner,e,tuple(context['scope']),position,context=context)

def facts(owner,e,context):
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=9:return context
 out=dict(context);position=context['position'];rows=copy.deepcopy(context['team'])
 for p in peers(owner,e,context,position):
  rows.append(dict(actor=p['scope'][0],scope=tuple(context['scope']),peer_scope=tuple(p['scope']),
   lease_token=p['lease_token'],generation=p['generation'],hp=tuple(p['hp']),position=tuple(p['position']),
   team_verified=True,is_party=True,is_team_member=True,alive=p['hp'][0]>0))
 out['team']=rows;return out

def centers(owner,e,context,origin):
 status=e.state['career_semantics']['9']['statuses']['tiandi'];allies=set(status['allies'])
 return [origin,*[p['position']for p in peers(owner,e,context,origin)if p['hp'][0]>0 and p['scope'][0]in allies and math.dist(p['position'][:3],origin[:3])<=2500]]

def publish(c,e,value):
 scope=value['scope'];own=(e.state or{}).get('career_semantics',{}).get('9',{})
 if e.scope!=scope or tuple(own.get('scope',()))!=scope or own.get('profile_sha')!=profile_fingerprint(e.profile):return value
 now=e.clock()
 from native_career_tick_owner import _owner
 owner=_owner(e)
 if owner is None or owner.c is not c or not owner.active():return value
 from native_yihua_fusion import QISHA,selected as fusion_selected
 for tag in('tiandi','tiandi_team_armor','zuidi'):
  s=own['statuses'].get(tag)
  expected=QISHA if tag=='zuidi'else ROOT
  if tag=='zuidi'and fusion_selected(e.profile)!=expected:continue
  if not s or s['until']<=now or s['source']!=expected:continue
  root,generation,flow=map(int,s['cast_key'].split(':'));cast=owner.casts.get((root,flow))
  if(root!=expected or not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)or cast.get('entry_generation')!=generation):continue
  actual=cast['entry_scope']
  if(actual['actor'],actual['map_id'],actual['scene'],actual['instance'])!=scope:continue
  from native_yihua_fusion import POLICY as FUSION_POLICY
  value['sources'].append(dict(root=root,key=s['cast_key'],position=value['position'],radius=2500,
   created=s['start'],until=s['until'],allies=tuple(s['allies']),armor_until=s['until']if tag=='tiandi_team_armor'else 0,variant=tag,policy=FUSION_POLICY if tag=='zuidi'else POLICY))
 return value

def sources(owner,e,context):
 from native_career_team_effects import _sources
 from native_yihua_fusion import QISHA
 return tuple(s for root in(ROOT,QISHA)for s in _sources(owner,e,context,root)if e.actor in s['allies'])

def crit_value(source,now):
 from native_yihua_fusion import layers
 return layers(source['created'],now)/10 if source['variant']=='zuidi'else .7*min(1,max(0,(now-source['created'])/20))

def damage_values(owner,e,facts,values,state):
 from native_yihua_fusion import damage_stamp
 facts['yihua_own_fusion_damage']=damage_stamp(e,state,facts['now'])
 current=tuple(s for s in sources(owner,e,facts)if s['variant']in('tiandi','zuidi'))
 if not current:return values
 facts['yihua_team_damage_sources']=current;out=dict(values);now=facts['now']
 own=state.get('career_semantics',{}).get('9',{}).get('statuses',{}).get('tiandi')if e.profile['id']==9 else None
 existing=.7*min(1,max(0,(now-own['start'])/20))if own and now<own['until']else 0
 fused=facts['yihua_own_fusion_damage']
 existing=max(existing,fused[2]/10 if fused else 0)
 strongest=max(crit_value(s,now)for s in current)
 out['crit_damage_add']=out.get('crit_damage_add',0)+max(0,strongest-existing)
 return out

def validate_damage(owner,e,facts):
 from native_yihua_fusion import damage_stamp
 if 'yihua_own_fusion_damage'in facts and damage_stamp(e,e.state,e.clock())!=facts['yihua_own_fusion_damage']:
  raise ValueError('醉笛自身来源或层数在伤害提交前改变')
 promised=facts.get('yihua_team_damage_sources')
 if promised is not None:
  actual=tuple(s for s in sources(owner,e,dict(facts,now=e.clock()))if s['variant']in('tiandi','zuidi'))
  if actual!=promised or any(s['variant']=='zuidi'and crit_value(s,e.clock())!=crit_value(s,facts['now'])for s in promised):
   raise ValueError('天地醉心队友来源或醉笛层数在伤害提交前改变')

def tick(owner,e,context,state):
 current=tuple(s for s in sources(owner,e,context)if context['now']<s['armor_until'])
 if not current and not any(tag.startswith('yihua-team-armor:')for tag in state.get('status',{}).get('career_effect_leases',{})):return state
 out=copy.deepcopy(state);leases=out.setdefault('status',{}).setdefault('career_effect_leases',{})
 for tag in list(leases):
  if tag.startswith('yihua-team-armor:'):del leases[tag]
 for s in current:
  tag='yihua-team-armor:'+str(s['actor'])+':'+s['key']
  leases[tag]=dict(target=e.actor,until=s['armor_until'],source=ROOT,scope=tuple(context['scope']),
   modifiers=dict(immune_control=1),kind='superarmor',policy=POLICY)
 context['yihua_team_tick_sources']=current
 return out

def validate_tick(owner,e,context,actual):
 promised=context.get('yihua_team_tick_sources',())
 current=tuple(s for s in sources(owner,e,actual)if actual['now']<s['armor_until'])
 if current!=promised:raise ValueError('天地醉心队友霸体来源在周期提交前改变')

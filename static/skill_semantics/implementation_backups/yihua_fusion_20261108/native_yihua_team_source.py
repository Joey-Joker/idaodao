"""天地醉心真实队伍来源；接收者自己的命中/周期事务消费。"""
import copy,math
from native_career_mechanic_state import profile_fingerprint

ROOT=20009001
POLICY='LOCAL actual paid Tiandi/connected party2500cm;linear0..70percent20s;named buff strongest once;second armor2/5s'

def peers(owner,e,context,position):
 from native_tianxiang_team_source import peers as actual_peers
 return actual_peers(owner,e,tuple(context['scope']),position)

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
 for tag in('tiandi','tiandi_team_armor'):
  s=own['statuses'].get(tag)
  if not s or s['until']<=now or s['source']!=ROOT:continue
  root,generation,flow=map(int,s['cast_key'].split(':'));cast=owner.casts.get((root,flow))
  if(root!=ROOT or not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)or cast.get('entry_generation')!=generation):continue
  actual=cast['entry_scope']
  if(actual['actor'],actual['map_id'],actual['scene'],actual['instance'])!=scope:continue
  value['sources'].append(dict(root=ROOT,key=s['cast_key'],position=value['position'],radius=2500,
   created=s['start'],until=s['until'],allies=tuple(s['allies']),armor_until=s['until']if tag=='tiandi_team_armor'else 0,variant=tag,policy=POLICY))
 return value

def sources(owner,e,context):
 from native_career_team_effects import _sources
 return tuple(s for s in _sources(owner,e,context,ROOT)if e.actor in s['allies'])

def damage_values(owner,e,facts,values,state):
 current=tuple(s for s in sources(owner,e,facts)if s['variant']=='tiandi')
 if not current:return values
 facts['yihua_team_damage_sources']=current;out=dict(values);now=facts['now']
 own=state.get('career_semantics',{}).get('9',{}).get('statuses',{}).get('tiandi')if e.profile['id']==9 else None
 existing=.7*min(1,max(0,(now-own['start'])/20))if own and now<own['until']else 0
 strongest=max(.7*min(1,max(0,(now-s['created'])/20))for s in current)
 out['crit_damage_add']=out.get('crit_damage_add',0)+max(0,strongest-existing)
 return out

def validate_damage(owner,e,facts):
 promised=facts.get('yihua_team_damage_sources')
 if promised is not None and tuple(s for s in sources(owner,e,dict(facts,now=e.clock()))if s['variant']=='tiandi')!=promised:raise ValueError('天地醉心队友来源在伤害提交前改变')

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

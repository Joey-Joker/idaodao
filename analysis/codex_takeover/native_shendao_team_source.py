"""真实神刀队伍会伤来源；发布者不写队友状态，收益并入接收者原命中事务。"""
from native_career_mechanic_state import profile_fingerprint

ROOTS={19030001:'canghai',19300001:'canghai'}
POLICY='LOCAL connected same-party2000cm;Canghai15s;10percent effect once across peers'

def publish(c,e,value):
 scope=value['scope'];own=(e.state or{}).get('career_semantics',{}).get('8',{})
 if e.scope!=scope or tuple(own.get('scope',()))!=scope or own.get('profile')!=profile_fingerprint(e.profile):return value
 from native_career_tick_owner import _owner
 owner=_owner(e)
 if owner is None or owner.c is not c or not owner.active():return value
 for root,tag in ROOTS.items():
  s=own['statuses'].get(tag)
  if not s or s['until']<=e.clock()or s['source']!=root:continue
  cast=owner.casts.get((root,s['flow']))
  if(not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)
   or cast.get('entry_generation')!=s['generation']):continue
  actual=cast['entry_scope']
  if(actual['actor'],actual['map_id'],actual['scene'],actual['instance'])!=scope:continue
  value['sources'].append(dict(root=root,key=f'{root}:{s["generation"]}:{s["flow"]}',position=value['position'],
   radius=2000,created=s['started'],until=s['until'],policy=POLICY))
 return value

def sources(owner,e,context):
 from native_career_team_effects import _sources
 return tuple(s for root in ROOTS for s in _sources(owner,e,context,root))

def damage_values(owner,e,facts,values,state):
 current=sources(owner,e,facts)
 if not current:return values
 facts['shendao_team_damage_sources']=current;out=dict(values)
 own=state.get('career_semantics',{}).get('8',{}).get('statuses',{})if e.profile['id']==8 else{}
 status=own.get('canghai')
 if not status or facts['now']>=status['until']:
  out['crit_damage_add']=out.get('crit_damage_add',0)+.1
 return out

def validate_damage(owner,e,facts):
 promised=facts.get('shendao_team_damage_sources')
 if promised is not None and sources(owner,e,dict(facts,now=e.clock()))!=promised:
  raise ValueError('神刀队友会伤来源在本次命中提交前改变')

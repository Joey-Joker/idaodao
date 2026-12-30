"""Current Jianghu second-form utility contact,without invented HP damage.

Original four prefixes have no HP coefficients. Reuse the existing LOCAL
control-style utility contact in the original cast direction (LOCAL 500cm);
Pojun counts each contacted NPC. Each target receives the existing 50 Dingli effect.
No original attack roll,native spray radius or recovered callback is claimed.
"""
from native_career_mechanic_state import profile_fingerprint

DRUNK_FEATURE='gaibang.spray_drunk'
DRUNK_POLICY='LOCAL Jianghu actual spray contact marks target drunk for its same local 3s hit-reduction lease;original enemy Buff/callback unavailable'


def facts(owner,e,context):
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=3 or context.get('root')!=13108001:return context
 from native_career_event_read import values
 from native_career_target_registry import bind,selected
 from native_career_effects import POLICY as EFFECT_POLICY
 state,now,scope=values(e,context);actor=context.get('target')
 target=selected(bind(owner,e,context),actor)if actor else None
 lease=(state or{}).get('status',{}).get('career_effect_leases',{}).get(f'{actor}:13112001:{DRUNK_FEATURE}')
 active=bool(target and lease and lease['target']==actor and lease['generation']==target.generation
  and tuple(lease['scope'])==scope and lease['source']==13112001 and now<lease['until']
  and lease['kind']=='stats'and lease['policy']==EFFECT_POLICY)
 out=dict(context,target_drunk=active);out['fact_origins']=dict(context.get('fact_origins',{}),target_drunk=DRUNK_POLICY)
 return out

def contacts(p,primary):
 e=p.controller;phase=p.issued
 if(e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=3
    or phase['root']!=13112001 or phase['kind']!='default'or phase['skill']!=13112001
    or primary and primary.get('damage',0)>0):return ()
 from native_career_phase_bridge import Phase,_SEAL
 if type(p)is not Phase or p.seal is not _SEAL or e.generation!=phase['generation']:raise ValueError('Actual Jianghu utility DEFAULT required')
 rows=[raw for raw,current in e.issued.items()if current is phase and e.authorize(raw)is phase]
 if len(rows)!=1 or phase.get('done'):raise ValueError('One current original Jianghu DEFAULT required')
 root=13112001;key=f'cast:{root}:{phase["flow"]}:{phase["generation"]}'
 status=p.builder.state.get('career_semantics',{}).get('3',{}).get('statuses',{}).get(key)
 if not status or status.get('branch')!='spray'or e.clock()>=status['until']:return ()
 cast=p.owner.casts.get((root,phase['flow']))
 if(not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)
    or cast.get('entry_generation')!=phase['generation']or p.profile_sha256!=profile_fingerprint(e.profile)):
  raise ValueError('Actual paid Jianghu second-input source required')
 from native_career_target_registry import Target,bind,selected,within,in_front_half_circle
 from native_longshou_party import SharedNpcTarget
 registry=bind(p.owner,e,p.facts);position=p.facts['position'];direction=cast['request']['caster_direction']
 if 13112300 in e.profile.get('_knack_deco_groups',()):
  candidates=within(registry,position,500)
 else:
  actor=p.facts.get('target')
  candidates=(selected(registry,actor),) if actor else ()
 return tuple(t.actor for t in candidates if type(t) in (Target,SharedNpcTarget) and (registry.private or cast['generation_map'].get(t.actor)==t.generation)
              and in_front_half_circle(position,t.physical,direction,500))


def publish_qisha(e,value):
 from native_career_mechanic_state import selected_knack
 own=(e.state or {}).get('career_semantics',{}).get('3',{})
 if e.scope!=value['scope'] or tuple(own.get('scope',()))!=value['scope']:return value
 wine=own['statuses'].get('jianghu_wine')
 if (not wine or e.clock()>=wine['until'] or own['profile']!=profile_fingerprint(e.profile)
     or not selected_knack(e.profile,13112200)):return value
 value['sources'].append(dict(root=13112001,key=f"{wine['source']}:{wine['generation']}:{wine['flow']}",
     position=value['position'],radius=3000,created=wine['until']-80,until=wine['until'],
     policy='LOCAL 同场景同层队伍范围沿用30米，同名增益取最高'))
 return value


def team_damage(owner,e,facts,values,state):
 if facts.get('target_is_player') is not False:return values
 own=state.get('career_semantics',{}).get('3',{})
 wine=own.get('statuses',{}).get('jianghu_wine')
 if (e.profile['id']==3 and 13112200 in e.profile.get('_knack_deco_groups',())
     and wine and facts['now']<wine['until']):return values
 from native_career_team_effects import _sources
 sources=_sources(owner,e,facts,13112001)
 if not sources:return values
 facts['jianghu_team_sources']=sources
 return dict(values,damage_multiplier=values.get('damage_multiplier',1)*1.06)


def validate_team_damage(owner,e,facts):
 promised=facts.get('jianghu_team_sources')
 if promised is None:return
 from native_career_team_effects import _sources
 if promised!=_sources(owner,e,dict(facts,now=e.clock()),13112001):
  raise ValueError('江湖醉队友来源在命中提交前已改变')

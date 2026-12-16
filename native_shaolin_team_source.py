"""无生法忍真实队友来源：读Registry，所有收益写接收者自身事务。

LOCAL 共享10秒状态：外攻/速度20%，七杀对NPC30%，破军外攻再10%。
同类多来源取一次；禅意每秒4点与一次伏魔强化仅对真实少林队友生效。
原队伍选区3000cm，离队/离场/来源过期即时失去资格，不补历史tick。
"""
import copy,math
from native_career_mechanic_state import profile_fingerprint

ROOT=11013002
POLICY='LOCAL current Wusheng real party10s/3000cm;shared base20percent;QishaNPC30percent/Pojunexternal10percent;no same-kind stacking'


def publish(c,e,value):
 scope=value['scope'];own=(e.state or{}).get('career_semantics',{}).get('6',{})
 if e.scope!=scope or tuple(own.get('scope',()))!=scope:return value
 s=own['statuses'].get('wusheng');now=e.clock()
 if(not s or s['until']<=now or not(s['qisha']or s['pojun'])
    or s.get('profile')!=profile_fingerprint(e.profile)):return value
 from native_career_tick_owner import _owner
 owner=_owner(e)
 if owner is None or owner.c is not c or not owner.active():return value
 form=11013012 if s['qisha']else 11013011
 if form not in e.profile.get('_knack_deco_groups',())or form not in e.profile.get('deco_ids',()):return value
 cast=owner.casts.get((ROOT,s['flow']))
 if(not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)
    or cast.get('entry_generation')!=s['generation']):return value
 actual=cast['entry_scope']
 if(actual['actor'],actual['map_id'],actual['scene'],actual['instance'])!=scope:return value
 value['sources'].append(dict(root=ROOT,key=f'{ROOT}:{s["generation"]}:{s["flow"]}',position=value['position'],
  radius=3000,created=cast['created'],until=s['until'],qisha=s['qisha'],pojun=s['pojun'],policy=POLICY))
 return value


def sources(owner,e,context):
 from native_career_team_effects import _sources
 return _sources(owner,e,context,ROOT)


def own_status(e,state,now):
 s=state.get('career_semantics',{}).get('6',{}).get('statuses',{}).get('wusheng')if e.profile['id']==6 else None
 return s if s and now<s['until']else None


def cast_facts(owner,e,context):
 if e.profile['id']!=6 or context['root']!=11009001:return context
 out=dict(context);current=sources(owner,e,context)
 out['shaolin_team_empower_sources']=[dict(lease=s['lease_token'],cast=s['key'],scope=list(context['scope']))for s in current]
 return out


def damage_values(owner,e,facts,values,state):
 current=sources(owner,e,facts)
 if not current:return values
 facts['shaolin_team_damage_sources']=current;out=dict(values);own=own_status(e,state,facts['now'])
 if not own:out['external_attack_multiplier']=out.get('external_attack_multiplier',1)*1.2
 if any(s['pojun']for s in current)and not(own and own['pojun']):
  out['external_attack_multiplier']=out.get('external_attack_multiplier',1)*1.1
 if(facts.get('target_is_player')is False and any(s['qisha']for s in current)and not(own and own['qisha'])):
  out['damage_multiplier']=out.get('damage_multiplier',1)*1.3
 return out


def validate_damage(owner,e,facts):
 promised=facts.get('shaolin_team_damage_sources')
 if promised is None:return
 if sources(owner,e,dict(facts,now=e.clock()))!=promised:raise ValueError('无生队友来源在本次命中提交前改变')


def tick(owner,e,facts,state,changes):
 if e.profile['id']!=6:return state,{}
 current=sources(owner,e,facts)
 out=copy.deepcopy(state);receipts=out['status'].setdefault('shaolin_team_receipts',[])
 own=own_status(e,out,facts['now']);statuses=out['career_semantics']['6']['statuses']
 mark=statuses.get('luohan_empower');keys=[dict(lease=s['lease_token'],cast=s['key'],scope=list(facts['scope']))for s in current]
 if mark and mark.get('team_source') and mark['team_source']not in keys:statuses.pop('luohan_empower')
 if not current:return out,{}
 eligible=[];pair=tuple(changes.get(9,facts['powers'][9]));value,maximum=pair
 for s in current:
  key=(s['lease_token'],s['key'],tuple(facts['scope']));grant=('empower',key)
  if grant not in receipts:
   receipts.append(grant)
   statuses['luohan_empower']=dict(source=ROOT,until=s['until'],
    team_source=dict(lease=s['lease_token'],cast=s['key'],scope=list(facts['scope'])))
  n=math.floor(facts['now']-s['created']);receipt=('zen',key,n)
  if n>=1 and receipt not in receipts:
   receipts.append(receipt);eligible.append(s)
 if eligible and not own:value=min(maximum,value+4)
 out['status']['shaolin_team_receipts']=receipts[-512:]
 facts['shaolin_team_tick_sources']=current
 return out,({9:(value,maximum)}if value!=pair[0]else{})


def validate_tick(owner,e,facts,actual):
 promised=facts.get('shaolin_team_tick_sources')
 if promised is not None and sources(owner,e,actual)!=promised:raise ValueError('无生队友来源在接收者回复提交前改变')


def speed_sources(owner,e,state,context):
 if owner.store.state.powers[0][0]<=0 or own_status(e,state,context.get('now',e.clock())):return ()
 return sources(owner,e,dict(context,now=context.get('now',e.clock())))

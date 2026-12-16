"""飞鸿陌雾真实队友来源；接收者施法/受击沿自己的Store事务。"""
import copy
from native_career_mechanic_state import profile_fingerprint

ROOT=11128001
POLICY='LOCAL陌雾同层3000cm动态队伍来源；七杀20秒对非玩家伤害20%；破军8秒不可受他人攻击，接收者成功施法退出；不猜原Buff'
KEY='conglong_team_mowu_consumed'
QISHA_DAMAGE=1.2


def publish(c,e,value):
 scope=value['scope'];own=(e.state or{}).get('career_semantics',{}).get('10',{})
 if e.scope!=scope or tuple(own.get('scope',()))!=scope:return value
 s=own['statuses'].get('mowu_party');now=e.clock()
 if not s or s['until']<=now or s['profile']!=profile_fingerprint(e.profile):return value
 group=11111044 if s['variant']=='qisha'else 11111043
 from native_knack_effects import expand_groups
 if group not in e.profile.get('_knack_deco_groups',())or not set(expand_groups([group]))<=set(e.profile['deco_ids']):return value
 from native_career_tick_owner import _owner
 owner=_owner(e)
 if owner is None or owner.c is not c or not owner.active():return value
 cast=owner.casts.get((ROOT,s['flow']))
 if(not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)
    or cast.get('entry_generation')!=s['generation']):return value
 actual=cast['entry_scope']
 if(actual['actor'],actual['map_id'],actual['scene'],actual['instance'])!=scope:return value
 value['sources'].append(dict(root=ROOT,key=f'{ROOT}:{s["generation"]}:{s["flow"]}',position=value['position'],
  radius=3000,created=cast['created'],until=s['until'],variant=s['variant'],policy=POLICY))
 return value


def receipt(s,scope):return dict(lease=s['lease_token'],cast=s['key'],scope=list(scope))


def sources(owner,e,context,variant,state=None):
 from native_career_team_effects import _sources
 consumed=((e.state or{})if state is None else state).get('status',{}).get(KEY,[])
 return tuple(s for s in _sources(owner,e,context,ROOT)if s['variant']==variant
  and(variant!='pojun'or receipt(s,context['scope'])not in consumed))


def cast_state(owner,e,state,context):
 current=sources(owner,e,context,'pojun',state)
 if not current:return state
 out=copy.deepcopy(state);rows=out['status'].setdefault(KEY,[])
 rows.extend(receipt(s,context['scope'])for s in current)
 out['status'][KEY]=rows[-128:];return out


def incoming(owner,e,context):
 out=dict(context);current=sources(owner,e,context,'pojun')
 out['conglong_team_mowu_sources']=current
 return out


def damage_values(owner,e,facts,values,state):
 if facts.get('target_is_player')is not False:return values
 own=state.get('career_semantics',{}).get('10',{}).get('statuses',{}).get('mowu_qisha')if e.profile['id']==10 else None
 if own and facts['now']<own['until']:return values
 current=sources(owner,e,facts,'qisha',state)
 if not current:return values
 facts['conglong_team_damage_sources']=current
 out=dict(values);out['damage_multiplier']=out.get('damage_multiplier',1)*QISHA_DAMAGE;return out


def validate_damage(owner,e,facts):
 promised=facts.get('conglong_team_damage_sources')
 if promised is not None and sources(owner,e,dict(facts,now=e.clock()),'qisha')!=promised:
  raise ValueError('从龙陌雾队友来源在伤害提交前改变')


def pvp_qisha_sources(relation):
 """七杀长提示仅增加非玩家伤害；真人报价不领取此来源。"""
 return ()

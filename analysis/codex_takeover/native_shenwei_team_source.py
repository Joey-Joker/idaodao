"""龙罡队伍调息与禁伤；来源由本人发布，收益在接收者原事务提交。"""
from native_career_mechanic_state import profile_fingerprint
from native_shenwei_fusion import QISHA,POJUN,TEAM

POLICY=('LOCAL 龙罡取原七杀选择范围5000cm，同队同地图实例物理层、活体新鲜来源；'
    '同名20%调息不叠加，包含自身并与自身40%相乘；仅当前门派主动伤害阶段，'
    '排除融合根、杀意、被动、纯辅助和通用武学；原文绝大部分的完整排除表未恢复')


def _own(owner,e,context):
    if e.profile['id']!=2:return None
    scope=tuple(context['scope']);own=(e.state or{}).get('career_semantics',{}).get('2',{})
    status=own.get('statuses',{}).get(TEAM)
    if(not status or not context['now']<status['until']or status['source']not in(QISHA,POJUN)
        or status['source']not in e.profile['skills']or e.scope!=scope or tuple(own['scope'])!=scope
        or own['profile_sha']!=profile_fingerprint(e.profile)):return None
    root=status['source'];cast=owner.casts.get((root,status['flow']))
    if(not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)
        or cast.get('entry_generation')!=status['generation']):return None
    actual=cast['entry_scope']
    if(actual['actor'],actual['map_id'],actual['scene'],actual['instance'])!=scope:return None
    return dict(root=root,key=f'{root}:{status["generation"]}:{status["flow"]}',
        position=tuple(context['position']),radius=5000,created=status['created'],until=status['until'],policy=POLICY)


def publish(c,e,value):
    from native_career_tick_owner import _owner
    owner=_owner(e)
    if owner is None or owner.c is not c or not owner.active():return value
    source=_own(owner,e,dict(value,now=e.clock()))
    if source:value['sources'].append(source)
    return value


def sources(owner,e,context):
    from native_career_team_effects import _sources
    peers=(*_sources(owner,e,context,QISHA),*_sources(owner,e,context,POJUN));own=_own(owner,e,context)
    return (*peers,*((dict(own,actor=e.actor,scope=tuple(context['scope'])),)if own else()))


def cooldown_factor(owner,e,plan,context):
    from native_entry_skills import damaging
    meta=e.data['entries'][plan['spell']]
    if(not meta.get('original_principal')or meta.get('xp')
        or not any(damaging(s['row'])and not s['row'].get('_career_current_support_root')for s in plan['stages'])):return 1.
    current=sources(owner,e,context)
    if not current:return 1.
    context['longgang_team_cooldown_sources']=current
    return .8


def validate_cast(owner,e,context,actual):
    promised=context.get('longgang_team_cooldown_sources')
    if promised is not None and sources(owner,e,dict(actual,now=e.clock()))!=promised:
        raise ValueError('龙罡队伍调息来源在本次付款前改变')


def damage_values(owner,e,facts,values):
    current=tuple(source for source in sources(owner,e,facts)if source['root']==QISHA)
    if not current:return values
    facts['longgang_team_damage_sources']=current
    if facts.get('target_is_player')is True:return dict(values,damage_multiplier=0)
    return values


def validate_damage(owner,e,facts):
    promised=facts.get('longgang_team_damage_sources')
    if promised is not None and tuple(source for source in sources(owner,e,dict(facts,now=e.clock()))if source['root']==QISHA)!=promised:
        raise ValueError('龙罡队伍伤害来源在本次命中提交前改变')

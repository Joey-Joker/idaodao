"""真实同服队友阵法；来源只在其socket线程发布，收益并入接收者事务。

LOCAL 共处规则：同一Registry、已确认同队、同地图/实例与物理层。
各客户端scene token是本连接生命周期，不能要求两人的随机token相等。
离渊沿用4秒/400cm。守中破军按原18109621选取团队成员，蓄力期每秒恢复10%最大定力，缺席不补发。
"""
import copy,math
from native_career_mechanic_state import profile_fingerprint
from native_career_target_registry import inside_radius
from native_raid_team import RaidTeam

POLICY='LOCAL Liyuan400cm/4s same subteam; Shouzhong original 18109621 team round radius800cm/height300cm, LOCAL10percent/1s'
FRESH_SECONDS=1.
SHOUZHONG_DINGLI_RADIUS=800
SHOUZHONG_DINGLI_HEIGHT=300


def shouzhong_dingli_inside(center,position):
    # Original 18109701 (self) and 18109621 (raid members) share these dimensions.
    return inside_radius(center,position,SHOUZHONG_DINGLI_RADIUS,height_cm=SHOUZHONG_DINGLI_HEIGHT)


def snapshot(c,terrain):
    if not c.scene_ready or c.role is None or len(c.active)<3:return None
    e=c.active[0].entry_skills
    if e is None or e.profile.get('_description_semantics_enabled')is not True:return None
    hp=tuple(c.active[2].store.state.powers[0])
    loc=c.travel.location;sample=terrain.player_sample(c.npcs.scene,e.actor,loc['map_id'])if terrain is not None else None
    if sample is None:return None
    position=(*sample['physical_position'][:3],sample['position'][3])
    instance=c.instances.context;scope=(e.actor,loc['map_id'],c.npcs.scene,instance['id']if instance else 0)
    value=dict(scope=scope,position=position,hp=hp,generation=id(e),sources=[])
    from native_shenbing_dabei import publish as dabei_publish
    value=dabei_publish(c,e,value)
    from native_career_image_team import publish as image_team_publish
    value=image_team_publish(c,e,value)
    from native_career_image_transfer import publish as image_transfer_publish
    value=image_transfer_publish(c,e,value)
    from native_career_image_periodic import publish as image_periodic_publish
    value=image_periodic_publish(c,e,value)
    from native_xueyi_autonomous_image import publish as autonomous_image_publish
    value=autonomous_image_publish(c,e,value)
    from native_tangmen_owned_image import publish as tangmen_owned_image_publish
    value=tangmen_owned_image_publish(c,e,value)
    from native_tianxiang_team_source import publish as tianxiang_team_publish
    value=tianxiang_team_publish(c,e,value)
    from native_wanxiang_team_source import publish as wanxiang_team_publish
    value=wanxiang_team_publish(c,e,value)
    if hp[0]<=0:return value
    if e.profile['id']==2:
        from native_shenwei_team_source import publish
        return publish(c,e,value)
    if e.profile['id']==3:
        from native_gaibang_jianghu import publish_qisha
        return publish_qisha(e,value)
    if e.profile['id']==10:
        from native_conglong_team_source import publish
        return publish(c,e,value)
    if e.profile['id']==6:
        from native_shaolin_team_source import publish
        return publish(c,e,value)
    if e.profile['id']==8:
        from native_shendao_team_source import publish
        return publish(c,e,value)
    if e.profile['id']==9:
        from native_yihua_team_source import publish
        return publish(c,e,value)
    if e.profile['id']!=0 or e.scope is None:return value
    from native_career_tick_owner import _owner
    owner=_owner(e)
    if owner is None or owner.c is not c or not owner.active():return value
    # 世界武功以实例 0 持有原施放，队伍发布保留实际活动实例以隔离不同活动。
    cast_scope=(*scope[:3],0)if owner is getattr(c,'world_mobs',None)else scope
    if e.scope!=cast_scope:return value
    own=e.state.get('career_semantics',{}).get('0',{})
    if not any(name in own.get('statuses',{})for name in('liyuan_area','shouzhong_array')):return value
    if tuple(own.get('scope',()))!=cast_scope or own.get('profile_sha')!=profile_fingerprint(e.profile):return value
    now=e.clock()
    for name,root in (('liyuan_area',18106001),('shouzhong_array',18109501)):
        area=own['statuses'].get(name)
        if not area or area['until']<=now or area['source']!=root or root not in e.profile['skills']:continue
        if root==18109501:
            if(18109701 not in e.profile.get('_knack_deco_groups',())or 18109701 not in e.profile.get('deco_ids',())
                or now>=area['ready_at']):continue
        key=area['cast_key'];source,generation,flow=map(int,key.split(':'));cast=owner.casts.get((root,flow))
        if(source!=root or cast is None or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)
            or cast.get('entry_generation')!=generation):continue
        actual=cast['entry_scope']
        if (actual['actor'],actual['map_id'],actual['scene'],actual['instance'])!=cast_scope:continue
        value['sources'].append(dict(key=key,root=root,position=tuple(area['position']),
            radius=SHOUZHONG_DINGLI_RADIUS if root==18109501 else 400,
            created=cast['created'],until=min(area['until'],area['ready_at'])if root==18109501 else area['until']))
    return value


def _sources(owner,e,context,root):
    from native_career_event_read import get
    view=get(e,context)
    if view is not None:
        from native_career_event_team_source import sources
        return sources(view.window.team_source,view,context,root)
    team=getattr(owner.c,'team',None)
    if type(team)is not RaidTeam or team.c is not owner.c or team.actor!=e.actor or team.detached:return ()
    if not owner.c.scene_ready:return ()
    scope=tuple(context['scope']);position=tuple(context['position']);now=context['now']
    if scope[0]!=e.actor or owner.c.active[0].entry_skills is not e:raise ValueError('真实队友效果接收者不符')
    instance=scope[3]
    if not instance and owner is getattr(owner.c,'world_mobs',None):
        current=owner.c.instances.context
        if current and current['phase']=='active'and current['map_id']==scope[1]:
            instance=current['id']
    result=[]
    for peer in team.registry.combat_peers(team.lease,same_subteam=root in(18106001,15322450)):
        ps=peer['scope']
        if ps[1]!=scope[1]or ps[3]!=instance or peer['hp'][0]<=0:continue
        age=team.registry.clock()-peer['published_at']
        if not 0<=age<=FRESH_SECONDS:continue
        for source in peer['sources']:
            center=source['position']
            if source['root']!=root or not source['created']<=now<source['until']:continue
            if root==18109501:
                if not shouzhong_dingli_inside(center,position):continue
            elif center[3]!=position[3]or math.dist(center[:3],position[:3])>source['radius']:continue
            result.append(dict(source,actor=ps[0],lease_token=peer['lease_token'],scope=tuple(ps),team_id=peer['team_id']))
    return tuple(result)


def liyuan_sources(owner,e,context):
    return _sources(owner,e,context,18106001)


def incoming(owner,e,context):
    from native_conglong_team_source import incoming as conglong_incoming
    out=conglong_incoming(owner,e,context);sources=liyuan_sources(owner,e,context)
    out['team_liyuan_ward_active']=bool(sources)
    if sources:
        out['team_liyuan_source']=tuple(sorted((s['actor'],s['lease_token'],s['key'],s['until'])for s in sources))
        out.setdefault('fact_origins',{})['team_liyuan_ward_active']=POLICY
    return out


def tick(owner,e,context,state,changes):
    from native_yihua_team_source import tick as yihua_team_tick
    state=yihua_team_tick(owner,e,context,state)
    from native_shaolin_team_source import tick as shaolin_tick
    state,shaolin_changes=shaolin_tick(owner,e,context,state,changes)
    from native_tianxiang_team_source import tick as tianxiang_team_tick
    state,tianxiang_changes=tianxiang_team_tick(owner,e,context,state,changes|shaolin_changes)
    shaolin_changes.update(tianxiang_changes)
    from native_wanxiang_team_source import tick as wanxiang_team_tick
    state,wanxiang_changes=wanxiang_team_tick(owner,e,context,state,changes|shaolin_changes)
    shaolin_changes.update(wanxiang_changes)
    sources=_sources(owner,e,context,18109501)
    if not sources or 3 not in context['powers']:return state,shaolin_changes
    pair=tuple(changes.get(3,context['powers'][3]));current,maximum=pair
    if maximum<=0:return state,shaolin_changes
    after=copy.deepcopy(state);receipts=after.setdefault('status',{}).setdefault('career_team_effect_receipts',[]);consumed=[]
    for source in sources:
        number=math.floor(context['now']-source['created'])
        if number<1:continue
        key=(source['lease_token'],source['key'],number,tuple(context['scope']))
        if key in receipts:continue
        current=min(maximum,current+maximum//10);receipts.append(key)
        consumed.append(source)
    context['team_tick_sources']=tuple(consumed)
    after['status']['career_team_effect_receipts']=receipts[-512:]
    return after,shaolin_changes|({3:(current,maximum)}if current!=pair[0]else{})


def validate_tick(owner,e,context,actual):
    from native_yihua_team_source import validate_tick as yihua_team_validate
    yihua_team_validate(owner,e,context,actual)
    from native_tianxiang_team_source import validate_tick as tianxiang_team_validate
    tianxiang_team_validate(owner,e,context,actual)
    from native_wanxiang_team_source import validate_tick as wanxiang_team_validate
    wanxiang_team_validate(owner,e,context,actual)
    from native_shaolin_team_source import validate_tick as shaolin_validate
    shaolin_validate(owner,e,context,actual)
    promised=context.get('team_tick_sources',())
    if not promised:return
    current=_sources(owner,e,actual,18109501)
    if any(source not in current for source in promised):raise ValueError('队友阵源在本次回复提交前已撤销')

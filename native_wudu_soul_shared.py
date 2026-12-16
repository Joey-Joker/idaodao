"""噬魂七杀共享NPC易伤：受方提交租约与施蛊者发布的真实魂标相交。"""
import copy

KEY='wudu_soul_vulnerability'
ROOT=17131101
GROUP=19004200
FACTOR=1.05


def source_view(owner,e,now):
    from native_career_wudu_tracking import _tracker,_token
    from native_career_mechanic_state import selected_knack
    if (e is None or e.profile.get('_description_semantics_enabled')is not True
        or e.profile['id']!=5 or ROOT not in e.profile['skills']
        or not selected_knack(e.profile,GROUP) or owner.store.state.powers[0][0]<=0):return {}
    tracker=_tracker(owner)
    scope=(e.actor,owner.context['map_id'],owner.scene,owner.instance)
    if tracker is None or tracker.scene!=_token(dict(scope=scope)):return {}
    return {str(actor):tuple(mark)for actor,mark in tracker.marks.items()if now<mark[1]}


def publish_tracker(tracker):
    owner=tracker.runtime;member=getattr(owner,'shared_npc',None)
    if member is None or member.closed or not member.ready:return
    from native_career_wudu_tracking import _tracker
    if _tracker(owner)is tracker:member.publish()


def stage(e,context,patches):
    from native_career_wudu_tracking import Tracking,_SEAL,validate
    from native_career_mechanic_state import selected_knack
    from native_longshou_party import SharedNpcTarget
    tracking=context.get('_career_wudu_tracking')
    if tracking is None:return
    if type(tracking)is not Tracking or tracking.seal is not _SEAL or tracking.entry is not e:
        raise ValueError('共享噬魂状态必须来自本次实际Tracking提案')
    validate(tracking)
    for target in tracking.targets:
        if type(target)is not SharedNpcTarget:continue
        member=target.member
        if member.runtime is not tracking.owner or member.lease.actor!=e.actor:
            raise ValueError('共享噬魂状态来源owner不符')
        rows=copy.deepcopy(target.before.get(KEY,{}));key=str(e.actor)
        mark=tracking.after.marks.get(target.actor)
        if mark is not None and selected_knack(e.profile,GROUP):
            rows[key]=dict(source_actor=e.actor,source_token=member.lease.token,
                source_entry=id(e),scope=tuple(context['scope']),generation=target.generation,
                serial=mark[0],until=mark[1],factor=FACTOR,source_root=ROOT)
        else:rows.pop(key,None)
        if rows!=target.before.get(KEY,{}):patches.setdefault(target.actor,[target,{}])[1][KEY]=rows


def values(registry,target,now):
    from native_longshou_party import SharedNpcTarget,FRESH_SECONDS
    if type(target)is not SharedNpcTarget:return {}
    with target.member.manager.registry.lock:
        encounter=target.member.encounter
        for row in target.before.get(KEY,{}).values():
            if (row['generation']!=target.generation
                or (row['scope'][1],row['scope'][3])!=(registry.scope[1],registry.scope[3])
                or now>=row['until']):continue
            source=encounter.members.get(row['source_token'])
            if(source is None or source.encounter is not encounter or source.closed or not source.ready
                or registry.owner.shared_npc is not target.member):continue
            view=source.snapshot
            expected_scope=(row['source_actor'],target.member.runtime.context['map_id'],
                source.scene,source.instance)
            if (view is None or view['actor']!=row['source_actor'] or view['entry']!=row['source_entry']
                or tuple(row['scope'])!=expected_scope or view['scene']!=row['scope'][2] or view['hp'][0]<=0
                or not 0<=now-view['at']<=FRESH_SECONDS
                or view['wudu_souls'].get(str(target.actor))!=(row['serial'],row['until'])):continue
            # LOCAL同名七杀易伤取一份5%，不因多个五毒相乘。
            return {'incoming_damage_multiplier':FACTOR}
    return {}

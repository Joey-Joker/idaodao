"""Speed projection folded into the existing combat owner's one transaction."""
from dataclasses import dataclass
import copy
import native_career_speed_owner as speed
from native_career_mechanic_state import profile_fingerprint


@dataclass(frozen=True)
class Unavailable:
    reason:str


def prepare(owner,e,state,context,store_draft,actions=(),*,document_override=None):
    from native_dungeon_jiuchi import Jiuchi
    from native_dungeon_gaolaoda import GaoLaoda
    mechanic=getattr(owner,'document_mechanics',None)
    from native_dungeon_lvxiangchuan import LvXiangChuan
    if type(mechanic) is LvXiangChuan:
        mechanic.stage_boundary(store_draft)
    if type(mechanic) is GaoLaoda and mechanic.stage_boundary(store_draft):
        if document_override is None and mechanic.coins.slow:
            document_override=mechanic.coins.speed_override(store_draft,False)
    from native_dungeon_wanrentu import KEY as WANRENTU_KEY, WanRenTu
    if type(mechanic) is WanRenTu:
        mechanic.stage_boundary(store_draft)
    if document_override is None and type(mechanic) is WanRenTu and mechanic.mist.dose:
        instance=store_draft.travel['instance']
        if store_draft.powers[0][0]<=0 or instance['hp'][str(mechanic.boss['actor'])][0]<=0:
            from native_dungeon_speed import prepare_override
            receipt=f'wanrentu:{mechanic.mist.token}:mist-end'
            instance['casts']=(instance['casts']+[receipt])[-256:]
            document_override=prepare_override(owner,0,receipt)
            # 速度安装比较整份存档，封存前先纳入同一次死亡清场。
            instance.pop(WANRENTU_KEY,None)
    if document_override is None and type(mechanic)is Jiuchi and mechanic.water_inside:
        instance=store_draft.travel['instance']
        if store_draft.powers[0][0]<=0 or instance['hp'][str(mechanic.boss['actor'])][0]<=0:
            receipt=f'jiuchi:{mechanic.token}:{mechanic.epoch}:store:{mechanic.transaction_serial}'
            if receipt not in instance['casts']:raise ValueError('久蚩死亡速度恢复缺少同事务清场凭据')
            from native_dungeon_speed import prepare_override
            document_override=prepare_override(owner,0,receipt)
    from native_dungeon_conglongxuan import CongLongXuan
    if document_override is None and type(mechanic) is CongLongXuan:
        instance=store_draft.travel['instance']
        if instance is not None:
            after=instance['conglongxuan']
            if after['slow_until_ms'] != mechanic.saved['slow_until_ms']:
                # 命中、清场或marker的原回执已封存；不再追加另一条casts。
                receipt=instance['casts'][-1]
                from native_dungeon_speed import prepare_override
                document_override=prepare_override(owner,after['slow_until_ms'],receipt)
    status=state.get('status',{})
    needed=speed.KEY in status or any(row.get('target')==e.actor and any(k in row.get('modifiers',{})for k in speed.SPEED)
        for row in status.get('career_effect_leases',{}).values())
    from native_shaolin_team_source import speed_sources as shaolin_speed_sources
    needed=needed or bool(shaolin_speed_sources(owner,e,state,context))
    from native_dungeon_speed import source as document_source,SourceChanged
    needed=needed or document_override is not None or document_source(owner)is not None
    mounted='11017'in state.get('buffs',{}).get(str(e.actor),{})
    needed=needed or mounted
    needed=needed or 'bianfu_native_speed'in status
    from fashion_speed_skills import sources as cosmetic_speed_sources
    needed=needed or bool(cosmetic_speed_sources(e,state))
    if not needed and not speed.sprint_buff(e,state,context.get('scope'),context.get('now',e.clock())):return None
    try:
        p=speed.prepare(owner,e,state,context,actions=actions,store_draft=store_draft,document_override=document_override,
                        pursuit=mounted or status.get(speed.KEY,{}).get('mount_baseline')is True)
        if p is not None:p=speed.bind_store(p,store_draft)
        return p
    except SourceChanged:raise
    except ValueError as error:
        # The original sealed effects/damage quote remains independently
        # validated. An unavailable speed baseline grants no invented packet.
        return Unavailable(str(error))


def validate(value):
    if isinstance(value,speed.Speed):return speed.validate(value)


def installed(owner,e,value,deferred):
    rows=list(copy.deepcopy(deferred))
    if value is None:return [],rows
    if isinstance(value,Unavailable):
        owner.emit('career_speed_unexecuted',reason=value.reason)
        return [],rows
    result=speed.install_after_store(value,committed_store=owner.store.state)
    claimed,remaining=speed.claim_deferred(value,rows)
    owner.emit('career_speed_committed',effective=list(result['effective']),
        leases=len(result['applied']),claimed=len(claimed),native_physics_speed_verified=False)
    return list(result['packets']),list(remaining)


def incoming(owner,e,transition,store_draft,*,document_override=None):
    if transition is None:return None
    ctl=transition.controller
    facts=ctl._facts({i:(v,m)for i,v,m in transition.before_powers},
        transition.original_damage,transition.event_id)
    return prepare(owner,e,transition.effects.state,facts,store_draft,transition.batch.actions,document_override=document_override)


def prepare_revoke(e,state,*,scope=None):
    """Prepare the cached baseline without changing the owner or emitting."""
    scope=e.scope if scope is None else tuple(scope)
    out=copy.deepcopy(state);marker=out.get('status',{}).pop(speed.KEY,None)
    if marker is None:return out,[],()
    try:
        if (tuple(marker.get('scope',()))!=scope or marker.get('profile')!=profile_fingerprint(e.profile)
            or marker.get('policy')!=speed.POLICY):raise ValueError('Cached current speed lifecycle source changed')
        owner=getattr(e,'_career_cast_owner',None);c=owner.c if owner is not None else None
        if c is None or c.npcs.scene!=scope[2]or not c.role or c.role['actor_id']!=e.actor:return out,[],()
        from native_roles import Roles
        if type(c.roles)is not Roles:raise ValueError('Actual Roles baseline missing during speed cleanup')
        raw=bytes.fromhex(marker['baseline']);base=speed.decode(raw)
        templates=[p for p in c.roles.scene_packets if len(p)==32 and int.from_bytes(p[4:8],'big')==0xda3 and p[22]==11]
        if e.profile.get('_manor_imprint_speed'):
            templates=[speed.manor_baseline(p,e.profile,e.actor) for p in templates]
        if templates!=[raw]:
            raise ValueError('Cached speed differs from actual role-scene baseline')
        packet=speed.encode(raw,e.actor,base['walk'],base['back'])
        return out,[packet]if tuple(marker['effective'])!=(base['walk'],base['back'])else[],()
    except (ValueError,AttributeError,KeyError)as error:
        return out,[],(str(error),)


def revoke(e,state):
    """Existing lifecycle cleanup restores its actually emitted cached base.

    Like that owner's native Buff removals,this has no independent Store.
    A new scene receives its own ordinary baseline instead of an old RID sync.
    """
    out,packets,diagnostics=prepare_revoke(e,state)
    for reason in diagnostics:e.emit('career_speed_cleanup_unexecuted',reason=reason)
    return out,packets

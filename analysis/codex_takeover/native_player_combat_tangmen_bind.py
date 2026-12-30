"""受方拥有的唐门基础困百骸控制；七杀仅允许非玩家目标。"""
import copy
import math

from native_player_combat_skills import TANGMEN_BIND
from native_player_combat_transfer import Prepared, TransferRejected

KEY_PREFIX='tangmen-bind:'
QISHA_GROUP=14112200
BIND_SECONDS=5.
QISHA_LEASES='player_tangmen_bind_qisha'
POLICY='Game long description: Qisha affects nonplayers only and amplifies only its caster; LOCAL base bind duration 5s'


def _geometry(player,relation):
    from native_career_tangmen_channels import _puppet
    from native_tangmen_mechanics import AREA

    source=relation.source_snapshot
    target=relation.target_snapshot
    context=dict(source.context,root=TANGMEN_BIND,spell=TANGMEN_BIND,flow=relation.flow,
        target=target.lease.actor,target_position=tuple(target.context['position']),
        target_powers=copy.deepcopy(target.context['powers']),target_is_player=True,
        target_is_enemy=True,target_is_boss=False,target_is_head=False,target_is_elite=False,battle=True)
    try:puppet=_puppet(player,player.entry,context)
    except ValueError as error:raise TransferRejected(str(error))from error
    if puppet['mode']!='placed' or puppet.get('ground_verified')is not True:
        raise TransferRejected('困百骸需要实际落地安置的傀儡')
    start=tuple(source.context['position']);end=tuple(target.context['position'])
    if start[3]!=end[3] or math.dist(start[:3],end[:3])>3000:
        raise TransferRejected('困百骸目标超出原30米牵制距离或物理层')
    placed=tuple(puppet['position'])
    if placed[3]!=end[3] or math.dist(placed[:3],end[:3])>AREA:
        raise TransferRejected('困百骸目标超出傀儡实际安置点600厘米范围')
    return dict(actor=puppet['actor'],revision=puppet['revision'],position=placed)


def _base_facts(relation):
    from native_career_mechanic_state import selected_knack

    source=relation.source_snapshot
    target=relation.target_snapshot
    return dict(root=TANGMEN_BIND,flow=relation.flow,generation=source.generation,
        scope=tuple(source.context['scope']),source_entry_id=source.entry_id,
        target=target.lease.actor,target_scope=tuple(target.context['scope']),
        target_entry_id=target.entry_id,qisha=selected_knack(source.profile,QISHA_GROUP))


def _facts(player,relation):
    return dict(_base_facts(relation),puppet=_geometry(player,relation))


def _key(facts):
    return f'{KEY_PREFIX}{facts["flow"]}:{facts["generation"]}'


def preflight(player,relation):
    from native_career_mechanic_state import selected_knack
    source=relation.source_snapshot
    if (relation.root!=TANGMEN_BIND or source.profile['id']!=4
            or TANGMEN_BIND not in source.profile['skills']
            or source.profile.get('_description_semantics_enabled') is not True):
        raise TransferRejected('困百骸需要已学唐门原技能和描述效果')
    if selected_knack(source.profile,QISHA_GROUP):
        raise TransferRejected('困百骸七杀仅允许非玩家目标')
    _geometry(player,relation)


def submit(player,packet,phase,cast,relation):
    facts=_facts(player,relation)
    key=_key(facts)
    if key in player.sources:return []
    payload=dict(relation=relation.token,source_snapshot=relation.source_snapshot.signature,
        source=dict(facts=facts),key=key)
    player.sources[key]=(phase,cast);player.raw[key]=packet
    try:player.tx.submit(key,relation.target,payload,deadline=phase['expires'])
    except ValueError:
        player.sources.pop(key);player.raw.pop(key);raise
    return []


def _check_common(relation,request):
    facts=request.payload['source']['facts']
    if (relation.root!=TANGMEN_BIND or facts['qisha'] is not False
            or request.payload['source_snapshot']!=relation.source_snapshot.signature
            or request.key!=_key(facts)
            or {k:facts[k] for k in _base_facts(relation)}!=_base_facts(relation)
            or type(facts.get('puppet')) is not dict
            or type(facts['puppet'].get('actor')) is not int
            or type(facts['puppet'].get('revision')) is not int
            or type(facts['puppet'].get('position')) is not tuple):
        raise TransferRejected('困百骸原施放、目标代次或七杀选择凭据已改变')
    return facts


def validate_request(player,relation,request):
    facts=_check_common(relation,request)
    if player.lease is relation.source:
        phase,cast=player.sources[request.key]
        expected_skills={TANGMEN_BIND}
        from native_tangmen_mechanics import KNACK
        from native_career_mechanic_state import selected_knack
        for knack in (42702,42703,42704):
            if selected_knack(relation.source_snapshot.profile,KNACK[knack]):expected_skills.add(KNACK[knack])
        if (player.entry.authorize(player.raw[request.key]) is not phase or phase.get('done')
                or phase['root']!=TANGMEN_BIND or phase['kind']!='default'
                or phase['skill'] not in expected_skills or phase['ordinal']!=1
                or phase['generation']!=facts['generation'] or phase['flow']!=facts['flow']
                or phase['expires']!=request.deadline
                or player.host.casts.get((TANGMEN_BIND,facts['flow'])) is not cast
                or cast['charged'] is not True or cast['entry_scope']['boss']!=facts['target']):
            raise TransferRejected('困百骸需要原已付款的唯一控制阶段')
        if _facts(player,relation)!=facts:
            raise TransferRejected('困百骸傀儡、目标或受方代次在提交时已改变')


def prepare_target(player,relation,request):
    from native_player_combat_control import (
        _array_ward,_immune_lease,install_movement_lock,superarmor,tangmen_bind_lock,
    )
    from native_raid_actor_protocol import build_stop
    from native_taibai_player_poxue_effects import suppresses_control_output

    facts=_check_common(relation,request)
    entry=player.entry
    context=relation.target_snapshot.context
    scope=tuple(context['scope']);wire=tuple(context['wire_position'])
    position=tuple(context['position']);now=entry.clock()
    state=entry.fresh_state(scope)
    source=relation.source_snapshot
    lease=None
    if not (suppresses_control_output(source.state,source.lease.actor,source.context['scope'],now)
            or _immune_lease(entry,state,scope,now) or superarmor(entry,state,scope,now)
            or _array_ward(player.host,entry,scope,position,now)):
        lease=tangmen_bind_lock(player,state,scope,wire,source=relation.source.actor,
            flow=relation.flow,event=request.token,until=now+BIND_SECONDS)
    packets=() if lease is None else (build_stop(entry.actor,tuple(round(v)for v in wire[:3])+(wire[3],),0.),)

    def validate():
        relation.service.validate(relation,player.lease)
        if _check_common(relation,request)!=facts:raise ValueError('困百骸受方Request准备态改变')

    def install():
        install_movement_lock(entry,state,lease)
        player.c.fashion_youyu.publish_current()

    return Prepared(copy.deepcopy(player.host.store.state),validate,install,
        dict(request=request.token,applied=lease is not None,qisha=lease is not None and facts['qisha']),packets)


def settle(player,request,ack):
    from skill_support import build_cast_failure

    phase,cast=player.sources[request.key]
    packets=(player.raw[request.key],) if ack.accepted else (build_cast_failure(TANGMEN_BIND,phase['flow']),)

    def validate():
        player.tx.validate_ack(request,ack)
        if ack.accepted and ack.value['request']!=request.token:
            raise ValueError('困百骸受方回执改变')

    def install():
        phase['done']=True;cast['hit']=True
        player.sources.pop(request.key);player.raw.pop(request.key)
        player.manager.relations.grants.pop(request.payload['relation'],None)
        player.c.fashion_youyu.publish_current()

    return Prepared(None,validate,install,{},packets,{})


def project(entry,combatant,*,context=None):
    return combatant

"""普通破穴真人三秒减益，复用原受击与速度事务。"""
from native_taibai_player_poxue import ROOT,request_facts

SECONDS=3.
POLICY='Description: authenticated Taibai Poxue player slow and lightness/control-output denial for 3 seconds'


def tag(actor):return f'{actor}:{ROOT}:poxue.player_conditions'


def update_receiver_state(source,context,state,at):
    relation=source.relation
    facts=request_facts(relation,relation.service._reservation(relation).request.payload['source']['facts'])
    from native_taibai_mechanics import evaluate
    snapshot=relation.source_snapshot
    actions=evaluate('hit',snapshot.profile,snapshot.state,dict(facts,hit=True,damage=0,killed=False)).actions
    actor=relation.target.actor
    action=next((value for value in actions if value.get('kind')=='target_status_request'),None)
    if not context['hit'] or action is None:return
    if (action.get('target')!=actor or action.get('movement_speed_percent')!=-30
        or action.get('seconds')!=SECONDS or action.get('disable_qinggong')is not True
        or action.get('disable_control_output')is not True):
        raise ValueError('破穴真人条件与门派技能描述不一致')
    state.setdefault('status',{}).setdefault('career_effect_leases',{})[tag(actor)]=dict(
        target=actor,until=at+SECONDS,source=ROOT,scope=context['scope'],generation=None,
        modifiers={'speed_multiplier':.7},kind='stats',policy=POLICY,
        disable_qinggong=True,disable_control_output=True,source_actor=relation.source.actor,
        source_request=relation.service._reservation(relation).request.key,
        source_snapshot=snapshot.signature)
    return dict(kind='taibai_debuff_start',ledger='career_effect_leases',
        tag=tag(actor),seconds=SECONDS,source_root=ROOT)


def receiver_speed_lease(key,row,actor,scope,at):
    return(key==tag(actor)and row.get('target')==actor and row.get('source')==ROOT
        and row.get('policy')==POLICY and tuple(row['scope'])==tuple(scope)
        and row.get('generation')is None and row['kind']=='stats' and at<row['until']
        and row['modifiers']=={'speed_multiplier':.7} and row['disable_qinggong']is True
        and row['disable_control_output']is True and row['source_actor']!=actor
        and row['source_request'].startswith(f'player:{ROOT}:')and bool(row['source_snapshot']))


def bind_committed_speed(projection,transition):
    import copy
    from dataclasses import replace
    import native_career_speed_owner as speed
    import native_career_incoming as incoming
    if (type(projection)is not speed.Speed or projection.seal is not speed._SEAL
        or projection.payload_sha256!=speed._payload(projection)
        or type(transition)is not incoming.Transition or transition.seal is not incoming._SEAL
        or transition.payload_sha256!=incoming._fingerprint(transition)):
        raise ValueError('破穴速度续接要求原受击及速度提案')
    e=projection.controller;ctl=transition.controller
    receipt=e._career_incoming_receipts[transition.receipt]
    if (ctl.entry is not e or ctl.player_source.relation.root!=ROOT
        or receipt['token']is not transition.token or not receipt['installed']):
        raise ValueError('破穴速度续接要求本次已安装受击凭据')
    starts=[a for a in transition.effects.primitive.applied
        if a['kind']=='taibai_debuff_start'and a['tag']==tag(e.actor)]
    if not starts:return projection
    start,=starts
    if start['seconds']!=SECONDS or start['ledger']!='career_effect_leases':
        raise ValueError('破穴速度续接时长或账本不符')
    state=copy.deepcopy(projection.state)
    quoted=state['status']['career_effect_leases'][tag(e.actor)]
    actual=e.state['status']['career_effect_leases'][tag(e.actor)]
    if actual!=dict(quoted,until=actual['until']) or actual['until']<quoted['until']:
        raise ValueError('破穴保存后只能更新本次减速截止')
    quoted['until']=actual['until']
    applied=tuple(dict(a,until=actual['until'])if a['lease']==tag(e.actor)else a for a in projection.applied)
    result=replace(projection,state=state,applied=applied)
    return replace(result,payload_sha256=speed._payload(result))


def active(state,actor,scope,at):
    if scope is None:return False
    row=(state or{}).get('status',{}).get('career_effect_leases',{}).get(tag(actor))
    return row is not None and receiver_speed_lease(tag(actor),row,actor,scope,at)


def denies_lightness(state,actor,scope,at):return active(state,actor,scope,at)


def suppresses_control_output(state,actor,scope,at):return active(state,actor,scope,at)


def published_control_suppressed(relations,source_token,at):
    from fashion_youyu_effects import _check
    with relations.registry.lock:
        snapshot=relations.casts.snapshots[source_token]
        _check(snapshot)
        return suppresses_control_output(snapshot.state,snapshot.lease.actor,snapshot.context['scope'],at)

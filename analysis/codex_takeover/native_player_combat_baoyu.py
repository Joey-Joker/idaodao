"""暴雨梨花武曲只将实际反制的压制和内伤送回原攻击者。"""
from dataclasses import replace

from native_career_internal_injury import POLICY
from native_career_tangmen_owned_channel import ROOT, _service
from native_player_combat_incoming import Unsupported


TRANSFER='baoyu.wuqu_transfer'
CONTROL='baoyu.wuqu_suppress'
INJURY='baoyu.wuqu_injury2'
FEATURES=frozenset((TRANSFER,CONTROL,INJURY))


def reaction(actions):
    return {a['feature']:a for a in actions if a.get('feature') in FEATURES}


def split_actions(calc, actions, facts):
    matched=reaction(actions)
    if not matched:return actions
    channel=_service(calc.entry)
    if (calc.entry.profile['id']!=4 or 14201421 not in calc.entry.profile['_knack_deco_groups']
        or not facts['hit'] or channel is None or not channel.valid() or not channel.specs()
        or set(matched)!=FEATURES):
        raise Unsupported(('baoyu_wuqu_requires_actual_channel_and_incoming_hit',))
    return [a for a in actions if a.get('feature') not in FEATURES]


def intent(transition,relation):
    matched=reaction(transition.batch.actions)
    if not matched:return None
    channel=_service(transition.controller.entry)
    transfer,control,injury=(matched[key] for key in (TRANSFER,CONTROL,INJURY))
    after=transition.effects.state['career_semantics']['4']['statuses']['baoyu']
    if (transition.event_id!=relation.request_token or transfer['kind']!='delegate_mechanic'
        or after['mode']!='puppet_only' or after['transferred'] is not True
        or after['actor']!=transfer['puppet_actor'] or after['until']!=channel.source.until
        or control['kind'] not in ('control','control_resisted') or control['control']!='suppression'
        or control['seconds']!=1.5 or control['target']!=relation.source.actor
        or injury['kind']!='internal_injury' or injury['target']!=relation.source.actor
        or injury['source_actor']!=relation.target.actor or injury['added']!=2
        or not 2<=injury['layers']<=5 or injury['seconds']!=10
        or any(a['source_root']!=ROOT for a in matched.values())):
        raise ValueError('暴雨梨花反制回执须来自同次已授权来袭与实际傀儡接替')
    from native_taibai_player_poxue_effects import suppresses_control_output
    e=transition.controller.entry
    suppressed=suppresses_control_output(transition.effects.state,e.actor,transition.scope,e.clock())
    return dict(event=transition.event_id,flow=channel.source.flow,layers=injury['layers'],
                suppress=control['kind']=='control'and not suppressed)


def retain(player,request,ack,draft):
    result=ack.value['baoyu_wuqu']
    player.tx.validate_ack(request,ack)
    if (result['event']!=request.token or request.source.lease_token!=player.lease.token
        or request.source.entry_id!=id(player.entry)):
        raise ValueError('暴雨梨花反制须送回原攻击连接')

    def install():
        draft.install()
        player.baoyu_reaction=(request.source,request.target.actor,result,player.entry.clock())

    return replace(draft,install=install)


def poll(player):
    if player.baoyu_reaction is None or player.blocked:return []
    binding,source,result,at=player.baoyu_reaction
    e=player.entry;host=player.host;scope=binding.scope;now=e.clock()
    if e.scope!=scope or id(e)!=binding.entry_id or host.store.state.powers[0][0]<=0 or now>=at+10:
        player.baoyu_reaction=None
        return []
    suppress=result['suppress'] and now<at+1.5
    sample=host._sample() if suppress else None
    if suppress and sample is None:return []
    state=e.fresh_state(scope)
    layers=result['layers']
    state['status'].setdefault('career_effect_leases',{})[f'{e.actor}:{ROOT}:{source}:internal_injury']=dict(
        target=e.actor,source=ROOT,source_actor=source,scope=scope,generation=None,kind='internal_injury',
        layers=layers,until=at+10,modifiers={'internal_attack_multiplier':1-.05*layers},policy=POLICY)
    from native_player_combat_control import install_suppression, _immune_lease, superarmor, _array_ward
    packets=[]
    e.state=state
    if suppress:
        wire=tuple(sample['position']);physical=tuple(sample['physical_position'])+(wire[3],)
        if not (_immune_lease(e,state,scope,now) or superarmor(e,state,scope,now)
                or _array_ward(host,e,scope,physical,now)):
            packets=install_suppression(player,state,scope,wire,source=source,root=ROOT,flow=result['flow'],
                                        event=result['event'],until=at+1.5)
    player.baoyu_reaction=None
    player.c.fashion_youyu.publish_current()
    return packets

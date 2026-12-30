"""LOCAL Wanxiang Pojun PvP guard-hit scaling and fifth-stage damage lease."""
from native_career_mechanic_state import Draft, profile_fingerprint

CAREER = 13
GUARD = 11160101
POJUN = 11414300
BUFF = 'wanxiang_guard_pojun_damage'
MAX_PLAYERS = 64
POLICY = 'LOCAL +10% per extra actual player hit; counter cap50%; fifth-stage buff cap27.5% for15s'


def _player_count(value):
    if type(value) is not int or not 0 <= value <= MAX_PLAYERS:
        raise ValueError('Wanxiang PvP hit count must be an actual bounded player count')
    return value


def counter_multiplier(player_hits):
    count = _player_count(player_hits)
    return 1 + min(.5, max(0, count - 1) * .1)


def fifth_multiplier(player_hits):
    count = _player_count(player_hits)
    return 1 + min(.275, max(0, count - 1) * .1)


def settled_player_hits(outcomes, *, owner_scope, guard_receipt):
    """Count distinct players from accepted, signed one-target PvP receipts."""
    from native_player_combat_transfer import Ack, Request

    if type(outcomes) not in (tuple, list) or len(outcomes) > MAX_PLAYERS:
        raise ValueError('Bounded Wanxiang PvP counter receipts required')
    if type(owner_scope) is not tuple or len(owner_scope) != 4:
        raise ValueError('Wanxiang counter owner scope required')
    if type(guard_receipt) is not str or not guard_receipt:
        raise ValueError('Original paid guard receipt required')

    hits = set()
    source = None
    for request, ack in outcomes:
        if type(request) is not Request or type(ack) is not Ack:
            raise ValueError('Original player combat Request/Ack required')
        if request.payload.get('wanxiang_guard_receipt') != guard_receipt:
            raise ValueError('PvP counter result is not bound to this paid Wanxiang guard')
        if request.source.scope != owner_scope or request.source.actor != owner_scope[0]:
            raise ValueError('Wanxiang counter source owner changed')
        if source is None:
            source = request.source
        elif request.source != source:
            raise ValueError('Wanxiang counter results have mixed source owners')
        if (request.target.actor == owner_scope[0]
            or (request.target.scope[1], request.target.scope[3]) != (owner_scope[1], owner_scope[3])):
            raise ValueError('Wanxiang counter target is not a same-map-instance opponent')
        if not ack.accepted:
            if ack.value:
                raise ValueError('Rejected Wanxiang counter ACK cannot carry a hit result')
            continue

        value = ack.value
        plan = value['plan']
        quotation = value['quotation']
        if (value.get('hit') is not any(hit['hit'] is True for hit in plan['hits'])
            or plan['caster'] != request.source.actor or plan['target'] != request.target.actor
            or plan['skill_id'] != GUARD or quotation['request'] != request.token
            or quotation['source'] != vars(request.source) or quotation['target'] != vars(request.target)):
            raise ValueError('Settled Wanxiang PvP counter quote identity changed')
        if value['hit']:
            hits.add(request.target.actor)

    return frozenset(hits)


def fifth_stage_buff(profile, state, context, outcomes, *, guard_receipt):
    """Propose the fifth-stage PvP damage lease from settled target receipts."""
    targets = settled_player_hits(outcomes, owner_scope=tuple(context['scope']), guard_receipt=guard_receipt)
    return _fifth_stage_buff_for_player_hits(profile, state, context, len(targets), guard_receipt)


def _fifth_stage_buff_for_player_hits(profile, state, context, player_hits, guard_receipt):
    """Build the fifth-stage lease from a previously validated distinct-player count."""
    if (profile.get('id') != CAREER or profile.get('_description_semantics_enabled') is not True
        or GUARD not in profile.get('skills', ()) or POJUN not in profile.get('_knack_deco_groups', ())):
        return None
    if context.get('root') != GUARD or context.get('guard_fifth_stage') is not True:
        raise ValueError('Actual Wanxiang fifth guard stage required')
    count = _player_count(player_hits)
    multiplier = fifth_multiplier(count)
    if multiplier == 1:
        return None

    d = Draft('wanxiang.guard_pojun_fifth', profile, state, context)
    d.own['scope'] = list(d.scope)
    d.set_status(BUFF, 15, multiplier=multiplier, player_hits=count,
        guard_receipt=guard_receipt, profile=profile_fingerprint(profile), scope=list(d.scope), policy=POLICY)
    d.handled.add('guard.pojun_fifth_player_damage')
    return d.finish()

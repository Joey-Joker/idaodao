"""Wanxiang player-hit receipts and LOCAL Pojun scaling for guard counters."""
import copy
import math

from native_player_combat_transfer import Ack, Request
from native_wanxiang_player_guard import counter_multiplier, _fifth_stage_buff_for_player_hits

ROOT = 11160101
LEAF = 11160002
KEY = 'wanxiang-guard:'
POLICY = 'LOCAL +10% per extra distinct accepted player hit; counter cap50%; fifth-stage cap27.5%/15s'
MAX_PLAYERS = 64


def _wave_id(value):
    if type(value) is not str or not 1 <= len(value) <= 256:
        raise ValueError('Wanxiang player counter wave identity required')
    return value


def settled_player_hits(owner, outcomes, *, owner_scope, guard_receipt, wave_id, skill_id=LEAF,
                        stage='apply', flow=None, generation=None, ordinal=None):
    """Validate applied-hit ACKs with their source Transfer owner before counting."""
    wave_id = _wave_id(wave_id)
    if type(skill_id) is not int or skill_id <= 0:
        raise ValueError('Wanxiang hit-count skill identity required')
    if stage != 'apply':
        raise ValueError('Wanxiang hit counts require applied damage receipts')
    if type(outcomes) not in (tuple, list) or len(outcomes) > MAX_PLAYERS:
        raise ValueError('Bounded Wanxiang player-counter outcomes required')
    if (type(owner_scope) is not tuple or len(owner_scope) != 4
        or type(guard_receipt) is not str or not guard_receipt):
        raise ValueError('Wanxiang paid guard owner scope and receipt required')

    hits = set()
    for request, ack in outcomes:
        if type(request) is not Request or type(ack) is not Ack:
            raise ValueError('Original player combat Request/Ack required')
        transfers = owner.manager.transfers
        job = transfers.jobs.get(request.token)
        if job is None:
            raise ValueError('Wanxiang player-counter Transfer job is missing')
        transfers._check(job)
        if (job.request != request or job.status != 'settled'
            or ack.accepted and not job.target_committed
            or job.ack != ack):
            raise ValueError('Wanxiang player-counter ACK is not a committed settled transfer')
        facts = request.payload['source']['facts']
        if (request.source is not owner.tx.binding or request.source.actor != owner_scope[0]
            or request.source.scope != owner_scope or request.target.actor == owner_scope[0]
            or (request.target.scope[1], request.target.scope[3]) != (owner_scope[1], owner_scope[3])
            or request.payload.get('wanxiang_guard_receipt') != guard_receipt
            or request.payload.get('wanxiang_wave_id') != wave_id
            or request.payload.get('wanxiang_player_stage') != stage
            or not request.key.startswith(KEY + wave_id + ':' + stage + ':')
            or facts.get('root') != ROOT or facts.get('phase') != skill_id
            or facts.get('target') != request.target.actor
            or flow is not None and facts.get('flow') != flow
            or generation is not None and facts.get('generation') != generation
            or ordinal is not None and facts.get('ordinal') != ordinal
            or facts.get('wanxiang_guard_receipt') != guard_receipt
            or facts.get('wanxiang_wave_id') != wave_id):
            raise ValueError('Wanxiang applied hit is not bound to this paid guard wave')
        if not ack.accepted:
            if ack.value:
                raise ValueError('Rejected Wanxiang PvP ACK cannot carry a hit result')
            continue

        value = ack.value
        plan = value['plan']
        quotation = value['quotation']
        if (type(value.get('hit')) is not bool
            or value['hit'] is not any(hit['hit'] is True for hit in plan['hits'])
            or plan['caster'] != owner_scope[0] or plan['target'] != request.target.actor
            or plan['skill_id'] != skill_id or quotation['request'] != request.token
            or quotation['relation'] != request.payload['relation']
            or quotation['source'] != vars(request.source)
            or quotation['target'] != vars(request.target)):
            raise ValueError('Settled Wanxiang player-counter quote identity changed')
        if value['hit']:
            hits.add(request.target.actor)
    return frozenset(hits)


def scaled_source(source, hit_actors, *, target, guard_receipt, wave_id):
    """Bind a second-pass damage source to the completed probe cohort."""
    wave_id = _wave_id(wave_id)
    if type(hit_actors) not in (tuple, list, set, frozenset) or not 1 <= len(hit_actors) <= MAX_PLAYERS:
        raise ValueError('Actual positive bounded Wanxiang player-hit cohort required')
    actors = tuple(sorted(hit_actors))
    if (any(type(actor) is not int or actor <= 0 for actor in actors)
        or len(set(actors)) != len(actors) or target not in actors):
        raise ValueError('Wanxiang apply target must belong to distinct actual hit players')
    if (type(source) is not dict or type(source.get('facts')) is not dict
        or type(source.get('career')) is not dict):
        raise ValueError('Encoded Wanxiang player-counter source required')
    facts = source['facts']
    if (facts.get('root') != ROOT or facts.get('phase') != LEAF or facts.get('target') != target
        or facts.get('wanxiang_guard_receipt') != guard_receipt
        or facts.get('wanxiang_wave_id') != wave_id
        or facts.get('wanxiang_pojun_policy') is not None):
        raise ValueError('Wanxiang player-counter source or single-application marker changed')
    factor = source['career'].get('damage_factor')
    if type(factor) not in (int, float) or not math.isfinite(factor) or factor < 0:
        raise ValueError('Wanxiang base PvP damage factor required')

    result = copy.deepcopy(source)
    multiplier = counter_multiplier(len(actors))
    result['career']['damage_factor'] = factor * multiplier
    result['facts'].update(target_count=len(actors), target_player_count=len(actors),
        player_target_count=len(actors), wanxiang_player_hit_actors=list(actors),
        wanxiang_pojun_policy=POLICY, wanxiang_pojun_multiplier=multiplier)
    return result


def fifth_stage_buff_plan(profile, state, context, owner, outcomes, *,
                          guard_receipt, wave_id, skill_id):
    """Create the existing Draft lease only from validated applied-player ACKs."""
    if context.get('root') != ROOT or context.get('ordinal') != 5:
        raise ValueError('Actual Wanxiang fifth guard stage required')
    hits = settled_player_hits(owner, outcomes, owner_scope=tuple(context['scope']),
        guard_receipt=guard_receipt, wave_id=wave_id, skill_id=skill_id,
        flow=context['flow'], generation=context['generation'], ordinal=context['ordinal'])
    return _fifth_stage_buff_for_player_hits(profile, state, context, len(hits), guard_receipt)

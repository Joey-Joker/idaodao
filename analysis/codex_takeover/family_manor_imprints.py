"""领地印记的原生面板、选择与重置。"""
import copy
import hashlib
import random
import re
import struct
from dataclasses import replace
from functools import lru_cache

from actor_activity_state import DAY
from skill_protocol import request_body, response
from weekly_calendar_state import week_start


QUERY, SYNC, GET_REQ, GET_RSP, SELECT_REQ, SELECT_RSP, RESET_REQ, RESET_RSP = range(0x8bd9, 0x8be1)
REQUESTS = frozenset((QUERY, GET_REQ, SELECT_REQ, RESET_REQ))
SAVE_VERSION = 198
DIPAN = 2
IMPRINT_IDS = range(101, 128)
SELECT_COST = 500_000
RESET_COSTS = tuple(range(20_000_000, 111_000_000, 10_000_000))
LIMITS = (9, 10, 11, 12, 13, 14, 15)
CHOICES = 2
GROUPS = tuple(frozenset(range(first, first+3)) for first in range(101, 128, 3))


def active_selection(state, now):
    from family_manor_battle import CombatSide, fight_open

    context = state.travel['instance']
    if (state.travel['pending'] is not None or context is None or context['phase'] != 'active'
            or 'manor_match' not in context or context['manor_match'].get('raid')
            or not fight_open(context['created'], int(now))):
        return ()
    if state.social['family_id'] != CombatSide.from_context(context).guild:
        return ()
    saved = state.social['manor_imprint']
    if saved is None or saved['week'] != week_start(now):
        return ()
    return tuple(tuple(row) for row in saved['selected'])


@lru_cache(maxsize=81)
def attribute_source(imprint, quality):
    from additional_attributes import normalize

    return normalize(202621000 + quality*1000 + imprint-100, source_kind='manor_imprint')


def project_profile(profile, selected):
    from native_growth_profile import apply_sources

    sources = [attribute_source(*row) for row in selected]
    projected = apply_sources(profile, sources)
    owned = {imprint for imprint, _ in selected}
    projected['_manor_imprint_selection'] = selected
    projected['_manor_imprint_resonances'] = sum(group <= owned for group in GROUPS)
    projected['_manor_imprint_speed'] = sum(source['fields']['nSpeed'] for source in sources)
    return projected


def project_combatant(profile, combatant):
    sets = profile.get('_manor_imprint_resonances', 0)
    if sets >= 3:
        outgoing = 1.2 if combatant.hp * 2 < combatant.max_hp else 1
        return replace(combatant, hp_damage_multiplier=combatant.hp_damage_multiplier * .8,
                       outgoing_hp_multiplier=combatant.outgoing_hp_multiplier * outgoing)
    if sets == 2:
        return replace(combatant, outgoing_hp_multiplier=combatant.outgoing_hp_multiplier * 1.2)
    return combatant


def week_view(saved, now):
    week = week_start(now)
    return saved if saved is not None and saved['week'] == week else dict(week=week, resets=0, selected=[], receipts={})


def choice_limit(week, now):
    return LIMITS[(now - week) // DAY]


def reset_cost(resets):
    return RESET_COSTS[resets] if resets < len(RESET_COSTS) else 0


def candidates(state, actor, maximum):
    if len(state['selected']) >= maximum:
        return ()
    owned = {row[0] for row in state['selected']}
    available = [imprint for imprint in IMPRINT_IDS if imprint not in owned]
    rng = random.Random(f"{actor}:{state['week']}:{state['resets']}:{len(owned)}")
    return tuple(zip(rng.sample(available, CHOICES), rng.choices(range(3), weights=(40, 30, 30), k=CHOICES)))


def decode_request(mid, inner, actor):
    body = request_body(mid, inner)
    size = {QUERY: 4, GET_REQ: 4, SELECT_REQ: 12, RESET_REQ: 8}[mid]
    if len(body) != size or int.from_bytes(inner[16:24], 'big') != actor:
        raise ValueError('无效领地印记请求')
    return struct.unpack(f'>{size // 4}i', body)


def sync(state, maximum, *, error=0):
    selected = state['selected']
    return response(SYNC, struct.pack('>6i', error, DIPAN, state['resets'], reset_cost(state['resets']),
                                      maximum, len(selected))
                    + b''.join(struct.pack('>2i', *row) for row in selected))


def offers(rows, *, error=0):
    return response(GET_RSP, struct.pack('>3i', error, DIPAN, len(rows))
                    + b''.join(struct.pack('>2i', *row) for row in rows))


def result(mid, selected=(), *, error=0):
    if mid == SELECT_REQ:
        return response(SELECT_RSP, struct.pack('>5i', error, DIPAN, *(selected or (0, 0, 0))))
    return response(RESET_RSP, struct.pack('>2i', error, DIPAN))


def validate(state):
    if state is None:
        return
    if type(state) is not dict or state.keys() != {'week', 'resets', 'selected', 'receipts'}:
        raise ValueError('无效领地印记存档')
    week, resets, selected, receipts = (state[key] for key in ('week', 'resets', 'selected', 'receipts'))
    if (type(week) is not int or not 0 < week < 2**31 or week != week_start(week)
            or type(resets) is not int or not 0 <= resets <= len(RESET_COSTS)
            or type(selected) is not list or len(selected) > LIMITS[-1]
            or type(receipts) is not dict or len(receipts) > (resets+1)*LIMITS[-1]+resets):
        raise ValueError('无效领地印记周账目')

    def valid_row(row):
        return (type(row) is list and len(row) == 2 and all(type(value) is int for value in row)
                and row[0] in IMPRINT_IDS and 0 <= row[1] < 3)

    if any(not valid_row(row) for row in selected) or len({row[0] for row in selected}) != len(selected):
        raise ValueError('无效已选领地印记')
    for token, receipt in receipts.items():
        if (not re.fullmatch(r'[0-9a-f]{64}', token) or type(receipt) is not list
                or receipt and (len(receipt) != 3 or type(receipt[0]) is not int or not 0 <= receipt[0] < CHOICES
                                or not valid_row(receipt[1:]))):
            raise ValueError('无效领地印记操作回执')


def handle(session, mid, arguments, inner):
    from native_purchase_store import transaction_lock
    from native_social import SocialError

    social = session.social
    store = social.mall.store
    with social.lock, transaction_lock(store):
        store.assert_current_save()
        now = int(store.wall_clock())
        state = week_view(store.state.social['manor_imprint'], now)
        maximum = choice_limit(state['week'], now)
        if not social.membership(social.actor)['family_id']:
            raise SocialError('加入帮派后可选择领地印记。')
        if mid == QUERY:
            return [sync(state, maximum)]
        offer = state['week'], state['resets'], len(state['selected'])
        if mid == GET_REQ:
            rows = candidates(state, social.actor, maximum)
            session.manor_imprint_offer = offer if rows else None
            return [offers(rows)]

        token = hashlib.sha256((social.mall.nonce + ':').encode() + inner).hexdigest()
        receipt = state['receipts'].get(token)
        if receipt is not None:
            return [result(mid, receipt), sync(state, maximum), social.mall.money()]
        next_state = copy.deepcopy(state)
        if mid == SELECT_REQ:
            index, loop = arguments
            rows = candidates(state, social.actor, maximum)
            if session.manor_imprint_offer != offer or loop != offer[2] or not 0 <= index < len(rows):
                raise SocialError('领地印记选择次数或候选项已变化。')
            selected = list(rows[index])
            next_state['selected'].append(selected)
            receipt, fee = [index, *selected], SELECT_COST
        else:
            count, = arguments
            fee = reset_cost(state['resets'])
            if count != state['resets'] or not fee or not state['selected']:
                raise SocialError('当前无法重置领地印记。')
            next_state.update(resets=count+1, selected=[])
            receipt = []
        if store.state.wallets['silver'] < fee:
            raise SocialError('银两不足。')
        proposed = copy.deepcopy(store.state)
        next_state['receipts'][token] = receipt
        proposed.social['manor_imprint'] = next_state
        proposed.wallets['silver'] -= fee
        profile = session.manor_imprint_prepare(proposed) if session.manor_imprint_prepare is not None else None
        store._commit(proposed)
        packets = [result(mid, receipt), sync(next_state, maximum), social.mall.money()]
        if profile is not None:
            packets.extend(session.manor_imprint_install(profile))
        return packets

"""Guild-scoped manual assistance for already declared free wars."""
import struct

from build_create_role_probe import cs
from family_friendship import LIMIT, INQUIRY_SECONDS
import family_free_war as war
from skill_protocol import response

REQUEST, RESULT, INQUIRY, ANSWER = range(0x2668, 0x266c)
MUTATIONS = {REQUEST: 'free_war_aid_request', ANSWER: 'free_war_aid_answer'}


def initial():
    return dict(pending={}, paid={})


def relations(wars, families, guild):
    supporting, supported_by = {}, set()
    for war_id, attacker, row in wars:
        for side, principal in (('attack', attacker), ('defence', row['target'])):
            helpers = set(row.get('aids', {}).get(side, ())) & families.keys()
            if principal == guild:
                supported_by.update(helpers)
            elif guild in helpers:
                supporting.setdefault(principal, []).append((war_id, attacker, row))
    return supporting, supported_by


def offer(wars, families, requester, helper):
    supporting, _ = relations(wars, families, helper)
    _, supported_by = relations(wars, families, requester)
    if requester in supporting:
        raise ValueError('该友帮已在援助这场帮战。')
    if len(supporting) >= LIMIT or len(supported_by) >= LIMIT:
        raise ValueError('帮派援助名额已满。')
    selected = [battle for battle in wars if requester in (battle[1], battle[2]['target'])]
    if not selected:
        raise ValueError('当前没有可邀请援助的帮派宣战。')
    if war.aiding_count(wars, helper) + len(selected) > war.AIDING_LIST_LIMIT:
        raise ValueError('该友帮的参战名单已满。')
    if any(len(war.aides(row, 'attack' if attacker == requester else 'defence')) >= LIMIT
           for _, attacker, row in selected):
        raise ValueError('相关场次的援助阵营名额已满。')
    if any(helper in attack or helper in defence
           for _, attacker, row in selected for attack, defence in (war.camps(attacker, row),)):
        raise ValueError('该友帮已在相关场次参战。')
    return sorted(selected, key=lambda battle: battle[0])


def active_inquiry(actors, sender, helper, now):
    row = actors[sender['leader']]['free_war_aid']['pending'].get(f'{helper:016x}')
    return row if row is not None and row['at'] <= now < row['at'] + INQUIRY_SECONDS else None


def cost(helper, ledger, previous_payments, requester, selected, now):
    day, power, count = war.accounting(ledger, helper['created_at'], now, aid_payments=previous_payments)
    charged = any(attacker == requester for _, attacker, _ in selected)
    if not charged:
        return day, power, count, (0, 0)
    config, costs = war.rules()
    if helper['level'] not in costs:
        raise ValueError('付费援助要求帮派达到5级。')
    if count >= config['iDeclaredWartimes']:
        raise ValueError('援助帮派已用完本周宣战次数。')
    # 2A216D4: 0–3, 4–7, 8+ select the three Extra tiers; 2A21761 doubles money.
    return day, power, count, war.paid_aid_cost(helper['level'], count)


def validate(data, family):
    from social_state import _hex, _id_key, _integer

    if type(data) is not dict or data.keys() != {'pending', 'paid'} or (family is None and data != initial()):
        raise ValueError('无效帮派援助账目')
    pending, paid = data['pending'], data['paid']
    if type(pending) is not dict or len(pending) > LIMIT or type(paid) is not dict or len(paid) > 4096:
        raise ValueError('无效帮派援助邀请或付费账目')
    for peer, row in pending.items():
        _id_key(peer, 'war.aid.peer')
        if int(peer, 16) == family['id'] or type(row) is not dict or row.keys() != {'token', 'at', 'wars', 'fee'}:
            raise ValueError('无效帮派援助邀请')
        _hex(row['token'], 64, 'war.aid.token')
        _integer(row['at'], family['created_at'], 2**31-1, 'war.aid.at')
        if type(row['wars']) is not list or not 1 <= len(row['wars']) <= 2*war.LIST_LIMIT:
            raise ValueError('无效帮派援助场次')
        for war_id in row['wars']:
            _integer(war_id, 1, 2**64-1, 'war.aid.id')
        if row['wars'] != sorted(set(row['wars'])):
            raise ValueError('无效帮派援助场次顺序')
        if type(row['fee']) is not list or len(row['fee']) != 2:
            raise ValueError('无效帮派援助费用')
        for value in row['fee']:
            _integer(value, 0, 2**31-1, 'war.aid.fee')
    for token, at in paid.items():
        _hex(token, 64, 'war.aid.payment')
        _integer(at, family['created_at'], 2**31-1, 'war.aid.payment.at')


def build_inquiry(guild, name, charged):
    return response(INQUIRY, struct.pack('>Q', guild) + cs(name.encode('utf-8')) + struct.pack('>i', charged))


def build_result(error=0):
    return response(RESULT, struct.pack('>i', error))

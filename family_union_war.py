"""Alliance participation in public-map family wars."""
import struct

from build_create_role_probe import cs
import family_free_war as war
import family_union
from skill_protocol import response

INQUIRY, ANSWER_REQ, ANSWER_RSP = range(0x2685, 0x2688)
AUTO_REQ, AUTO_RSP = 0x2691, 0x2692
REQUESTS = frozenset((ANSWER_REQ, AUTO_REQ))
ANSWER_ACTION = 'free_war_union_answer'
INQUIRY_SECONDS = 30


def auto(actors, family):
    return actors[family['leader']]['family_free_war'].get('auto', True)


def plan(actors, families, attacker, defender, now):
    unions, _ = family_union.project(actors, families)
    attack_union, defence_union = attacker['union_id'], defender['union_id']
    if attack_union and attack_union == defence_union:
        raise ValueError('不能向本帮派联盟内的帮派宣战。')
    allies = dict(attack=[], defence=[])
    fees = {}
    if attack_union:
        cfg, costs = war.rules()
        for member in unions[attack_union][2]:
            if member['id'] == attacker['id']:
                continue
            if auto(actors, member):
                allies['attack'].append(member['id'])
                continue
            state = actors[member['leader']]
            _, _, count = war.accounting(state['family_free_war'], member['created_at'], now,
                                         aid_payments=state['free_war_aid']['paid'].values())
            if member['level'] in costs and count < cfg['iDeclaredWartimes']:
                fees[f"{member['id']:016x}"] = list(war.paid_aid_cost(member['level'], count))
    targets = 1
    if defence_union:
        members = unions[defence_union][2]
        targets = len(members)
        allies['defence'] = [member['id'] for member in members
                             if member['id'] != defender['id'] and auto(actors, member)]
    extras = {}
    if any(allies.values()):
        extras['allies'] = allies
    if fees:
        extras['union_offer'] = dict(union=attack_union, until=now+INQUIRY_SECONDS, fees=fees)
    return targets, extras


def active_offer(row, family, now):
    offer = row.get('union_offer')
    if offer is not None and offer['union'] == family['union_id'] and now < offer['until']:
        return offer['fees'].get(f"{family['id']:016x}")
    return None


def overlaps(wars, attack, defence):
    for _, attacker, row in wars:
        other_attack, other_defence = war.camps(attacker, row)
        if (attack & other_attack and defence & other_defence
                or attack & other_defence and defence & other_attack):
            return True
    return False


def validate_offer(row, attacker):
    from social_state import _id_key, _integer

    offer = row['union_offer']
    if type(offer) is not dict or offer.keys() != {'union', 'until', 'fees'}:
        raise ValueError('无效联盟协战邀请')
    _integer(offer['union'], 1, 2**64-1, 'war.union.id')
    _integer(offer['until'], row['starts'], row['starts']+INQUIRY_SECONDS, 'war.union.until')
    fees = offer['fees']
    if type(fees) is not dict or len(fees) > family_union.rules()['nFamilyUnionMaxCount']-1:
        raise ValueError('无效联盟协战邀请名单')
    for peer, fee in fees.items():
        _id_key(peer, 'war.union.peer')
        if int(peer, 16) in (attacker, row['target']) or type(fee) is not list or len(fee) != 2:
            raise ValueError('无效联盟协战费用')
        for value in fee:
            _integer(value, 0, 2**31-1, 'war.union.fee')


def build_inquiry(war_id, attacker, defender, fee):
    power, money = fee
    return response(INQUIRY, struct.pack('>Q', war_id) + cs(attacker['name'].encode())
                    + cs(defender['name'].encode()) + struct.pack('>Qiii', defender['id'], money, power, 0))


def build_auto(enabled, error=0):
    return response(AUTO_RSP, struct.pack('>iB', error, enabled))


def build_answer(error=0):
    return response(ANSWER_RSP, struct.pack('>i', error))

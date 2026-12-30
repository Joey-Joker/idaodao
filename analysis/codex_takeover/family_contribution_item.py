"""Personal guild contribution from the original 1/5/50-point tokens."""

from copy import deepcopy
from dataclasses import asdict, replace
import hashlib
import json
from functools import cache
from pathlib import Path

from family_protocol import build_self_contribution
from native_item_lifetime import activate
from native_items import NormalItem, build_result, build_used, decode_use
from native_purchase_store import MAX_RECEIPTS, Offer, PurchaseError, transaction_lock
from native_social import _family_contribution
from native_system_chat import build_system_chat


ITEM = 3000008
POINTS = 50
TOKENS = {ITEM: (POINTS, 50), 2002047: (1, 200), 2002048: (50, 200), 2002052: (5, 200)}
RESTRICTED_BUFFS = (30001, 30002, 3401)


@cache
def rule(template_id=ITEM):
    path = Path(__file__).resolve().parent / 'static/gifts/item_gift_rows.json'
    points, cooldown = TOKENS[template_id]
    item = json.loads(path.read_bytes())['items'][str(template_id)]
    if (item['other_effect'] != f'LuaAddFamilyContWithoutSum({points}*GetItemBatchUseCount())'
            or 'LuaCheckUseForFight()' not in item['condition']
            or any(f'CheckBuffLayerNum({buff},1)' not in item['condition'] for buff in RESTRICTED_BUFFS)
            or not item['condition'].endswith('return LuaCheckActorJoinFamily()end')
            or (item['min_level'], item['max_level'], item['use_num'], item['batch_max'], item['cooldown']) != (1,0,1,999,cooldown)):
        raise ValueError('Unexpected original guild contribution item')
    return item


def credit_reward(coordinator, proposed, points):
    family = coordinator.social.family_for(coordinator.social.mall.actor)
    if family is None:
        raise PurchaseError('加入帮派后才能领取礼包内的帮派贡献，礼包已保留。')
    key = f"{family['id']:016x}"
    if _family_contribution(proposed.social, key) + points >= 2**31:
        raise PurchaseError('个人帮派贡献已达上限。')
    ledger = proposed.social['item_contributions']
    ledger[key] = ledger.get(key, 0) + points


def reward_snapshot(coordinator):
    social = coordinator.social
    with social.lock:
        family = social.family_for(social.mall.actor)
        amount = _family_contribution(social.mall.store.state.social, f"{family['id']:016x}") if family is not None else 0
        return build_self_contribution(amount, notify=True)


def handle(coordinator, mid, inner, *, replay_only=False):
    if mid != 0x3e80 or len(inner) < 29 or inner[28] not in (3, 7, 8):
        return None
    social = coordinator.social
    mall = social.mall
    store = mall.store
    if int.from_bytes(inner[16:24], 'big') != mall.actor:
        return None
    request = decode_use(inner)
    token = f'familycont.{coordinator.session_nonce}.{hashlib.sha256(inner).hexdigest()}'
    with social.lock, transaction_lock(store):
        previous = store.state.receipts.get(token)
        if replay_only and previous is None:
            return None
        source = mall.items.bag.items.get((request['container'], request['position']))
        if previous is None and (type(source) is not NormalItem or source.template_id not in TOKENS):
            return None
        if previous is not None:
            line, = store._receipt_lines(previous)
            template_id = line['template_id']
        else:
            template_id = source.template_id
        try:
            store.assert_current_save()
            if previous is not None:
                quantity, bound = line['quantity'], line['flags']
                family = social.family_for(mall.actor)
                amount = _family_contribution(store.state.social, f"{family['id']:016x}") if family is not None else 0
            else:
                item = rule(template_id)
                points, _ = TOKENS[template_id]
                quantity = request['batch'] or 1
                if (request['action'] != 3 or request['container'] != 2 or request['target_type'] or any(request['target'])
                        or request['reward'] or request['slots'] or request['amounts']
                        or not 1 <= quantity <= min(source.count, item['batch_max'])):
                    raise PurchaseError('群侠令仅支持背包内对自身使用。')
                owner = coordinator.player_combat
                if owner is not None and owner.lease.token in owner.manager.relations.members:
                    raise PurchaseError('不能在决斗中使用群侠令。')
                entry = coordinator.active[0].entry_skills
                if entry is not None and entry.state is not None:
                    now = entry.clock()
                    if any(entry._buff(entry.state, mall.actor, buff, now) for buff in RESTRICTED_BUFFS):
                        raise PurchaseError('不能在论剑、极限挑战或切磋时使用群侠令。')
                family = social.family_for(mall.actor)
                if family is None:
                    raise PurchaseError('加入帮派后才能使用群侠令。')
                activate(source, store.wall_clock())
                now = store.mono_clock()
                if now < store.state.gift_ready_at.get(template_id, 0):
                    raise PurchaseError('群侠令尚在冷却中。')
                if len(store.state.receipts) >= MAX_RECEIPTS:
                    raise PurchaseError('道具使用回执已满，群侠令未消耗。')
                key = f"{family['id']:016x}"
                amount = _family_contribution(store.state.social, key) + points*quantity
                if amount >= 2**31:
                    raise PurchaseError('个人帮派贡献已达上限。')
                proposed = deepcopy(store.state)
                ledger = proposed.social['item_contributions']
                ledger[key] = ledger.get(key, 0) + points*quantity
                proposed.items.remove(source)
                if source.count > quantity:
                    proposed.items.append(replace(source, count=source.count-quantity))
                bound = int(bool(source.flags & 1))
                marker = Offer(f'familycont.{template_id}', template_id, 1, 'points', 0, bound)
                proposed.receipts[token] = {'lines': [dict(asdict(marker), quantity=quantity)]}
                proposed.gift_ready_at[template_id] = now + item['cooldown']/1000
                store._commit(proposed)
                mall._restore()
        except ValueError as error:
            return [build_system_chat(str(error), server_time=int(store.wall_clock())),
                    build_result(request['action'], -120008, template_id, request['callback'])]

        return [*mall.snapshot_packets(), build_self_contribution(amount, notify=True), build_used(template_id, quantity, bound),
                build_result(request['action'], 0, template_id, request['callback'])]

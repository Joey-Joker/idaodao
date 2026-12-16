"""原名望令牌和盟会英雄令，复用现有本地名望银行的当前余额政策。"""
from copy import deepcopy
from dataclasses import asdict, replace
from functools import cache
from hashlib import sha256
import json
from pathlib import Path

from native_item_lifetime import activate
from native_items import NormalItem, build_result, build_used, decode_use
from native_purchase_store import MAX_RECEIPTS, Offer, PurchaseError, transaction_lock
from native_system_chat import build_system_chat
from renown_protocol import build_sync
from renown_state import credit

ITEMS = {2500009: 50, 3000015: 200}
ALLIANCE_CONDITION = 'if GetActorAllianceId()==0 then LuaSendNotice("加入盟会后才可使用名望令牌") return false else return true end'


@cache
def rule(template_id):
    rows = json.loads((Path(__file__).resolve().parent/'static/gifts/item_gift_rows.json').read_bytes())['items']
    row = rows[str(template_id)]
    if (row['other_effect'] != 'ActorIncFameValue(50*GetItemBatchUseCount())'
            or row['condition'] != (ALLIANCE_CONDITION if template_id == 2500009 else '')
            or (row['min_level'], row['max_level'], row['use_num'], row['batch_max'], row['cooldown']) != (51,0,1,999,ITEMS[template_id])
            or row['sex'] != [1,2,3] or row['careers'] != [-1]
            or any(row[k] for k in ('other_batch_effect','client_effect','preprocess','skill','quest',
                'extra_type','extra_param','multi_select','choose_num','use_rewards','gift_drop_ctrl',
                'reward_id','cost_item','cost_item_id','cost_item_counts'))):
        raise ValueError('原名望道具合同发生变化')
    return row


def handle(coordinator, mid, inner, *, replay_only=False):
    if mid != 0x3e80 or len(inner) < 29 or inner[28] not in (3,7,8):
        return None
    social = coordinator.social
    mall = social.mall
    if int.from_bytes(inner[16:24], 'big') != mall.actor:
        return None
    request = decode_use(inner)
    store = mall.store
    token = 'renownitem.'+coordinator.session_nonce+'.'+sha256(inner).hexdigest()
    with social.lock, transaction_lock(store):
        previous = store.state.receipts.get(token)
        if replay_only and previous is None:
            return None
        source = mall.items.bag.items.get((request['container'], request['position']))
        if previous is None and (type(source) is not NormalItem or source.template_id not in ITEMS):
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
            else:
                row = rule(template_id)
                quantity = request['batch'] or 1
                if (request['action'] != 3 or request['container'] != 2 or request['target_type'] or any(request['target'])
                        or request['reward'] or request['slots'] or request['amounts']
                        or not 1 <= quantity <= min(source.count, row['batch_max'])):
                    raise PurchaseError('名望道具仅支持背包内对自身使用。')
                if coordinator.role['level'] < row['min_level']:
                    raise PurchaseError('达到51级后才能使用名望道具。')
                if template_id == 2500009 and not social.membership(mall.actor)['alliance_id']:
                    raise PurchaseError('加入盟会后才可使用名望令牌。')
                activate(source, store.wall_clock())
                now = store.mono_clock()
                if now < store.state.gift_ready_at.get(template_id, 0):
                    raise PurchaseError('名望道具尚在冷却中。')
                if len(store.state.receipts) >= MAX_RECEIPTS:
                    raise PurchaseError('道具使用回执已满，名望道具未消耗。')
                proposed = deepcopy(store.state)
                credit(proposed, 50*quantity)
                proposed.items.remove(source)
                if source.count > quantity:
                    proposed.items.append(replace(source, count=source.count-quantity))
                bound = int(bool(source.flags & 1))
                marker = Offer(f'renownitem.{template_id}', template_id, 1, 'points', 0, bound)
                proposed.receipts[token] = dict(lines=[dict(asdict(marker), quantity=quantity)])
                proposed.gift_ready_at[template_id] = now+row['cooldown']/1000
                store._commit(proposed)
                mall._restore()
        except ValueError as error:
            return [build_system_chat(str(error), server_time=int(store.wall_clock())),
                    build_result(request['action'], -120008, template_id, request['callback'])]
        return [*mall.snapshot_packets(), build_sync(store.state.renown), build_used(template_id,quantity,bound),
                build_result(request['action'], 0, template_id, request['callback'])]

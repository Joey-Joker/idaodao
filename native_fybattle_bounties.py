"""原1080条商人悬赏，以已批准的本地刷新规则同档交付。"""
from copy import deepcopy
from datetime import datetime
from functools import cache
from hashlib import sha256
import json
from pathlib import Path

from mall_period_policy import LOCAL_TIME
from native_purchase_store import Offer, PurchaseError, transaction_lock

SOURCE = Path(__file__).parent/'static/gifts/fybattle_scope50_20261207/bounty1080.json'
SOURCE_SHA256 = 'cd75bf31d1bacff5339d7ddb888de99feba387ce0acc51ec0cf7ea548f255be2'
SHOPS = (4255, 4256, 4267)


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('馥郁悬赏原表或本地规则改变')
    return json.loads(raw)


def board(state, now):
    if state['phase'] != 'running' or now < state['started_at']:
        return []
    process = min(20, (now-state['started_at'])//600+1)
    local = datetime.fromtimestamp(now, LOCAL_TIME)
    day, weekday = local.strftime('%Y%m%d'), local.isoweekday()
    claimed = {(r['command']['day'], r['command']['progress'], r['command']['shop'])
               for r in state['receipts'].values() if r['command']['operation'] == 'bounty'}
    result = []
    for shop in SHOPS:
        eligible = [row for row in resources()['tasks'].values() if row['shop'] == shop
                    and row['process'] == process and (not row['weekdays'] or weekday in row['weekdays'])]
        if not eligible:
            continue
        total = sum(row['weight'] for row in eligible)
        seed = f'{state["instance_id"]}:{state["started_at"]}:{process}:{day}:{shop}'
        ticket = int.from_bytes(sha256(seed.encode('ascii')).digest(), 'big') % total
        for task in eligible:
            if ticket < task['weight']:
                break
            ticket -= task['weight']
        result.append(dict(task_id=task['id'], progress=process, day=day, shop=shop,
                           claimed=(day, process, shop) in claimed))
    return result


def validate_receipt(command, response, state):
    if (set(command) != {'operation', 'instance_id', 'task_id', 'progress', 'day', 'shop'}
            or type(command['task_id']) is not int or str(command['task_id']) not in resources()['tasks']
            or type(command['progress']) is not int or not 1 <= command['progress'] <= 20
            or type(command['day']) is not str or len(command['day']) != 8 or not command['day'].isascii()
            or not command['day'].isdigit() or type(command['shop']) is not int or command['shop'] not in SHOPS
            or set(response) != {'task_id', 'at', 'consumed', 'rewards', 'currency', 'amount'}
            or response['task_id'] != command['task_id'] or type(response['at']) is not int
            or response['at'] < state['started_at'] or response['currency'] != '15'):
        raise PurchaseError('馥郁悬赏回执字段无效')
    task = resources()['tasks'][str(command['task_id'])]
    choices = board(dict(state, phase='running'), response['at'])
    expected = dict(task_id=command['task_id'], progress=command['progress'], day=command['day'], shop=command['shop'])
    if not any({k:v for k,v in row.items() if k != 'claimed'} == expected for row in choices):
        raise PurchaseError('馥郁悬赏回执与本地原权重栏位不符')
    if response['rewards'] != task['rewards'] or response['amount'] != task['money']:
        raise PurchaseError('馥郁悬赏回执奖励与原表不符')
    consumed = response['consumed']
    if type(consumed) is not list or not consumed:
        raise PurchaseError('馥郁悬赏缺少原材料扣除回执')
    seen, count = set(), 0
    for row in consumed:
        if (type(row) is not dict or set(row) != {'guid', 'template_id', 'count', 'bound', 'expire_time'}
                or type(row['guid']) is not int or not 0 < row['guid'] < 2**64 or row['guid'] in seen
                or row['template_id'] != task['submit'] or type(row['count']) is not int or row['count'] <= 0
                or type(row['bound']) is not bool or type(row['expire_time']) is not int
                or not (row['expire_time'] == 0 or response['at'] < row['expire_time'] < 2**32)):
            raise PurchaseError('馥郁悬赏材料扣除回执无效')
        count += row['count']
        seen.add(row['guid'])
    if count != task['count']:
        raise PurchaseError('馥郁悬赏材料数量与原表不符')


class Bounties:
    def __init__(self, service):
        self.service = service
        self.backend = service.backend

    def complete(self, command, token):
        from native_fybattle_backend import CAPACITIES, MAX_MONEY, SECTION, pack, validate_state
        from native_fybattle_item_uses import ItemUses
        from native_fybattle_packets import initial
        from native_system_chat import build_system_chat
        backend, mall = self.backend, self.service.mall
        store = backend.store
        with transaction_lock(store):
            store.assert_current_save()
            original = backend._state()
            previous = ItemUses(backend)._begin(original, command, token)
            if previous is not None:
                notice = build_system_chat(f"悬赏交付成功，获得{previous['amount']}馥郁令及原定物品奖励。",
                                           server_time=int(store.wall_clock()))
                backend.last_packets = [*mall.snapshot_packets(), *initial(original['containers']), notice]
                return previous
            now = int(store.wall_clock())
            wanted = {k:command[k] for k in ('task_id', 'progress', 'day', 'shop')}
            entry = next((row for row in board(original, now)
                          if {k:row[k] for k in wanted} == wanted), None)
            if entry is None or entry['claimed']:
                raise PurchaseError('悬赏已变化或本栏位已经交付，请刷新')
            task = resources()['tasks'][str(command['task_id'])]
            proposed = deepcopy(store.state)
            state = proposed.identity['activities'][SECTION]
            from native_fybattle_crafting import progress
            state['progress']=progress(original)
            state['progress']['bounties']+=1
            bag = state['containers']['bag']
            remaining, consumed = task['count'], []
            available = sorted((row for row in bag if row['template_id'] == task['submit']
                               and (row['expire_time'] == 0 or now < row['expire_time'])),
                               key=lambda row:(not row['bound'], row['slot']))
            for row in available:
                take = min(remaining, row['count'])
                consumed.append(dict(guid=row['guid'], template_id=row['template_id'], count=take,
                                     bound=row['bound'], expire_time=row['expire_time']))
                row['count'] -= take
                remaining -= take
                if row['count'] == 0:
                    bag.remove(row)
                if remaining == 0:
                    break
            if remaining:
                raise PurchaseError('悬赏所需行囊材料不足或已到期')
            for tid, count in task['rewards']:
                item = resources()['reward_items'][str(tid)]
                if str(tid) in resources()['special_items']:
                    grant = dict(template_id=tid, count=count, bound=bool(item['flags']), expire_time=0, kind='normal')
                    pack(bag, [grant], CAPACITIES['bag'], lambda:backend._allocate(proposed))
                else:
                    offer = Offer(f'fybattle.bounty.{task["id"]}.{tid}', tid, count, 'points', 0, item['flags'])
                    store._offer(offer)
                    store._deliver(proposed, offer, 1)
            balance = state['wallets'].get('15', 0)+task['money']
            if balance > MAX_MONEY:
                raise PurchaseError('馥郁令超过本地持有上限')
            state['wallets']['15'] = balance
            response = dict(task_id=task['id'], at=now, consumed=consumed, rewards=deepcopy(task['rewards']),
                            currency='15', amount=task['money'])
            state['receipts'][token] = dict(command=deepcopy(command), response=deepcopy(response))
            validate_state(state)
            ordinary = [*mall.snapshot_packets(proposed),
                        build_system_chat(f"悬赏交付成功，获得{response['amount']}馥郁令及原定物品奖励。",
                                          server_time=now)]
            backend._commit(proposed, extra_packets=ordinary)
            mall._restore()
            return response

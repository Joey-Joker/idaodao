"""馥郁165配方、25货架和独立余额兑换的同档事务。"""
from copy import deepcopy
from functools import cache
from hashlib import sha256
import json
from pathlib import Path

from native_purchase_store import PurchaseError, transaction_lock

SOURCE = Path(__file__).parent/'static/gifts/fybattle_scope50_20261207/craft165_shop25.json'
SOURCE_SHA256 = '7b8769b3dd56dbd34b47a50c468bf5e781626b20c6c9be53f791a169c4ea680e'


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('馥郁打造及商店原资源或本地规则改变')
    return json.loads(raw)


def progress(state):
    if 'progress' in state:
        return deepcopy(state['progress'])
    return dict(version=1, bounties=sum(r['command']['operation']=='bounty' for r in state['receipts'].values()))


def level(state):
    return min(8, 1+progress(state)['bounties']//3)


def roll(generation, gate, ticket):
    from native_fybattle_identify import from_ticket
    group = resources()['generations'][str(generation)]
    if type(gate) is not int or not 0 <= gate < 1000:
        raise PurchaseError('馥郁打造词缀触发票据无效')
    if gate >= group['iAffix1Prob']:
        if ticket is not None:
            raise PurchaseError('未触发的馥郁词缀不应带抽样票据')
        return dict(generation=generation,ids=[],additions=[])
    return from_ticket(generation,ticket)


def validate_progress(value):
    if (type(value) is not dict or set(value) != {'version','bounties'} or value['version'] != 1
            or type(value['bounties']) is not int or not 0 <= value['bounties'] < 2**63):
        raise PurchaseError('馥郁陨照度累计悬赏账本无效')


def validate_receipt(command,response,state):
    operation=command['operation']
    if type(response.get('at')) is not int or response['at'] < state['started_at']:
        raise PurchaseError('馥郁制作购买回执时间无效')
    if operation=='fy_exchange':
        if (set(command) != {'operation','instance_id','amount'}
                or type(command['amount']) is not int or not 1 <= command['amount'] < 2**63
                or set(response) != {'at','amount','from_currency','to_currency'}
                or type(response['amount']) is not int or response['amount'] != command['amount'] or response['from_currency'] != '15'
                or response['to_currency'] != '31'):
            raise PurchaseError('馥郁余额兑换回执无效')
        return
    if operation not in ('fy_craft','fy_buy'):
        raise PurchaseError('馥郁制作购买操作无效')
    field,source=('craft_id','crafts') if operation=='fy_craft' else ('offer_id','shops')
    if (set(command) != {'operation','instance_id',field,'quantity'}
            or type(command[field]) is not int or str(command[field]) not in resources()[source]
            or type(command['quantity']) is not int or not 1 <= command['quantity'] <= 40):
        raise PurchaseError('馥郁制作购买回执命令无效')
    entry=resources()[source][str(command[field])]
    fields={'at','currency','cost','outputs'} | ({'consumed','level','rolls'} if operation=='fy_craft' else set())
    currency='15' if operation=='fy_craft' else str(entry['currency'])
    if (set(response) != fields or response['currency'] != currency
            or response['cost'] != entry['cost']*command['quantity']
            or type(response['outputs']) is not list or not response['outputs']):
        raise PurchaseError('馥郁制作购买回执金额无效')
    outputs=response['outputs']
    if sum(o['count'] for o in outputs) != entry['count']*command['quantity']:
        raise PurchaseError('馥郁制作购买回执数量无效')
    from native_fybattle_identify import validate_row
    seen=set()
    for row in outputs:
        validate_row(row)
        if (row['template_id'] != entry['target'] or type(row['guid']) is not int
                or not 0 < row['guid'] < 2**64 or row['guid'] in seen
                or type(row['count']) is not int or row['count']<=0
                or type(row['bound']) is not bool or row['expire_time'] != 0
                or row['kind'] != resources()['items'][str(entry['target'])]['catalog']['kind']
                or type(row['slot']) is not int or not 0 <= row['slot'] < 40):
            raise PurchaseError('馥郁制作购买回执物品无效')
        seen.add(row['guid'])
    if operation=='fy_buy':
        if not all(o['bound'] for o in outputs):
            raise PurchaseError('馥郁商店原绑定不符')
        return
    if type(response['level']) is not int or not entry['level'] <= response['level'] <= 8:
        raise PurchaseError('馥郁打造陨照度门槛回执无效')
    counts={}
    seen=set()
    if type(response['consumed']) is not list or not response['consumed']:
        raise PurchaseError('馥郁打造缺少原材料扣除')
    for row in response['consumed']:
        if (type(row) is not dict or set(row) != {'guid','template_id','count','bound','expire_time'}
                or type(row['guid']) is not int or not 0 < row['guid'] < 2**64 or row['guid'] in seen
                or type(row['template_id']) is not int or type(row['count']) is not int or row['count']<=0
                or type(row['bound']) is not bool or type(row['expire_time']) is not int
                or not (row['expire_time']==0 or response['at'] < row['expire_time'] < 2**32)):
            raise PurchaseError('馥郁打造扣料回执无效')
        seen.add(row['guid'])
        counts[row['template_id']]=counts.get(row['template_id'],0)+row['count']
    if counts != {tid:count*command['quantity'] for tid,count in entry['materials']}:
        raise PurchaseError('馥郁打造扣料数量与原配方不符')
    expected_bound=any(r['bound'] for r in response['consumed']) or resources()['items'][str(entry['target'])]['policy']['binding']==2
    if type(response['rolls']) is not list or len(response['rolls']) != command['quantity'] or len(outputs)!=command['quantity']:
        raise PurchaseError('馥郁打造抽样回执数量无效')
    for output,sample in zip(outputs,response['rolls'],strict=True):
        if (type(sample) is not dict or set(sample) != {'gate','ticket'}
                or output['bound'] != expected_bound or output['count'] != 1
                or output['affix'] != roll(entry['generation'],sample['gate'],sample['ticket'])):
            raise PurchaseError('馥郁打造词缀或绑定与原抽样不符')


class Crafting:
    def __init__(self,service):
        self.service=service
        self.backend=service.backend

    def execute(self,command,token):
        from native_fybattle_backend import SECTION,MAX_MONEY,CAPACITIES,pack,validate_state
        from native_fybattle_item_uses import ItemUses
        from native_fybattle_identify import choices
        from native_fybattle_packets import require_context
        from native_system_chat import build_system_chat
        operation=command['operation']
        if operation=='fy_exchange':
            if (type(command.get('amount')) is not int or not 1 <= command['amount'] <= MAX_MONEY
                    or set(command) != {'operation','instance_id','amount'}):
                raise PurchaseError('兑换数量应为正整数')
        elif operation in ('fy_craft','fy_buy'):
            field,source=('craft_id','crafts') if operation=='fy_craft' else ('offer_id','shops')
            if (set(command) != {'operation','instance_id',field,'quantity'}
                    or type(command.get(field)) is not int or str(command[field]) not in resources()[source]
                    or type(command.get('quantity')) is not int or not 1 <= command['quantity'] <= 40):
                raise PurchaseError('请选择本批原配方或货架及1至40份数量')
            entry=resources()[source][str(command[field])]
        else:
            raise PurchaseError('未知馥郁消费操作')
        backend,store=self.backend,self.backend.store
        with transaction_lock(store):
            store.assert_current_save()
            original=backend._state()
            require_context(store.state.travel,original,self.service.c.session_nonce)
            previous=ItemUses(backend)._begin(original,command,token)
            if previous is not None:
                return previous
            proposed=deepcopy(store.state)
            state=proposed.identity['activities'][SECTION]
            state['progress']=progress(original)
            now=int(store.wall_clock())
            bag=state['containers']['bag']
            if operation=='fy_exchange':
                amount=command['amount']
                if state['wallets'].get('15',0)<amount:
                    raise PurchaseError('馥郁令余额不足')
                if state['wallets'].get('31',0)+amount>MAX_MONEY:
                    raise PurchaseError('商店余额超过本地上限')
                state['wallets']['15']-=amount
                state['wallets']['31']=state['wallets'].get('31',0)+amount
                response=dict(at=now,amount=amount,from_currency='15',to_currency='31')
                message=f'已兑换{amount}商店余额。'
            else:
                currency='15' if operation=='fy_craft' else str(entry['currency'])
                cost=entry['cost']*command['quantity']
                if state['wallets'].get(currency,0)<cost:
                    raise PurchaseError('馥郁打造余额不足' if operation=='fy_craft' else '商店币种31余额不足，请先兑换')
                consumed=[]
                if operation=='fy_craft':
                    if level(state)<entry['level']:
                        raise PurchaseError('陨照度尚未达到原打造等级')
                    for tid,count in entry['materials']:
                        remaining=count*command['quantity']
                        candidates=sorted((r for r in bag if r['template_id']==tid
                            and (not r['expire_time'] or now<r['expire_time'])),key=lambda r:(not r['bound'],r['slot']))
                        for row in candidates:
                            take=min(remaining,row['count'])
                            consumed.append(dict(guid=row['guid'],template_id=tid,count=take,bound=row['bound'],expire_time=row['expire_time']))
                            row['count']-=take
                            remaining-=take
                            if row['count']==0:bag.remove(row)
                            if remaining==0:break
                        if remaining:raise PurchaseError('原配方材料不足或已到期')
                state['wallets'][currency]-=cost
                item=resources()['items'][str(entry['target'])]
                bound=True if operation=='fy_buy' else any(r['bound'] for r in consumed) or item['policy']['binding']==2
                outputs,samples=[],[]
                # 先按同模板、绑定位预检全部容量，失败不抽样。
                grants=[dict(template_id=entry['target'],count=entry['count'],bound=bound,expire_time=0,kind=item['catalog']['kind'])
                        for _ in range(command['quantity'])]
                pack(deepcopy(bag),grants,CAPACITIES['bag'],lambda:0)
                for grant in grants:
                    if operation=='fy_craft':
                        gate=backend.randbelow(1000)
                        ticket=backend.randbelow(sum(choices(entry['generation'])[1])) if gate<resources()['generations'][str(entry['generation'])]['iAffix1Prob'] else None
                        grant['affix']=roll(entry['generation'],gate,ticket)
                        samples.append(dict(gate=gate,ticket=ticket))
                    before={r['guid']:r['count'] for r in bag}
                    pack(bag,[grant],CAPACITIES['bag'],lambda:backend._allocate(proposed))
                    for row in bag:
                        added=row['count']-before.get(row['guid'],0)
                        if added:
                            existing=next((r for r in outputs if r['guid']==row['guid']),None)
                            if existing is None:outputs.append(dict(deepcopy(row),count=added))
                            else:existing['count']+=added
                response=dict(at=now,currency=currency,cost=cost,outputs=outputs)
                if operation=='fy_craft':response.update(consumed=consumed,level=level(state),rolls=samples)
                message=f'打造完成{command["quantity"]}件装备。' if operation=='fy_craft' else f'购买成功，共{command["quantity"]}份。'
            state['receipts'][token]=dict(command=deepcopy(command),response=deepcopy(response))
            validate_state(state)
            notice=build_system_chat(message,server_time=now)
            backend._commit(proposed,extra_packets=[notice])
            return response

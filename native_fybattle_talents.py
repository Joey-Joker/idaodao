"""馥郁64天赋的批量学习、原属性和入场招财事务。"""
from copy import deepcopy
from dataclasses import replace
from functools import cache
from hashlib import sha256
import json
from pathlib import Path

from native_purchase_store import PurchaseError, transaction_lock

SOURCE=Path(__file__).parent/'static/gifts/fybattle_scope50_20261207/talents64.json'
SOURCE_SHA256='cbf4575e5f117df0e13d4ae492c91a1d1d6f846d24aceef2b6f53c24f93a7b03'
BOOKS=(10520094,10510730)
MONSTER_DEFENSE=frozenset((23,24,25))
PLAYER_DEFENSE=frozenset((26,27,28))
MONSTER_DAMAGE=frozenset((43,44,45))
PLAYER_DAMAGE=frozenset((56,57,58))
DAMAGE_EFFECTS=MONSTER_DEFENSE|PLAYER_DEFENSE|MONSTER_DAMAGE|PLAYER_DAMAGE


@cache
def resources():
    raw=SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:
        raise ValueError('馥郁64天赋原资源或本地规则改变')
    return json.loads(raw)


def learned(state):
    return state['talents']['learned'] if 'talents'in state else []


def validate(value):
    if (type(value) is not dict or set(value)!={'version','learned'} or value['version']!=1
            or type(value['learned']) is not list or any(type(i) is not int for i in value['learned'])
            or value['learned']!=sorted(set(value['learned']))
            or any(str(i) not in resources()['talents'] for i in value['learned'])):
        raise PurchaseError('馥郁已学天赋账本无效')
    known=set(value['learned'])
    if any(not set(resources()['talents'][str(i)]['requirements'])<=known for i in known):
        raise PurchaseError('馥郁已学天赋缺少原前置或前一级')


def ordered(ids,before):
    if (type(ids) is not list or not 1<=len(ids)<=64
            or any(type(i) is not int or str(i) not in resources()['talents'] for i in ids)
            or len(set(ids))!=len(ids)):
        raise PurchaseError('请选择1至64个不同的原天赋节点')
    known=set(before)
    if known.intersection(ids):
        raise PurchaseError('所选天赋已有学成节点，请刷新')
    remaining=set(ids);result=[]
    while remaining:
        ready=sorted(i for i in remaining if set(resources()['talents'][str(i)]['requirements'])<=known)
        if not ready:
            raise PurchaseError('天赋原前置或前一级尚未满足')
        result.extend(ready);known.update(ready);remaining.difference_update(ready)
    return result


def entry_money(state):
    return max((amount for key,amount in resources()['entry_money'].items() if int(key) in learned(state)),default=0)


def attribute_sources(state):
    result=[]
    for tid in learned(state):
        aid=resources()['talents'][str(tid)]['attribute']
        if aid:
            row=deepcopy(resources()['attributes'][str(aid)]['normalized'])
            row.update(source_key='fybattle_talent:'+str(tid),explicit_rating=0,explicit_pve_rating=0)
            result.append(row)
    return result


def damage_effects(state):
    from decimal import Decimal
    known=set(learned(state))
    unit=Decimal('0.01')
    return dict(outgoing_npc=unit*len(known&MONSTER_DAMAGE),
        outgoing_player=unit*len(known&PLAYER_DAMAGE),
        incoming_npc=unit*len(known&MONSTER_DEFENSE),
        incoming_player=unit*len(known&PLAYER_DEFENSE))


def effect_status(talent_id):
    row=resources()['talents'][str(talent_id)]
    return 'active_local_combat' if talent_id in DAMAGE_EFFECTS else row['effect_status']


def validate_receipt(command,response,state):
    if (set(command)!={'operation','instance_id','ids'} or command['operation']!='fy_learn'
            or set(response)!={'at','before','learned','consumed','book_count'}
            or type(response['at']) is not int or response['at']<state['started_at']):
        raise PurchaseError('馥郁天赋学习回执结构无效')
    validate(dict(version=1,learned=response['before']))
    if response['learned']!=ordered(command['ids'],response['before']):
        raise PurchaseError('馥郁天赋学习回执顺序无效')
    if not set(response['before']+response['learned'])<=set(learned(state)):
        raise PurchaseError('馥郁天赋学习回执未记入本人账本')
    cost=sum(resources()['talents'][str(i)]['materials'][0][1] for i in response['learned'])
    if type(response['book_count']) is not int or response['book_count']!=cost:
        raise PurchaseError('馥郁天赋回执耗书不符')
    rows=response['consumed']
    if type(rows) is not list or not rows:
        raise PurchaseError('馥郁天赋缺少耗书实物回执')
    seen=set()
    for row in rows:
        if (type(row) is not dict or set(row)!={'guid','template_id','count','container','bound','expire_time'}
                or type(row['guid']) is not int or not 0<row['guid']<2**64 or row['guid'] in seen
                or type(row['template_id']) is not int or row['template_id'] not in BOOKS
                or type(row['count']) is not int or not 1<=row['count']<=9999
                or type(row['container']) is not int or row['container'] not in (2,42)
                or row['template_id']==10520094 and row['container']!=2
                or type(row['bound']) is not bool or type(row['expire_time']) is not int
                or not (row['expire_time']==0 or response['at']<row['expire_time']<2**32)):
            raise PurchaseError('馥郁天赋耗书实物回执无效')
        seen.add(row['guid'])
    if sum(r['count'] for r in rows)!=cost:
        raise PurchaseError('馥郁天赋实际耗书与原费用不符')


class Talents:
    def __init__(self,service):
        self.service=service
        self.backend=service.backend

    def learn(self,command,token):
        from native_fybattle_backend import SECTION,validate_state
        from native_fybattle_item_uses import ItemUses
        from native_fybattle_packets import require_context
        from native_items import build_update
        from native_system_chat import build_system_chat
        store=self.backend.store
        if set(command)!={'operation','instance_id','ids'} or command['operation']!='fy_learn':
            raise PurchaseError('馥郁天赋学习命令无效')
        with transaction_lock(store):
            store.assert_current_save()
            original=self.backend._state()
            require_context(store.state.travel,original,self.service.c.session_nonce)
            previous=ItemUses(self.backend)._begin(original,command,token)
            if previous is not None:
                return previous
            ids=ordered(command['ids'],learned(original))
            cost=sum(resources()['talents'][str(i)]['materials'][0][1] for i in ids)
            proposed=deepcopy(store.state)
            state=proposed.identity['activities'][SECTION]
            now=int(store.wall_clock());remaining=cost;consumed=[]
            bag=state['containers']['bag']
            candidates=sorted((r for r in bag if r['template_id']==10510730
                and (not r['expire_time'] or now<r['expire_time'])),key=lambda r:(not r['bound'],r['slot']))
            for row in candidates:
                take=min(remaining,row['count'])
                consumed.append(dict(guid=row['guid'],template_id=row['template_id'],count=take,
                    container=42,bound=row['bound'],expire_time=row['expire_time']))
                row['count']-=take;remaining-=take
                if row['count']==0:bag.remove(row)
                if remaining==0:break
            changed=[];cleared=[]
            if remaining:
                from native_fybattle_transfer import base_item
                candidates=sorted((i for i in proposed.items if i.container==2 and i.template_id in BOOKS
                    and (not i.expire_time or now<i.expire_time)),key=lambda i:(not i.flags&1,i.position))
                for item in candidates:
                    # 旧原表材料仍在普通背包；当前书须沿已冻结基础normal契约。
                    from native_items import NormalItem,item_wire
                    if type(item) is not NormalItem or (item.template_id==10510730 and not base_item(item)):
                        raise PurchaseError('绝智书实物不符合原基础物品结构')
                    if item.template_id==10520094 and item_wire(item)!=item_wire(NormalItem(item.template_id,item.guid,
                            item.count,item.position,container=2,flags=item.flags&1,expire_time=item.expire_time)):
                        raise PurchaseError('旧绝智书附加状态尚未恢复')
                    take=min(remaining,item.count)
                    consumed.append(dict(guid=item.guid,template_id=item.template_id,count=take,
                        container=2,bound=bool(item.flags&1),expire_time=item.expire_time))
                    proposed.items.remove(item);remaining-=take
                    if item.count>take:
                        revised=replace(item,count=item.count-take);proposed.items.append(revised);changed.append(revised)
                    else:cleared.append((2,item.position))
                    if remaining==0:break
            if remaining:
                raise PurchaseError('有效绝智书不足，整批天赋未学习')
            state['talents']=dict(version=1,learned=sorted(learned(original)+ids))
            response=dict(at=now,before=list(learned(original)),learned=ids,consumed=consumed,book_count=cost)
            state['receipts'][token]=dict(command=deepcopy(command),response=deepcopy(response))
            validate_state(state)
            prepared=self.service.prepare_profile(proposed)
            packets=[build_system_chat(f'已学习{len(ids)}个天赋节点，消耗{cost}本绝智书。',server_time=now)]
            if changed or cleared:packets.append(build_update(changed,clear=cleared))
            if prepared is not None:packets.extend(prepared[1])
            self.backend._commit(proposed,extra_packets=packets)
            self.service.install_profile(prepared)
            return response

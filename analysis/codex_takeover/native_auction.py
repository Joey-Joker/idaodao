"""本地商品拍卖：物品托管、银两交易和邮件，与角色存档联合提交。"""
from copy import deepcopy
from dataclasses import replace
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re
import struct

import auction_protocol as wire
from family_warehouse import stored_item, place_reward
from native_items import NormalItem, EquipmentItem, item_wire
from native_purchase_store import (FamilySavePending, MAX_MONEY, PurchaseError, commit_family_saves,
    integer, purchase_save_guard, read_purchase_save, row, transaction_lock, _replace_purchase_bytes)
from native_system_chat import build_system_chat
from skill_protocol import response

WORLD_FILE = 'offline_commodity_auction.json'
MAX_WORLD_BYTES = 2 * 1024 * 1024
MAIL_PREFIX = 0x79 << 48
MAX_TIME = 2**31 - 1


@lru_cache(maxsize=1)
def rules():
    return json.loads((Path(__file__).parent / 'static/social/auction_rules_20261204.json').read_bytes())


def initial():
    return dict(version=1, next_id=1, lots={}, point_lots={}, mail={}, receipts={}, daily={}, history=[])


def validate(state):
    if type(state) is not dict or state.keys() != initial().keys() or state['version'] != 1:
        raise PurchaseError('商品拍卖存档结构无效')
    next_id = integer(state['next_id'], 1, (1 << 48)-1, '拍卖流水号')
    for field in ('lots', 'point_lots', 'mail', 'receipts', 'daily'):
        if type(state[field]) is not dict:
            raise PurchaseError('商品拍卖账本无效')
    if len(state['receipts']) > 4096 or type(state['history']) is not list or len(state['history']) > 100:
        raise PurchaseError('商品拍卖历史超出容量')
    for key, lot in state['lots'].items():
        if type(lot) is not dict or lot.keys() != {'id','seller','name','item','count','price','opened','expires','anonymous'}:
            raise PurchaseError('商品拍卖记录无效')
        integer(lot['id'], 1, next_id-1, '拍品编号')
        if str(lot['id']) != key:
            raise PurchaseError('拍品编号与索引不一致')
        integer(lot['seller'], 1, 2**64-1, '拍品卖家')
        integer(lot['count'], 1, 65535, '拍品数量')
        integer(lot['price'], 1, rules()['limits']['max_unit'], '拍品单价')
        integer(lot['opened'], 1, MAX_TIME, '上架时间')
        integer(lot['expires'], lot['opened']+1, MAX_TIME, '下架时间')
        integer(lot['anonymous'], 0, 1, '匿名上架')
        if type(lot['name']) is not str or len(lot['name'].encode('utf8')) > 31 or '\0' in lot['name']:
            raise PurchaseError('拍品卖家名称无效')
        item = stored_item(lot['item'])
        if item.flags != 0 or lot['count'] != (item.count if type(item) is NormalItem else 1):
            raise PurchaseError('拍品托管数量或绑定状态无效')
        policy=rules()['items'].get(str(item.template_id))
        if policy is None or not policy['silver'] or policy['binding']==2:
            raise PurchaseError('银两拍品不在原商品目录中')
        item_wire(item)
    for key, message in state['mail'].items():
        if type(message) is not dict or message.keys() != {'actor','sent','read_at','title','text','item','money','currency','claimed'}:
            raise PurchaseError('拍卖邮件存档无效')
        if type(key) is not str or not key.isascii() or not key.isdecimal():
            raise PurchaseError('拍卖邮件编号无效')
        integer(int(key), MAIL_PREFIX+1, MAIL_PREFIX+next_id-1, '拍卖邮件编号')
        integer(message['actor'], 1, 2**64-1, '拍卖邮件收件人')
        integer(message['sent'], 1, MAX_TIME, '拍卖邮件时间')
        integer(message['read_at'], message['sent'] if message['read_at'] else 0, MAX_TIME, '拍卖邮件读取时间')
        integer(message['money'], 0, MAX_MONEY, '拍卖邮件银两')
        if message['currency'] not in ('silver','bound_points'):
            raise PurchaseError('拍卖邮件货币无效')
        if type(message['claimed']) is not bool or message['claimed'] and not message['read_at'] and (message['item'] or message['money']):
            raise PurchaseError('拍卖邮件领取状态无效')
        if (type(message['title']) is not str or len(message['title'].encode('utf8')) > 63
                or type(message['text']) is not str or len(message['text'].encode('utf8')) > 1023
                or bool(message['item']) and message['money']):
            raise PurchaseError('拍卖邮件附件无效')
        if message['item'] is not None:
            item_wire(stored_item(message['item']))
    for key, receipt in state['receipts'].items():
        if (type(key) is not str or re.fullmatch('[0-9a-f]{64}', key) is None or type(receipt) is not list
                or len(receipt) != 2 or type(receipt[0]) is not int or receipt[0] not in (wire.SELL,wire.BUY,wire.CANCEL,0x7727,0x7729)
                or type(receipt[1]) is not str or re.fullmatch('(?:[0-9a-f]{2})+',receipt[1]) is None):
            raise PurchaseError('拍卖交易回执无效')
    for actor, value in state['daily'].items():
        if type(actor) is not str or not actor.isascii() or not actor.isdecimal() or str(int(actor)) != actor:
            raise PurchaseError('拍卖次数角色无效')
        integer(int(actor), 1, 2**64-1, '拍卖次数角色')
        if type(value) is not list or len(value) != 2:
            raise PurchaseError('拍卖次数记录无效')
        integer(value[0], 0, MAX_TIME, '拍卖次数日期')
        integer(value[1], 0, rules()['limits']['daily'], '拍卖上架次数')
    for entry in state['history']:
        if type(entry) is not list or len(entry) != 4:
            raise PurchaseError('拍卖成交历史无效')
        for value, maximum in zip(entry, (2**32-1, rules()['limits']['max_unit'], 65535, MAX_TIME)):
            integer(value, 1, maximum, '拍卖成交历史')
    from commodity_point_auction import validate_lots
    validate_lots(state['point_lots'],next_id)
    if state['lots'].keys() & state['point_lots'].keys():
        raise PurchaseError('银两和点券拍品编号重复')


def encode_world(state):
    validate(state)
    raw = json.dumps(state, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf8')
    if len(raw) > MAX_WORLD_BYTES:
        raise PurchaseError('商品拍卖存档已达到容量上限')
    return raw


def world(root):
    from native_inventory_store import no_duplicate_keys
    raw = read_purchase_save(root / WORLD_FILE)
    if raw is None:
        return initial()
    if len(raw) > MAX_WORLD_BYTES:
        raise PurchaseError('商品拍卖存档超过容量')
    try:
        state = json.loads(raw, object_pairs_hook=no_duplicate_keys)
        validate(state)
    except (ValueError, TypeError, KeyError) as error:
        raise PurchaseError(f'商品拍卖存档无效：{error}') from error
    return state


def commit(root, state, changes=()):
    for store,_ in changes:
        if store.persisted_sha256 is None:
            store._commit(deepcopy(store.state))
    if not (root / WORLD_FILE).exists():
        _replace_purchase_bytes(root / WORLD_FILE, encode_world(initial()))
    commit_family_saves(root, changes, auction_state=state)


def add_mail(state, actor, now, kind, *, item=None, money=0, points=False):
    mail = rules()['mail'][int(points)]
    title, text = {'buy': (1,2), 'sell': (3,4), 'expire': (5,6), 'cancel': (7,8), 'return': (9,9)}[kind]
    mail_id = MAIL_PREFIX + state['next_id']
    state['next_id'] += 1
    state['mail'][str(mail_id)] = dict(actor=actor, sent=now, read_at=0, title=mail[title], text=mail[text],
                                      item=None if item is None else row(item), money=money,
                                      currency='bound_points' if points else 'silver',claimed=item is None and not money)


def settle(root, state, now, policies):
    expired = [key for key, lot in state['lots'].items() if now >= lot['expires']]
    for key in expired:
        lot = state['lots'].pop(key)
        add_mail(state, lot['seller'], lot['expires'], 'expire', item=stored_item(lot['item']))
    from commodity_point_auction import stage_settlement
    changed,changes = stage_settlement(root,state,now,policies)
    if expired or changed:
        commit(root, state, changes)


def mail_rows(store):
    with purchase_save_guard:
        state = world(store.path.parent)
        settle(store.path.parent, state, int(store.wall_clock()),store.policies)
        rows = []
        for key, message in state['mail'].items():
            if message['actor'] != store.actor:
                continue
            item = None if message['claimed'] or message['item'] is None else stored_item(message['item'])
            money = 0 if message['claimed'] else message['money']
            rows.append(dict(id=int(key), sender=rules()['mail'][0][0], title=message['title'], text=message['text'],
                sent=message['sent'], expires=MAX_TIME, read_at=message['read_at'], claimed=message['claimed'],
                exact_attachments=[] if item is None else [item],
                money_attachments=[] if not money else [(2 if message['currency']=='bound_points' else 0,money)],
                commodity_auction=True))
        return rows


def update_mail(mailbox, incoming, now, mode, slot):
    import family_drunk_mail_protocol as mailwire
    store, mall = mailbox.store, mailbox.mall
    with transaction_lock(store), purchase_save_guard:
        store.assert_current_save()
        state = world(store.path.parent)
        message = state['mail'].get(str(incoming['id']))
        if message is None or message['actor'] != store.actor:
            raise PurchaseError('拍卖邮件不存在')
        draft = deepcopy(store.state)
        granted = mode is not None and not message['claimed']
        if mode is not None and (slot not in (None,0) or mode == mailwire.CLAIM_ITEM and message['item'] is None
                or mode == mailwire.CLAIM_MONEY and not message['money']):
            raise PurchaseError('拍卖邮件附件类型无效')
        if granted:
            if message['item'] is not None:
                item, = store._items([message['item']])
                item = replace(item, guid=store.allocate_guid(draft, store.inventory_guids(draft)))
                if not place_reward(draft, item, store.policies):
                    raise PurchaseError('背包空间不足，拍卖物品仍在邮件中。')
            if message['money']:
                currency = message['currency']
                amount = draft.wallets.get(currency, 0) + message['money']
                integer(amount, 0, MAX_MONEY, '领取拍卖银两后的余额')
                draft.wallets[currency] = amount
            message['claimed'] = True
        message['read_at'] = message['read_at'] or max(now, message['sent'])
        commit(store.path.parent, state, [(store,draft)] if granted else [])
    mall._restore()
    if mode is None:
        return [mailwire.read_mail(mall.actor, mailbox.role['name'], dict(incoming, read_at=message['read_at']))]
    return [*(mall.snapshot_packets() if granted else []), *([mall.money()] if granted and message['money'] else []),
            mailwire.claim_result(incoming['id'])]


def delete_mail(mailbox,ids):
    import family_drunk_mail_protocol as mailwire
    from personal_mail import MAIL_PREFIX as PERSONAL_PREFIX
    store=mailbox.store
    if any(mid >> 48 not in (MAIL_PREFIX >> 48,PERSONAL_PREFIX >> 48) for mid in ids):
        raise PurchaseError('只能删除已领取附件的商品拍卖邮件或个人邮件。')
    with transaction_lock(store),purchase_save_guard:
        store.assert_current_save()
        state=world(store.path.parent);draft=deepcopy(store.state);changed=False
        for mid in set(ids):
            if mid >> 48==MAIL_PREFIX >> 48:
                message=state['mail'].get(str(mid))
                if message is None:continue
                if message['actor']!=store.actor:raise PurchaseError('只能删除自己的拍卖邮件。')
                if not message['claimed']:raise PurchaseError('请先领取邮件附件。')
                del state['mail'][str(mid)];changed=True
            else:
                inbox=draft.social['personal_mail']['inbox'];key=f'{mid:016x}'
                message=inbox.get(key)
                if message is None:continue
                if any(message['attachments'])or message['charge']:raise PurchaseError('请先领取邮件附件。')
                del inbox[key];changed=True
        if changed:commit(store.path.parent,state,[(store,draft)]if draft!=store.state else [])
    mailbox.unread_gifts.difference_update(ids)
    return [mailwire.delete_result()]


class AuctionHouse:
    def __init__(self, social, family_auction=None):
        self.social, self.mall = social, social.mall
        self.root = social.root
        self.family_auction = family_auction
        self.balances = dict(self.store.state.wallets)
        self.outbid_notices = set()
        self.deal_notices = set()

    @property
    def store(self):
        return self.mall.store

    def _item(self, lot):
        item, = self.store._items([lot['item']])
        return item

    def poll_replies(self):
        if not (self.root / WORLD_FILE).exists():return []
        try:
            with transaction_lock(self.store),purchase_save_guard:
                state=world(self.root)
                settle(self.root,state,int(self.store.wall_clock()),self.store.policies)
                balances=dict(self.store.state.wallets)
                notifications=[]
                for lot in state['point_lots'].values():
                    bid=lot['bids'].get(str(self.store.actor))
                    if bid and lot['bidder']!=self.store.actor and not bid[2]:
                        marker=(lot['id'],bid[0],bid[1])
                        if marker not in self.outbid_notices:
                            self.outbid_notices.add(marker)
                            notifications.append(response(0x772f,struct.pack('>QIiii',lot['id'],
                                lot['item']['template_id'],bid[0],lot['price'],lot['expires'])))
                    if lot['seller']==self.store.actor and lot['settled']and lot['bidder']and lot['id']not in self.deal_notices:
                        self.deal_notices.add(lot['id'])
                        notifications.append(response(0x7730,struct.pack('>QIii',lot['id'],lot['item']['template_id'],lot['count'],lot['price'])))
        except (OSError,PurchaseError)as error:
            self.social.emit('commodity_auction_poll_failed',actor=self.store.actor,reason=str(error))
            return []
        if balances==self.balances:return notifications
        self.balances=balances
        self.mall._restore()
        return [self.mall.money(),self.mall.account(),*notifications]

    def handle_request(self, mid, packet, *, _recovering=False):
        from commodity_point_auction import REQUESTS, handle
        if mid in REQUESTS:
            return handle(self,mid,packet,recovering=_recovering)
        if mid not in wire.REQUESTS:
            return None
        try:
            request = wire.decode(mid, packet, self.store.actor)
        except ValueError:
            return []
        now = int(self.store.wall_clock())
        try:
            with transaction_lock(self.store), purchase_save_guard:
                self.store.assert_current_save()
                state = world(self.root)
                settle(self.root, state, now,self.store.policies)
                if mid in (wire.SELL, wire.BUY, wire.CANCEL):
                    return self._trade(mid, packet, request, state, now)
                return self._query(mid, request, state, now)
        except FamilySavePending:
            if not _recovering:
                return self.handle_request(mid,packet,_recovering=True)
            return [self._error_reply(mid,request,now),build_system_chat(
                '拍卖交易已登记，存档恢复后请刷新列表。',server_time=now)]
        except (OSError, PurchaseError) as error:
            self.social.emit('commodity_auction_failed', actor=self.store.actor, request=mid, reason=str(error))
            return [self._error_reply(mid,request,now),build_system_chat(str(error),server_time=now)]

    def _error_reply(self,mid,request,now):
        if mid in (wire.SELL,wire.BUY,wire.CANCEL):
            return wire.result(mid,request,wire.REJECT)
        if mid in (wire.QUERY,wire.OWN):
            return wire.listing_packet(wire.QUERY_RSP if mid==wire.QUERY else wire.OWN_RSP,error=wire.REJECT)
        return self._query(mid,request,initial(),now,error=wire.REJECT)[0]

    def _token(self, packet):
        return sha256(self.mall.nonce.encode() + b':commodity-auction:' + packet).hexdigest()

    def _trade(self, mid, packet, request, state, now):
        token = self._token(packet)
        if token in state['receipts']:
            self.mall._restore()
            self.balances = dict(self.store.state.wallets)
            return [*self.mall.snapshot_packets(),self.mall.money(),bytes.fromhex(state['receipts'][token][1])]
        draft = deepcopy(self.store.state)
        if mid == wire.SELL:
            self._sell(request, state, draft, now)
        else:
            lot = state['lots'].get(str(request['record']))
            if lot is None:
                raise PurchaseError('拍品已成交、下架或过期，请刷新列表。')
            if mid == wire.CANCEL:
                if lot['seller'] != self.store.actor:
                    raise PurchaseError('只能撤下自己上架的商品。')
                add_mail(state, self.store.actor, now, 'cancel', item=self._item(lot))
                del state['lots'][str(lot['id'])]
            else:
                self._buy(request, state, draft, lot, now)
        reply = wire.result(mid, request)
        state['receipts'][token] = [mid, reply.hex()]
        if len(state['receipts']) > 4096:
            del state['receipts'][next(iter(state['receipts']))]
        commit(self.root, state, [(self.store,draft)])
        self.mall._restore()
        self.balances = dict(self.store.state.wallets)
        return [*self.mall.snapshot_packets(), self.mall.money(), reply]

    def _sell(self, request, state, draft, now):
        count, price, duration = request['count'], request['price'], request['duration']
        terms = rules()
        item = next((i for i in draft.items if i.container == 2 and i.position == request['slot']),None)
        if item is None or type(item) not in (NormalItem,EquipmentItem):
            raise PurchaseError('上架物品不在普通背包中。')
        policy = terms['items'].get(str(item.template_id))
        if policy is None or not policy['silver'] or item.flags or policy['binding'] == 2:
            raise PurchaseError('绑定物品或该物品不能拍卖。')
        if item.expire_time or item.expire_duration:
            raise PurchaseError('限时物品不能上架。')
        available = item.count if type(item) is NormalItem else 1
        integer(count, 1, available, '上架数量')
        integer(price, 1, terms['limits']['max_unit'], '上架单价')
        integer(price*count, 1, terms['limits']['max_total'], '上架总价')
        integer(request['anonymous'], 0, 1, '匿名上架')
        if str(duration) not in terms['storage']:
            raise PurchaseError('保管时长无效。')
        mine = sum(lot['seller']==self.store.actor for lot in state['lots'].values())
        mine += sum(lot['seller']==self.store.actor and not lot['settled'] for lot in state['point_lots'].values())
        if mine >= terms['limits']['onsale']:
            raise PurchaseError('在售商品已达到50单上限。')
        day = (now + 28800)//86400
        previous = state['daily'].get(str(self.store.actor), [day,0])
        times = previous[1] if previous[0] == day else 0
        if times >= terms['limits']['daily']:
            raise PurchaseError('今日上架次数已达到上限。')
        storage = terms['storage'][str(duration)]
        fee = storage['base'] + price*count*storage['percent']//100
        if draft.wallets.get('silver',0) < fee:
            raise PurchaseError('银两不足以支付保管费。')
        draft.wallets['silver'] = draft.wallets.get('silver',0)-fee
        escrow = replace(item,count=count) if type(item) is NormalItem else item
        if count == available:
            draft.items.remove(item)
        else:
            draft.items[draft.items.index(item)] = replace(item,count=available-count)
            escrow = replace(escrow,guid=self.store.allocate_guid(draft,self.store.inventory_guids(draft)))
        rid = state['next_id']
        state['next_id'] += 1
        state['lots'][str(rid)] = dict(id=rid,seller=self.store.actor,name=self.social.role['name'],item=row(escrow),
            count=count,price=price,opened=now,expires=now+storage['hours']*3600,anonymous=request['anonymous'])
        state['daily'][str(self.store.actor)] = [day,times+1]

    def _buy(self, request, state, draft, lot, now):
        if lot['seller'] == self.store.actor:
            raise PurchaseError('不能购买自己上架的商品。')
        count = integer(request['count'],1,lot['count'],'购买数量')
        total = lot['price']*count
        if draft.wallets.get('silver',0) < total:
            raise PurchaseError('银两不足。')
        draft.wallets['silver'] -= total
        item = self._item(lot)
        if type(item) is NormalItem:
            item = replace(item,count=count)
        if rules()['items'][str(item.template_id)]['trade_bound']:
            item = replace(item,flags=1)
        tax = rules()['tax']
        proceeds = max(0,total-tax['base']-total*tax['percent']//100)
        add_mail(state,self.store.actor,now,'buy',item=item)
        add_mail(state,lot['seller'],now,'sell',money=proceeds)
        state['history'].append([item.template_id,lot['price'],count,now])
        state['history'] = state['history'][-rules()['limits']['history']:]
        if count == lot['count']:
            del state['lots'][str(lot['id'])]
        else:
            lot['count'] -= count
            lot['item'] = row(replace(self._item(lot),count=lot['count']))

    def _query(self, mid, request, state, now, *, error=0):
        if mid in (wire.QUERY,wire.OWN):
            lots = list(state['lots'].values())
            if mid == wire.OWN:
                lots = [lot for lot in lots if lot['seller'] == self.store.actor]
                start,count,rsp = 0,50,wire.OWN_RSP
            else:
                lots = [lot for lot in lots if self._matches(request,lot)]
                order = request['order']
                lots.sort(key=lambda lot:(lot['price'] if order == 1 else lot['expires'] if order == 2 else lot['id'],lot['id']),reverse=not request['ascending'])
                start,count,rsp = request['start'],request['count'],wire.QUERY_RSP
            page = [wire.listing(lot,self._item(lot)) for lot in lots[start:start+count]]
            return [wire.listing_packet(rsp,page,error=error,total=len(lots),start=start)]
        if mid == wire.SELL_TIMES:
            day,times = state['daily'].get(str(self.store.actor),[0,0])
            if day != (now+28800)//86400:
                times = 0
            return [response(wire.SELL_TIMES_RSP,struct.pack('>iIIHHHi',error,0,now,times,0,0,0))]
        if mid == wire.PRICE_LIMIT:
            return [response(wire.PRICE_LIMIT_RSP,struct.pack('>iq',error,rules()['limits']['equipment_price']))]
        if mid == wire.LOWEST:
            prices = [lot['price'] for lot in state['lots'].values() if lot['item']['template_id'] == request['value']]
            return [response(wire.LOWEST_RSP,struct.pack('>iIq',error,request['value'],min(prices,default=0)))]
        queries = request['history']
        values = []
        for tid,query,special in queries:
            history = [r for r in state['history'] if r[0] == tid] if not special else []
            price = sum(r[1]*r[2] for r in history)//sum(r[2] for r in history) if history else 0
            values.append(struct.pack('>i',error)+query+struct.pack('>q',price) if mid == wire.HISTORY else query+struct.pack('>iq',error,price))
        return [response(wire.HISTORY_RSP if mid == wire.HISTORY else wire.MULTI_HISTORY_RSP,
                         (b'' if mid == wire.HISTORY else struct.pack('>ii',error,len(values)))+b''.join(values))]

    def _matches(self, query, lot):
        item = rules()['items'][str(lot['item']['template_id'])]
        categories = (query['mask'] & ((1 << 40)-1)) | query['ext'] << 40
        quality = query['mask'] >> 56
        return (query['name'] in item['name'] and query['low'] <= item['level']
            and (query['high'] <= 0 or item['level'] <= query['high'])
            and (not categories or categories & (1 << item['category']))
            and (not quality or quality & (1 << item['quality']))
            and (not query['gender'] or any(query['gender'] & (1 << (g-1)) for g in item['genders']))
            and not query['affixes'] and query['actor'] in (0,lot['seller']))

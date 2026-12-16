"""普通点券拍卖7725..7736；原BidAuctionItemTable决定起价、封顶和流拍补偿。"""
from copy import deepcopy
from dataclasses import replace
import struct

import auction_protocol as silver
from build_create_role_probe import Reader
from family_warehouse import stored_item
from native_items import NormalItem,item_wire
from native_purchase_store import (FamilySavePending,MAX_MONEY,PurchaseError,PurchaseStore,integer,purchase_save_guard,
                                  row,transaction_lock)
from native_system_chat import build_system_chat
from role_appearance_store import store_path
from skill_protocol import request_body,response

QUERY,SELL,BID,OWN,INFO,CLEAR,MINE,PROFIT = 0x7725,0x7727,0x7729,0x772b,0x772d,0x7731,0x7733,0x7735
REQUESTS = {QUERY,SELL,BID,OWN,INFO,CLEAR,MINE,PROFIT}


def decode(mid,packet,actor):
    reader=Reader(request_body(mid,packet))
    if struct.unpack_from('>Q',packet,16)[0]!=actor:
        raise ValueError('点券拍卖角色不匹配')
    if mid==QUERY:
        # 普通和帮派查询共用前段，帮派业务由既有服务处理。
        result=silver.query(reader)
        silver.entry(reader)
    elif mid==SELL:
        result=dict(slot=reader.number('i'),count=reader.number('i'),anonymous=reader.number('B'))
        silver.entry(reader)
    elif mid==BID:
        result=dict(record=reader.number('Q'),price=reader.number('i'))
        silver.entry(reader)
        business=reader.number('B')
        if business==1:raise silver.FamilyBusiness()
        if business!=0:raise ValueError('竞价业务类型无效')
    elif mid in (OWN,MINE):
        reader.number('i');silver.entry(reader);result={}
    elif mid in (INFO,CLEAR):
        count=reader.number('i')
        if not 0<=count<=50:raise ValueError('拍品数量无效')
        result=dict(records=[reader.number('Q')for _ in range(count)])
        if mid==INFO:silver.entry(reader)
    else:
        reader.number('i');result={}
    reader.end()
    return result


def validate_lots(lots,next_id):
    from native_auction import MAX_TIME,rules
    base={'id','seller','name','item','count','price','opened','expires','anonymous','bidder','bids','settled'}
    for key,lot in lots.items():
        if type(lot)is not dict or lot.keys() not in (base,base|{'source_template'}) or str(lot['id'])!=key:
            raise PurchaseError('点券拍卖记录无效')
        integer(lot['id'],1,next_id-1,'点券拍品编号')
        integer(lot['seller'],1,2**64-1,'点券卖家')
        integer(lot['bidder'],0,2**64-1,'点券竞买人')
        integer(lot['count'],1,65535,'点券拍品数量')
        integer(lot['price'],1,2**31-1,'点券竞拍价')
        integer(lot['opened'],1,MAX_TIME,'点券上架时间')
        integer(lot['expires'],lot['opened'],MAX_TIME,'点券截止时间')
        integer(lot['anonymous'],0,1,'点券匿名上架')
        item=stored_item(lot['item'])
        if type(item)is not NormalItem or item.count!=lot['count'] or item.flags or str(item.template_id)not in rules()['bids']:
            raise PurchaseError('点券托管物品无效')
        if 'source_template' in lot:
            from gift_composite_use_rules import auction_template
            if type(lot['source_template'])is not int or auction_template(lot['source_template'])!=item.template_id:
                raise PurchaseError('点券托管物品的原包装关联无效')
        item_wire(item)
        if (type(lot['bids'])is not dict or type(lot['settled'])is not bool or lot['bidder']==lot['seller']
                or type(lot['name'])is not str or len(lot['name'].encode('utf8'))>31):
            raise PurchaseError('点券竞价记录无效')
        for actor,bid in lot['bids'].items():
            if type(actor)is not str or not actor.isascii()or not actor.isdecimal()or str(int(actor))!=actor:
                raise PurchaseError('点券竞价人无效')
            integer(int(actor),1,2**64-1,'点券竞价人')
            if type(bid)is not list or len(bid)!=3 or type(bid[2])is not bool:
                raise PurchaseError('点券竞价明细无效')
            integer(bid[0],1,lot['price'],'历史竞价')
            integer(bid[1],lot['opened'],lot['expires'],'历史竞价时间')
        if lot['bidder']and (str(lot['bidder'])not in lot['bids']or lot['bids'][str(lot['bidder'])][0]!=lot['price']):
            raise PurchaseError('点券押款与最高价不一致')


def credit(root,changes,actor,amount,policies,now,*,currency='points'):
    if actor not in changes:
        store=PurchaseStore(store_path(root,actor),actor,policies,wall_clock=lambda:now)
        if store.persisted_sha256 is None:raise PurchaseError('点券交易对方的角色存档不存在')
        changes[actor]=(store,deepcopy(store.state))
    draft=changes[actor][1]
    value=draft.wallets.get(currency,0)+amount
    integer(value,0,MAX_MONEY if currency=='bound_points'else 0xffffffff,'点券余额')
    draft.wallets[currency]=value


def stage_settlement(root,state,now,policies):
    from native_auction import add_mail,rules
    changed=False;changes={}
    for lot in state['point_lots'].values():
        if lot['settled']or lot['expires']>now:continue
        item=stored_item(lot['item']);config=rules()['bids'][str(item.template_id)]
        if lot['bidder']:
            credit(root,changes,lot['seller'],lot['price'],policies,now,
                currency='bound_points'if 'source_template'in lot else'points')
            delivered=replace(item,template_id=config['return_item']or item.template_id,flags=1)
            if delivered.template_id not in policies:raise PurchaseError('缺少原拍卖物品领取策略')
            add_mail(state,lot['bidder'],lot['expires'],'buy',item=delivered,points=True)
            add_mail(state,lot['seller'],lot['expires'],'sell',points=True)
        elif config['abort_return']:
            returned=replace(item,template_id=config['return_item']or item.template_id,flags=1)
            if returned.template_id not in policies:raise PurchaseError('缺少原流拍退件策略')
            add_mail(state,lot['seller'],lot['expires'],'return',item=returned,points=True)
        else:
            add_mail(state,lot['seller'],lot['expires'],'expire',money=config['start_price']*lot['count'],points=True)
        lot['settled']=True;changed=True
    return changed,list(changes.values())


def record(lot,actor=0):
    bid=lot['bids'].get(str(actor),[0,0,False])
    return struct.pack('>QiQIiiQiii',lot['id'],2 if lot['settled']else 1,lot['seller'],
        lot['item']['template_id'],lot['count'],lot['price'],lot['bidder'],lot['expires'],bid[0],bid[1])


def listing(lot):
    return struct.pack('>QQ',lot['id'],lot['seller'])+item_wire(stored_item(lot['item']))+struct.pack('>iiQI',
        lot['count'],lot['price'],lot['bidder'],lot['expires'])


def result(mid,request,lot=None,actor=0,error=0):
    if mid in (SELL,BID):body=struct.pack('>i',error)+(bytes(52)if lot is None else record(lot,actor))
    elif mid in (QUERY,MINE):
        body=struct.pack('>iiiii',error,0,request.get('start',0),0,request.get('custom',0))if mid==QUERY else struct.pack('>iii',error,0,0)
    elif mid in (OWN,INFO,CLEAR):body=struct.pack('>ii',error,0)
    else:body=struct.pack('>iQQ',error,actor,0)
    return response(mid+1,body)


def handle(service,mid,packet,*,recovering=False):
    from native_auction import commit,settle,world
    try:
        request=decode(mid,packet,service.store.actor)
    except silver.FamilyBusiness:return None
    except ValueError:return []
    now=int(service.store.wall_clock())
    try:
        with service.social.lock,transaction_lock(service.store),purchase_save_guard:
            service.store.assert_current_save()
            state=world(service.root);settle(service.root,state,now,service.store.policies)
            if mid in (SELL,BID):
                token=service._token(packet)
                if token in state['receipts']:
                    service.mall._restore()
                    service.balances=dict(service.store.state.wallets)
                    return [*service.mall.snapshot_packets(),service.mall.money(),service.mall.account(),bytes.fromhex(state['receipts'][token][1])]
                lot,changes=trade(service,mid,request,state,now)
                reply=result(mid,request,lot,service.store.actor)
                state['receipts'][token]=[mid,reply.hex()]
                if len(state['receipts'])>4096:del state['receipts'][next(iter(state['receipts']))]
                commit(service.root,state,changes)
                service.mall._restore()
                service.balances=dict(service.store.state.wallets)
                return [*service.mall.snapshot_packets(),service.mall.money(),service.mall.account(),reply]
            return query(service,mid,request,state,now,packet)
    except FamilySavePending:
        # 当前请求已写入事务日志，读盘会先完成恢复，再按回执回答。
        if not recovering:return handle(service,mid,packet,recovering=True)
        return [result(mid,request,actor=service.store.actor,error=-1),build_system_chat(
            '拍卖交易已登记，存档恢复后请刷新列表。',server_time=now)]
    except (OSError,PurchaseError)as error:
        service.social.emit('commodity_point_auction_failed',actor=service.store.actor,request=mid,reason=str(error))
        return [result(mid,request,actor=service.store.actor,error=-1),build_system_chat(str(error),server_time=now)]


def trade(service,mid,request,state,now):
    from native_auction import rules
    draft=deepcopy(service.store.state);changes={service.store.actor:(service.store,draft)}
    if mid==SELL:
        item=next((i for i in draft.items if i.container==2 and i.position==request['slot']),None)
        if type(item)is not NormalItem or item.expire_time or item.expire_duration:
            raise PurchaseError('请选择普通背包中未绑定、非限时的原点券拍卖物品。')
        from gift_composite_use_rules import auction_template
        original=auction_template(item.template_id)
        if item.flags and (original is None or item.flags!=1):
            raise PurchaseError('该绑定物品没有原点券拍卖包装关联。')
        config=rules()['bids'].get(str(original if original is not None else item.template_id))
        if config is None:raise PurchaseError('该物品不能进行点券拍卖。')
        count=integer(request['count'],1,item.count,'点券上架数量')
        integer(request['anonymous'],0,1,'匿名上架')
        price=integer(config['start_price']*count,1,2**31-1,'起拍价')
        mine=sum(lot['seller']==service.store.actor and not lot['settled']for lot in state['point_lots'].values())
        mine+=sum(lot['seller']==service.store.actor for lot in state['lots'].values())
        day=(now+28800)//86400;previous=state['daily'].get(str(service.store.actor),[day,0])
        times=previous[1]if previous[0]==day else 0
        if mine>=rules()['limits']['onsale']or times>=rules()['limits']['daily']:
            raise PurchaseError('在售商品或今日上架次数已达到50单上限。')
        escrow=replace(item,count=count,template_id=original if original is not None else item.template_id,
            flags=0 if original is not None else item.flags)
        if count==item.count:draft.items.remove(item)
        else:
            draft.items[draft.items.index(item)]=replace(item,count=item.count-count)
            escrow=replace(escrow,guid=service.store.allocate_guid(draft,service.store.inventory_guids(draft)))
        rid=state['next_id'];state['next_id']+=1
        lot=dict(id=rid,seller=service.store.actor,name=service.social.role['name'],item=row(escrow),count=count,price=price,
            opened=now,expires=now+config['hours']*3600,anonymous=request['anonymous'],bidder=0,bids={},settled=False)
        if original is not None:lot['source_template']=item.template_id
        state['point_lots'][str(rid)]=lot;state['daily'][str(service.store.actor)]=[day,times+1]
    else:
        lot=state['point_lots'].get(str(request['record']))
        if lot is None or lot['settled']or now>=lot['expires']:raise PurchaseError('拍品已结束，请刷新列表。')
        if lot['seller']==service.store.actor:raise PurchaseError('不能竞拍自己的商品。')
        config=rules()['bids'][str(lot['item']['template_id'])]
        cap=min((v*lot['count']for v in (config['top_price'],config['max_price'])if v>0),default=2**31-1)
        minimum=lot['price']if not lot['bidder']else min(cap,(lot['price']*(100+config['bid_percent'])+99)//100)
        price=integer(request['price'],minimum,cap,'竞拍价格')
        if lot['bidder']==service.store.actor:
            if price<=lot['price']:raise PurchaseError('请提高当前出价。')
            draft.wallets['points']=draft.wallets.get('points',0)+lot['price']
        if draft.wallets.get('points',0)<price:raise PurchaseError('点券余额不足。')
        draft.wallets['points']-=price
        if lot['bidder']and lot['bidder']!=service.store.actor:
            credit(service.root,changes,lot['bidder'],lot['price'],service.store.policies,now)
        lot['price']=price;lot['bidder']=service.store.actor
        lot['bids'][str(service.store.actor)]=[price,now,False]
        lot['expires']=now if price==cap else max(lot['expires'],now+config['extra_seconds'])
        if price==cap:
            changed,settled=stage_settlement(service.root,state,now,service.store.policies)
            for store,proposed in settled:
                if store.actor in changes:raise PurchaseError('点券结算收款人与押款人冲突')
                changes[store.actor]=(store,proposed)
    return lot,list(changes.values())


def query(service,mid,request,state,now,packet):
    from native_auction import commit
    lots=state['point_lots']
    actor=service.store.actor
    if mid==QUERY:
        selected=[lot for lot in lots.values()if not lot['settled']and service._matches(request,lot)]
        order=request['order'];selected.sort(key=lambda lot:(lot['price']if order==1 else lot['expires']if order==2 else lot['id'],lot['id']),reverse=not request['ascending'])
        page=selected[request['start']:request['start']+request['count']]
        return [response(QUERY+1,struct.pack('>iiii',0,len(selected),request['start'],len(page))+b''.join(map(listing,page))+struct.pack('>i',request['custom']))]
    if mid==OWN:
        selected=[lot for lot in lots.values()if lot['seller']==actor and not lot['settled']]
        return [response(OWN+1,struct.pack('>ii',0,len(selected))+b''.join(map(listing,selected)))]
    if mid==INFO:
        selected=[lots[str(rid)]for rid in request['records']if str(rid)in lots]
        rows=[record(lot,actor)for lot in selected]
        remaining=set(request['records'])-{lot['id']for lot in selected}
        if remaining and service.family_auction is not None:
            from family_auction import lot_view
            guild=service.store.state.social['family_id']
            for rid,lot in lot_view(service.family_auction._actors()).items():
                if rid in remaining and guild and lot.guild==guild:
                    bids=service.store.state.social['gift_depot']['auction']['bids'].values()
                    bid=max((bid for bid in bids if bid[0]==rid),key=lambda bid:bid[1],default=None)
                    rows.append(struct.pack('>QiQIiiQiii',rid,1 if lot.open_at(now)else 2,lot.guild,lot.template,1,
                        lot.price,lot.bidder,lot.expires,0 if bid is None else bid[3],0 if bid is None else bid[2]))
        return [response(INFO+1,struct.pack('>ii',0,len(rows))+b''.join(rows))]
    if mid==PROFIT:return [result(mid,request,actor=actor)]
    if mid==MINE:
        selected=[lot for lot in lots.values()if str(actor)in lot['bids']and not lot['bids'][str(actor)][2]]
        selected.sort(key=lambda lot:lot['bids'][str(actor)][1],reverse=True)
        if service.family_auction is not None:
            family=service.family_auction.handle_request(mid,packet)
            if not selected:return family
        else:family=[]
        rows=[record(lot,actor)for lot in selected]
        for message in family:
            if struct.unpack_from('>I',message,4)[0]==MINE+1 and struct.unpack_from('>i',message,12)[0]==0:
                count=struct.unpack_from('>i',message,16)[0]
                rows.extend(message[20+i*52:72+i*52]for i in range(count))
        rows=rows[:50]
        return [response(MINE+1,struct.pack('>ii',0,len(rows))+b''.join(rows)+bytes(4))]
    owned=[rid for rid in request['records']if str(rid)in lots]
    for rid in owned:
        lot=lots[str(rid)]
        if not lot['settled']or str(actor)not in lot['bids']:raise PurchaseError('只能清除自己的已结束竞价。')
        lot['bids'][str(actor)][2]=True
    remaining=[rid for rid in request['records']if rid not in owned]
    changes=[]
    if remaining:
        if service.family_auction is None:raise PurchaseError('竞价记录不存在')
        from family_auction import lot_view
        ledger=service.store.state.social['gift_depot']['auction']
        mine={bid[0]for bid in ledger['bids'].values()}
        if any(rid not in mine for rid in remaining):raise PurchaseError('只能清除自己的历史竞价。')
        new=[rid for rid in remaining if rid not in ledger['cleared']]
        family_lots=lot_view(service.family_auction._actors())if new else {}
        if any(family_lots[rid].expires>now and not family_lots[rid].finalized for rid in new):
            raise PurchaseError('进行中的竞价不能清除。')
        if new:
            draft=deepcopy(service.store.state)
            draft.social['gift_depot']['auction']['cleared'].extend(new)
            changes=[(service.store,draft)]
    if owned or changes:commit(service.root,state,changes)
    return [response(CLEAR+1,struct.pack('>ii',0,len(request['records']))+b''.join(struct.pack('>Q',rid)for rid in request['records']))]

"""Original nearby NPC shops backed by the same atomic bag/wallet store."""
import copy,hashlib,json
from dataclasses import asdict
from pathlib import Path
from npc_protocol import (NpcShopStock,decode_npc_shop_open_request,build_npc_shop_open_response,
                          decode_npc_shop_buy_request,build_npc_shop_buy_response,
                          decode_npc_shop_sell_request,build_npc_shop_sell_response)
from native_items import EquipmentItem,NormalItem
from native_purchase_store import MAX_MONEY,MAX_RECEIPTS,Offer,PurchaseError,transaction_lock
from housing_deed_exchange import SHOP as HOUSE_DEED_SHOP, add_shop as add_house_deed_shop
from niuyin_exchange import WAIST,original as niuyin_original
from gem_fragment_exchange import TICKET,original as gem_fragment_original
from tie_dye_exchange import PATTERN_SALES, pattern_sale
from skill_protocol import request_body

CATALOG=Path(__file__).resolve().parent/'static/npc/npc_shop_catalog.json'
CURRENCIES={1:'silver',2:'bound_silver',3:'bound_points'}
MALL_ITEM_TRADE_INS={
    1801417:(1801418,50),
    **dict.fromkeys(range(2490683,2490689),(1801584,1)),
}
LEGACY_MEMBERSHIP_VOUCHERS=frozenset((9554001,9554002,9554003,9554004))

class NpcShops:
    def __init__(self,world,mall,nonce,emit,*,catalog=None,role=None):
        self.world,self.mall,self.owner,self.nonce,self.emit=world,mall,mall.actor,nonce,emit
        self.role=role
        self.catalog=catalog or add_house_deed_shop(json.loads(CATALOG.read_text(encoding='utf-8')));self.opened=None
        self.extra_stocks=None
        self.clock=mall.store.wall_clock
        from native_npc_money_sales import NpcMoneySales
        self.money_sales=NpcMoneySales(self, frozenset((*LEGACY_MEMBERSHIP_VOUCHERS, *WAIST,
            *PATTERN_SALES, *MALL_ITEM_TRADE_INS, TICKET)))
        # Starter balances are granted only when this currency is first added
        # to an offline save. Purchases never refill an existing balance.
        if any(k not in mall.store.state.wallets for k in ('silver','bound_silver')):
            state=copy.deepcopy(mall.store.state)
            for key in ('silver','bound_silver'):state.wallets.setdefault(key,1000000)
            mall.store._commit(state)
        self.offers={};self.prices={}
        for key,row in self.catalog['shelves'].items():
            try:offer,prices=self._quote(row)
            except PurchaseError:continue
            self.offers[int(key)]=offer;self.prices[int(key)]=prices

    def _quote(self,row):
        source=row['source'];costs=row['costs']
        if row['condition_blockers'] or source['limited'] or source['personal_limit'] or source['combine_limit']:
            raise PurchaseError('Conditional or limited shelf is not implemented')
        if source['reference_price'] or source['suit_subitems'] or source['time_limit_condition']:
            raise PurchaseError('Dynamic shelf is not implemented')
        active=[c for c in costs if c['money_type']!=0]
        if len(active)!=1:raise PurchaseError('Multi-currency or barter shelf is not implemented')
        c=active[0]
        if row.get('shop_ids')==[HOUSE_DEED_SHOP] and c['money_type']==7 and len(c['cost_param2'])==1:
            currency=f'item.{c["cost_param2"][0]}'
            self.mall.store._item_currency(currency)
        else:
            currency=CURRENCIES.get(c['money_type']) if not c['cost_param2'] else None
        if currency is None or c['price_param1'] or c['cost_range'] or c['cost_param1']<0:
            raise PurchaseError('Unsupported NPC shop price')
        policy=self.mall.store.policies.get(row['item_id'])
        if policy is None or source['bound'] not in policy.allowed_flags:
            raise PurchaseError('Unsupported NPC shop item')
        prices=tuple(v['cost_param1'] if v['money_type'] else 0 for v in costs)
        offer=Offer('npc.shelf.'+str(row['shelf_id']),row['item_id'],row['quantity_per_unit'],currency,c['cost_param1'],source['bound'])
        self.mall.store._offer(offer)
        return offer,prices

    def _bound(self,npc,shop_id):
        point=self.world.interaction_point(npc)
        if point is None or str(shop_id) not in self.catalog['shops']:return False
        binding=self.world.functions['npcs'].get(str(point['template_id']),{})
        for fid in binding.get('unconditional_leaves',[]):
            tree=binding.get('nodes',{}).get(str(fid),{}).get('tree',{})
            params=tree.get('arrays',{}).get('func_params',[])
            if tree.get('attributes',{}).get('iFunc_type')=='1' and params and params[0]==shop_id:return True
        return False

    def _stocks(self,shop_id):
        rows=[]
        for shelf in self.catalog['shops'][str(shop_id)]['shelf_ids']:
            if shelf not in self.offers:continue
            price=self.prices[shelf]
            # All eligible source shelves have bLimit=0/personalLimit=0.
            # The native consumer ignores stock counters in this case;
            # mode0 is an inactive baseline, not an inferred enum meaning.
            rows.append(NpcShopStock(shelf,limited=0,stock_mode=0,current_stock=0,
                                    price=price,original_price=price))
        if callable(self.extra_stocks):rows.extend(self.extra_stocks(shop_id))
        return rows

    def handle_request(self,mid,inner):
        money_packets=self.money_sales.handle_request(mid,inner)
        if money_packets is not None:return money_packets
        if mid!=0x37de or len(inner)<29:return None
        if inner[28]==3:return self.sell(inner)
        if inner[28] not in (1,2):return None
        body=request_body(mid,inner)
        if int.from_bytes(inner[16:24],'big')!=self.owner:raise ValueError('NPC shop request owner')
        expected=13 if body[0]==1 else 21
        if len(body)!=expected:raise ValueError('NPC shop request length')
        target=int.from_bytes(body[1:9],'big')
        if (target>>48)&15!=2:
            # RID0 shops are a legitimate separate native feature (e.g.
            # XINFA_PANEL). Never disconnect or treat them as map vendors.
            self.emit('npc_shop_unsupported',npc=target,action=body[0],reason='not an ordinary map NPC')
            return []
        if inner[28]==1:
            request=decode_npc_shop_open_request(inner,self.owner);npc,shop=request['npc'],request['shop_id']
            valid=self._bound(npc,shop);stocks=self._stocks(shop) if valid else []
            self.opened=(self.world.scene,npc,shop) if valid else None
            self.money_sales.close()
            self.emit('npc_shop_open',npc=npc,shop=shop,error=0 if valid else -1,shelves=len(stocks))
            packets=[build_npc_shop_open_response(npc,shop,stocks,error=0 if valid else -1)]
            if valid:
                packets.append(self.money_sales._list(self.money_sales._current(self.mall.store.state)))
            return packets
        request=decode_npc_shop_buy_request(inner,self.owner)
        npc,shop,shelf,count=(request[k] for k in ('npc','shop_id','shelf_id','count'))
        error=0;reason=None;committed=False
        try:
            if self.opened!=(self.world.scene,npc,shop) or not self._bound(npc,shop):raise PurchaseError('NPC shop is out of range or not open')
            if shelf not in self.catalog['shops'][str(shop)]['shelf_ids'] or shelf not in self.offers:raise PurchaseError('Unsupported shelf')
            token='npc:'+self.nonce+':'+hashlib.sha256(inner).hexdigest()
            with transaction_lock(self.mall.store):
                self.mall.store.assert_current_save()
                committed=self.mall.store.purchase_cart([(self.offers[shelf],count)],token,
                                                         weekly_level=self.role['level'] if self.role is not None else None,
                                                         exchange_deeds=shop==HOUSE_DEED_SHOP)
        except (PurchaseError,OSError) as exc:error=-1;reason=str(exc)
        if not error:self.mall._restore()
        self.emit('npc_shop_purchase',npc=npc,shop=shop,shelf=shelf,count=count,error=error,reason=reason,new_commit=committed)
        result=build_npc_shop_buy_response(npc,shop,shelf,count,stock=0,error=error)
        if error:return [result]
        # Commit precedes both item delivery and the absolute currency reply.
        return [*self.mall.snapshot_packets(),self.mall.money(),result]

    def sale_token(self,inner):
        return 'npc-sale:'+self.nonce+':'+hashlib.sha256(inner).hexdigest()

    def sell(self,inner):
        npc,container,position,sold_type=decode_npc_shop_sell_request(inner,self.owner)
        store=self.mall.store
        request_token=self.sale_token(inner)
        try:
            with transaction_lock(store):
                store.assert_current_save()
                previous=store.state.receipts.get(request_token)
                if previous is not None:
                    line,=store._receipt_lines(previous)
                    _,_,*fields=line['product_id'].split('.')
                    template,guid,flags=map(int,fields)
                    if store.policies[template].kind=='normal':
                        item=NormalItem(template,guid,line['quantity'],position,flags=flags)
                    else:
                        item=EquipmentItem(template,guid,position,store.policies[template].durability,flags=flags)
                else:
                    if (not self.opened or self.opened[:2]!=(self.world.scene,npc)
                        or not self._bound(npc,self.opened[2])):
                        raise PurchaseError('NPC shop is out of range or not open')
                    if container!=2 or sold_type!=0:
                        raise PurchaseError('Unsupported NPC sale container or type')
                    item=next((i for i in store.state.items if (i.container,i.position)==(container,position)),None)
                    currency_credit = 0
                    if type(item) is NormalItem and item.template_id in LEGACY_MEMBERSHIP_VOUCHERS and item.subtype==0:
                        from native_pet_shop_sales import quote

                        money_type,currency_credit=quote(item)
                        if money_type!=3:raise PurchaseError('旧会员券原售店货币不符')
                        kind,reward_id,unit_count,quantity='legacy-membership',item.template_id,1,item.count
                    elif type(item) is EquipmentItem and item.template_id in WAIST:
                        reward=niuyin_original()['duplicate_sale_reward']
                        kind,reward_id,unit_count,quantity='niuyin',reward['item'],reward['count'],1
                    elif type(item) is NormalItem and item.template_id==TICKET and item.subtype==0:
                        sale=gem_fragment_original()['source_items'][str(TICKET)]
                        kind,reward_id,unit_count,quantity='gem-ticket',sale['nSellItem'],sale['nSellItemNum'],item.count
                    elif type(item) is NormalItem and item.template_id in PATTERN_SALES and item.subtype==0:
                        reward_id,unit_count=pattern_sale(item.template_id)
                        kind,quantity='tie-dye',item.count
                    elif type(item) is NormalItem and item.template_id in MALL_ITEM_TRADE_INS and item.subtype==0:
                        reward_id,unit_count=MALL_ITEM_TRADE_INS[item.template_id]
                        kind,quantity='mall-trade-in',item.count
                    else:
                        raise PurchaseError('Unsupported NPC sale item')
                    if len(store.state.receipts)>=MAX_RECEIPTS:
                        raise PurchaseError('Receipt capacity reached')
                    currency='bound_points' if currency_credit else 'points'
                    offer=Offer(f'npc-sale.{kind}.{item.template_id}.{item.guid}.{item.flags}',
                                reward_id,unit_count,currency,0,item.flags if currency_credit else 1)
                    proposed=copy.deepcopy(store.state)
                    proposed.items.remove(item)
                    store._offer(offer)
                    if currency_credit:
                        balance=proposed.wallets.get(currency,0)+currency_credit
                        if balance>MAX_MONEY:raise PurchaseError('出售会超过绑定点券持有上限')
                        proposed.wallets[currency]=balance
                    else:
                        store._deliver(proposed,offer,quantity)
                    proposed.receipts[request_token]={'lines':[dict(asdict(offer),quantity=quantity)]}
                    store._commit(proposed)
        except (PurchaseError,OSError) as error:
            self.emit('npc_shop_sale_rejected',npc=npc,position=position,reason=str(error))
            return [build_npc_shop_sell_response(npc,container,position,sold_type,error=-1)]
        self.mall._restore()
        self.emit('npc_shop_sale',npc=npc,template_id=item.template_id,guid=item.guid,new_commit=previous is None)
        money=[self.mall.money()] if item.template_id in LEGACY_MEMBERSHIP_VOUCHERS else []
        return [*self.mall.snapshot_packets(),*money,
                build_npc_shop_sell_response(npc,container,position,sold_type,error=0,item=item)]

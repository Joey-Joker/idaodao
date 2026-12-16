"""七期神池原兑换货架；材料、个人限购与奖励复用统一事务存档。"""
import datetime
import hashlib
import json
from pathlib import Path
import re

from market_protocol import decode_group_request,decode_global_open_request,build_group_response
from npc_protocol import NpcShopStock,decode_npc_shop_buy_request,build_npc_shop_buy_response,build_npc_shop_open_response
from native_purchase_store import Offer,PurchaseError
from fitting_lottery_shop_protocol import decode_limit_request,build_personal_limits,build_achievement_complete

PATH=Path(__file__).resolve().parent/'static/fitting_lottery/shop_catalog.json'
LOCAL_TIME=datetime.timezone(datetime.timedelta(hours=8))
ACHIEVEMENTS={37573:16,37816:22,37907:26,38030:28,38122:32,38253:34,38331:36}


class FittingShop:
    def __init__(self,mall,nonce,emit,lottery,*,catalog=None):
        self.mall=mall;self.nonce=nonce;self.emit=emit;self.lottery=lottery;self.opened=set()
        self.catalog=json.loads(PATH.read_text(encoding='utf8'))if catalog is None else catalog

    def quote(self,shelf,now):
        row=self.catalog['shelves'][str(shelf)];source=row['source']
        if source['refresh_mode']==0:suffix=''
        elif source['refresh_mode']==4 and source['refresh_parameter']=='1-00:01':
            suffix='.month.'+datetime.datetime.fromtimestamp(now-60,LOCAL_TIME).strftime('%Y%m')
        else:raise PurchaseError('神池货架刷新规则未恢复')
        cost=next(c for c in row['costs']if c['money_type'])
        if cost['money_type']!=7 or len(cost['cost_param2'])!=1:raise PurchaseError('神池兑换材料配置异常')
        offer=Offer('fitting.shelf.'+str(shelf)+suffix,row['item_id'],row['quantity_per_unit'],
                    'item.'+str(cost['cost_param2'][0]),cost['cost_param1'],source['bound'],
                    purchase_limit=source['personal_limit']or None)
        self.mall.store._offer(offer)
        return offer

    def counts(self,now):
        identities={self.quote(int(k),now).product_id:int(k)for k in self.catalog['shelves']}
        counts={int(k):0 for k in self.catalog['shelves']}
        for receipt in self.mall.store.state.receipts.values():
            for line in self.mall.store._receipt_lines(receipt):
                shelf=identities.get(line['product_id'])
                if shelf is not None:counts[shelf]+=line['quantity']
        return counts

    def stocks(self,shop):
        result=[]
        for shelf in self.catalog['shops'][str(shop)]['shelf_ids']:
            row=self.catalog['shelves'][str(shelf)]
            prices=tuple(c['cost_param1']if c['money_type']else 0 for c in row['costs'])
            result.append(NpcShopStock(shelf,price=prices,original_price=prices))
        return result

    def limit_rows(self):
        counts=self.counts(self.mall.store.wall_clock())
        # 原库存模式仍为不限全局库存；这里同步真实的个人已购数和额度。
        return [dict(shelf_id=int(k),bought=counts[int(k)],refresh=0,last_refresh=0,
            stock=row['source']['personal_limit'])for k,row in self.catalog['shelves'].items()if row['source']['personal_limit']]

    def limits(self):return build_personal_limits(self.limit_rows())

    def check_condition(self,shelf):
        condition=self.catalog['shelves'][str(shelf)]['source']['buy_condition']
        if not condition:return
        match=re.fullmatch(r'if IsAchvComplete\((\d+)\) then return true else LuaSendNotice\("本期神池问影点券抽取(?:需)?达9800次"\) return false end',condition)
        if match is None or int(match[1])not in ACHIEVEMENTS:raise PurchaseError('神池货架购买条件未恢复')
        activity=self.lottery['lucky_draw'][str(ACHIEVEMENTS[int(match[1])])]
        pool_id=self.lottery['configs'][str(activity['nOneSSRId'])]['nPoolId']
        pool=self.mall.store.state.fitting_lottery['pools'].get(str(pool_id))
        if pool is None or pool['count']<9800:raise PurchaseError('本期神池问影点券抽取需达9800次')

    def completed_achievements(self,state=None):
        state=self.mall.store.state if state is None else state
        completed={}
        for achievement,lucky_id in ACHIEVEMENTS.items():
            activity=self.lottery['lucky_draw'][str(lucky_id)]
            pool_id=self.lottery['configs'][str(activity['nOneSSRId'])]['nPoolId']
            pool=state.fitting_lottery['pools'].get(str(pool_id))
            if pool is not None and pool['count']>=9800:
                # 旧存档在首次事务前尚无通用记录；新达标时间随抽取事务保存。
                completed[achievement]=state.achievements.get('completed',{}).get(
                    str(achievement),int(self.mall.store.wall_clock()))
        return completed

    def condition_updates(self):
        # 原七个门槛成就不增加成就积分或成就币。
        from achievement_progress import totals, levels
        from achievement_protocol import build_achievement_complete
        points,score=totals(self.mall.store.state)
        return [build_achievement_complete(achievement,stamp,total_points=points,total_score=score,
                                          levels=levels(self.mall.store.state))
                for achievement,stamp in self.completed_achievements().items()]

    def handle_request(self,mid,inner):
        if mid!=0x37de or len(inner)<29:return None
        action=inner[28]
        if action==7:
            decode_limit_request(inner,self.mall.actor)
            return [self.limits()]
        if action==9:
            shops=decode_group_request(inner,self.mall.actor)
            if not shops or any(str(s)not in self.catalog['shops']for s in shops):return None
            self.opened.update(shops)
            self.emit('fitting_shop_open',shops=shops,shelves=[len(self.stocks(s))for s in shops])
            return [build_group_response([(shop,self.stocks(shop),0)for shop in shops]),self.limits()]
        if action not in (1,2) or len(inner)<41 or int.from_bytes(inner[29:37],'big')!=0:return None
        shop=int.from_bytes(inner[37:41],'big')
        if str(shop)not in self.catalog['shops']:return None
        if action==1:
            decode_global_open_request(inner,self.mall.actor);self.opened.add(shop)
            return [build_npc_shop_open_response(0,shop,self.stocks(shop),error=0,allow_global=True),self.limits()]
        request=decode_npc_shop_buy_request(inner,self.mall.actor,allow_global=True)
        shelf,count=request['shelf_id'],request['count']
        token='fitting.shop:'+self.nonce+':'+hashlib.sha256(inner).hexdigest()
        error=0;reason=None;committed=False
        try:
            if shop not in self.opened or shelf not in self.catalog['shops'][str(shop)]['shelf_ids']:
                raise PurchaseError('神池货架不属于当前已打开的商店')
            if token not in self.mall.store.state.receipts:
                self.check_condition(shelf)
                offer=self.quote(shelf,self.mall.store.wall_clock())
                committed=self.mall.store.purchase(offer,count,token)
        except (PurchaseError,OSError)as exc:error=-1;reason=str(exc)
        if not error:self.mall._restore()
        self.emit('fitting_shop_purchase',shop=shop,shelf=shelf,count=count,error=error,reason=reason,new_commit=committed)
        result=build_npc_shop_buy_response(0,shop,shelf,count,stock=0,error=error,allow_global=True)
        return [result]if error else [*self.mall.snapshot_packets(),result,self.limits()]

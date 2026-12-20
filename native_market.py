"""Personal market group sync and original fixed-price/material purchases."""
import hashlib,json,struct,time
from bisect import bisect_right
from dataclasses import replace
from datetime import datetime,timedelta
from functools import cache
from pathlib import Path
import family_farm as farm
from market_protocol import decode_group_request,build_group_response,decode_global_open_request
from npc_protocol import (NpcShopStock,build_npc_shop_open_response,decode_npc_shop_open_request,
                          decode_npc_shop_buy_request,build_npc_shop_buy_response)
from native_purchase_store import Offer,PurchaseError,transaction_lock
from housing_legacy_bookshelf import SONG_COST_TYPE, SONG_MONEY_SLOT, SONG_SHOP, SONG_WALLET, exchange_shelves
from money_protocol import MONEY_TYPES
from fitting_lottery_shop_protocol import build_personal_limits
from mall_period_policy import LOCAL_TIME
from gongli_achievements import SHELF_ACHIEVEMENTS,rules as gongli_rules
from niuyin_exchange import SHOP as NIUYIN_SHOP,market_rows as niuyin_market_rows
from child_skill_books import (GOLDEN_SHOP as CHILD_GOLDEN_SHOP,golden_exchange as child_golden_exchange,
                               COMBINED_SHOP,combined_book)
from gem_fragment_exchange import SHOP as GEM_FRAGMENT_SHOP,original as gem_fragment_exchange
from wardrobe_achievements import LINGGU_ACHIEVEMENT,LINGGU_OPEN_AT
import charm_shop
import fashion_coupon_event as fashion_coupon

CATALOG=Path(__file__).resolve().parent/'static/market/market_catalog.json'
CURRENCIES={1:'silver',2:'bound_silver',3:'bound_points',6:'points',15:'dangjian',16:'native_money_6',23:'shenbing_soul',25:'qingmei_tokens',29:'langwen_smelt_points',40:'xiuwei',
            fashion_coupon.FESTIVAL_COST_TYPE:fashion_coupon.FESTIVAL_COIN}
WEEKLY_LANGWEN={11067:10,11095:5}
QINGMEI_WEEKLY={7100:4,7101:4,14000:50,15763:10,14001:3}
QINGMEI_PERMANENT={sid:1 for sid in range(8598,8603)}
HAIR_DYE_SHOP=4215
HAIR_DYE_WEEKLY={16243:20,16244:20,16245:20,16246:10,16247:10,16248:10,16249:10,16879:20,16880:20}
RAINBOW_FEATHER_WEEKLY={16348:5}
RAINBOW_FEATHER_PERMANENT=dict.fromkeys((13106,13107,13362,13363),1)
TIANYI_TREASURE_PERMANENT={16349:35}
TIANYI_TREASURE_MONTHLY={16352:3}
VOUCHER_SHOP=4278
DANGJIAN_SHOP=4038
VICTORY_SHOP=4065
VICTORY_RULES={8523:(1083001,20,50,90,3),24060:(150261,50,5,0,3),
               24061:(1083004,600,4,0,4),24063:(20251037,200,15,80,3),
               11258:(10701030,5,2000,0,3),11259:(10701028,5,2000,0,3),
               11277:(10701031,5,2000,0,3),11278:(10701032,5,2000,0,3),
               11104:(450031001,200,20,110,3)}
VICTORY_ZHUOMO={11258:(55,'琢磨最低55级以上才能购买'),11259:(0,''),
                11277:(60,'琢磨最低60级以上才能购买'),11278:(60,'琢磨最低65级以上才能购买')}
WENXIN_SHOPS=(4411,4424)
YANXIN_SHOP=4439
YANXIN_SHOP_CATALOG=CATALOG.with_name('yanxin_shop_4439.json')
YANXIN_TIERS={42797:((10,60),(100,240),(300,480)),42798:((1,500),(4,1500),(10,4500)),42799:((5,100),(20,300),(50,900))}
WENXIN_MONTHLY={201157:1,201158:20,201160:1,201161:20,201163:1,201164:20}
WENXIN_EXCHANGE_CATALOG=CATALOG.with_name('wenxin_exchange_20261119.json')
CAMPAIGN_EXCHANGE_CATALOG=CATALOG.with_name('campaign_coin_exchanges_20261119.json')
LEGACY_EVENT_EXCHANGE_CATALOG=CATALOG.with_name('legacy_event_coin_exchanges_20261119.json')
PENGUIN_RACE_EXCHANGE_CATALOG=CATALOG.with_name('penguin_race_coin_exchange_20261120.json')
VOUCHER_REDEMPTION_CATALOG=CATALOG.with_name('ordinary_voucher_redemption_20261120.json')
NEW_SERVER_VOUCHER_CATALOG=CATALOG.with_name('new_server_voucher_exchanges_20261202.json')
FEMALE_FASHION_SHELF=41677
FEMALE_FASHION_NOTICE='仅限成女、少女玩家购买'
PURPLE_AFFIX_EXCHANGE_CATALOG=CATALOG.with_name('purple_affix_voucher_exchange_20261120.json')
HAIR_DYE_TOKEN_EXCHANGE_CATALOG=CATALOG.with_name('hair_dye_token_exchange_20261119.json')
LINGGU_EXCHANGE_CATALOG=CATALOG.with_name('linggu_coin_exchange_20261119.json')
ZHENPAI_STONE_EXCHANGE_CATALOG=CATALOG.with_name('zhenpai_stone_shard_exchange_20261119.json')
LINGGU_AVATAR_SHELF=17638
LINGGU_AVATAR_NOTICE='9.20后且开启100个铃鼓吟咏礼解锁'
TIANYI_EXCHANGE_CATALOG=CATALOG.with_name('tianyi_coin_exchange_20261119.json')
FASHION_ADVANCE_EXCHANGE_CATALOG=CATALOG.with_name('fashion_advance_material_exchange_20261119.json')
QIZHEN_EXCHANGE_CATALOG=CATALOG.with_name('qizhen_exchange_20261119.json')
QIZHEN_EXCHANGE_SHOPS=(4398,4399,4400)
LEGACY_QIZHEN_EXCHANGE_CATALOG=CATALOG.with_name('qizhen_legacy_exchange_20261120.json')
QIZHEN_PERSONAL_SHOPS=(*QIZHEN_EXCHANGE_SHOPS,5015)
FULING_EXCHANGE_CATALOG=CATALOG.with_name('fuling_personal_exchange_20261120.json')
PAINT_AND_YANNANFEI_CATALOG=CATALOG.with_name('hair_paint_palettes_and_yannanfei_shops_20261120.json')
SEASONAL_COIN_CATALOG=CATALOG.with_name('bamboo_swallow_dragon_coin_shops_20261120.json')
YANNANFEI_SHELVES={16190:4418,16508:4295,16191:4278}
YANNANFEI_MIN_LEVEL=101
YANNANFEI_LEVEL_NOTICE='101级以上才能购买'
PAINT_GIFT_SHELF=42178
PAINT_GIFT_NOTICE='绘彩福袋的递增掉落规则尚待核实，本次未扣绘彩晶尘。'
PAINT_PENDING_SHELVES={
    42176:'青丝绘彩的抽取规则尚待核实，本次未扣绘彩晶玉。',
    PAINT_GIFT_SHELF:PAINT_GIFT_NOTICE,
}
FULING_FASHIONS={16774:(4709,1986),16775:(4710,2002),16776:(4711,2003),16777:(4712,2049),16778:(4713,2050)}
FULING_OWNED_NOTICE='不满足兑换条件'
DANGJIAN_PERMANENT={11115:50,11189:50,11191:50,11192:50,**dict.fromkeys(SHELF_ACHIEVEMENTS,40)}
DANGJIAN_SCHEDULED={6567:3,6568:5}
LIMIT_SYNC_SHOPS=(4226,4268,6001,HAIR_DYE_SHOP,VOUCHER_SHOP,DANGJIAN_SHOP,VICTORY_SHOP,farm.FORESTER_SHOP,*WENXIN_SHOPS,YANXIN_SHOP)
VOUCHER_PERMANENT={16230:(16339,5,250),16500:(180932,180,5),17185:(1801609,15,500),17186:(450031002,8,500)}
VOUCHER_MONTHLY={16231:(1801195,3,500),16327:(1801612,3,500),40487:(180908,20,5),42833:(151302,3,5),
    24505:(2491403,18,12),24506:(3333051,3,70),40369:(1002401,18,12),40370:(2491169,1,500),42408:(2491401,4,45)}
VOUCHER_TIERS={24505:((6,18),(12,25)),24506:((30,3),(70,5)),40369:((6,18),(12,25)),
    40370:((300,1),(500,2)),42408:((30,4),(45,6))}
MARKET_TIERS={**VOUCHER_TIERS,**YANXIN_TIERS,**dict.fromkeys(VICTORY_ZHUOMO,((200,5),(400,10),(600,20),(2000,40)))}
VOUCHER_RULES={**VOUCHER_PERMANENT,**VOUCHER_MONTHLY}
VOUCHER_FORGE_CATALOG=CATALOG.with_name('voucher_forge_exchange_20261118.json')
VOUCHER_XINFA_CATALOG=CATALOG.with_name('voucher_xinfa_exchange_20261118.json')
SHENBING_VOUCHER_CATALOG=CATALOG.with_name('purple_shenbing_voucher_20261119.json')
WEEKLY_LIMITS={**WEEKLY_LANGWEN,**QINGMEI_WEEKLY,**HAIR_DYE_WEEKLY,**RAINBOW_FEATHER_WEEKLY,
               **dict.fromkeys(farm.SEED_SHELVES,1)}
PERMANENT_LIMITS={**QINGMEI_PERMANENT,**DANGJIAN_PERMANENT,**RAINBOW_FEATHER_PERMANENT,**TIANYI_TREASURE_PERMANENT,
                  **{sid:rule[2] for sid,rule in VOUCHER_PERMANENT.items()}}
PERSONAL_LIMITS={**{sid:rule[2] for sid,rule in VICTORY_RULES.items()},**WEEKLY_LIMITS,**PERMANENT_LIMITS,**DANGJIAN_SCHEDULED,**WENXIN_MONTHLY,**TIANYI_TREASURE_MONTHLY,
                 **{sid:rule[2] for sid,rule in VOUCHER_MONTHLY.items()}}
QINGMEI_BUY_CONDITION='if CheckActorMinLevel(31) then return true else LuaSendNotice("31级以上才能购买") return false end'
QINGMEI_ITEM_POLICIES=Path(__file__).resolve().parent/'static/mall/16079b4879dd456ebe217b76df95fbab_qingmei_market_item_policies.json'

@cache
def base_market_catalog():
    return json.loads(CATALOG.read_text(encoding='utf-8'))


@cache
def campaign_exchange_catalog():
    return json.loads(CAMPAIGN_EXCHANGE_CATALOG.read_bytes())


def voucher_month_start(now):
    return datetime.fromtimestamp(now-60,LOCAL_TIME).replace(day=1,hour=0,minute=1,second=0,microsecond=0)

@cache
def scheduled_refreshes(parameter):
    # Mode 5 parses each configured UTC+8 date and time in list order.
    stamps=tuple(int(datetime.strptime(value,'%Y-%m-%d %H:%M:%S').replace(tzinfo=LOCAL_TIME).timestamp())
                 for value in parameter.split(','))
    if any(left>=right for left,right in zip(stamps,stamps[1:])):
        raise ValueError('货架刷新时间表必须按时间升序排列')
    return stamps

def scheduled_period(parameter,now):
    stamps=scheduled_refreshes(parameter)
    index=bisect_right(stamps,now)
    return stamps[index-1] if index else 0,stamps[index] if index<len(stamps) else 0

class Market:
    def __init__(self,mall,nonce,emit,*,catalog=None,clock=time.monotonic,role=None,npcs=None):
        self.mall=mall;self.owner=mall.actor;self.nonce=nonce;self.emit=emit;self.opened=set();self.role=role
        self.npcs=npcs;self.forester_open=None
        self.lock=transaction_lock(mall.store)
        self.clock=clock;self.group_replies={}
        self.catalog=base_market_catalog() if catalog is None else catalog
        forge=json.loads(VOUCHER_FORGE_CATALOG.read_bytes())
        xinfa=json.loads(VOUCHER_XINFA_CATALOG.read_bytes())
        shenbing_voucher=json.loads(SHENBING_VOUCHER_CATALOG.read_bytes())
        child_gold=child_golden_exchange()
        child_combined=combined_book()
        gems=gem_fragment_exchange()
        wenxin=json.loads(WENXIN_EXCHANGE_CATALOG.read_bytes())
        campaign=campaign_exchange_catalog()
        legacy_event=json.loads(LEGACY_EVENT_EXCHANGE_CATALOG.read_bytes())
        penguin_race=json.loads(PENGUIN_RACE_EXCHANGE_CATALOG.read_bytes())
        voucher_redemption=json.loads(VOUCHER_REDEMPTION_CATALOG.read_bytes())
        new_server_vouchers=json.loads(NEW_SERVER_VOUCHER_CATALOG.read_bytes())
        purple_affix=json.loads(PURPLE_AFFIX_EXCHANGE_CATALOG.read_bytes())
        hair_dye_token=json.loads(HAIR_DYE_TOKEN_EXCHANGE_CATALOG.read_bytes())
        linggu=json.loads(LINGGU_EXCHANGE_CATALOG.read_bytes())
        zhenpai_stone=json.loads(ZHENPAI_STONE_EXCHANGE_CATALOG.read_bytes())
        tianyi=json.loads(TIANYI_EXCHANGE_CATALOG.read_bytes())
        fashion_advance=json.loads(FASHION_ADVANCE_EXCHANGE_CATALOG.read_bytes())
        qizhen=json.loads(QIZHEN_EXCHANGE_CATALOG.read_bytes())
        legacy_qizhen=json.loads(LEGACY_QIZHEN_EXCHANGE_CATALOG.read_bytes())
        fuling=json.loads(FULING_EXCHANGE_CATALOG.read_bytes())
        paint_exchange=json.loads(PAINT_AND_YANNANFEI_CATALOG.read_bytes())
        seasonal_coins=json.loads(SEASONAL_COIN_CATALOG.read_bytes())
        self.material_exchange_refresh={int(sid):row['source']['refresh_mode']
            for sid,row in (paint_exchange['shelves']|new_server_vouchers['shelves']).items()
            if row['source']['personal_limit'] and row['source']['refresh_mode'] in (3,4) and int(sid) not in PAINT_PENDING_SHELVES}
        qizhen_shops=qizhen['shops']|legacy_qizhen['shops']
        qizhen_shelves=qizhen['shelves']|legacy_qizhen['shelves']
        niuyin_shop,niuyin_shelves=niuyin_market_rows()
        exchange_shops={**campaign['shops'],**legacy_event['shops'],**penguin_race['shops'],**hair_dye_token['shops'],
                        **voucher_redemption['shops'],**new_server_vouchers['shops'],**purple_affix['shops'],**fuling['shops'],**paint_exchange['shops'],**seasonal_coins['shops'],
                        **linggu['shops'],**zhenpai_stone['shops'],**tianyi['shops'],
                        '4321':fashion_advance['shop'],str(NIUYIN_SHOP):niuyin_shop}
        exchange_shelves={**campaign['shelves'],**legacy_event['shelves'],**penguin_race['shelves'],**hair_dye_token['shelves'],
                          **voucher_redemption['shelves'],**new_server_vouchers['shelves'],**purple_affix['shelves'],**fuling['shelves'],**paint_exchange['shelves'],**seasonal_coins['shelves'],
                          **linggu['shelves'],**zhenpai_stone['shelves'],**tianyi['shelves'],
                          '17265':fashion_advance['shelf'],**niuyin_shelves}
        charm=charm_shop.catalog()
        coupon_shop=fashion_coupon.market_catalog()
        festival_shop=fashion_coupon.festival_catalog()
        exchange_shops={**exchange_shops,**charm['shops'],**coupon_shop['shops'],**festival_shop['shops']}
        exchange_shelves={**exchange_shelves,**charm['shelves'],**coupon_shop['shelves'],**festival_shop['shelves']}
        self.material_exchange_shops=frozenset(map(int,exchange_shops))
        self.penguin_race_shops=frozenset(map(int,penguin_race['shops']))
        self.material_exchange_limits={int(sid):row['source']['personal_limit'] for sid,row in exchange_shelves.items()
                                       if row['source']['personal_limit'] and int(sid) not in PAINT_PENDING_SHELVES}
        self.limit_sync_shops=(*LIMIT_SYNC_SHOPS,*self.material_exchange_shops,*QIZHEN_PERSONAL_SHOPS)
        self.personal_limits={**PERSONAL_LIMITS,**self.material_exchange_limits,
            **{int(sid):row['source']['personal_limit'] for sid,row in qizhen_shelves.items()
               if not row['condition_blockers'] and row['source']['personal_limit']}}
        from select_gift_catalog import load_catalog
        from wenxin_training import breakthrough_material,potion_rules,reset_material
        from native_wenxin_tree import RULES as tree_rules
        self.wenxin_rewards={33350033,reset_material(),breakthrough_material(),*map(int,load_catalog()['items']),
                             *potion_rules(),*(rule.item for rule in tree_rules.values())}
        yanxin_shop=json.loads(YANXIN_SHOP_CATALOG.read_bytes())
        self.catalog=dict(self.catalog,
            shops={**self.catalog['shops'],'4108':forge['shop'],'4287':xinfa['shop'],'4310':shenbing_voucher['shop'],
                   str(CHILD_GOLDEN_SHOP):child_gold['shop'],str(COMBINED_SHOP):child_combined['shop'],str(GEM_FRAGMENT_SHOP):gems['shop'],
                   **wenxin['shops'],**yanxin_shop['shops'],**exchange_shops,**qizhen_shops},
            shelves={**self.catalog['shelves'],'6419':forge['shelf'],**xinfa['shelves'],**shenbing_voucher['shelves'],
                     **child_gold['shelves'],**child_combined['shelves'],**gems['shelves'],**wenxin['shelves'],**yanxin_shop['shelves'],**exchange_shelves,**qizhen_shelves})
        qingmei=json.loads(QINGMEI_ITEM_POLICIES.read_bytes())
        if not(qingmei['read_only']and qingmei['stable']and qingmei['capture_complete'])or qingmei['missing_items']:
            raise ValueError('Incomplete original Qingmei item policies')
        self.qingmei_policies=qingmei['item_policies']
        if set(map(int,self.qingmei_policies))!={self.catalog['shelves'][str(sid)]['item_id']for sid in self.catalog['shops']['6001']['shelf_ids']}:
            raise ValueError('Original Qingmei shop item scope changed')
        from identity_supply_catalog import merge_personal_shops
        self.catalog=merge_personal_shops(self.catalog)
        from identity_tools import rows as identity_tool_rows
        # The old general item snapshot omitted the separate IdentityEquip
        # table. Exact current tool definitions now establish these shelves;
        # their original shop binding, price and conditions remain unchanged.
        tools=identity_tool_rows()
        self.catalog=dict(self.catalog,shelves=dict(self.catalog['shelves']))
        for key,row in self.catalog['shelves'].items():
            tool=tools.get(row['item_id'])
            if tool and row.get('item_name') is None:
                self.catalog['shelves'][key]=dict(row,item_name=tool['name'],item_kind='equipment')
        self.offers={};self.prices={};self.rejected={}
        for key,row in self.catalog['shelves'].items():
            try:offer,prices=self.quote(row)
            except PurchaseError as error:self.rejected[int(key)]=str(error);continue
            self.offers[int(key)]=offer;self.prices[int(key)]=prices
            if offer.purchase_limit and int(key) not in self.personal_limits:
                self.personal_limits[int(key)]=offer.purchase_limit
        emit('market_initialized',shops=len(self.catalog['shops']),offers=len(self.offers),unsupported=len(self.rejected),
            weekly_langwen=sorted(sid for sid in WEEKLY_LANGWEN if sid in self.offers))
    def quote(self,row,now=None):
        if row['source']['shop_ids']==[charm_shop.SHOP]:
            return charm_shop.quote(self,row,self.mall.store.wall_clock() if now is None else now)
        if row['source']['shop_ids']==[fashion_coupon.SHOP]:
            return fashion_coupon.quote(self.mall.store,row)
        source=row['source']
        victory=VICTORY_RULES.get(row['shelf_id'])
        if victory is not None:
            tid,price,limit,level,period=victory
            minimum,notice=VICTORY_ZHUOMO.get(row['shelf_id'],(0,''))
            condition=(f'if CheckActorMinLevel({level}) then return true else LuaSendNotice("{level}级以上才能购买") return false end') if level else ''
            if minimum:condition=f'if LuaGetEquipSlotAttrData(3,-1,0)>={minimum} then return true else LuaSendNotice("{notice}") return false end'
            if (source['shop_ids']!=[VICTORY_SHOP] or row['item_id']!=tid or row['quantity_per_unit']!=1
                or source['bound']!=1 or source['personal_limit']!=limit or source['personal_inventory_max']
                or source['refresh_mode']!=period or source['refresh_parameter']!='1-00:01'
                or any(source[k] for k in ('refresh_start','refresh_end','sale_end'))
                or source['buy_condition']!=condition or row['condition_blockers']!=(['buy_condition'] if level or minimum else [])
                or [c for c in row['costs'] if c['money_type']]!=[dict(money_type=16,cost_param1=price,price_param1=[unit for _,unit in MARKET_TIERS.get(row['shelf_id'],())],cost_range=0,cost_param2=[])]):
                raise PurchaseError('胜负令货架原条件或限购配置不符')
        song_shelf=None
        if SONG_SHOP in source['shop_ids']:
            song_shelf=exchange_shelves().get(row['shelf_id'])
            price=row['costs'][0]
            if (song_shelf!=(row['item_id'],price['cost_param1']) or source['shop_ids']!=[SONG_SHOP]
                    or row['quantity_per_unit']!=1 or source['bound']!=1
                    or price['money_type']!=SONG_COST_TYPE or price['cost_param2']
                    or any(source[key] for key in ('refresh_mode','refresh_start','refresh_end','refresh_parameter',
                                                  'init_num','inventory_max','personal_limit','random_weight','group_id'))):
                raise PurchaseError('宋钱货架的原始固定兑换规则未接通')
        qizhen=(any(shop in QIZHEN_PERSONAL_SHOPS for shop in source['shop_ids']) and not row['condition_blockers']
                and source['bound']==1 and not source['personal_inventory_max']
                and not any(source[k] for k in ('refresh_start','refresh_end','sale_end')))
        qingmei=(source['shop_ids']==[6001]and row['costs'][0]['money_type']==25 and source['bound']==1
            and source['buy_condition']==QINGMEI_BUY_CONDITION and row['condition_blockers']==['buy_condition'])
        if qingmei:
            policy=self.qingmei_policies[str(row['item_id'])]
            if (policy['kind']!=self.mall.store.policies[row['item_id']].kind or policy['binding']not in(0,1,2)
                or any(policy[k]for k in('expire_type','expire_duration','expire_type2','expire_duration2',
                                         'expire_cron_bytes','expire_cron2_bytes','count_limit_id'))):
                raise PurchaseError('青梅令商店物品时效或使用限制尚未恢复')
        hair_dye=(row['shelf_id'] in HAIR_DYE_WEEKLY and source['shop_ids']==[HAIR_DYE_SHOP]
                  and row['costs'][0]['money_type']==7 and row['costs'][0]['cost_param2']==[1801584]
                  and row['quantity_per_unit']==1 and source['bound']==1)
        feather=(source['shop_ids']==[4215] and row['costs'][0]['money_type']==7
                 and row['costs'][0]['cost_param2']==[1801119] and row['quantity_per_unit']==1 and source['bound']==1)
        seed=(row['shelf_id'] in farm.SEED_SHELVES and row['item_id']==farm.SEED_SHELVES[row['shelf_id']]
              and source['shop_ids']==[farm.FORESTER_SHOP,4293] and row['costs'][0]['money_type']==2
              and row['costs'][0]['cost_param1']==10000 and row['quantity_per_unit']==source['bound']==1
              and source['buy_condition']==QINGMEI_BUY_CONDITION and row['condition_blockers']==['buy_condition'])
        weekly=(((row['shelf_id']in WEEKLY_LANGWEN and source['shop_ids']==[4226]and row['costs'][0]['money_type']==29)
                 or(row['shelf_id']in QINGMEI_WEEKLY and qingmei) or hair_dye
                 or(row['shelf_id']in RAINBOW_FEATHER_WEEKLY and feather) or seed)
            and source['personal_limit']==WEEKLY_LIMITS[row['shelf_id']]
            and source['refresh_mode']==3 and source['refresh_parameter']=='1-00:01'
            and not source['personal_inventory_max']
            and not any(source[k]for k in('refresh_start','refresh_end','sale_end')))
        weekly=weekly or (qizhen and source['refresh_mode']==3 and source['refresh_parameter']=='1-00:01')
        if row['shelf_id']in WEEKLY_LIMITS and not weekly:raise PurchaseError('货架原周限购配置未恢复')
        shelf=row['shelf_id']
        if shelf in PAINT_PENDING_SHELVES:
            raise PurchaseError(PAINT_PENDING_SHELVES[shelf])
        refresh=self.material_exchange_refresh.get(shelf)
        weekly=weekly or refresh==3 or bool(victory and victory[4]==3)
        wenxin=source['shop_ids'] in ([4411],[4424])
        if wenxin and row['item_id'] not in self.wenxin_rewards:
            raise PurchaseError('文心兑换物品的使用规则尚未接入')
        voucher=(shelf in VOUCHER_RULES and source['shop_ids']==[VOUCHER_SHOP]
            and row['costs'][0]['money_type']==7 and row['costs'][0]['cost_param2']==[1801578]
            and row['quantity_per_unit']==1 and source['bound']==1
            and (row['item_id'],row['costs'][0]['cost_param1'],source['personal_limit'])==VOUCHER_RULES[shelf]
            and not source['personal_inventory_max'] and not any(source[k]for k in('refresh_start','refresh_end','sale_end')))
        treasure=(source['shop_ids']==[4215] and row['costs'][0]['money_type']==7
                 and row['costs'][0]['cost_param2']==[1801598] and row['costs'][0]['cost_param1']==1
                 and row['quantity_per_unit']==1 and source['bound']==1 and not source['personal_inventory_max']
                 and not any(source[k] for k in ('refresh_start','refresh_end','sale_end')))
        monthly=(((voucher and shelf in VOUCHER_MONTHLY) or
                 qizhen or
                 (treasure and shelf in TIANYI_TREASURE_MONTHLY
                  and source['personal_limit']==TIANYI_TREASURE_MONTHLY[shelf]) or
                 (wenxin and shelf in WENXIN_MONTHLY and source['personal_limit']==WENXIN_MONTHLY[shelf]
                  and not source['personal_inventory_max']
                  and not any(source[k] for k in ('refresh_start','refresh_end','sale_end'))))
                 and source['refresh_mode']==4 and source['refresh_parameter']=='1-00:01')
        monthly=monthly or refresh==4 or bool(victory and victory[4]==4)
        if shelf in WENXIN_MONTHLY and not monthly:raise PurchaseError('文心货架原月限购配置不符')
        dangjian=(source['shop_ids']==[DANGJIAN_SHOP] and row['costs'][0]['money_type']==15
                  and source['bound']==1 and not source['personal_inventory_max']
                  and not any(source[k]for k in('refresh_start','refresh_end','sale_end')))
        gongli_achievement=SHELF_ACHIEVEMENTS.get(shelf)
        if gongli_achievement is not None:
            _,required=gongli_rules()[gongli_achievement]
            condition=(f'if IsAchvComplete({gongli_achievement}) then return true else '
                       f'LuaSendNotice("功力值达成{required}可以购买") return false end')
            if (not dangjian or source['buy_condition']!=condition or row['condition_blockers']!=['buy_condition']
                or row['item_id']!=1801609 or row['quantity_per_unit']!=1 or row['costs'][0]['cost_param1']!=900):
                raise PurchaseError('顿悟兑换券原功力成就条件不符')
        scheduled=(dangjian and shelf in DANGJIAN_SCHEDULED and source['personal_limit']==DANGJIAN_SCHEDULED[shelf]
                   and source['refresh_mode']==5 and bool(source['refresh_parameter']))
        permanent=(shelf in self.material_exchange_limits and refresh is None) or (qizhen and source['personal_limit'] and not source['refresh_mode']
            and not source['refresh_parameter']) or (((voucher and shelf in VOUCHER_PERMANENT)or(qingmei and shelf in QINGMEI_PERMANENT)
                    or(dangjian and shelf in DANGJIAN_PERMANENT)or(feather and shelf in RAINBOW_FEATHER_PERMANENT)
                    or(treasure and shelf in TIANYI_TREASURE_PERMANENT))
            and source['personal_limit']==PERMANENT_LIMITS[shelf]and not source['refresh_mode']
            and not source['refresh_parameter']and not source['personal_inventory_max']
            and not any(source[k]for k in('refresh_start','refresh_end','sale_end')))
        if shelf in VOUCHER_RULES and not(permanent or monthly):raise PurchaseError('珍藏兑换券货架配置不符')
        if shelf in DANGJIAN_PERMANENT and not permanent or shelf in DANGJIAN_SCHEDULED and not scheduled:
            raise PurchaseError('荡剑币货架原限购配置不符')
        wenxin_level=wenxin and row['minimum_level'] and row['condition_blockers']==['buy_condition']
        import re as _mkt_re
        _lv=_mkt_re.fullmatch(r'if CheckActorMinLevel\((\d+)\) then return true else LuaSendNotice\("[^"]+"\) return false end',source.get('buy_condition',''))
        _lv_clean=bool(_lv and row['condition_blockers']==['buy_condition'] and not source['personal_inventory_max'] and not any(source[k] for k in ('refresh_start','refresh_end','sale_end')))
        daily=False
        level_gated=bool(_lv_clean and (
            (source['personal_limit']==0 and not source['refresh_mode'] and not source['refresh_parameter'])
            or (source['personal_limit']>0 and (
                (not source['refresh_mode'] and not source['refresh_parameter'])
                or (source['refresh_mode']==2 and source['refresh_parameter']=='00:01')
                or (source['refresh_mode']==3 and source['refresh_parameter']=='1-00:01')))))
        if level_gated:
            if self.role is None or self.role['level']<int(_lv.group(1)):raise PurchaseError('角色等级不足：'+str(_lv.group(1))+'级才能购买')
            row=dict(row,condition_blockers=[])
            if source['personal_limit']>0:
                if source['refresh_mode']==2:daily=True
                elif source['refresh_mode']==3:weekly=True
                else:permanent=True
        yannanfei_level=(shelf in YANNANFEI_SHELVES and source['shop_ids']==[YANNANFEI_SHELVES[shelf]]
                         and row['minimum_level']==YANNANFEI_MIN_LEVEL and row['condition_blockers']==['buy_condition']
                         and source['buy_condition']==f'if CheckActorMinLevel({YANNANFEI_MIN_LEVEL}) then return true else '
                         f'LuaSendNotice("{YANNANFEI_LEVEL_NOTICE}") return false end')
        linggu_achievement=shelf==LINGGU_AVATAR_SHELF and source['shop_ids']==[4332] and (
            source['buy_condition']==f'if IsAchvComplete({LINGGU_ACHIEVEMENT}) then return true else '
            f'LuaSendNotice("{LINGGU_AVATAR_NOTICE}") return false end') and row['condition_blockers']==['buy_condition']
        fuling=shelf in FULING_FASHIONS and source['shop_ids']==[4297] and row['condition_blockers']==['buy_condition']
        female_fashion=shelf==FEMALE_FASHION_SHELF and source['shop_ids']==[4391] and row['item_id']==1801503 and row['condition_blockers']==['buy_condition']
        if female_fashion and source['buy_condition']!=f'if ActorGenderIsMatching(0) then LuaSendNotice("{FEMALE_FASHION_NOTICE}") return false else return true end':
            raise PurchaseError('商城外观兑换原性别条件不符')
        if fuling:
            alternate, original=FULING_FASHIONS[shelf]
            condition=(f'if IsCollectFashionForever({alternate}) or IsCollectFashionForever({original}) '
                       f'then LuaSendNotice("{FULING_OWNED_NOTICE}") return false else return true end')
            if source['buy_condition']!=condition:
                raise PurchaseError('福灵商店原衣柜收录条件不符')
        festival_mount=(source['shop_ids']==[fashion_coupon.FESTIVAL_SHOP]
            and source['buy_condition']==fashion_coupon.MOUNT_CONDITION and row['condition_blockers']==['buy_condition'])
        if row['condition_blockers']and not(qingmei or seed or gongli_achievement is not None or wenxin_level or yannanfei_level or linggu_achievement or fuling or female_fashion or festival_mount or victory is not None) or source['limited'] or source['personal_limit']and not(daily or weekly or permanent or monthly or scheduled)or source['combine_limit']:
            raise PurchaseError('Conditional or limited shelf is not implemented')
        if source['reference_price'] or source['suit_subitems'] or source['time_limit_condition'] or any(source['teji']):
            raise PurchaseError('Dynamic or enhanced shelf is not implemented')
        active=[c for c in row['costs'] if c['money_type']]
        if len(active)!=1:raise PurchaseError('Multi-cost shelf is not implemented')
        cost=active[0]
        tiers=MARKET_TIERS.get(shelf,())
        if cost['price_param1']!=[unit for _,unit in tiers] or cost['cost_range'] or cost['cost_param1']<1:
            raise PurchaseError('Unsupported price rule')
        if song_shelf is not None:
            currency=SONG_WALLET
        elif cost['money_type']==7:
            if len(cost['cost_param2'])!=1:raise PurchaseError('Alternative exchange materials are not implemented')
            currency='item.'+str(cost['cost_param2'][0]);self.mall.store._item_currency(currency)
        else:
            if cost['cost_param2'] or cost['money_type'] not in CURRENCIES:raise PurchaseError('Unsupported market currency')
            currency=CURRENCIES[cost['money_type']]
        offer=Offer('market.shelf.'+str(row['shelf_id']),row['item_id'],row['quantity_per_unit'],currency,cost['cost_param1'],source['bound'])
        if daily:
            day=datetime.fromtimestamp((self.mall.store.wall_clock()if now is None else now)-60,LOCAL_TIME).date().strftime('%Y%m%d')
            offer=replace(offer,product_id=offer.product_id+'.day.'+day,purchase_limit=source['personal_limit'])
        elif weekly:
            # Original natural-week parameter1-00:01. Use the existing local
            # UTC+8 Monday convention, retaining the configured extra minute.
            day=datetime.fromtimestamp((self.mall.store.wall_clock()if now is None else now)-60,LOCAL_TIME).date()
            week=(day-timedelta(days=day.weekday())).strftime('%Y%m%d')
            offer=replace(offer,product_id=offer.product_id+'.week.'+week,purchase_limit=source['personal_limit'])
        elif monthly:
            month=voucher_month_start(self.mall.store.wall_clock()if now is None else now).strftime('%Y%m')
            offer=replace(offer,product_id=offer.product_id+'.month.'+month,purchase_limit=source['personal_limit'])
        elif scheduled:
            start,_=scheduled_period(source['refresh_parameter'],self.mall.store.wall_clock()if now is None else now)
            offer=replace(offer,product_id=f'{offer.product_id}.since.{start}',purchase_limit=source['personal_limit'])
        elif permanent:offer=replace(offer,purchase_limit=source['personal_limit'])
        self.mall.store._offer(offer)
        return offer,tuple(c['cost_param1'] if c['money_type'] else 0 for c in row['costs'])
    def _bought(self,identities):
        counts={sid:0 for sid in identities.values()}
        for receipt in self.mall.store.state.receipts.values():
            for line in self.mall.store._receipt_lines(receipt):
                sid=identities.get(line['product_id'].partition('.tier.')[0])
                if sid is not None:counts[sid]+=line['quantity']
        return counts
    def _order(self,shelf,offer,count):
        tiers=MARKET_TIERS.get(shelf)
        if tiers is None:return [(offer,count)]
        bought=self._bought({offer.product_id:shelf})[shelf]
        if bought+count>offer.purchase_limit:raise PurchaseError('Purchase limit exceeded')
        entries=[];previous_end=0
        for tier,(end,unit) in enumerate(tiers,1):
            quantity=max(0,min(bought+count,end)-max(bought,previous_end))
            if quantity:
                priced=replace(offer,product_id=f'{offer.product_id}.tier.{tier}',unit_price=unit,
                    purchase_limit=end-previous_end)
                entries.append((priced,quantity))
            previous_end=end
        return entries
    def limit_rows(self):
        now=self.mall.store.wall_clock()
        identities={self.quote(self.catalog['shelves'][str(sid)],now)[0].product_id:sid
            for sid in self.personal_limits if sid in self.offers}
        counts=self._bought(identities)
        # 32D7510 adds iStock to the catalog limit before subtracting dwCount.
        next_month=int((voucher_month_start(now)+timedelta(days=31)).replace(day=1).timestamp())
        rows=[]
        local_day=datetime.fromtimestamp(now-60,LOCAL_TIME).date()
        next_week=int(datetime.combine(local_day+timedelta(days=7-local_day.weekday()),
                                       datetime.min.time(),tzinfo=LOCAL_TIME).timestamp())+60
        for sid,count in counts.items():
            source=self.catalog['shelves'][str(sid)]['source']
            previous=0
            refresh=next_month if sid in VOUCHER_MONTHLY or sid in WENXIN_MONTHLY or sid in TIANYI_TREASURE_MONTHLY else 0
            if source['shop_ids']==[charm_shop.SHOP] and source['refresh_mode']==4:
                refresh=charm_shop.next_refresh(now)
            if source['shop_ids']==[YANXIN_SHOP] and source['refresh_mode']==3:refresh=next_week
            if sid in RAINBOW_FEATHER_WEEKLY or sid in farm.SEED_SHELVES:refresh=next_week
            if sid in VICTORY_RULES:refresh={3:next_week,4:next_month}[VICTORY_RULES[sid][4]]
            if sid in self.material_exchange_refresh:
                refresh={3:next_week,4:next_month}[self.material_exchange_refresh[sid]]
            if source['shop_ids'][0] in QIZHEN_PERSONAL_SHOPS:
                refresh={0:0,3:next_week,4:next_month}[source['refresh_mode']]
            if sid in DANGJIAN_SCHEDULED:
                previous,refresh=scheduled_period(source['refresh_parameter'],now)
            rows.append(dict(shelf_id=sid,bought=count,refresh=refresh,last_refresh=previous,stock=0))
        return rows
    def limits(self):return build_personal_limits(self.limit_rows())
    def allowed_shop(self,shop):
        row=self.catalog['shops'].get(str(shop))
        if not row or row['attributes'].get('bCarryOn')!='SHOP_CARRY_ON_TYPE_PERSON':return False
        refresh=row['attributes'].get('eShopRefreshType','SRT_NORMAL')
        if shop in (SONG_SHOP,charm_shop.SHOP):
            return refresh=='SRT_DYNAMIC' and any(sid in self.offers for sid in row['shelf_ids'])
        return refresh=='SRT_NORMAL'
    def stocks(self,shop):
        if not self.allowed_shop(shop):return []
        stocks=[]
        for sid in self.catalog['shops'][str(shop)]['shelf_ids']:
            row=self.catalog['shelves'][str(sid)];source=row['source']
            if shop==SONG_SHOP and (sid not in exchange_shelves() or sid not in self.offers):continue
            if row.get('item_name') is None:continue
            # Item definitions and buy conditions live in the original client.
            # Missing a supported purchase rule must not erase the shelf.
            # The client reads the configured tier prices and the separate
            # personal limit snapshot to price an order across tiers.
            if source['limited'] or source['reference_price'] or source['suit_subitems']:continue
            if (sid not in MARKET_TIERS or sid not in self.offers) and any(
                c['price_param1'] or c['cost_range'] or c['cost_param1']<0 for c in row['costs']):continue
            prices=tuple(c['cost_param1'] if c['money_type'] else 0 for c in row['costs'])
            stocks.append(NpcShopStock(sid,price=prices,original_price=prices))
        return stocks
    def handle_request(self,mid,inner):
        if mid!=0x37de or len(inner)<29:return None
        action=inner[28]
        if action==9:
            shops=decode_group_request(inner,self.owner);children=[]
            key=tuple(shops);now=self.clock()
            if now-self.group_replies.get(key,-1e9)<.5:return []
            self.group_replies[key]=now
            if len(self.group_replies)>64:self.group_replies.pop(next(iter(self.group_replies)))
            for shop in shops:
                valid=self.allowed_shop(shop);stocks=self.stocks(shop)
                if valid:self.opened.add(shop)
                children.append((shop,stocks,0 if valid else -1))
            self.emit('market_group_open',shops=shops,stock_counts=[len(c[1]) for c in children])
            # Unsupported background refreshes (e.g.4063) must not receive an
            # empty/error child union. The client echoed that raw response and
            # disconnected in session327472ce before crashing. Keep the prior
            # unsupported-query behavior until that native error path is fixed.
            if not any(error==0 and stocks for _,stocks,error in children):
                self.emit('market_group_unsupported',shops=shops)
                return []
            #6CD emits EVENT_PLAYER_MONEY_UPDATE even when unchanged. The market
            # callback queries this group again, so never send money on a read.
            group=build_group_response(children,dynamic_shops=(SONG_SHOP,charm_shop.SHOP))
            synced={s for s,_,err in children if err==0 and s in self.limit_sync_shops}
            if synced=={farm.FORESTER_SHOP}:
                # Keep the existing grouped reply last when the seed shop adds a limit packet.
                return [self.limits(),group]
            return [group,self.limits()] if synced else [group]
        if action not in (1,2):return None
        if len(inner)<37:return None
        npc=int.from_bytes(inner[29:37],'big')
        scope=None
        if npc:
            if (self.npcs is None or self.npcs.map_id!=farm.MAP or (npc>>48)&15!=2
                    or int.from_bytes(inner[37:41],'big')!=farm.FORESTER_SHOP):
                return None
            point=self.npcs.interaction_point(npc)
            if point and point['template_id']==farm.FORESTER_TEMPLATE:
                scope=(self.npcs.scene,npc)
        if action==1:
            if npc:
                shop=decode_npc_shop_open_request(inner,self.owner)['shop_id']
                valid=scope is not None and self.allowed_shop(shop)
                self.forester_open=scope if valid else None
            else:
                shop=decode_global_open_request(inner,self.owner)
                valid=self.allowed_shop(shop)
                if valid:self.opened.add(shop)
            stocks=self.stocks(shop) if valid else ()
            self.emit('market_open',shop=shop,shelves=len(stocks),error=0 if valid else -1)
            replies=[build_npc_shop_open_response(npc,shop,stocks,error=0 if valid else -1,
                                                 dynamic=int(valid and shop in (SONG_SHOP,charm_shop.SHOP)),allow_global=True)]
            return [*replies,self.limits()]if valid and shop in self.limit_sync_shops else replies
        request=decode_npc_shop_buy_request(inner,self.owner,allow_global=True)
        shop,shelf,count=(request[k] for k in ('shop_id','shelf_id','count'))
        error=0;reason=None;committed=False
        try:
            # The original Penguin panel loads its shop locally and sends action 2
            # without an action 1 or 9 open. Shelf ownership and all costs still apply.
            opened=(scope is not None and self.forester_open==scope) if npc else (
                shop in self.opened or shop in self.penguin_race_shops or shop in (charm_shop.SHOP,YANXIN_SHOP))
            if not self.allowed_shop(shop) or not opened:
                raise PurchaseError('Market shop is not open')
            if (shelf not in self.catalog['shops'][str(shop)]['shelf_ids']
                    or shop==SONG_SHOP and shelf not in exchange_shelves()):raise PurchaseError('Unsupported shelf')
            if shelf not in self.offers:raise PurchaseError(self.rejected.get(shelf,'Unsupported shelf'))
            maximum=self.catalog['shelves'][str(shelf)]['source']['max_buy_num']
            if maximum and count>maximum:raise PurchaseError('Purchase count exceeds original limit')
            token='market:'+self.nonce+':'+hashlib.sha256(inner).hexdigest()
            with self.lock:
                if shop in (DANGJIAN_SHOP,HAIR_DYE_SHOP,VICTORY_SHOP,farm.FORESTER_SHOP,*WENXIN_SHOPS,YANXIN_SHOP,*QIZHEN_PERSONAL_SHOPS) or shop in self.material_exchange_shops or shelf in QINGMEI_PERMANENT:
                    self.mall.store.assert_current_save()
                if token not in self.mall.store.state.receipts:
                    shelf_row=self.catalog['shelves'][str(shelf)]
                    item_cost=None
                    if shop==fashion_coupon.SHOP:
                        fashion_coupon.check_purchase(shelf_row,self.mall.store.state,self.role,self.mall.store.wall_clock())
                        coupon,=shelf_row['costs'][0]['cost_param2']
                        item_cost=(coupon,count)
                    if shop==fashion_coupon.FESTIVAL_SHOP and shelf_row['source']['buy_condition']==fashion_coupon.MOUNT_CONDITION:
                        from achievement_progress import completed
                        if fashion_coupon.MOUNT_ACHIEVEMENT not in completed(self.mall.store.state):
                            raise PurchaseError(fashion_coupon.MOUNT_NOTICE)
                    if shop==charm_shop.SHOP:
                        charm_shop.check(shelf_row,self.mall.store.state,self.role)
                    achievement=SHELF_ACHIEVEMENTS.get(shelf)
                    if achievement is not None and achievement not in self.mall.store.state.gongli_achievements:
                        _,required=gongli_rules()[achievement]
                        raise PurchaseError(f'功力值达成{required}可以购买')
                    if shelf==LINGGU_AVATAR_SHELF and (self.mall.store.wall_clock()<LINGGU_OPEN_AT
                            or LINGGU_ACHIEVEMENT not in self.mall.store.state.wardrobe_achievements):
                        raise PurchaseError(LINGGU_AVATAR_NOTICE)
                    if shelf in FULING_FASHIONS and any(self.mall.store.state.fashion_owned.get(fid)==0
                            for fid in FULING_FASHIONS[shelf]):
                        raise PurchaseError(FULING_OWNED_NOTICE)
                    if (shelf_row['source']['buy_condition']==QINGMEI_BUY_CONDITION
                        and (self.role is None or self.role['level']<31)):
                        raise PurchaseError('31级以上才能购买')
                    if shop in WENXIN_SHOPS and shelf_row['minimum_level'] and (
                            self.role is None or self.role['level']<shelf_row['minimum_level']):
                        raise PurchaseError(f"{shelf_row['minimum_level']}级以上才能购买")
                    victory=VICTORY_RULES.get(shelf)
                    if victory is not None and victory[3] and (self.role is None or self.role['level']<victory[3]):
                        raise PurchaseError(f'{victory[3]}级以上才能购买')
                    zhuomo=VICTORY_ZHUOMO.get(shelf)
                    if zhuomo and zhuomo[0]:
                        if self.role is None:raise PurchaseError(zhuomo[1])
                        from native_longzhu import normalize
                        slots=normalize(self.mall.store.state.cultivation['longzhu'],self.role['career'])['slots']
                        if min(row['zhuomo_level'] for row in slots)<zhuomo[0]:raise PurchaseError(zhuomo[1])
                    if shelf in YANNANFEI_SHELVES and (self.role is None or self.role['level']<YANNANFEI_MIN_LEVEL):
                        raise PurchaseError(YANNANFEI_LEVEL_NOTICE)
                    if shelf==FEMALE_FASHION_SHELF and (self.role is None or int.from_bytes(bytes.fromhex(self.role['model'])[:4],'big')==0):
                        raise PurchaseError(FEMALE_FASHION_NOTICE)
                    offer,_=self.quote(shelf_row,self.mall.store.wall_clock())
                    if shop==SONG_SHOP:
                        held,=struct.unpack_from('>Q',self.mall.money_template,20+8*(MONEY_TYPES+SONG_MONEY_SLOT))
                        if offer.unit_price*count>self.mall.store.state.wallets.get(SONG_WALLET,0)-held:
                            raise PurchaseError('宋钱余额不足')
                    entries=self._order(shelf,offer,count)
                    committed=self.mall.store.purchase_cart(entries,token,
                        weekly_level=self.role['level'] if self.role is not None else None,item_cost=item_cost)
        except OSError:
            if shop!=fashion_coupon.SHOP:raise
            error=-1;reason='外观折扣商店保存失败，请重试。'
        except PurchaseError as exc:error=-1;reason=str(exc)
        if not error:self.mall._restore()
        self.emit('market_purchase',shop=shop,shelf=shelf,count=count,error=error,reason=reason,new_commit=committed)
        result=build_npc_shop_buy_response(npc,shop,shelf,count,stock=0,error=error,allow_global=True)
        if reason and (shop==fashion_coupon.SHOP or reason in (LINGGU_AVATAR_NOTICE,FULING_OWNED_NOTICE,YANNANFEI_LEVEL_NOTICE,FEMALE_FASHION_NOTICE,fashion_coupon.MOUNT_NOTICE,*PAINT_PENDING_SHELVES.values(),*(notice for minimum,notice in VICTORY_ZHUOMO.values() if minimum))):
            from native_system_chat import build_system_chat
            return [build_system_chat(reason,server_time=int(self.mall.store.wall_clock())),result]
        extra_sync=[]
        if not error and getattr(self.offers.get(shelf),'currency',None)=='xiuwei':
            from jingmai_protocol import build_xiuwei_sync
            extra_sync=[build_xiuwei_sync(self.mall.store.state.wallets.get('xiuwei',0))]
        elif not error and getattr(self.offers.get(shelf),'currency',None)=='points':
            extra_sync=[self.mall.account()]
        replies=[result]if error else[*self.mall.snapshot_packets(),self.mall.money(),*extra_sync,result]
        return [*replies,self.limits()]if shelf in self.personal_limits and not error else replies

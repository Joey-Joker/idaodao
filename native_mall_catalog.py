"""Server-side quotes from original native goods; never trust request prices."""
import json,re
import time
from datetime import datetime
from pathlib import Path
from career_transfer_rules import BOX_PRODUCT
from gift_decoded_cached_rules import (
    PENDING_SPECIAL_OFFER_BOXES,SPECIAL_OFFER_UNAVAILABLE,
    ZANHUA_GIFT,ZANHUA_GIFT_UNAVAILABLE,
)
from native_purchase_store import ItemPolicy,Offer
from native_role_face import GENDER_CHANGE_PILLS
from mall_period_policy import LOCAL_TIME,period_suffix
from mall_sale_time import DRAW_TICKET_UNAVAILABLE,load_draw_ticket_sale,load_sale_windows,load_tianji_sale,sale_reason
from mall_promotions import load_promotions
from mall_purchase_conditions import evaluate_condition
from offline_gift_probability import ENABLED as OFFLINE_PROGRESSIVE_GIFTS

ROOT=Path(__file__).resolve().parent/'static/mall'
CURRENCIES={0:'points',1:'bound_points',2:'score'}
# Optional materials in HouseFsMaterialTable category 40002.
PENDING_HOUSE_BUILD_ITEMS=frozenset((575003,575004))
HOUSE_BUILD_ITEM_UNAVAILABLE='house_build_item_consumer_pending'
HOUSE_BUILD_ITEM_PURCHASE_NOTICE='额外风水材料暂不可提交，本次未扣款。'
SHIP_SAIL_PAINT=9100501
SHIP_SAIL_PAINT_UNAVAILABLE='ship_sail_paint_target_unavailable'
SHIP_SAIL_PAINT_PURCHASE_NOTICE='当前没有尚待解锁的可用船帆配色，本次未扣款。'
GENDER_CHANGE_SESSION_UNAVAILABLE='gender_change_session_unavailable'
GENDER_CHANGE_SESSION_NOTICE='当前会话不满足体型变更条件，本次未扣款。'
PARTNER_TRAINING_BOOK=3330203
PAINT_DRAW_TICKET=3000511
QINGLONG_TICKET_PRODUCT=11491
PAINT_DRAW_UNAVAILABLE='hair_paint_draw_pending'
PAINT_DRAW_PURCHASE_NOTICE='青丝绘彩的抽取规则尚待核实，本次未扣款。'
YANXIN_GIFTS=frozenset((2491891,2491892))
YANXIN_GIFT_UNAVAILABLE='yanxin_scroll_consumer_pending'
YANXIN_GIFT_PURCHASE_NOTICE='衍心卷的衍心规则尚待核实，本次未扣款。'
RALLY_ITEMS=frozenset((2490081,9554041))
RALLY_UNAVAILABLE='family_and_alliance_rally_pending'
RALLY_PURCHASE_NOTICE='当前会话无法进行联机召集，本次未扣款。'
RALLY_USE_NOTICE='当前会话无法进行联机召集，召集令已保留。'
QIZHEN_TOKEN=3000392
QIZHEN_DRAW_UNAVAILABLE='qizhen_draw_pending'
QIZHEN_PURCHASE_NOTICE='琳琅奇珍的抽取规则尚待核实，本次未扣款。'
WOMEN_ONLY_NOTICE='仅限成女、少女玩家购买'
WOMEN_ONLY_CONDITION=(
    f'if ActorGenderIsMatching(0) then LuaSendNotice("{WOMEN_ONLY_NOTICE}") return false else return true end'
)
WARDROBE_OWNED_NOTICE='已拥有该外观'
WARDROBE_CONDITION=re.compile(
    r'if not IsAchvComplete\(([1-9]\d*)\) then return true else LuaSendNotice\("已拥有该外观"\) return false end'
)
# StoreCombineLimitCfgTable groups 1 and 2, with period 2 and 15 purchases each.
COMBINED_WEEKLY_GROUPS={1:(10493,10494),2:(10495,10496)}
STEP_PRODUCT=3514
# CommodityStepPrice row 3; the original calculator extends the final price.
STEP_PRICES=((10,300),(20,750),(30,1200),(40,2000),(50,3000))
TREASURE_BOX_PRODUCTS={11603:2491817,11604:2491818}
LINGSHI_BUY_ACTIVITIES={10660:'7',10661:'8'}
LINGSHI_BUY_CONDITION='if CheckActorMinLevel(120) then return true else LuaSendNotice("120级以上才能购买") end '
WENXIN_BUY_LEVEL=92
WENXIN_BUY_PRODUCTS=frozenset((24001,24002))
WENXIN_BUY_NOTICE='92级以上才能购买'
WENXIN_BUY_CONDITION=f'if CheckActorMinLevel({WENXIN_BUY_LEVEL}) then return true else LuaSendNotice("{WENXIN_BUY_NOTICE}") end '
# 原两种四盟令均为 GET 后21天；库存发放器已支持该倒计时。
ALLIANCE_TIMED_TOKENS=frozenset((3333043,3333044))

class CatalogError(ValueError):
    pass

class MallCatalog:
    def __init__(self,root=ROOT):
        catalog_raw=(root/'catalog.json').read_bytes()
        self.products={r['id']:r for r in json.loads(catalog_raw)['products']}
        self.sale_windows=load_sale_windows(root,catalog_raw,self.products)
        self.tianji_windows=load_tianji_sale(root,self.products)
        self.draw_ticket_windows=load_draw_ticket_sale(root,self.products)
        self.promotions=load_promotions(root,catalog_raw)
        wardrobe_rules=json.loads((root/'wardrobe_purchase_rules_20261118.json').read_bytes())
        if wardrobe_rules['schema']!='mall-wardrobe-purchase-rules-v1':
            raise ValueError('Unsupported wardrobe purchase rules')
        self.wardrobe_rules=wardrobe_rules['products']
        self.items=json.loads((root/'item_catalog.json').read_text(encoding='utf-8'))['items']
        dabei_ov=root.parent/'shenbing/dabei_shenjian_1223.json'
        if dabei_ov.is_file():
            self.items.update(json.loads(dabei_ov.read_text(encoding='utf-8')).get('items',{}))
        act_ov=root.parent/'activities_1228.json'
        if act_ov.is_file():
            self.items.update(json.loads(act_ov.read_text(encoding='utf-8')).get('items',{}))
        self.timed_items=json.loads((root/'item_lifetimes.json').read_text(encoding='utf-8'))['items']
        self.policies={}
        for key,r in self.items.items():
            kind=r['kind']
            if kind not in ('normal','equipment'):continue
            stack=1 if kind=='equipment' else max(1,min(65535,r['stack_limit']))
            self.policies[int(key)]=ItemPolicy(kind,stack,r['durability'] or 0,allowed_flags=(0,1))
        from identity_tools import policies as tool_policies
        self.policies.update(tool_policies())
        from dataclasses import replace
        from gift_finite_use_rules import SOURCES
        for tid,uses in SOURCES.items():
            self.policies[tid]=replace(self.policies[tid],use_count=uses)

    def quote(self,row,*,now=None,level=None,role_model=None,first_buy=False,purchased_count=0,completed_achievements=None,
              rally_available=False,purchase_context=None,ship_paint_available=False,gender_change_available=False,
              qinglong_available=False):
        p=self.products.get(row['commodity_id'])
        if p is None:raise CatalogError('commodity_not_found')
        # Complex promotion, scripted and time-limited grants require their
        # own verified native rules. Unknown strings are not empty conditions.
        if p['buy_exec']!='':raise CatalogError('scripted_or_unknown_condition')
        if p['buy_condition']==WOMEN_ONLY_CONDITION:
            # The first i32 of the saved role model is the native gender 0/1/2.
            gender=role_model[:8] if role_model is not None else ''
            if gender not in ('00000000','00000001','00000002'):
                raise CatalogError('actor_gender_required')
            if gender=='00000000':
                raise CatalogError('actor_gender_mismatch')
        elif condition:=WARDROBE_CONDITION.fullmatch(p['buy_condition']):
            rule=self.wardrobe_rules.get(str(p['id']))
            if rule is None or rule['achievement']!=int(condition[1]):
                raise CatalogError('scripted_or_unknown_condition')
            if completed_achievements is None:
                raise CatalogError('actor_achievement_required')
            if int(condition[1]) in completed_achievements:
                raise CatalogError('fashion_already_owned')
        elif p['id'] in LINGSHI_BUY_ACTIVITIES and p['buy_condition']==LINGSHI_BUY_CONDITION:
            from native_fitting_lottery import market_draw_catalog
            activity=market_draw_catalog()['activities'][LINGSHI_BUY_ACTIVITIES[p['id']]]
            if level is None:raise CatalogError('actor_level_required')
            if level<activity['nLevelLimit']:raise CatalogError('actor_level_too_low')
            stamp=datetime.fromtimestamp(time.time() if now is None else now,LOCAL_TIME).strftime('%Y-%m-%d %H:%M:%S')
            if stamp<activity['sStartTime']:raise CatalogError('sale_not_started')
            if stamp>activity['sEndTime']:raise CatalogError('sale_ended')
        elif p['id'] in WENXIN_BUY_PRODUCTS and p['buy_condition']==WENXIN_BUY_CONDITION:
            if level is None:raise CatalogError('actor_level_required')
            if level<WENXIN_BUY_LEVEL:raise CatalogError('wenxin_purchase_level_too_low')
        elif p['buy_condition']:
            reason=evaluate_condition(p['buy_condition'],level=level,context=purchase_context)
            if reason:raise CatalogError(reason)
        if p['id']in TREASURE_BOX_PRODUCTS:
            from gift_weighted_rules import load_treasure_rules
            item=TREASURE_BOX_PRODUCTS[p['id']]
            rule=load_treasure_rules().get(str(item))
            if not rule or rule['mode']!='native_weighted_refreshing':
                raise CatalogError('item_consumer_not_recovered')
        if p['off_sell']:raise CatalogError('off_sell')
        if p['buy_from_daojucheng']:
            from medal_calendar import checkout_issue
            issue=checkout_issue(p,time.time() if now is None else now)
            if issue:raise CatalogError(issue)
        if p['id'] in self.draw_ticket_windows:
            draw_window=self.draw_ticket_windows[p['id']]
            reason=sale_reason(draw_window,now) if draw_window is not None else None
            if reason:raise CatalogError(reason)
            if p['id'] != QINGLONG_TICKET_PRODUCT or not qinglong_available:
                raise CatalogError(DRAW_TICKET_UNAVAILABLE)
        tianji=self.tianji_windows.get(p['id'])
        if tianji is not None:
            reason=sale_reason(tianji,now)
            if reason:raise CatalogError(reason)
            if level is None:raise CatalogError('actor_level_required')
            if level<tianji['level']:raise CatalogError('actor_level_too_low')
            raise CatalogError('item_consumer_not_recovered')
        window=self.sale_windows.get(p['id'])
        if window is not None:
            reason=sale_reason(window,now)
            if reason:raise CatalogError(reason)
        elif p['sell_duration'] or p['sell_time_type']:
            raise CatalogError('special_sale_rules_not_recovered')
        if p.get('accumulate_limit',1) or any(p[k] for k in ('buy_from_daojucheng','server_limit_count')):
            raise CatalogError('special_sale_rules_not_recovered')
        if p['combine_limit'] and (
            p['id'] not in COMBINED_WEEKLY_GROUPS.get(p['combine_limit_cfg'], ())
            or (p['personal_limit_period'],p['personal_limit_count'])!=(2,15)
        ):
            raise CatalogError('special_sale_rules_not_recovered')
        limit=p['personal_limit_count']
        if limit and (p['personal_limit_period'] not in (1,2,3,4) or type(limit) is not int or limit<1):
            raise CatalogError('periodic_limit_rules_not_recovered')
        suffix=period_suffix(p['personal_limit_period'],now) if limit else ''
        promotion=self.promotions.get(p['id'])
        if promotion and promotion['activity']:raise CatalogError('purchase_activity_reward_not_recovered')
        first=promotion['first']if first_buy and promotion and 'first'in promotion else None
        # Native2EF8588/2EF8599 selects the absolute discount field, even zero.
        price=0 if p['is_free'] else p['discount'] if p['use_discount'] else p['price']
        if type(price) is not int or price<0 or p['currency_id'] not in CURRENCIES:raise CatalogError('invalid_catalog_price')
        if type(row['count']) is not int or not 1<=row['count']<=65535:raise CatalogError('invalid_quantity')
        tier_lines=[]
        if p['step_price_id']:
            if (p['id'],p['step_price_id'],p['personal_limit_period'],limit)!=(STEP_PRODUCT,3,2,9999) or promotion:
                raise CatalogError('special_sale_rules_not_recovered')
            remaining=row['count']
            for tier,(end,unit) in enumerate(STEP_PRICES,1):
                quantity=remaining if tier==len(STEP_PRICES) else min(remaining,max(0,end-purchased_count))
                if quantity:
                    tier_lines.append((tier,quantity,unit))
                    purchased_count+=quantity
                    remaining-=quantity
                if not remaining:
                    break
        # Native iPrice is the row total. An unused first-buy price applies
        # once; its separate receipt line preserves exact quantities and cost.
        total=price*row['count']if first is None else first['price']+price*(row['count']-1)
        if tier_lines:total=sum(quantity*unit for _,quantity,unit in tier_lines)
        if row['price']!=total or row['price_type']!=(p['currency_id']if first is None else first['currency']):raise CatalogError('price_mismatch')
        if not p['items']:raise CatalogError('no_physical_items')
        grants=[]
        for i,item in enumerate(p['items']):
            identity=f'c{p["id"]}.{i}{suffix}'
            if i==0 and tier_lines:
                grants.extend((item,f'{identity}.step{tier}',quantity,unit,None)
                              for tier,quantity,unit in tier_lines)
            elif i==0 and first is not None:
                grants.append((item,identity+'.first',1,first['price'],1))
                if row['count']>1:grants.append((item,identity,row['count']-1,price,limit or None))
            else:grants.append((item,identity,row['count'],price if i==0 else 0,limit if i==0 and limit else None))
        if promotion and promotion['bonus_item']:
            grants.append((dict(template_id=promotion['bonus_item'],count=promotion['bonus_count']),
                           f'c{p["id"]}.bonus{suffix}',row['count'],0,None))
        if first is not None:
            grants.append((dict(template_id=promotion['first_bonus_item'],count=promotion['first_bonus_count']),
                           f'c{p["id"]}.first_bonus{suffix}',1,0,None))
        offers=[]
        for item,identity,quantity,unit_price,purchase_limit in grants:
            tid=item['template_id'];count=item['count']
            if tid in PENDING_SPECIAL_OFFER_BOXES and tid not in OFFLINE_PROGRESSIVE_GIFTS:raise CatalogError(SPECIAL_OFFER_UNAVAILABLE)
            if tid == ZANHUA_GIFT and tid not in OFFLINE_PROGRESSIVE_GIFTS:raise CatalogError(ZANHUA_GIFT_UNAVAILABLE)
            if tid in PENDING_HOUSE_BUILD_ITEMS:raise CatalogError(HOUSE_BUILD_ITEM_UNAVAILABLE)
            if tid == SHIP_SAIL_PAINT and not ship_paint_available:raise CatalogError(SHIP_SAIL_PAINT_UNAVAILABLE)
            if tid in GENDER_CHANGE_PILLS and not gender_change_available:raise CatalogError(GENDER_CHANGE_SESSION_UNAVAILABLE)
            if tid in RALLY_ITEMS and not rally_available:raise CatalogError(RALLY_UNAVAILABLE)
            if tid not in self.policies or type(count) is not int or count<=0:raise CatalogError('unsupported_item')
            if str(tid) in self.timed_items and (p['id'],tid)!=(BOX_PRODUCT,180956):
                from timed_fashion_catalog import enabled_ids
                if tid not in ALLIANCE_TIMED_TOKENS and tid not in enabled_ids():raise CatalogError('item_lifetime_not_recovered')
            offers.append((Offer(identity,tid,count,CURRENCIES[p['currency_id']],unit_price,int(bool(p['bound'])),
                                 purchase_limit=purchase_limit),quantity))
        return offers

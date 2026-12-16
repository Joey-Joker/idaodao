"""Server-side quotes from original native goods; never trust request prices."""
import json,re
from pathlib import Path
from native_purchase_store import ItemPolicy,Offer
from mall_period_policy import period_suffix
from mall_sale_time import load_sale_windows,sale_reason

ROOT=Path(__file__).resolve().parent/'static/mall'
CURRENCIES={0:'points',1:'bound_points',2:'score'}
# 这三款原等级条件虽已恢复，但随机保底或宋钱周利润消费者尚缺，先在扣款前拒绝。
PENDING_LEVEL_CONSUMERS={11603,11604,6759}

class CatalogError(ValueError):
    pass

class MallCatalog:
    def __init__(self,root=ROOT):
        catalog_raw=(root/'catalog.json').read_bytes()
        self.products={r['id']:r for r in json.loads(catalog_raw)['products']}
        self.sale_windows=load_sale_windows(root,catalog_raw,self.products)
        self.items=json.loads((root/'item_catalog.json').read_text(encoding='utf-8'))['items']
        self.timed_items=json.loads((root/'item_lifetimes.json').read_text(encoding='utf-8'))['items']
        self.policies={}
        for key,r in self.items.items():
            kind=r['kind']
            if kind not in ('normal','equipment'):continue
            stack=1 if kind=='equipment' else max(1,min(65535,r['stack_limit']))
            self.policies[int(key)]=ItemPolicy(kind,stack,r['durability'] or 0,allowed_flags=(0,1))
        from identity_tools import policies as tool_policies
        self.policies.update(tool_policies())

    def quote(self,row,*,now=None,level=None):
        p=self.products.get(row['commodity_id'])
        if p is None:raise CatalogError('commodity_not_found')
        # Complex promotion, scripted and time-limited grants require their
        # own verified native rules. Unknown strings are not empty conditions.
        if p['buy_exec']!='':raise CatalogError('scripted_or_unknown_condition')
        if p['buy_condition']:
            condition=re.fullmatch(r'\s*return\s+CheckActorMinLevel\(\s*([1-9]\d*)\s*\)\s*;?\s*',p['buy_condition'])
            if condition is None:raise CatalogError('scripted_or_unknown_condition')
            if level is None:raise CatalogError('actor_level_required')
            if level<int(condition[1]):raise CatalogError('actor_level_too_low')
            if p['id']in PENDING_LEVEL_CONSUMERS:raise CatalogError('item_consumer_not_recovered')
        if p['off_sell']:raise CatalogError('off_sell')
        window=self.sale_windows.get(p['id'])
        if window is not None:
            reason=sale_reason(window,now)
            if reason:raise CatalogError(reason)
        elif p['sell_duration'] or p['sell_time_type']:
            raise CatalogError('special_sale_rules_not_recovered')
        if p.get('accumulate_limit',1) or any(p[k] for k in ('step_price_id','buy_from_daojucheng','server_limit_count','combine_limit')):
            raise CatalogError('special_sale_rules_not_recovered')
        limit=p['personal_limit_count']
        if limit and (p['personal_limit_period'] not in (1,2,3,4) or type(limit) is not int or limit<1):
            raise CatalogError('periodic_limit_rules_not_recovered')
        suffix=period_suffix(p['personal_limit_period'],now) if limit else ''
        # Native2EF8588/2EF8599 selects the absolute discount field, even zero.
        price=0 if p['is_free'] else p['discount'] if p['use_discount'] else p['price']
        if type(price) is not int or price<0 or p['currency_id'] not in CURRENCIES:raise CatalogError('invalid_catalog_price')
        if type(row['count']) is not int or not 1<=row['count']<=65535:raise CatalogError('invalid_quantity')
        # Native iPrice is the row total (e.g. three 4800-point bags send14400).
        # Offer still carries the authoritative UNIT price for purchase_cart.
        if row['price']!=price*row['count'] or row['price_type']!=p['currency_id']:raise CatalogError('price_mismatch')
        if not p['items']:raise CatalogError('no_physical_items')
        offers=[]
        for i,item in enumerate(p['items']):
            tid=item['template_id'];count=item['count']
            if tid not in self.policies or type(count) is not int or count<=0:raise CatalogError('unsupported_item')
            if str(tid) in self.timed_items:
                from timed_fashion_catalog import enabled_ids
                if tid not in enabled_ids():raise CatalogError('item_lifetime_not_recovered')
            offers.append((Offer(f'c{p["id"]}.{i}{suffix}',tid,count,CURRENCIES[p['currency_id']],
                                 price if i==0 else 0,int(bool(p['bound'])),
                                 purchase_limit=limit if i==0 and limit else None),row['count']))
        return offers
